# test_quick.py - quick tests. GitHub runs them before the pipeline, and again before the weekly file is stored
#
# How it works:   python -m pytest -v tests/test_quick.py
#   typos in the code, the settings file, the weight rules and price maths of every store, info pages set aside,
#   and every weekly file: the 10 columns, no empty cells, real prices, the right week
#
# Tried and tuned:
#   - the tests run again right before the upload -> a broken weekly file never reaches Backblaze
#   - a test for every store's weight rule -> a change in one store can't quietly break the weight style

import csv
import glob
import os
import py_compile
import sys

import pytest
import yaml

sys.path.insert(0, "pipeline")                    # so that "import storage" finds pipeline/storage.py
import storage
import load                                       # pipeline/load.py: the weight rules of every store
import validate                                   # pipeline/validate.py: the price maths of Netto, Lidl and Penny
import structure                                  # pipeline/structure.py: the page text of info pages

WEEKLY_FILES = "data/output/offers_*-W*.csv"         # one final file per week: offers_2026-W46.csv
COLUMNS = ["week", "store", "offer_start_date", "offer_end_date", "brand",
           "product_name", "product_weight", "price_eur", "offer_applied", "app_or_card_price"]


def test_code_files_have_no_typos():
    """a missing bracket or wrong indent in any .py file -> stop before running"""
    for file_name in ["run.py"] + glob.glob("pipeline/*.py"):
        py_compile.compile(file_name, doraise=True)


def test_settings_file():
    with open("config/settings.yaml", encoding="utf-8") as file:
        settings = yaml.safe_load(file)
    for key in ["stores", "data_folder", "keep_weeks"]:
        assert key in settings, "config/settings.yaml has no line for " + key
    assert isinstance(settings["stores"], list) and len(settings["stores"]) > 0, "stores: must be a list like [kaufland, netto]"


def test_week_from_flyer_name():
    assert storage.week_of("kaufland_2026-W46.pdf") == "2026-W46"
    assert storage.week_of("netto_2026-W46.pdf") == "2026-W46"
    assert storage.week_of("Prospekt KW47.pdf") is None


def test_kaufland_weight():
    """Kaufland's weight rule (load.py): the text after "je" -> '150 g', '24 x 0.33 l', 'Stück', ..."""
    assert load.kaufland_size_text("150-g-Becher") == "150 g"
    assert load.kaufland_size_text("Ka. 24 x 0,33-l-Fl.") == "24 x 0.33 l"
    assert load.kaufland_size_text("150 - 175-g-Packg.") == "150-175 g"
    assert load.kaufland_size_text("8 St. = 240-g-Packg.") == "240 g"
    assert load.kaufland_size_text("16 - 36-St.-Packg.") == "16-36 Stück"
    assert load.kaufland_size_text("Stück") == "Stück"
    assert load.kaufland_size_text("kg") == "1 kg"
    assert load.kaufland_size_text("") == "UNKNOWN"


def test_netto_weight():
    """Netto's weight rule (load.py): '0,75 Liter' -> '0.75 l', ... (the same style as Kaufland)"""
    assert load.netto_weight("0,75 Liter") == "0.75 l"
    assert load.netto_weight("300 g – 400 g") == "300-400 g"
    assert load.netto_weight("4 x 100 g") == "4 x 100 g"
    assert load.netto_weight("Stück") == "Stück"
    assert load.netto_weight("") == "UNKNOWN"


def test_netto_price_maths():
    """Netto's unit-price check (validate.py): price / size = the printed unit price"""
    assert validate.netto_money("5.-") == 5.0
    assert validate.netto_money("1.299.-") == 1299.0
    assert validate.netto_unit_price_fits(1.99, "500 g", "(3.98 / kg)")
    assert validate.netto_unit_price_fits(0.69, "0,5 Liter - 1 Liter", "(0.69 – 1.38 / l)")
    assert not validate.netto_unit_price_fits(2.99, "500 g", "(3.98 / kg)")


def test_lidl_weight():
    """Lidl's weight rule (load.py): the text after "Je" -> '100 g', '1.75 l', '2 x 100 g', 'Topf' (the same style)"""
    assert load.lidl_weight("100 g") == "100 g"
    assert load.lidl_weight("1,75 l") == "1.75 l"
    assert load.lidl_weight("2x100 g") == "2 x 100 g"
    assert load.lidl_weight("80/100 g") == "80/100 g"
    assert load.lidl_weight("Topf") == "Topf"
    assert load.lidl_weight("") == "UNKNOWN"


def test_lidl_price_maths():
    """Lidl's unit-price check (validate.py): '1 kg = 9.95' and 'Je 200 g' -> the price must be 1.99"""
    sizes = validate.lidl_all_sizes("Je 200 g; 1 kg = 9.95")
    unit_prices = validate.lidl_unit_prices_of("Je 200 g; 1 kg = 9.95")
    assert validate.lidl_fits(1.99, sizes, unit_prices)
    assert not validate.lidl_fits(2.49, sizes, unit_prices)
    assert validate.lidl_unit_prices_of("1 WL = -.19") == [(1.0, "WL", 0.19)]


def test_penny_weight():
    """Penny's weight rule (load.py): the text after "je" -> '250 g', '1000 g', '0.7 l', 'Stück' (the same style)"""
    assert load.penny_weight("250 g") == "250 g"
    assert load.penny_weight("1.000 g") == "1000 g"                 # Penny writes 1000 g as "1.000 g"
    assert load.penny_weight("400-g-Packung") == "400 g"
    assert load.penny_weight("0,7 l") == "0.7 l"
    assert load.penny_weight("20 x 0,5 l") == "20 x 0.5 l"
    assert load.penny_weight("z. B. 500 g") == "500 g"
    assert load.penny_weight("kg") == "1 kg"
    assert load.penny_weight("Stück") == "Stück"
    assert load.penny_weight("") == "UNKNOWN"


def test_penny_price_maths():
    """Penny's unit-price check (validate.py): 'je 250 g (1 kg = 3.96)' -> the price must be 0.99"""
    text = "Mildgesäuert, je 250 g (1 kg = 3.96)"
    assert validate.penny_fits(0.99, validate.penny_sizes(text), validate.penny_unit_prices(text))
    assert not validate.penny_fits(1.15, validate.penny_sizes(text), validate.penny_unit_prices(text))
    assert validate.penny_sizes("je 1.000 g") == [(1.0, "kg")]
    assert validate.penny_sizes("je 1.200-g-Packung") == [(1.2, "kg")]


def test_info_pages_are_set_aside():
    """an info page / a text without a price (structure.py) is never checked as an offer, in every store:
    validate.py only sets it aside, load.py writes UNKNOWN for offer_applied and app_or_card_price"""
    reason = "not read as an offer: a page without offers (info or coupon page)"
    assert validate.netto_check({"structure_notes": reason})[1] == [reason]
    assert validate.lidl_check({"structure_notes": reason})[3] == [reason]
    assert validate.penny_check({"structure_notes": reason})[3] == [reason]
    for store, columns in [("kaufland", validate.KAUFLAND_COLUMNS), ("netto", validate.NETTO_COLUMNS),
                           ("lidl", validate.LIDL_COLUMNS), ("penny", validate.PENNY_COLUMNS)]:
        row = {column: "" for column in columns}
        row["problems"] = reason
        weekly_row = {"kaufland": load.kaufland, "netto": load.netto, "lidl": load.lidl, "penny": load.penny}[store](row)
        assert weekly_row["offer_applied"] == "UNKNOWN" and weekly_row["app_or_card_price"] == "UNKNOWN", store


def test_info_page_text():
    """the text of an info page (details column): a text printed twice on the same spot is taken once,
    Kaufland's page code and page number are left out, Netto's cents ("1." + "79") stay"""
    def piece(text, left, top, block, line=0, size=10.0):
        return {"text": text, "word": text, "left": left, "top": top, "block": block, "line": line, "size": size,
                "horizontal": True}
    kaufland_page = [piece("TIEFSTPREIS", 10, 10, 0, size=30), piece("TIEFSTPREIS", 10.5, 10.5, 0, size=30),
                     piece("11_D49_6640_OES-RS", 10, 700, 1), piece("11", 300, 760, 2)]
    assert structure.kaufland_page_text(kaufland_page) == "TIEFSTPREIS"
    assert structure.kaufland_headline(kaufland_page) == "TIEFSTPREIS"
    netto_page = [piece("XOX Pommes", 10, 10, 0), piece("1.", 10, 40, 1, size=37), piece("79", 40, 40, 1, size=22)]
    assert structure.netto_page_text(netto_page) == "XOX Pommes | 1. 79"


def test_weekly_files_are_healthy():
    """every data/output/offers_<week>.csv: the 10 columns, no empty cells, prices are numbers,
    start date not after end date, and every row belongs to the week in the file name"""
    week_files = sorted(glob.glob(WEEKLY_FILES))
    if len(week_files) == 0:
        pytest.skip("no weekly file yet (normal before run.py and when you push code)")
    for week_file in week_files:
        name = os.path.basename(week_file)
        week = name[len("offers_"):-len(".csv")]                     # offers_2026-W46.csv -> 2026-W46
        with open(week_file, encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file)
            assert reader.fieldnames == COLUMNS, name + " does not have the 10 expected columns"
            rows = list(reader)
        assert len(rows) > 0, name + " has no rows"
        for line, row in enumerate(rows, start=2):                   # line 1 = the column names
            where = name + " line " + str(line)
            for column in COLUMNS:
                assert row[column] not in ("", None), "empty cell in " + where + ", column " + column
            assert row["week"] == week, "a row of week " + row["week"] + " in " + where
            try:
                float(row["price_eur"])
            except ValueError:
                pytest.fail("price is not a number in " + where + ": " + row["price_eur"])
            start = row["offer_start_date"]
            end = row["offer_end_date"]
            if start[:1].isdigit() and end[:1].isdigit():            # both are real dates (not UNKNOWN)
                assert start <= end, "start date after end date in " + where