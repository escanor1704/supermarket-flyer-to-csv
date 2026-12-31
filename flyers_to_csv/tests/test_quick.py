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
import ingest                                     # pipeline/ingest.py: which flyers belong to a week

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
    # a multipack that verify.py repaired: 0.355 is a decimal, not the German thousands "0.355" (CORONA was "6 x 355 l")
    assert load.kaufland_weight({"unit": "l", "verify_note": "multipack 6 x 0.355 l", "weight": "", "pack_size": "2.13"}) == "6 x 0.355 l"
    assert load.number_text("1.000") == "1000"                    # the flyer's own "1.000-g-Packg." stays a thousand


def test_kaufland_flyer_date():
    """Kaufland prints dates without a year: a New Year flyer's "SAMSTAG, 02.01." belongs to the next year (W53 2026)"""
    import datetime
    monday = datetime.date(2026, 12, 28)                                    # week 2026-W53
    assert structure.kaufland_flyer_date(2, 1, "", monday) == datetime.date(2027, 1, 2)
    assert structure.kaufland_flyer_date(29, 12, "", monday) == datetime.date(2026, 12, 29)
    assert structure.kaufland_flyer_date(14, 11, "2026", datetime.date(2026, 11, 9)) == datetime.date(2026, 11, 14)
    assert structure.kaufland_flyer_date(44, 44, "", monday) is None          # a placeholder, not a date


def test_netto_weight():
    """Netto's weight rule (load.py): '0,75 Liter' -> '0.75 l', ... (the same style as Kaufland)"""
    assert load.netto_weight("0,75 Liter") == "0.75 l"
    yeast = {"weight": "6 x 500 g", "description": "für 6 x 500 g Mehl (0.16 / kg)"}   # Trockenbackhefe
    assert load.netto_product_weight(yeast) == "UNKNOWN"              # the flour it is for, not its weight
    assert load.netto_product_weight({"weight": "4 x 100 g", "description": "versch. Sorten"}) == "4 x 100 g"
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


def flyer_list(*flyers):
    """a small flyer list like Kaufland's and Lidl's: (category, subcategory, start, end, pdf, page)"""
    categories = {}
    for category, subcategory, start, end, pdf, page in flyers:
        categories.setdefault(category, {}).setdefault(subcategory, []).append(
            {"name": "", "title": pdf, "offerStartDate": start, "offerEndDate": end, "pdfUrl": pdf + ".pdf",
             "id": "", "flyerUrlAbsolute": "https://www.lidl.de/l/prospekte/" + page + "/ar/19"})
    import json
    return json.dumps({"categories": [{"name": c, "subcategories": [{"name": s, "flyers": f} for s, f in subs.items()]}
                                      for c, subs in categories.items()]})


def test_extra_flyers_of_a_week():
    """29 Dec 2026, the real lists: Lidl's fireworks flyer and Kaufland's 3-day flyer are extras of week 53;
    a long flyer counts once, in the week it starts; travel, phone tariffs and company reports are not offers"""
    assert ingest.shopping_week(__import__("datetime").date(2026, 12, 27)) == (2026, 53)     # a Sunday start = Monday
    lidl = flyer_list(
        ("Filial-Angebote", "Unsere Aktionsprospekte", "2026-12-29", "2027-01-01", "fireworks",
         "aktionsprospekt-29-12-2026-01-01-2027-6d4b45"),
        ("Filial-Angebote", "Unsere Aktionsprospekte", "2026-12-28", "2027-01-02", "weekly",
         "aktionsprospekt-28-12-2026-02-01-2027-e2c951"),
        ("Filial-Angebote", "Unsere Aktionsprospekte", "2027-01-04", "2027-01-09", "next-week",
         "aktionsprospekt-04-01-2027-09-01-2027-bf0d53"),
        ("Filial-Angebote", "Aktuelle Sonderprospekte", "2026-08-28", "2050-08-28", "lidl-plus", "deine-lidl-plus"),
        ("Lidl-Reisen", "Aktuelle Reiseprospekte", "2026-12-11", "2027-01-15", "travel", "dezember-januar-reise"),
        ("Lidl Connect", "Lidl Connect", "2024-03-11", "2027-03-11", "tariffs", "lidl-connect-tarifflyer"))
    weekly = ingest.lidl_name_in(lidl, 2026, 53)
    assert weekly == "aktionsprospekt-28-12-2026-02-01-2027-e2c951"          # the fireworks flyer came first
    assert [f["pdf"] for f in ingest.extra_flyers_in(lidl, "lidl", 2026, 53, weekly)] == ["fireworks.pdf"]
    assert [f["pdf"] for f in ingest.extra_flyers_in(lidl, "lidl", 2026, 35, "")] == ["lidl-plus.pdf"]
    assert ingest.extra_flyers_in(lidl, "lidl", 2026, 50, "") == []                       # travel is not offers
    kaufland = flyer_list(
        ("Germany- German", "KDZ1", "2026-12-27", "2027-01-02", "Prospekt-27-12-2026-02-01-2027-00", "x"),
        ("Germany- German", "Leaflet1", "2026-12-29", "2026-12-31", "Kaufland-29-12-2026-31-12-2026-00", "y"),
        ("Germany- German", "Leaflet5", "2026-10-01", "2027-02-28", "Dauerhaft-im-Preis-gesenkt-00", "z"),
        ("Germany- German", "Magazine4", "2026-12-28", "2026-12-29", "Nachhaltigkeitsbericht-00", "r"))
    weekly = "Prospekt-27-12-2026-02-01-2027-00.pdf"
    assert [f["pdf"] for f in ingest.extra_flyers_in(kaufland, "kaufland", 2026, 53, weekly)] == [
        "Kaufland-29-12-2026-31-12-2026-00.pdf"]                              # not the weekly, not the report
    assert [f["pdf"] for f in ingest.extra_flyers_in(kaufland, "kaufland", 2026, 40, weekly)] == [
        "Dauerhaft-im-Preis-gesenkt-00.pdf"]                                 # 5 months: once, in its first week
    assert ingest.offer_flyers(b"<html>not a list</html>", "lidl") == []
    assert storage.week_of("lidl_2026-W53_2.pdf") is None          # an extra flyer is never taken as a weekly flyer


def a_folder_of_its_own(tmp_path, monkeypatch, keep_weeks=4):
    """the tests below work in an empty folder of their own (with its own settings), so your data is not touched"""
    monkeypatch.chdir(tmp_path)
    os.makedirs("config")
    with open("config/settings.yaml", "w", encoding="utf-8") as file:
        file.write("stores: [kaufland, lidl]\ndata_folder: data\nkeep_weeks: " + str(keep_weeks) + "\n")


def test_new_extra_flyers_are_downloaded_once(tmp_path, monkeypatch):
    """python run.py with the weekly flyer already there: a NEW extra flyer is still downloaded (into the store's
    folder), the next run does not download it again, and a flyer that is the same file as your weekly flyer is not
    saved (your weekly flyer is then the wrong one, like Lidl's week 53 on 28 Dec)"""
    a_folder_of_its_own(tmp_path, monkeypatch)
    os.makedirs("data/flyers/lidl")
    with open("data/flyers/lidl/lidl_2026-W53.pdf", "wb") as file:
        file.write(b"%PDF the weekly flyer")
    asked = []

    def fake_download(url, show_errors=True):        # no internet: every PDF is a few bytes named after its link
        asked.append(url)
        return b"%PDF the weekly flyer" if url == "same-as-weekly.pdf" else b"%PDF " + url.encode()
    monkeypatch.setattr(ingest, "download", fake_download)

    weekly = "aktionsprospekt-28-12-2026-02-01-2027-e2c951"
    monday = flyer_list(
        ("Filial-Angebote", "Unsere Aktionsprospekte", "2026-12-28", "2027-01-02", "weekly", weekly),
        ("Filial-Angebote", "Unsere Aktionsprospekte", "2026-12-29", "2027-01-01", "fireworks", "fireworks"))
    assert ingest.download_new_extra_flyers("lidl", "2026-W53", 2026, 53, monday, weekly) == (1, False)
    assert storage.extra_flyers("lidl", "2026-W53") == ["data/flyers/lidl/lidl_2026-W53_2.pdf"]
    line = storage.read_extra_list()[0]
    assert (line["file"], line["in_week_file"], line["pdf_link"]) == ("lidl_2026-W53_2.pdf", "no", "fireworks.pdf")
    assert storage.weekly_flyers("lidl") == ["lidl_2026-W53.pdf"]           # an extra flyer is not a weekly flyer
    assert ingest.download_new_extra_flyers("lidl", "2026-W53", 2026, 53, monday, weekly) == (0, False)   # not again
    assert asked == ["fireworks.pdf"]

    wednesday = flyer_list(                           # 2 days later: a new special, and one that is the weekly file
        ("Filial-Angebote", "Unsere Aktionsprospekte", "2026-12-28", "2027-01-02", "weekly", weekly),
        ("Filial-Angebote", "Unsere Aktionsprospekte", "2026-12-29", "2027-01-01", "fireworks", "fireworks"),
        ("Filial-Angebote", "Aktuelle Sonderprospekte", "2026-12-31", "2027-01-02", "same-as-weekly", "copy"),
        ("Filial-Angebote", "Aktuelle Sonderprospekte", "2026-12-31", "2027-01-02", "new-year", "new-year"))
    assert ingest.download_new_extra_flyers("lidl", "2026-W53", 2026, 53, wednesday, weekly) == (1, True)
    assert [os.path.basename(path) for path in storage.extra_flyers("lidl", "2026-W53")] == [
        "lidl_2026-W53_2.pdf", "lidl_2026-W53_3.pdf"]
    assert [line["pdf_link"] for line in storage.read_extra_list()] == ["fireworks.pdf", "new-year.pdf"]

    os.remove("data/flyers/lidl/lidl_2026-W53_2.pdf")            # a deleted extra flyer is downloaded again,
    assert ingest.download_new_extra_flyers("lidl", "2026-W53", 2026, 53, wednesday, weekly) == (1, True)
    assert os.path.exists("data/flyers/lidl/lidl_2026-W53_2.pdf")         # under the same name
    assert len(storage.read_extra_list()) == 2
    assert storage.next_extra_number("lidl", "2026-W53") == 4
    assert sorted(os.listdir("data/flyers")) == ["extra_flyers.csv", "lidl"]   # no other folders


def test_old_flyers_are_deleted_with_their_extras(tmp_path, monkeypatch):
    """keep_weeks: 2 -> weeks 50 and 51 go, with their extra flyer; an extra flyer of week 53 and one of a NEWER week
    (its weekly flyer is not downloaded yet) stay"""
    a_folder_of_its_own(tmp_path, monkeypatch, keep_weeks=2)
    os.makedirs("data/flyers/lidl")
    for name in ["lidl_2026-W50.pdf", "lidl_2026-W51.pdf", "lidl_2026-W52.pdf", "lidl_2026-W53.pdf",
                 "lidl_2026-W50_2.pdf", "lidl_2026-W53_2.pdf", "lidl_2027-W01_2.pdf"]:
        with open("data/flyers/lidl/" + name, "wb") as file:
            file.write(b"%PDF")
    storage.delete_old_flyers("lidl")
    assert sorted(os.listdir("data/flyers/lidl")) == [
        "lidl_2026-W52.pdf", "lidl_2026-W53.pdf", "lidl_2026-W53_2.pdf", "lidl_2027-W01_2.pdf"]


def test_extra_flyer_dates_from_the_list():
    """Kaufland's fireworks flyer prints only "AB DIENSTAG, 29.12." -> its offers were 29.12. - 29.12.; the store's
    list says 29.12. - 31.12. A date the flyer prints itself stays."""
    def dates(start, end):
        row = storage.fill_flyer_days({"offer_start_date": start, "offer_end_date": end}, "2026-12-29", "2026-12-31")
        return row["offer_start_date"], row["offer_end_date"]
    assert dates("2026-12-29", "2026-12-29") == ("2026-12-29", "2026-12-31")     # only the first day printed
    assert dates("UNKNOWN", "UNKNOWN") == ("2026-12-29", "2026-12-31")           # no date printed at all
    assert dates("2026-12-30", "2026-12-30") == ("2026-12-30", "2026-12-31")     # a page that starts later
    assert dates("2026-12-29", "2026-12-30") == ("2026-12-29", "2026-12-30")     # an end the flyer prints stays
    assert dates("2026-12-31", "2026-12-31") == ("2026-12-31", "2026-12-31")     # the last day itself
    row = {"offer_start_date": "2026-12-29", "offer_end_date": "2026-12-29"}
    assert storage.fill_flyer_days(row, "", "") == row                           # no days in the list -> unchanged


def test_the_old_extra_folder_is_moved_once(tmp_path, monkeypatch):
    """data/flyers/extra/<store>/ (a folder and a list per store, until 29 Dec) -> the flyers go into the store
    folders, the lines into data/flyers/extra_flyers.csv, the empty old folders are removed; nothing is lost"""
    a_folder_of_its_own(tmp_path, monkeypatch)
    for store in ["kaufland", "lidl"]:
        os.makedirs("data/flyers/extra/" + store)
        with open("data/flyers/extra/" + store + "/" + store + "_2026-W53_2.pdf", "wb") as file:
            file.write(b"%PDF " + store.encode())
        with open("data/flyers/extra/" + store + "/extra_flyers.csv", "w", encoding="utf-8-sig", newline="") as file:
            file.write("week,file,title,first_day,last_day,in_week_file,pdf_link\r\n2026-W53," + store
                       + "_2026-W53_2.pdf,Special,2026-12-29,2026-12-31,yes,https://x/" + store + ".pdf\r\n")
    storage.move_old_extra_folder()
    assert sorted(os.listdir("data/flyers")) == ["extra_flyers.csv", "kaufland", "lidl"]
    assert os.listdir("data/flyers/lidl") == ["lidl_2026-W53_2.pdf"]
    assert [(line["file"], line["in_week_file"]) for line in storage.read_extra_list()] == [
        ("kaufland_2026-W53_2.pdf", "yes"), ("lidl_2026-W53_2.pdf", "yes")]
    storage.move_old_extra_folder()                   # the second time: nothing to do
    assert len(storage.read_extra_list()) == 2


def test_a_newer_weekly_flyer_makes_only_its_store_again(tmp_path, monkeypatch):
    """Lidl's weekly flyer downloaded after the week's file was made -> Lidl is not done (made again);
    Kaufland, whose flyer is older than the file, stays done. An extra flyer is never taken as a weekly flyer."""
    a_folder_of_its_own(tmp_path, monkeypatch)
    for store in ["kaufland", "lidl"]:
        os.makedirs("data/flyers/" + store)
        with open("data/flyers/" + store + "/" + store + "_2026-W53.pdf", "wb") as file:
            file.write(b"%PDF")
    os.makedirs("data/output")
    with open("data/output/offers_2026-W53.csv", "w", encoding="utf-8-sig") as file:
        file.write("week,store\n2026-W53,kaufland\n2026-W53,lidl\n")
    os.utime("data/flyers/kaufland/kaufland_2026-W53.pdf", (1000, 1000))        # older than the week's file
    os.utime("data/output/offers_2026-W53.csv", (2000, 2000))
    os.utime("data/flyers/lidl/lidl_2026-W53.pdf", (3000, 3000))                # newer: downloaded again
    assert storage.already_done("kaufland", "2026-W53")
    assert storage.has_offers("lidl", "2026-W53") and not storage.already_done("lidl", "2026-W53")
    assert not storage.already_done("penny", "2026-W53")                        # no offers at all
    assert storage.is_extra_flyer("lidl_2026-W53_2.pdf") and not storage.is_extra_flyer("lidl_2026-W53.pdf")
    assert storage.extra_store_week("kaufland_2026-W53_2.pdf") == ("kaufland", "2026-W53")

def test_penny_week_with_a_year_in_the_first_date():
    """Penny week 53 prints "KW 53 vom 28.12.2026 - 2.1.2027" (a year after the first date too) -> week 53, not unknown
    (a "-" here: the test PDF's font has no long dash; the real flyers have one, the check takes both)"""
    import pymupdf
    for text, week in [("KW 53 vom 28.12.2026 - 2.1.2027", (2026, 53)), ("KW 1 vom 4.1. - 9.1.2027", (2027, 1)),
                       ("KW 49 vom 30.11. - 5.12.2026", (2026, 49))]:
        pdf = pymupdf.open()
        pdf.new_page().insert_text((50, 50), text)
        assert ingest.penny_pdf_week(pdf.tobytes()) == week, text