# storage.py - where the files of data_analysis go + reads config/settings.yaml
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent  # the data_analysis folder
DATA = ROOT / "data"
RAW = DATA / "raw"          # step 1: untouched copies of the Backblaze files
CLEAN = DATA / "clean"      # step 3: the tidy table with the right types
TRANSFORMED = DATA / "transformed"  # step 4: + brand, size, price per kg / l, group
REPORTS = DATA / "reports"  # step 2+: reports for you to read


def settings():
    with open(ROOT / "config" / "settings.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)