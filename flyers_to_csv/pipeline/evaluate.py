# evaluate.py (stage 8 of 8) - the quality report: how well did this week go?
#
# How it works:
#   For every store: how many products were found, how many reached the weekly file, how many are set aside.
#   CHECK lines when something looks wrong: less than 70% made it, a page could not be read, a flyer was not downloaded.
#   -> logs/quality_report.txt (one part per week made in this run; GitHub shows it on the run page)
#   + data/review/needs_review_<week>.csv: the offers to check of ALL stores, the same 10 columns as the weekly file + page + problems
#     + details (the text read for it; for an info page all its text)
#
# Tried and tuned:
#   - it listed every empty page and every leftover price -> too confusing (coupon pages), now only the numbers that matter
#   - needs_review.csv was one file per store and only the last week -> now one file per week for all stores, like the weekly file
#   - info and coupon pages were lost -> they are in the needs review file too, their text in the new details column
#     (first Penny, then the same for Kaufland, Netto and Lidl)
#   - adding a store to a week that was already done (Penny in week 49) wiped the other stores' rows to check
#     -> rows of stores not made in this run are kept, like load.py does for the weekly file

import os
import csv
import datetime
import storage
import load                      # load.py's store functions: one row -> the 10 columns of the weekly file

report_file = "logs/quality_report.txt"


def read_rows(file_name):
    """all rows of a CSV file (an empty list if the file is not there)"""
    if not os.path.exists(file_name):
        return []
    with open(file_name, encoding="utf-8-sig") as file:
        return list(csv.DictReader(file))


def expected_week():
    """the week of TOMORROW: a run on Sunday expects Monday's new flyer -> '2026-W47'"""
    year, week_number, weekday = (datetime.date.today() + datetime.timedelta(days=1)).isocalendar()
    return str(year) + "-W" + str(week_number).zfill(2)


# =====================================================================================================
# KAUFLAND
# =====================================================================================================
def kaufland(week):
    """Kaufland's part of the report of one week -> (lines, warnings)"""
    review_folder = "data/review/kaufland"
    found = read_rows(review_folder + "/offers_checked.csv")          # every product found on the flyer
    final = read_rows(review_folder + "/offers_verified.csv")          # -> went into data/output/offers_<week>.csv
    review = read_rows(review_folder + "/needs_review.csv")            # -> set aside, you look at these
    removed = read_rows(review_folder + "/not_offers.csv")             # -> letters (not products)
    info = [r for r in review if "not read as an offer" in r.get("problems", "")]   # info pages, texts without a price
    review = [r for r in review if r not in info]
    pages = read_rows("data/offers/kaufland/page_summary.csv")         # what was found on each page
    newest_week = storage.week_of(os.path.basename(storage.newest_flyer("kaufland") or ""))

    # the newest Kaufland flyer is older than this week's? -> the download did not work
    warnings = []
    if week == newest_week and week < expected_week():
        warnings.append("the Kaufland flyer of " + expected_week() + " was not downloaded - the newest one is " + week)

    if not os.path.exists(storage.flyer_path("kaufland", week)):
        return ["KAUFLAND " + week + ": no flyer of this week", ""], warnings
    if len(found) == 0 and storage.already_done("kaufland", week):
        return ["KAUFLAND " + week + ": already done in an earlier run -> " + storage.weekly_file(week), ""], warnings
    if len(found) == 0:
        return (["KAUFLAND " + week + ": no results - look for its error in the log above", ""],
                warnings + ["Kaufland has no offers in " + week])

    # the numbers
    products = len(found) - len(removed) - len(info)                   # real products (without letters/info)
    share = round(100 * len(final) / products) if products > 0 else 0
    page_errors = [p["page"] + ": " + p["error"] for p in pages if p.get("error")]

    # what to check
    if len(final) == 0:
        warnings.append("NO Kaufland offers reached the final file - did Kaufland change the flyer design?")
    elif share < 70:
        warnings.append("only " + str(share) + "% of the Kaufland products reached the final file - look at "
                        + "data/review/needs_review_" + week + ".csv")
    if page_errors:
        warnings.append("Kaufland: " + str(len(page_errors)) + " page(s) could not be read")

    lines = []
    lines.append("KAUFLAND " + week + " - " + str(len(pages)) + " pages")
    lines.append("Products found on the flyer:   " + str(products))
    lines.append("In the final file:             " + str(len(final)) + "  (" + str(share) + "%)  -> " + storage.weekly_file(week))
    lines.append("Set aside, please check:       " + str(len(review)) + "  -> " + "data/review/needs_review_" + week + ".csv")
    lines.append("Info pages / texts, no price:  " + str(len(info)) + "  -> the same file, text in the details column")
    for error in page_errors:
        lines.append("Page error:                    page " + error)
    lines.append("")
    return lines, warnings


# =====================================================================================================
# NETTO
# =====================================================================================================
def netto(week):
    """Netto's part of the report of one week -> (lines, warnings)"""
    review_folder = "data/review/netto"
    found = read_rows(review_folder + "/offers_checked.csv")          # every product (+ every price without a product)
    final = read_rows(review_folder + "/offers_verified.csv")          # -> went into data/output/offers_<week>.csv
    review = read_rows(review_folder + "/needs_review.csv")            # -> set aside, you look at these
    removed = read_rows(review_folder + "/not_offers.csv")             # -> prices without a product, repeats
    info = [r for r in review if "not read as an offer" in r.get("problems", "")]   # info pages, texts without a price
    review = [r for r in review if r not in info]
    pages = read_rows("data/offers/netto/page_summary.csv")            # what was found on each page
    newest_week = storage.week_of(os.path.basename(storage.newest_flyer("netto") or ""))

    # the newest Netto flyer is older than this week's? -> the download did not work
    warnings = []
    if newest_week is None:
        warnings.append("no Netto flyer at all - was it downloaded? (see the ingest SUMMARY)")
    elif week == newest_week and week < expected_week():
        warnings.append("the Netto flyer of " + expected_week() + " was not downloaded - the newest one is " + week)

    if not os.path.exists(storage.flyer_path("netto", week)):
        return ["NETTO " + week + ": no flyer of this week", ""], warnings
    if len(found) == 0 and storage.already_done("netto", week):
        return ["NETTO " + week + ": already done in an earlier run -> " + storage.weekly_file(week), ""], warnings
    if len(found) == 0:
        return (["NETTO " + week + ": FAILED - look for its WARNING in the log above", ""],
                warnings + ["Netto failed in " + week + " - its offers are NOT in the final file"])

    # the numbers
    products = len(found) - len(removed) - len(info)                   # real products (without prices alone/repeats/info)
    share = round(100 * len(final) / products) if products > 0 else 0
    page_errors = [p["page"] + ": " + p["error"] for p in pages if p.get("error")]

    # what to check
    if len(final) == 0:
        warnings.append("NO Netto offers reached the final file - did Netto change the flyer design (fonts)?")
    elif share < 70:
        warnings.append("only " + str(share) + "% of the Netto products reached the final file - look at "
                        + "data/review/needs_review_" + week + ".csv")
    if page_errors:
        warnings.append("Netto: " + str(len(page_errors)) + " page(s) could not be read")

    lines = []
    lines.append("NETTO " + week + " - " + str(len(pages)) + " pages")
    lines.append("Products found on the flyer:   " + str(products))
    lines.append("In the final file:             " + str(len(final)) + "  (" + str(share) + "%)  -> " + storage.weekly_file(week))
    lines.append("Set aside, please check:       " + str(len(review)) + "  -> " + "data/review/needs_review_" + week + ".csv")
    lines.append("Info pages / texts, no price:  " + str(len(info)) + "  -> the same file, text in the details column")
    for error in page_errors:
        lines.append("Page error:                    page " + error)
    lines.append("")
    return lines, warnings


# =====================================================================================================
# LIDL
# =====================================================================================================
def lidl(week):
    """Lidl's part of the report of one week -> (lines, warnings)"""
    review_folder = "data/review/lidl"
    found = read_rows(review_folder + "/offers_checked.csv")          # every product (+ every price without a product)
    final = read_rows(review_folder + "/offers_verified.csv")          # -> went into data/output/offers_<week>.csv
    review = read_rows(review_folder + "/needs_review.csv")            # -> set aside, you look at these
    removed = read_rows(review_folder + "/not_offers.csv")             # -> prices without a product, repeats
    info = [r for r in review if "not read as an offer" in r.get("problems", "")]   # info pages, texts without a price
    review = [r for r in review if r not in info]
    pages = read_rows("data/offers/lidl/page_summary.csv")             # what was found on each page
    newest_week = storage.week_of(os.path.basename(storage.newest_flyer("lidl") or ""))

    # the newest Lidl flyer is older than this week's? -> the download did not work
    warnings = []
    if newest_week is None:
        warnings.append("no Lidl flyer at all - was it downloaded? (see the ingest SUMMARY)")
    elif week == newest_week and week < expected_week():
        warnings.append("the Lidl flyer of " + expected_week() + " was not downloaded - the newest one is " + week)

    if not os.path.exists(storage.flyer_path("lidl", week)):
        return ["LIDL " + week + ": no flyer of this week", ""], warnings
    if len(found) == 0 and storage.already_done("lidl", week):
        return ["LIDL " + week + ": already done in an earlier run -> " + storage.weekly_file(week), ""], warnings
    if len(found) == 0:
        return (["LIDL " + week + ": FAILED - look for its WARNING in the log above", ""],
                warnings + ["Lidl failed in " + week + " - its offers are NOT in the final file"])

    # the numbers
    products = len(found) - len(removed) - len(info)                   # real products (without prices alone/repeats/info)
    share = round(100 * len(final) / products) if products > 0 else 0
    page_errors = [p["page"] + ": " + p["error"] for p in pages if p.get("error")]
    no_price_pages = [p["page"] for p in pages if p.get("prices") == "0" and p.get("products") not in ("0", "", None)]

    # what to check
    if len(final) == 0:
        warnings.append("NO Lidl offers reached the final file - did Lidl change the flyer design?")
    elif share < 70:
        warnings.append("only " + str(share) + "% of the Lidl products reached the final file - look at "
                        + "data/review/needs_review_" + week + ".csv")
    if page_errors:
        warnings.append("Lidl: " + str(len(page_errors)) + " page(s) could not be read")

    lines = []
    lines.append("LIDL " + week + " - " + str(len(pages)) + " pages")
    lines.append("Products found on the flyer:   " + str(products))
    lines.append("In the final file:             " + str(len(final)) + "  (" + str(share) + "%)  -> " + storage.weekly_file(week))
    lines.append("Set aside, please check:       " + str(len(review)) + "  -> " + "data/review/needs_review_" + week + ".csv")
    lines.append("Info pages / texts, no price:  " + str(len(info)) + "  -> the same file, text in the details column")
    if no_price_pages:
        lines.append("Pages with no price as text:   " + ", ".join(no_price_pages) + "  (the prices there are pictures)")
    for error in page_errors:
        lines.append("Page error:                    page " + error)
    lines.append("")
    return lines, warnings


# =====================================================================================================
# PENNY
# =====================================================================================================
def penny(week):
    """Penny's part of the report of one week -> (lines, warnings)"""
    review_folder = "data/review/penny"
    found = read_rows(review_folder + "/offers_checked.csv")          # every product (+ every price without a product)
    final = read_rows(review_folder + "/offers_verified.csv")          # -> went into data/output/offers_<week>.csv
    review = read_rows(review_folder + "/needs_review.csv")            # -> set aside, you look at these
    removed = read_rows(review_folder + "/not_offers.csv")             # -> prices without a product, repeats
    info = [r for r in review if "not read as an offer" in r.get("problems", "")]   # info pages, texts without a price
    review = [r for r in review if r not in info]
    pages = read_rows("data/offers/penny/page_summary.csv")            # what was found on each page
    newest_week = storage.week_of(os.path.basename(storage.newest_flyer("penny") or ""))

    # the newest Penny flyer is older than this week's? -> the download did not work
    warnings = []
    if newest_week is None:
        warnings.append("no Penny flyer at all - was it downloaded? (see the ingest SUMMARY)")
    elif week == newest_week and week < expected_week():
        warnings.append("the Penny flyer of " + expected_week() + " was not downloaded - the newest one is " + week)

    if not os.path.exists(storage.flyer_path("penny", week)):
        return ["PENNY " + week + ": no flyer of this week", ""], warnings
    if len(found) == 0 and storage.already_done("penny", week):
        return ["PENNY " + week + ": already done in an earlier run -> " + storage.weekly_file(week), ""], warnings
    if len(found) == 0:
        return (["PENNY " + week + ": FAILED - look for its WARNING in the log above", ""],
                warnings + ["Penny failed in " + week + " - its offers are NOT in the final file"])

    # the numbers
    products = len(found) - len(removed) - len(info)                   # real products (without prices alone/repeats/info)
    share = round(100 * len(final) / products) if products > 0 else 0
    page_errors = [p["page"] + ": " + p["error"] for p in pages if p.get("error")]

    # what to check
    if len(final) == 0:
        warnings.append("NO Penny offers reached the final file - did Penny change the flyer design (fonts)?")
    elif share < 70:
        warnings.append("only " + str(share) + "% of the Penny products reached the final file - look at "
                        + "data/review/needs_review_" + week + ".csv")
    if page_errors:
        warnings.append("Penny: " + str(len(page_errors)) + " page(s) could not be read")

    lines = []
    lines.append("PENNY " + week + " - " + str(len(pages)) + " pages")
    lines.append("Products found on the flyer:   " + str(products))
    lines.append("In the final file:             " + str(len(final)) + "  (" + str(share) + "%)  -> " + storage.weekly_file(week))
    lines.append("Set aside, please check:       " + str(len(review)) + "  -> " + "data/review/needs_review_" + week + ".csv")
    lines.append("Info pages / texts, no price:  " + str(len(info)) + "  -> the same file, text in the details column")
    for error in page_errors:
        lines.append("Page error:                    page " + error)
    lines.append("")
    return lines, warnings


# =====================================================================================================
# NEEDS REVIEW FILE: the offers to check of every store of this week, in ONE file like the weekly file
# =====================================================================================================
def save_needs_review(week):
    """data/review/<store>/needs_review.csv of every store made this week -> data/review/needs_review_<week>.csv
    the same 10 columns as data/output/offers_<week>.csv (made by load.py), + page, problems (why it was set aside)
    and details (the text the store read for it; for an info page: all its text)"""
    WEEKLY_ROW = {"kaufland": load.kaufland, "netto": load.netto, "lidl": load.lidl, "penny": load.penny}    # load.py: one row -> the 10 columns
    columns = load.SIMPLE_COLUMNS + ["page", "problems", "details"]
    review_file = "data/review/needs_review_" + week + ".csv"
    made_now = []
    rows = []
    for store in storage.stores():
        folder = "data/review/" + store
        # only stores made THIS week (verify.py writes offers_verified.csv and needs_review.csv together)
        if store not in WEEKLY_ROW or not os.path.exists(folder + "/offers_verified.csv"):
            continue
        made_now.append(store)
        for r in read_rows(folder + "/needs_review.csv"):
            try:
                row = WEEKLY_ROW[store](r)
            except Exception as error:         # a value load.py can not read (e.g. the price "7.–") -> UNKNOWN
                print("  needs review:", store, "page", r.get("page", "?"), "- could not read:", error)
                row = {"brand": r.get("brand", ""), "product_name": r.get("product_name", "")}
            row["week"] = week
            row["store"] = store
            row["page"] = r.get("page", "")
            row["problems"] = r.get("problems", "")
            row["details"] = " ".join((r.get("description") or "").split())      # the text read for it (one line)
            for column in columns:             # no empty cells, like the weekly file: yes/no -> "no", the rest -> "UNKNOWN"
                if str(row.get(column) or "").strip() == "":
                    row[column] = load.DEFAULTS.get(column, "UNKNOWN")
            rows.append(row)

    # stores NOT made in this run keep their rows (e.g. Penny added to a week that Kaufland, Netto and Lidl already did)
    kept = [r for r in read_rows(review_file) if r.get("store") not in made_now]
    for r in kept:
        for column in columns:                 # an older file has no details column -> UNKNOWN (no empty cells)
            if str(r.get(column) or "").strip() == "":
                r[column] = load.DEFAULTS.get(column, "UNKNOWN")
    rows = kept + rows
    os.makedirs("data/review", exist_ok=True)
    with open(review_file, "w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    print("Needs review:", len(rows), "offers of all stores ->", review_file,
          "(" + str(len(kept)) + " kept from stores not made in this run)" if kept else "")


# =====================================================================================================
# RUN: the report of the week the pipeline is working on (data/current_week.txt), every store, then the verdict
# (only when started as a program - python pipeline/evaluate.py - not when the tests read this file)
# =====================================================================================================
if __name__ == "__main__":
    STORE_PARTS = {"kaufland": kaufland, "netto": netto, "lidl": lidl, "penny": penny}

    # was there any result at all? (after the clean-up the work files are gone)
    if not any(os.path.exists("data/review/" + store + "/offers_checked.csv") for store in storage.stores()):
        print("No results of this week found - run the pipeline: python run.py")
        exit()

    week = storage.current_week()
    lines = ["QUALITY REPORT - week " + week, ""]
    warnings = []
    for store in storage.stores():
        if store in STORE_PARTS:
            store_lines, store_warnings = STORE_PARTS[store](week)
            lines = lines + store_lines
            warnings = warnings + store_warnings

    # the verdict: OK, or what to check
    if warnings:
        for warning in warnings:
            lines.append("CHECK: " + warning)
    else:
        lines.append("Verdict: OK")

    # ADD this week's report to the report file (run.py starts a new file at the start of every run,
    # so a run that makes week 46 and week 47 shows both reports)
    os.makedirs("logs", exist_ok=True)
    with open(report_file, "a", encoding="utf-8") as file:
        file.write("\n".join(lines) + "\n\n")
    print("\n".join(lines))
    print("\n(added to " + report_file + ")")

    # the offers to check of every store of this week in ONE file -> data/review/needs_review_<week>.csv
    save_needs_review(week)
