# storage.py - where the files of machine_learning go + reads config/settings.yaml
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parent.parent      # the machine_learning folder
DATA = ROOT / "data"
OFFERS = DATA / "input" / "offers_transformed.csv"  # input: data_analysis step 4, downloaded from Backblaze in step 1
CATALOGUE = DATA / "catalogue"   # step 1: products.csv, one row per product
REPORTS = DATA / "reports"       # step 6: suspects_<week>.csv, machine_learning.md, ml_summary.json


def settings():
    with open(ROOT / "config" / "settings.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def read_offers():
    """the offers table of data_analysis step 4 with the right types (keep it the same as data_analysis read_transformed)"""
    if not OFFERS.exists():
        raise SystemExit(f"{OFFERS} not found - run step 1 (python run.py): it downloads the table from Backblaze")
    return pd.read_csv(OFFERS, keep_default_na=False, na_values=[""],
                       parse_dates=["offer_start_date", "offer_end_date"],
                       dtype={"offer_applied": "boolean", "app_or_card_price": "boolean"})