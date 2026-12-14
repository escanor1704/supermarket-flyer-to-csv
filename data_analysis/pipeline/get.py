# get.py (step 1 of 9: collect and load)
# Copies the weekly CSV files from Backblaze to data/raw/ and joins them into one table.
#
# How it works:
#   1. connect to Backblaze with the read-only key from .env
#   2. download every file in weekly/ and review/ that is new (or has a new size)
#   3. read all weekly files into one table -> data/raw/offers_all.csv
#      (and all review files -> data/raw/review_all.csv)
#      an old column name gets today's name in the joined table (kaufland_card_xtra -> app_or_card_price);
#      the downloaded files themselves stay untouched
#
# Tried and tuned:
#   - 2026-12-10: W46 + W47 in Backblaze still had the old column name kaufland_card_xtra
#     -> read_one() renames it to app_or_card_price in the joined table; the downloaded files stay untouched

import os

import boto3
import pandas as pd
from botocore.config import Config
from dotenv import load_dotenv

from pipeline.storage import RAW, ROOT, settings

# columns that got a new name later: old name -> new name (same meaning, only the name changed)
# W46 + W47 still have kaufland_card_xtra; from W48 the pipeline writes app_or_card_price (Kaufland Card / app prices)
RENAMED = {"kaufland_card_xtra": "app_or_card_price"}


def connect():
    load_dotenv(ROOT / ".env")  # puts B2_KEY_ID and B2_APP_KEY from .env into the environment
    key_id = os.environ.get("B2_KEY_ID", "").strip()
    app_key = os.environ.get("B2_APP_KEY", "").strip()
    if not key_id or not app_key:
        raise SystemExit("step 1 get: key missing - copy .env.example to .env and fill it in")
    b2 = settings()["backblaze"]
    return boto3.client(
        "s3",
        endpoint_url=b2["endpoint"],
        region_name=b2["region"],
        aws_access_key_id=key_id,
        aws_secret_access_key=app_key,
        # Backblaze does not accept the new checksum way of newer AWS tools (same fix as in weekly.yml)
        config=Config(request_checksum_calculation="when_required",
                      response_checksum_validation="when_required"),
    )


def download_new(s3, bucket, folder):
    target = RAW / folder
    target.mkdir(parents=True, exist_ok=True)
    new = 0
    pages = s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=folder + "/")
    for page in pages:
        for obj in page.get("Contents", []):
            name = obj["Key"].split("/")[-1]  # "weekly/offers_2026-W50.csv" -> "offers_2026-W50.csv"
            if not name.endswith(".csv"):
                continue
            local = target / name
            if local.exists() and local.stat().st_size == obj["Size"]:
                continue  # already here with the same size -> skip
            s3.download_file(bucket, obj["Key"], str(local))
            new += 1
    return new


def read_one(path):
    """one CSV file, every value exactly as in the file; an old column name gets today's name"""
    # dtype=str + keep_default_na=False: every value stays exactly as in the file ("UNKNOWN" stays "UNKNOWN")
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    for old, new in RENAMED.items():
        if old in table.columns and new not in table.columns:
            table = table.rename(columns={old: new})
            print(f"step 1 get: {path.name}: column {old} -> {new}")
    return table


def join_all(folder, pattern, out_name):
    files = sorted((RAW / folder).glob(pattern))
    if not files:
        return None
    # the files in data/raw stay untouched - only the joined table gets the new column names
    table = pd.concat([read_one(f) for f in files], ignore_index=True)
    table.to_csv(RAW / out_name, index=False)
    print(f"step 1 get: {len(files)} file(s) -> data/raw/{out_name} ({len(table)} rows)")
    return table


def main():
    b2 = settings()["backblaze"]
    s3 = connect()
    for folder in b2["folders"]:
        print(f"step 1 get: {folder}/ -> {download_new(s3, b2['bucket'], folder)} new file(s)")

    offers = join_all("weekly", "offers_*.csv", "offers_all.csv")
    if offers is None:
        raise SystemExit("step 1 get: no offers files found in data/raw/weekly")
    join_all("review", "needs_review_*.csv", "review_all.csv")

    print("\nOffers per week and store:")
    print(pd.crosstab(offers["week"], offers["store"]))