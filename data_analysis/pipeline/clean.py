# clean.py (step 3 of 9: clean)
# Reads data/raw/offers_all.csv (everything is text) and writes a tidy table with the right types
#   -> data/clean/offers_clean.csv   (+ a short report: data/reports/clean.md)
# EVERY row stays: nothing is dropped.
#
# How it works:
#   1. tidy the text: one way of writing letters (ü), no invisible characters,
#      one kind of apostrophe, no extra spaces
#   2. "UNKNOWN" or empty -> really missing (an empty cell)
#   3. right types: price -> number, offer dates -> dates, yes/no -> True/False
#   4. a row with a problem STAYS and gets a note in the new column "problem"
#      (price not a number, wrong date, ends before it starts, not yes/no);
#      no problem -> "problem" is empty
#   5. repeated rows STAY: the same offer can be printed more than once in a flyer
#   6. check: rows in = rows out, else the run stops
#
# Tried and tuned:
#   - 2026-12-10: the first version moved bad rows to dropped_rows.csv -> changed: every row stays and the
#     new column "problem" says what is wrong (decision: use every row and every column)
#   - 2026-12-10: repeated rows are kept on purpose - the same offer can be printed more than once
#     (27 in W46, W47, W49, W50: 26 Kaufland + 1 Lidl)
#   - 2026-12-10: "Stück" was stored in two ways ("u" + "¨" and "ü") -> NFC makes them the same
#     (6 sizes tidied; 2 Lidl "Raclette-Grill" rows only became repeats after this)
#   - 2026-12-10: yes/no columns use the type "boolean" (True / False / empty), so a row with a
#     strange value like "ja" can stay instead of breaking the column

import unicodedata

import pandas as pd

from pipeline.storage import CLEAN, RAW, REPORTS

TEXT = ["week", "store", "brand", "product_name", "product_weight"]
DATES = ["offer_start_date", "offer_end_date"]
YES_NO = ["offer_applied", "app_or_card_price"]
REPLACE = {
    "\u00ad": "", "\u200b": "", "\u200c": "", "\u200d": "", "\ufeff": "",  # invisible characters from the PDFs
    "\u00a0": " ",                                                         # no-break space -> normal space
    "\u2019": "'", "\u00b4": "'", "`": "'",                                # ’ ´ ` -> '
}


def tidy(text):
    """one text value: one way of writing letters, no invisible characters, one apostrophe, single spaces"""
    text = unicodedata.normalize("NFC", text)  # "u" + "¨" (2 characters) -> "ü" (1 character)
    for old, new in REPLACE.items():
        text = text.replace(old, new)
    return " ".join(text.split())  # "  Bio   Äpfel " -> "Bio Äpfel"


def read_clean():
    """the clean table for the next steps, with the right types again (a CSV file only stores text)"""
    return pd.read_csv(CLEAN / "offers_clean.csv", keep_default_na=False, na_values=[""],
                       parse_dates=DATES, dtype={col: "boolean" for col in YES_NO})


def main():
    path = RAW / "offers_all.csv"
    if not path.exists():
        raise SystemExit("step 3 clean: data/raw/offers_all.csv missing - run step 1 first")
    raw = pd.read_csv(path, dtype=str, keep_default_na=False)
    df = raw.copy()
    changes = []

    # 1. tidy the text
    for col in TEXT:
        tidied = df[col].map(tidy)
        if (n := (tidied != df[col]).sum()):
            changes.append(f"{col}: {n} values tidied")
        df[col] = tidied

    # 2. "UNKNOWN" or empty -> missing
    for col in df.columns:
        missing = df[col].isin(["", "UNKNOWN"])
        if missing.any():
            changes.append(f"{col}: {missing.sum()} UNKNOWN/empty -> missing")
        df[col] = df[col].mask(missing)  # mask: where True, the cell becomes empty

    # 3. right types (a value that does not fit becomes empty - part 4 below notes it)
    df["price_eur"] = pd.to_numeric(df["price_eur"], errors="coerce")
    for col in DATES:
        df[col] = pd.to_datetime(df[col], format="%Y-%m-%d", errors="coerce")
    for col in YES_NO:
        df[col] = df[col].map({"yes": True, "no": False}).astype("boolean")  # True / False / empty

    # 4. a row with a problem stays and gets a note
    checks = {
        "week or store missing": df["week"].isna() | df["store"].isna(),
        "price is not a number": df["price_eur"].isna(),
        "start date is not a date": df["offer_start_date"].isna(),
        "end date is not a date": df["offer_end_date"].isna(),
        "ends before it starts": df["offer_end_date"] < df["offer_start_date"],
        "offer_applied is not yes/no": df["offer_applied"].isna(),
        "app_or_card_price is not yes/no": df["app_or_card_price"].isna(),
    }
    problem = pd.Series("", index=df.index, dtype=object)
    for text, bad in checks.items():
        problem[bad] = problem[bad] + text + "; "
    df["problem"] = problem.str.rstrip("; ").mask(problem == "")  # no problem -> empty

    # 5. repeated rows stay - only counted
    repeats = df.duplicated().sum()

    # 6. check: no row may get lost
    if len(df) != len(raw):
        raise SystemExit(f"step 3 clean: rows lost ({len(raw)} in, {len(df)} out)")

    CLEAN.mkdir(parents=True, exist_ok=True)
    df.to_csv(CLEAN / "offers_clean.csv", index=False, date_format="%Y-%m-%d")

    with_problem = df["problem"].notna().sum()
    report = [
        "# Clean",
        "",
        f"rows in {len(raw)} | rows out {len(df)} (every row stays) | rows with a problem {with_problem}",
        f"repeated rows kept: {repeats} (the same offer can be printed more than once)",
        "",
        "## What changed",
        *[f"- {c}" for c in changes],
        "",
        "## Problems (the row stays, see the column 'problem')",
        *([f"- {bad.sum()} x {text}" for text, bad in checks.items() if bad.any()] or ["- none"]),
        "",
        "## Column types now",
        *[f"- {col}: {dtype}" for col, dtype in df.dtypes.astype(str).items()],
    ]
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "clean.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report[2:]))
    print("\nstep 3 clean: data/clean/offers_clean.csv + data/reports/clean.md")