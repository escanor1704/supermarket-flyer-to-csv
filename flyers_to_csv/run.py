# run.py - runs the whole pipeline with one command
#
# How it works:
#   python run.py             download -> which weeks are new? -> for every new week: read, check, save -> report -> clean-up
#   python run.py structure   start again at one stage (for the week of the last run), e.g. after fixing an error
#   The result is one CSV file per week in data/output (offers_2026-W47.csv) with all stores together.
#   A week that is already there is skipped. To make a week again, delete its file and run again.
#   A store is also made again when its weekly flyer was downloaded after the week's file was made
#   (python pipeline/ingest.py 53, or a wrong weekly flyer replaced): its offers are replaced, the other stores stay.
#   If Kaufland fails the run stops; if Netto, Lidl or Penny fails, they are skipped and the rest goes on.
#   Extra flyers (a store's specials, see ingest.py): after the weeks, every extra flyer whose offers are not in its
#   week's file yet (in_week_file = no in data/flyers/extra_flyers.csv) goes through all stages in a
#   work folder of its own (data/extra_runs/lidl_2026-W53_2); its offers are added to the week's file, its offers to
#   check to needs_review_<week>.csv, and its line gets in_week_file = yes, so it is never added twice.
#   This also works for a week that is already done: python run.py adds a special that came out later.
#   An extra flyer that fails is only skipped (the next run tries it again).
#
# Tried and tuned:
#   - the weekly run was a Windows Task Scheduler job on my PC -> now GitHub Actions runs it every Sunday
#   - all weeks were in one big offers.csv -> now one file per week, so an old week is never touched again
#   - only the newest flyer was read, a missed week stayed missing -> now every week that is not done yet is made
#   - the work files are only needed during the run -> the clean-up keeps just the weekly files and needs_review.csv
#     (KEEP_WORK_FILES = True keeps everything, for checking)
#   - needs_review.csv was in every store's folder and only kept the last week -> evaluate.py now makes
#     data/review/needs_review_<week>.csv (all stores), and the clean-up removes the store folders in data/review
#   - week 53: Lidl's New Year fireworks flyer and Kaufland's 3-day flyer came out beside the weekly flyer -> extra
#     flyers. Each one runs on its own (not added to the weekly PDF): Lidl and Kaufland take the dates from the
#     flyer's pages, and a 2nd flyer in the same PDF could change the dates of the 1st one
#   - the extra flyers were only read when their week was new, so a special that came out after the week was done
#     never got in -> extra_flyers.csv says which ones are in; when load.py writes a store's rows of a week again
#     (that removes its extra offers), its extra flyers of that week are set back to in_week_file = no
#   - week 53: ingest.py downloaded the right Lidl weekly flyer, but the week's file still had the offers of the
#     fireworks flyer and nothing was made again -> a store whose weekly flyer is newer than its week's file is made
#     again (storage.already_done); first the whole week was made again with a copy in data/output/old - too many
#     folders and too much work, so now only that store, and the other stores' offers stay as they are

import os
import re
import sys
import csv
import glob
import shutil
import subprocess
import time
import yaml

sys.path.insert(0, "pipeline")
import storage                                   # pipeline/storage.py: where the files are

# the stages in order: (name, file)
STAGES = [
    ("ingest",     "pipeline/ingest.py"),       # download this week's flyers -> data/flyers/<store>   (once)
    ("preprocess", "pipeline/preprocess.py"),   # which weeks are new? then per week: pages -> pictures + manifest
    ("ocr",        "pipeline/ocr.py"),          # pages -> text pieces + boxes (+ thin lines for Netto)
    ("structure",  "pipeline/structure.py"),    # text -> offers (each store by its own look)
    ("validate",   "pipeline/validate.py"),     # clean + check
    ("verify",     "pipeline/verify.py"),       # deep verification: repair, sort out, set aside
    ("load",       "pipeline/load.py"),         # add every store to data/output/offers_<week>.csv
    ("evaluate",   "pipeline/evaluate.py"),     # quality report -> logs/quality_report.txt
]

# clean-up at the end of a run: only these files are kept
KEEP_WORK_FILES = False                       # True = keep ALL work files (e.g. when Claude asks for page_N.csv)
KEEP_IN_OUTPUT = r"offers_\d{4}-W\d\d\.csv"   # data/output: the final file of every week (offers_2026-W46.csv)
WORK_FOLDERS = ["data/pages", "data/text", "data/offers", "data/extra_runs"]    # made again by every run
WEEKS_FILE = "data/weeks_to_do.txt"           # preprocess.py plan writes the new weeks here
REPORT_FILE = "logs/quality_report.txt"       # evaluate.py adds the report of every week of this run
EXTRA_RUNS = "data/extra_runs"                # one work folder per extra flyer


def run_stage(name, command):
    """run one stage (same as typing: python pipeline/....py) -> stops the whole run if it fails"""
    print("\n========== Stage:", name, "==========")
    stage_start = time.time()
    result = subprocess.run([sys.executable] + command)
    seconds = round(time.time() - stage_start, 1)
    if result.returncode != 0 and name == "ingest":
        # a failed download does not stop the run: it goes on with the flyers you already have
        print("WARNING: not every download worked (see SUMMARY above) - going on with the flyers you have")
    elif result.returncode != 0:                         # 0 = everything fine, anything else = error
        print("\nSTOPPED: stage", name, "failed after", seconds, "seconds.")
        print("Fix the error above, then continue with:  python run.py", name)
        sys.exit(1)                                      # (no clean-up: the work files stay for the restart)
    print("---", name, "finished in", seconds, "seconds")


def add_rows(from_files, to_file, week, first_day="", last_day=""):
    """add the rows of some CSV files to another file with the same columns (made if it is not there), all of them in
    the week of that file (a flyer can print another week in its footer: Lidl reads the week from there) -> how many rows
    first_day, last_day: the extra flyer's days from the store's list, for the dates its pages do not print"""
    columns, new_rows = None, []
    for from_file in sorted(from_files):
        with open(from_file, newline="", encoding="utf-8-sig") as file:
            reader = csv.DictReader(file)
            columns = reader.fieldnames
            for row in reader:
                row["week"] = week
                new_rows.append(storage.fill_flyer_days(row, first_day, last_day))
    if columns is None:
        return 0
    old_rows = []
    if os.path.exists(to_file):
        with open(to_file, newline="", encoding="utf-8-sig") as file:
            reader = csv.DictReader(file)
            columns, old_rows = reader.fieldnames, list(reader)
    os.makedirs(os.path.dirname(to_file), exist_ok=True)
    with open(to_file, "w", newline="", encoding="utf-8-sig") as file:     # written like load.py writes it
        writer = csv.DictWriter(file, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(old_rows + new_rows)
    return len(new_rows)


def run_extra_flyer(store, week, pdf_path, first_day="", last_day=""):
    """one extra flyer through every stage after the download, in a work folder of its own
    (data/extra_runs/lidl_2026-W53_2: settings with only this store, the flyer as <store>_<week>.pdf, its own logs)
    -> its offers are added to data/output/offers_<week>.csv, its offers to check to data/review/needs_review_<week>.csv
    (dates the flyer does not print come from first_day and last_day, the days in the store's list)
    -> True if it worked. A stage that fails only skips this flyer: the weekly flyers of the week are already saved."""
    name = os.path.basename(pdf_path)[:-4]                        # lidl_2026-W53_2
    work = os.path.abspath(EXTRA_RUNS + "/" + name)
    print("\n----------  extra flyer", name, " ----------")
    if os.path.exists(work):
        shutil.rmtree(work)
    os.makedirs(work + "/config")
    os.makedirs(work + "/logs")                                   # evaluate.py writes its report there
    os.makedirs(work + "/data/flyers/" + store)
    settings = storage.settings()
    settings["stores"] = [store]                                  # only this store
    settings["data_folder"] = "data"
    with open(work + "/config/settings.yaml", "w", encoding="utf-8") as file:
        yaml.safe_dump(settings, file, allow_unicode=True)
    shutil.copy(pdf_path, work + "/data/flyers/" + store + "/" + store + "_" + week + ".pdf")   # read like a weekly flyer
    with open(work + "/data/current_week.txt", "w", encoding="utf-8") as file:
        file.write(week)
    for stage, file in STAGES[1:]:                                # every stage after ingest
        command = [sys.executable, os.path.abspath(file)] + ([week] if stage == "preprocess" else [])
        print("\n=====  extra flyer", name, "- stage:", stage, " =====")
        if subprocess.run(command, cwd=work).returncode != 0:
            print("WARNING: extra flyer", name, "failed in", stage, "- skipped (the weekly flyers are not affected)")
            return False
    offers = add_rows(glob.glob(work + "/data/output/offers_*-W*.csv"), storage.weekly_file(week), week,
                      first_day, last_day)
    to_check = add_rows(glob.glob(work + "/data/review/needs_review_*-W*.csv"), "data/review/needs_review_" + week + ".csv",
                        week, first_day, last_day)
    if os.path.exists(work + "/" + REPORT_FILE):                 # its quality report goes below the week's report
        with open(work + "/" + REPORT_FILE, encoding="utf-8") as file:
            report = file.read()
        os.makedirs("logs", exist_ok=True)
        with open(REPORT_FILE, "a", encoding="utf-8") as file:
            file.write("\n--- extra flyer " + name + " ---\n" + report)
    print("--- extra flyer", name + ":", offers, "offers added to", storage.weekly_file(week) + ",", to_check, "to check")
    return True


def week_rows():
    """the rows of every weekly file, per store and week: {('lidl', '2026-W53'): [...rows...]}
    (looked at before and after load.py, to see which stores' rows it wrote again)"""
    found = {}
    for path in glob.glob("data/output/offers_*-W*.csv"):
        week = os.path.basename(path)[len("offers_"):-len(".csv")]
        with open(path, newline="", encoding="utf-8-sig") as file:
            for row in csv.DictReader(file):
                found.setdefault((row.get("store"), week), []).append(tuple(row.values()))
    return {key: sorted(rows) for key, rows in found.items()}


def extras_out_again(before, after):
    """load.py wrote a store's rows of a week again = only its weekly offers, its extra offers are gone
    -> its extra flyers of that week get in_week_file = no (run.py adds them again after the weeks)"""
    changed = [key for key in set(before) | set(after) if before.get(key) != after.get(key)]
    flyers = storage.read_extra_list()
    out_again = [flyer for flyer in flyers
                 if storage.extra_store_week(flyer["file"]) in changed and flyer["in_week_file"] == "yes"]
    for flyer in out_again:
        flyer["in_week_file"] = "no"
        store, week = storage.extra_store_week(flyer["file"])
        print("extra flyer", flyer["file"] + ": load.py wrote", store, "of", week, "again -> it is added again")
    if out_again:
        storage.save_extra_list(flyers)


def show_stores_made_again():
    """a store whose weekly flyer is newer than its week's file (the file has its offers) is made again in this run:
    its weekly flyer was downloaded again, or a wrong one was replaced (week 53: Lidl's fireworks flyer)"""
    for week_file in sorted(glob.glob("data/output/offers_*-W*.csv")):
        week = os.path.basename(week_file)[len("offers_"):-len(".csv")]
        again = [store for store in storage.stores()
                 if storage.has_offers(store, week) and not storage.already_done(store, week)]
        if again:
            print("\n" + week + ": the weekly flyer of", ", ".join(again), "is newer than", week_file,
                  "-> made again (the other stores' offers stay)")


def can_write(path):
    """False if a file can not be written now (on Windows: it is open in Excel); a missing file is fine"""
    if not os.path.exists(path):
        return True
    try:
        with open(path, "a", encoding="utf-8"):
            return True
    except PermissionError:
        return False


def add_new_extra_flyers():
    """every extra flyer whose offers are not in its week's file yet (in_week_file = no in data/flyers/extra_flyers.csv)
    -> run it, add its offers, set in_week_file = yes -> how many were added.
    It waits (and is tried again in the next run) when
      - the store has no offers in that week's file yet: the weekly flyer comes first
      - the store's weekly flyer of that week is newer than the week's file: the store is made again first
        (that happens in a normal run; only after a restart like python run.py load it can still be so)
      - a file it writes is open (Excel)"""
    added = 0
    flyers = storage.read_extra_list()
    for flyer in flyers:
        store, week = storage.extra_store_week(flyer["file"])
        if flyer["in_week_file"] == "yes" or store not in storage.stores():
            continue
        pdf_path = storage.flyers_folder(store) + "/" + flyer["file"]
        week_file = storage.weekly_file(week)
        review_file = "data/review/needs_review_" + week + ".csv"
        if not os.path.exists(pdf_path):
            continue                                              # an old week: its flyer was deleted
        if not storage.has_offers(store, week):
            print("\nextra flyer", flyer["file"], "waits:", store, "has no offers in", week_file,
                  "yet (its weekly flyer comes first)")
            continue
        if not storage.already_done(store, week):
            print("\nextra flyer", flyer["file"], "waits: the weekly flyer of", store, "is newer than", week_file,
                  "-> python run.py makes", store, "again, then this flyer")
            continue
        if not (can_write(week_file) and can_write(review_file) and can_write(storage.extra_list_file())):
            print("\nextra flyer", flyer["file"], "waits:", week_file + ",", review_file, "or",
                  storage.extra_list_file(), "is open (Excel?) - close it, the next run adds it")
            continue
        if run_extra_flyer(store, week, pdf_path, flyer["first_day"], flyer["last_day"]):
            flyer["in_week_file"] = "yes"
            storage.save_extra_list(flyers)
            added = added + 1
    return added


names = []
for name, file in STAGES:
    names.append(name)

# 1. where to start? (default: the first stage)
start = names[0]
if len(sys.argv) > 1:
    start = sys.argv[1]
if start not in names:
    print("Unknown stage:", start, "- choose one of:", ", ".join(names))
    sys.exit(1)
# the stages after preprocess need the work files of the last run - the clean-up may have deleted them
if names.index(start) > names.index("preprocess") and not os.path.exists("data/pages"):
    print("The work files of the last run were deleted by the clean-up - run everything: python run.py")
    sys.exit(1)

total_start = time.time()

# 2. download (once)
storage.move_old_extra_folder()                      # once: data/flyers/extra/<store> -> the store folders
if start == "ingest":
    run_stage("ingest", ["pipeline/ingest.py"])
else:
    print("skip ingest (using the flyers you have)")

# 3. which weeks are new? (a store that is already in a week's file is not run again,
#    unless its weekly flyer of that week was downloaded after the week's file was made)
if names.index(start) <= names.index("preprocess"):
    show_stores_made_again()
    run_stage("preprocess (plan)", ["pipeline/preprocess.py", "plan"])
    with open(WEEKS_FILE, encoding="utf-8") as file:
        weeks = file.read().split()
    first_stage = "preprocess"
    if os.path.exists(REPORT_FILE):
        os.remove(REPORT_FILE)                       # a new report for this run
else:
    with open("data/current_week.txt", encoding="utf-8") as file:
        weeks = [file.read().strip()]                # a restart: only the week of the last run
    first_stage = start
if len(weeks) == 0:
    print("\nNothing new: every weekly flyer is already in data/output (new extra flyers are added below).")

# 4. every new week, oldest first: preprocess -> ocr -> structure -> validate -> verify -> load -> evaluate
for week in weeks:
    print("\n##################################  WEEK", week, " ##################################")
    for name, file in STAGES[names.index(first_stage):]:
        if name == "preprocess":
            run_stage(name, [file, week])            # preprocess.py 2026-W47 -> the pictures of week 47
        elif name == "load":
            before = week_rows()
            run_stage(name, [file])                  # load.py writes the stores of this week (their old rows go)
            extras_out_again(before, week_rows())    # -> those stores' extra flyers are added again (step 5)
        else:
            run_stage(name, [file])                  # the other stages work on that week (data/current_week.txt)
    first_stage = "preprocess"                       # (a restart only skips stages in its first week)

# 5. the extra flyers whose offers are not in their week's file yet (new ones, or ones load.py removed)
print("\n##################################  EXTRA FLYERS  ##################################")
extras_added = add_new_extra_flyers()
print("\nExtra flyers added in this run:", extras_added)

# 6. clean-up: delete the work files, keep only the weekly files and the offers to check
if KEEP_WORK_FILES:
    print("\nClean-up: skipped (KEEP_WORK_FILES = True) - all work files are kept")
else:
    try:
        for folder in WORK_FOLDERS:
            if os.path.exists(folder):
                shutil.rmtree(folder)
        if os.path.isdir("data/output"):                          # keep the weekly files, delete the rest
            for file_name in os.listdir("data/output"):           # (a folder in data/output is not touched)
                if not re.fullmatch(KEEP_IN_OUTPUT, file_name) and os.path.isfile("data/output/" + file_name):
                    os.remove("data/output/" + file_name)
        for review_folder in glob.glob("data/review/*"):          # data/review/kaufland, data/review/netto, ...
            if not os.path.isdir(review_folder):
                continue                                          # data/review/needs_review_<week>.csv files stay
            for file_name in os.listdir(review_folder):
                if os.path.isfile(review_folder + "/" + file_name):
                    os.remove(review_folder + "/" + file_name)
            if len(os.listdir(review_folder)) == 0:
                os.rmdir(review_folder)                           # the store's work folder is empty -> removed
        print("\nClean-up: done. Kept the weekly files data/output/offers_<week>.csv and data/review/needs_review_<week>.csv")
    except PermissionError as error:
        print("\nClean-up: could not delete", error.filename, "- is it open (e.g. in Excel)? Close it, the next run cleans up.")

print("\nAll done in", round(time.time() - total_start, 1), "seconds.",
      "Weeks made in this run:", ", ".join(weeks) if weeks else "none (nothing new)", "| extra flyers added:", extras_added)