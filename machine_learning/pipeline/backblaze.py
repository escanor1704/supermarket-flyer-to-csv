# backblaze.py (part of step 1): gets the offers table of data_analysis from Backblaze
# data_analysis puts the table of its step 4 into Backblaze as analysis/offers_transformed.csv
# (data_analysis/pipeline/upload.py); this file downloads it to data/input/offers_transformed.csv for step 1.
#
# Decisions (2026-12-31):
#   - downloaded at every step 1 (about 1.3 MB): step 1 always works with the newest table
#   - a read-only key is enough (.env: B2_KEY_ID + B2_APP_KEY; the read-only key of data_analysis works too)
#   - not imported from data_analysis: both code folders are called "pipeline" (like product_key in catalogue.py)

import os

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from dotenv import load_dotenv

from pipeline.storage import OFFERS, ROOT, settings


def connect():
    """a Backblaze client with the read-only key from .env"""
    load_dotenv(ROOT / ".env")  # puts B2_KEY_ID and B2_APP_KEY from .env into the environment
    key_id = os.environ.get("B2_KEY_ID", "").strip()
    app_key = os.environ.get("B2_APP_KEY", "").strip()
    if not key_id or not app_key:
        raise SystemExit("step 1: key missing - copy .env.example to .env and put a read-only Backblaze key in it")
    b2 = settings()["backblaze"]
    return boto3.client(
        "s3",
        endpoint_url=b2["endpoint"],
        region_name=b2["region"],
        aws_access_key_id=key_id,
        aws_secret_access_key=app_key,
        # Backblaze does not accept the new checksum way of newer AWS tools (the same as in data_analysis)
        config=Config(request_checksum_calculation="when_required",
                      response_checksum_validation="when_required"),
    )


def download_offers(s3=None, target=OFFERS):
    """the newest offers table of data_analysis from Backblaze -> data/input/offers_transformed.csv"""
    b2 = settings()["backblaze"]
    s3 = s3 or connect()
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        s3.download_file(b2["bucket"], b2["offers"], str(target))
    except (BotoCoreError, ClientError) as error:   # not there yet (404), no internet, wrong key ...
        raise SystemExit(f"step 1: could not get {b2['offers']} from Backblaze ({error})"
                         " - did data_analysis upload it? (python run.py inside data_analysis)")
    print(f"step 1: Backblaze {b2['offers']} -> data/input/offers_transformed.csv")