# profile_data.py (step 2 of 9: get to know the data)
# Looks at the weekly files in data/raw/ and writes a short health report -> data/reports/profile.md
# It changes nothing in the data.
#
# How it works:
#   1. things to check: a short list of everything that looks wrong (read this first)
#   2. files: every weekly file - rows, stores, and are its columns the 10 weekly columns?
#   3. every column: what kind of values, how many are missing (empty or UNKNOWN),
#      how many different values, and examples
#   4. missing values per store (a high number can be one store only)
#   5. rows per week and store - EVERY week from the first to the last, an empty week shows 0
#   6. price: smallest, middle, biggest - all stores and per store - + the cheapest and most expensive offers
#   7. dates: first and last day, offers that end before they start, start days far from their week
#   8. repeated rows: how many, in which week and store, examples
#
# Tried and tuned:
#   - 2026-12-10: the first version showed columns, price, dates, rows per week and store, and the number
#     of repeated rows -> added "Things to check" first, the files and their columns, missing values
#     per store, every week (empty weeks show 0), price per store with the cheapest offers,
#     start days far from their week, and repeated rows per week and store with examples
#   - 2026-12-10: the 44 offers that start more than a week early are Lidl wine and spirits offers
#     (W49: 18, W50: 26) that run 2 weeks from the Sunday before - real, not errors
#   - 2026-12-21: the price as a number is kept in its own list ("price"), not as an extra column,
#     so the table stays exactly as read and no column has to be removed again (same report as before)

import re
from datetime import date, timedelta

import pandas as pd

from pipeline.storage import RAW, REPORTS

MISSING = {"", "UNKNOWN"}
WEEKLY_COLUMNS = ["week", "store", "offer_start_date", "offer_end_date", "brand", "product_name",
                  "product_weight", "price_eur", "offer_applied", "app_or_card_price"]


def kind_of(values):
    """Guess what a column should become in step 3 (all values are still text after step 1)."""
    filled = [v for v in values if v not in MISSING]
    if not filled:
        return "empty"
    if set(filled) <= {"yes", "no"}:
        return "yes/no"
    if all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", v) for v in filled):
        return "date"
    if all(re.fullmatch(r"-?\d+(\.\d+)?", v) for v in filled):
        return "number"
    return "text"


def week_monday(week):
    """'2026-W49' -> the Monday of that week (date 2026-11-30)"""
    year, number = week.split("-W")
    return date.fromisocalendar(int(year), int(number), 1)


def all_weeks(first, last):
    """every week from first to last, also weeks without data: '2026-W46' ... '2026-W50' (works over New Year too)"""
    weeks = []
    monday = week_monday(first)
    while monday <= week_monday(last):
        year, number, _ = monday.isocalendar()
        weeks.append(f"{year}-W{number:02d}")
        monday += timedelta(days=7)
    return weeks


def file_table():
    """2. every weekly file: rows, stores, and are the columns the 10 weekly columns?"""
    lines = ["| file | rows | stores | columns |", "|---|---|---|---|"]
    problems = []
    for path in sorted((RAW / "weekly").glob("offers_*.csv")):
        table = pd.read_csv(path, dtype=str, keep_default_na=False)
        stores = ", ".join(f"{s} {n}" for s, n in table["store"].value_counts().items())
        extra = [c for c in table.columns if c not in WEEKLY_COLUMNS]
        lost = [c for c in WEEKLY_COLUMNS if c not in table.columns]
        if not extra and not lost:
            columns = "ok"
        else:
            columns = "DIFFERENT:" + (" extra " + ", ".join(extra) if extra else "") + \
                      (" | missing " + ", ".join(lost) if lost else "")
            problems.append(f"{path.name} has other columns ({columns.replace('DIFFERENT:', '').strip()})")
        lines.append(f"| {path.name} | {len(table)} | {stores} | {columns} |")
    return lines, problems


def column_table(df):
    """3. every column: kind, missing, different values, examples"""
    lines = ["| column | kind | missing | different values | examples |", "|---|---|---|---|---|"]
    for col in df.columns:
        values = df[col]
        missing = values.isin(MISSING).sum()
        counts = values[~values.isin(MISSING)].value_counts()
        counts = counts.sort_index().sort_values(ascending=False, kind="stable")  # same count -> A to Z (same order every time)
        if len(counts) <= 6:  # few values -> show all of them with how often they appear
            examples = ", ".join(f"{v} ({n})" for v, n in counts.items())
        else:
            examples = ", ".join(counts.index[:3])
        lines.append(f"| {col} | {kind_of(values.unique())} | {missing} ({missing / len(df):.1%}) "
                     f"| {len(counts)} | {examples} |")
    return lines


def missing_per_store(df):
    """4. only the columns that have missing values: how many per store"""
    columns = [c for c in df.columns if df[c].isin(MISSING).any()]
    if not columns:
        return ["no missing values"]
    stores = sorted(df["store"].unique())
    lines = ["| column | " + " | ".join(stores) + " |", "|---|" + "---|" * len(stores)]
    for col in columns:
        cells = []
        for store in stores:
            part = df.loc[df["store"] == store, col]
            n = part.isin(MISSING).sum()
            cells.append(f"{n} of {len(part)} ({n / len(part):.0%})")
        lines.append(f"| {col} | " + " | ".join(cells) + " |")
    return lines


def offer_line(r, price):
    return f"- {r.store} {r.week}: {r.brand} {r.product_name} ({r.product_weight}) - {price:.2f}"


def main():
    path = RAW / "offers_all.csv"
    if not path.exists():
        raise SystemExit("step 2 profile: data/raw/offers_all.csv missing - run step 1 first")
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    check = []                                           # "things to check" - filled by every part below

    # 2. files and their columns
    files, file_problems = file_table()
    check += file_problems

    # 5. rows per week and store - every week, empty weeks get 0
    weeks = all_weeks(df["week"].min(), df["week"].max())
    per_week = pd.crosstab(df["week"], df["store"]).reindex(weeks, fill_value=0)
    per_week["all stores"] = per_week.sum(axis=1)
    empty_weeks = [w for w in weeks if per_week.loc[w, "all stores"] == 0]
    if empty_weeks:
        check.append("weeks with no data at all: " + ", ".join(empty_weeks))
    for store in sorted(df["store"].unique()):
        gaps = [w for w in weeks if per_week.loc[w, store] == 0 and w not in empty_weeks]
        if gaps:
            check.append(f"{store} has no rows in " + ", ".join(gaps))

    # 6. price (as a number in its own list - the table itself stays text, exactly as read)
    price = pd.to_numeric(df["price_eur"], errors="coerce")
    not_number = price.isna().sum()
    if not_number:
        check.append(f"{not_number} prices are not a number")
    per_store_price = price.groupby(df["store"]).agg(["min", "median", "max"]).round(2)
    cheapest = price.nsmallest(5)                           # the 5 smallest prices and their row numbers
    dearest = price.nlargest(5)

    # 7. dates
    start = pd.to_datetime(df["offer_start_date"], errors="coerce")
    end = pd.to_datetime(df["offer_end_date"], errors="coerce")
    end_before_start = (end < start).sum()
    if end_before_start:
        check.append(f"{end_before_start} offers end before they start")
    monday = pd.to_datetime(df["week"].map(lambda w: week_monday(w).isoformat()))
    far = (start < monday - pd.Timedelta(days=7)) | (start > monday + pd.Timedelta(days=6))
    far_rows = df[far]
    if len(far_rows):
        check.append(f"{len(far_rows)} offers start more than a week before their week, or after it "
                     "(can be real, e.g. offers that run 2 weeks - see Dates)")

    # 8. repeated rows (all columns the same)
    repeated = df[df.duplicated()]
    if len(repeated):
        where = ", ".join(f"{s} {w}: {n}" for (w, s), n in repeated.groupby(["week", "store"]).size().items())
        check.append(f"{len(repeated)} repeated rows ({where})")

    report = [
        "# Profile of the offers data",
        "",
        f"{len(df)} rows, {len(df.columns)} columns, weeks {weeks[0]} to {weeks[-1]} ({len(weeks)} weeks)",
        "",
        "## Things to check",
        *([f"- {c}" for c in check] or ["- nothing found"]),
        "",
        "## Files",
        *files,
        "",
        "## Columns",
        *column_table(df),
        "",
        "## Missing values per store",
        *missing_per_store(df),
        "",
        "## Rows per week and store (0 = no data that week)",
        "```",
        per_week.to_string(),
        "```",
        "",
        "## Price (EUR)",
        f"all stores: smallest {price.min():.2f} | middle (median) {price.median():.2f} "
        f"| biggest {price.max():.2f}",
        "",
        "```",
        per_store_price.to_string(),
        "```",
        "",
        "Cheapest offers:",
        *[offer_line(df.loc[i], p) for i, p in cheapest.items()],
        "",
        "Most expensive offers:",
        *[offer_line(df.loc[i], p) for i, p in dearest.items()],
        "",
        "## Dates",
        f"first start day {start.min().date()} | last end day {end.max().date()} | "
        f"offers that end before they start: {end_before_start}",
        "",
        f"Offers that start more than a week before their week, or after it: {len(far_rows)}",
        *[f"- {store} {week}: {n} offers from {first} to {last}" for (store, week, first, last), n
          in far_rows.groupby(["store", "week", "offer_start_date", "offer_end_date"]).size().items()],
        "",
        "## Repeated rows (exactly the same row twice or more)",
        f"{len(repeated)} extra copies",
        *[f"- {r.store} {r.week}: {r.brand} {r.product_name} ({r.product_weight}) - {r.price_eur}"
          for r in repeated.head(5).itertuples()],
    ]
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "profile.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print("Things to check:")
    print("\n".join(f"- {c}" for c in check) or "- nothing found")
    print("\nstep 2 profile: report -> data/reports/profile.md")