# storage.py - the one place that knows where every file goes (the same for every store)
#
# How it works:
#   flyers:   data/flyers/<store>/<store>_2026-W47.pdf   (only the newest 4 weeks are kept)
#             + the store's other flyers of the same week (specials), in the same folder: lidl_2026-W53_2.pdf, _3.pdf ...
#   list:     data/flyers/extra_flyers.csv - every extra flyer that was downloaded, one line each: its file, its days,
#             its link (so it is downloaded only once) and in_week_file (yes = its offers are in the week's file)
#   result:   data/output/offers_2026-W47.csv            (one file per week, all stores)
#   already_done() looks into that file: a store that is already in it is not read again - unless the store's weekly
#             flyer is newer than the file (downloaded again): then only that store is made again
#   store_failed(): the first store in settings.yaml (Kaufland) stops the run, any other store is only skipped
#   Check it yourself:  python pipeline/storage.py
#
# Tried and tuned:
#   - the flyers were in data/inbox and data/raw/<week> -> now one folder per store with the week in the file name
#   - the paths were written inside every stage -> now every stage asks this file
#   - nothing here knows how a flyer looks: that stays in the kaufland(), netto(), lidl() and penny() functions of each stage
#   - week 53: Lidl and Kaufland had a 2nd flyer in the same week (New Year fireworks, a 3-day special) -> extra flyers
#   - a special can come out after the weekly flyer was downloaded -> extra_flyers.csv remembers every extra flyer,
#     so every run looks for new ones and adds each one to its week only once
#   - Kaufland's fireworks flyer prints only its first day, so its offers got 29.12. - 29.12. -> fill_flyer_days()
#     takes the missing end day from the store's flyer list (29.12. - 31.12.)
#   - the extra flyers had their own folders (data/flyers/extra/<store>, a list in each) and a week made again was
#     kept in data/output/old -> too many folders: the extra flyers are in the store's folder, one list for all stores,
#     and a newer weekly flyer makes only its own store again (the other stores' offers stay, so no copy is needed).
#     move_old_extra_folder() moves the old data/flyers/extra folder once.

import os
import re
import csv
import traceback
import yaml

SETTINGS_FILE = "config/settings.yaml"


def settings():
    """read config/settings.yaml -> {'stores': ['kaufland', 'netto'], 'data_folder': 'data', 'keep_weeks': 4}"""
    with open(SETTINGS_FILE, encoding="utf-8") as file:
        return yaml.safe_load(file)


def stores():
    """the stores the pipeline reads, in order: ['kaufland', 'netto']  (the first one is the main store)"""
    return settings()["stores"]


def store_failed(store, stage, error):
    """One store's part of a stage crashed.
    The main store (the first in settings.yaml) stops the run, like before.
    Any other store is only skipped for the rest of this run, so a Netto problem never stops Kaufland."""
    if store == stores()[0]:
        raise error
    traceback.print_exc()                                  # the error lines (send them to Claude)
    print("\nWARNING:", store, "failed in", stage, "->", error)
    print("        ", store, "is skipped for the rest of this run - the other stores go on")


def flyers_folder(store=None):
    """the folder with all flyers of one store, e.g. data/flyers/kaufland (made if it does not exist)"""
    if store is None:
        store = stores()[0]
    path = settings()["data_folder"] + "/flyers/" + store
    os.makedirs(path, exist_ok=True)
    return path


def week_of(file_name):
    """'kaufland_2026-W46.pdf' -> '2026-W46'   (None if the name has no week; an extra flyer has None too)"""
    match = re.search(r"_(\d{4}-W\d\d)\.pdf$", file_name)
    if match:
        return match.group(1)
    return None


def is_extra_flyer(file_name):
    """True for an extra flyer: 'lidl_2026-W53_2.pdf' (store, week, number)"""
    return re.fullmatch(r"[a-z]+_\d{4}-W\d\d_\d+\.pdf", file_name) is not None


def extra_store_week(file_name):
    """'lidl_2026-W53_2.pdf' -> ('lidl', '2026-W53')"""
    match = re.fullmatch(r"([a-z]+)_(\d{4}-W\d\d)_\d+\.pdf", file_name)
    if match is None:
        return None, None
    return match.group(1), match.group(2)


def weekly_flyers(store=None):
    """the weekly flyers of a store, oldest first: ['netto_2026-W45.pdf', 'netto_2026-W46.pdf'] (no extra flyers)"""
    names = [name for name in os.listdir(flyers_folder(store)) if week_of(name)]
    return sorted(names)


def newest_flyer(store=None):
    """the newest flyer of a store: data/flyers/netto/netto_2026-W47.pdf   (None if the store has no flyer)"""
    flyers = weekly_flyers(store)
    if len(flyers) == 0:
        return None
    return flyers_folder(store) + "/" + flyers[-1]


def delete_old_flyers(store=None):
    """keep only the newest weeks of flyers (keep_weeks in config/settings.yaml); an extra flyer is deleted when its
    week is older than the oldest weekly flyer that is kept (an extra flyer of a newer week always stays,
    e.g. when its weekly flyer could not be downloaded yet; its line in extra_flyers.csv stays, as a history)"""
    keep = settings()["keep_weeks"]
    for name in weekly_flyers(store)[:-keep]:
        os.remove(flyers_folder(store) + "/" + name)
        print("Deleted old flyer", name)
    kept_weeks = [week_of(name) for name in weekly_flyers(store)]
    if not kept_weeks:
        return
    for name in sorted(os.listdir(flyers_folder(store))):
        if is_extra_flyer(name) and extra_store_week(name)[1] < min(kept_weeks):   # '2026-W49' < '2026-W50'
            os.remove(flyers_folder(store) + "/" + name)
            print("Deleted old extra flyer", name)


def extra_flyer_path(store, week, number):
    """extra flyer number 2, 3 ... of one store and week: data/flyers/lidl/lidl_2026-W53_2.pdf"""
    return flyers_folder(store) + "/" + store + "_" + week + "_" + str(number) + ".pdf"


def extra_flyers(store, week):
    """the extra flyer files of one store and week, in their order: ['data/flyers/lidl/lidl_2026-W53_2.pdf']"""
    found = []
    for name in os.listdir(flyers_folder(store)):
        match = re.fullmatch(re.escape(store + "_" + week) + r"_(\d+)\.pdf", name)
        if match:
            found.append((int(match.group(1)), flyers_folder(store) + "/" + name))
    return [path for number, path in sorted(found)]


EXTRA_LIST_COLUMNS = ["file", "title", "first_day", "last_day", "in_week_file", "pdf_link"]


def extra_list_file():
    """the list of every extra flyer of every store: data/flyers/extra_flyers.csv"""
    return settings()["data_folder"] + "/flyers/extra_flyers.csv"


def read_extra_list():
    """every extra flyer, oldest first: [{'file': 'lidl_2026-W53_2.pdf', 'title': 'Guten Rutsch ins neue Jahr 2027',
    'first_day': '2026-12-29', 'last_day': '2027-01-01', 'in_week_file': 'no', 'pdf_link': 'https://...pdf'}]
    (the store and the week are in the file name; [] if there is no list yet)"""
    path = extra_list_file()
    if not os.path.exists(path):
        return []
    with open(path, newline="", encoding="utf-8-sig") as file:
        return list(csv.DictReader(file))


def save_extra_list(flyers):
    """write the list of extra flyers again (data/flyers/extra_flyers.csv)"""
    os.makedirs(os.path.dirname(extra_list_file()), exist_ok=True)
    with open(extra_list_file(), "w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=EXTRA_LIST_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(flyers)


def move_old_extra_folder():
    """once: the extra flyers were in data/flyers/extra/<store>/ with a list in each folder -> the flyers move into
    their store's folder, the lines into data/flyers/extra_flyers.csv, and the empty old folders are removed"""
    old = settings()["data_folder"] + "/flyers/extra"
    if not os.path.isdir(old):
        return
    flyers = read_extra_list()
    for store in sorted(os.listdir(old)):
        folder = old + "/" + store
        if not os.path.isdir(folder):
            continue
        for name in sorted(os.listdir(folder)):
            if is_extra_flyer(name):
                os.replace(folder + "/" + name, flyers_folder(store) + "/" + name)
                print("Moved", folder + "/" + name, "->", flyers_folder(store) + "/" + name)
        old_list = folder + "/extra_flyers.csv"
        if os.path.exists(old_list):
            with open(old_list, newline="", encoding="utf-8-sig") as file:
                for line in csv.DictReader(file):
                    if line["file"] not in [flyer["file"] for flyer in flyers]:
                        flyers.append(line)
            save_extra_list(flyers)                        # first the lines in the new list, then the old list goes
            os.remove(old_list)
        if len(os.listdir(folder)) == 0:
            os.rmdir(folder)
    if len(os.listdir(old)) == 0:
        os.rmdir(old)
        print("The extra flyers are now in the store folders, their list is", extra_list_file())


def fill_flyer_days(row, first_day, last_day):
    """the dates of one offer of an extra flyer: what the flyer does not print comes from the store's flyer list
    (first_day and last_day in extra_flyers.csv). Kaufland's fireworks flyer prints only "AB DIENSTAG, 29.12.",
    so its offers were read as 29.12. - 29.12.; the list says 29.12. - 31.12.
      no start date (UNKNOWN)                         -> the list's first day
      no end date, or the end is the start day and
      the list's last day is later                    -> the list's last day
    A date the flyer prints itself (a page that starts later, an earlier end) stays."""
    if not first_day or not last_day:
        return row
    start = row.get("offer_start_date") or ""
    end = row.get("offer_end_date") or ""
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", start):
        start = first_day
        row["offer_start_date"] = start
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", end) or (end == start and last_day > end):
        row["offer_end_date"] = last_day
    return row


def next_extra_number(store, week):
    """the number of the next extra flyer of one store and week: 2 for the first one, then 3, 4 ...
    (a number in the list or in the folder is never used twice)"""
    names = [os.path.basename(path) for path in extra_flyers(store, week)]
    names += [flyer["file"] for flyer in read_extra_list() if extra_store_week(flyer["file"]) == (store, week)]
    numbers = [1]
    for name in names:
        match = re.search(r"_(\d+)\.pdf$", name)
        if match:
            numbers.append(int(match.group(1)))
    return max(numbers) + 1


def output_folder():
    """the final files of ALL weeks together: data/output"""
    path = settings()["data_folder"] + "/output"
    os.makedirs(path, exist_ok=True)
    return path


def weekly_file(week):
    """the final file of one week, all stores together: data/output/offers_2026-W46.csv"""
    return output_folder() + "/offers_" + week + ".csv"


def has_offers(store, week):
    """True if the final file of this week has offers of this store"""
    path = weekly_file(week)
    if not os.path.exists(path):
        return False
    with open(path, encoding="utf-8-sig") as file:
        for row in csv.DictReader(file):
            if row.get("store") == store:
                return True
    return False


def already_done(store, week):
    """True if this store is done in this week: the week's file has its offers, and its weekly flyer is not newer
    than that file -> it is not run again (to make a whole week again: delete its file).
    A weekly flyer that is newer (downloaded again, or a wrong one replaced, like Lidl's in week 53) -> False:
    only this store is made again, load.py replaces its offers, the other stores' offers stay."""
    if not has_offers(store, week):
        return False
    flyer = flyer_path(store, week)
    return not (os.path.exists(flyer) and os.path.getmtime(flyer) > os.path.getmtime(weekly_file(week)))


def save_current_week(week):
    """remember the week the pipeline is working on now, e.g. '2026-W46' (preprocess.py does this for every new week;
    after the run it is the newest week - GitHub names the weekly file in Backblaze with it)"""
    with open(settings()["data_folder"] + "/current_week.txt", "w", encoding="utf-8") as file:
        file.write(week)


def current_week():
    """the week the pipeline is working on, e.g. '2026-W46'"""
    week_file = settings()["data_folder"] + "/current_week.txt"
    if not os.path.exists(week_file):
        print("No week yet - put the flyer in", flyers_folder(), "and run: python run.py")
        exit(1)
    with open(week_file, encoding="utf-8") as file:
        return file.read().strip()


def flyer_path(store=None, week=None):
    """the flyer of one store and week: data/flyers/netto/netto_2026-W46.pdf
    (default: the main store, and the week the pipeline is working on now)"""
    if store is None:
        store = stores()[0]
    if week is None:
        week = current_week()
    return flyers_folder(store) + "/" + store + "_" + week + ".pdf"


# python pipeline/storage.py -> shows the settings, the flyers and the week the pipeline works on
if __name__ == "__main__":
    print("Settings:     ", settings())
    for store in stores():
        print("Flyers of", store + ":", weekly_flyers(store), "-> newest:", newest_flyer(store))
    for flyer in read_extra_list():
        print("   extra flyer", flyer["file"], "(" + flyer["title"] + ") - offers in the week's file:", flyer["in_week_file"])
    if os.path.exists(settings()["data_folder"] + "/current_week.txt"):
        print("Week of the last run:", current_week())
    else:
        print("Week of the last run: none yet (run the pipeline once)")