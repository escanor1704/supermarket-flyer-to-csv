# upload.py (after the last step: the result goes to Backblaze, for machine_learning)
# Puts data/transformed/offers_transformed.csv (made by step 4) into Backblaze as analysis/offers_transformed.csv.
# machine_learning downloads it from there in its step 1, so both parts work with exactly the same table.
#
# How it works:
#   1. connect with the upload key from .env (B2_UPLOAD_KEY_ID + B2_UPLOAD_APP_KEY): it may read and write,
#      but only files whose name starts with analysis/ - so it can never change weekly/ or review/
#   2. Backblaze already has exactly this file (its ETag = the MD5 of the file) -> nothing is uploaded
#   3. else the file is uploaded; Backblaze keeps the old version too
#
# Decisions (2026-12-31):
#   - only the table of step 4: it is the one file machine_learning reads (the reports stay on this computer)
#   - its own key: the read-only key of step 1 cannot write, and a key for the whole bucket could overwrite weekly/
#   - a file over 8 MB is sent in parts; its ETag is then no MD5, so it is simply uploaded on every run

import hashlib

from pipeline.get import connect
from pipeline.storage import TRANSFORMED, settings


def md5_of(path):
    """the MD5 of a file: Backblaze gives the same value as ETag for a file that was sent in one part"""
    return hashlib.md5(path.read_bytes()).hexdigest()


def upload_if_changed(s3, bucket, path, key):
    """upload the file unless Backblaze already has exactly this file -> True when it was uploaded"""
    answer = s3.list_objects_v2(Bucket=bucket, Prefix=key)
    in_backblaze = [obj["ETag"].strip('"') for obj in answer.get("Contents", []) if obj["Key"] == key]
    if in_backblaze == [md5_of(path)]:
        return False
    s3.upload_file(str(path), bucket, key)
    return True


def main():
    b2 = settings()["backblaze"]
    path = TRANSFORMED / "offers_transformed.csv"
    if not path.exists():
        raise SystemExit("upload: data/transformed/offers_transformed.csv not found - run step 4 first")
    s3 = connect("B2_UPLOAD_KEY_ID", "B2_UPLOAD_APP_KEY")
    if upload_if_changed(s3, b2["bucket"], path, b2["upload"]):
        print(f"upload: data/transformed/offers_transformed.csv -> Backblaze {b2['upload']}")
    else:
        print(f"upload: Backblaze {b2['upload']} is already this file - not uploaded again")