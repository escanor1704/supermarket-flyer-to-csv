# test_quick.py - quick checks for data_analysis (no internet, no Backblaze, a few seconds)
# Run inside the data_analysis folder:   python -m pytest tests -q
# Each test is one decision we made. If a change in the code or in config/groups.yaml breaks one,
# the test fails and says which product went wrong.
# (The weekly workflow only runs flyers_to_csv/tests, so these tests never stop the Monday run.)

import pandas as pd

from pipeline import clean, transform, validate


def groups_of(rows, price=1.99):
    """a small table like the clean file -> {product name: group} after step 4's group part"""
    df = pd.DataFrame(rows, columns=["brand", "product_name", "product_weight"])
    df["price_eur"] = price                              # one price for all rows (the "expensive, no size" rule needs it)
    transform.add_group(df)
    return dict(zip(df["product_name"], df["group"]))


def test_tidy_text():
    assert clean.tidy("  Bio\u00a0  \u00c4\u00adpfel ") == "Bio \u00c4pfel"      # no-break space, soft hyphen, spaces
    assert clean.tidy("Stu\u0308ck") == "St\u00fcck"                              # "u" + "\u00a8" -> one "\u00fc"


def test_sizes():
    assert transform.read_amount("190-200 g", "") == (0.195, "kg", "flyer")         # a range -> the middle
    assert transform.read_amount("6 x 0.5 l", "") == (3.0, "l", "flyer")
    assert transform.read_amount(None, "Kerzen 12er-Pack") == (12.0, "piece", "count in name")
    assert transform.read_amount(None, "Puppe") == (1.0, "piece", "no size printed -> 1 piece")


def test_last_word_decides():
    g = groups_of([
        (None, "Butterkekse", "200 g"),                  # ends with "kekse"
        (None, "Kr\u00e4uterbutter", "125 g"),           # ends with "butter"
        (None, "Filets in Sauce", "400 g"),              # words after "in" are tried last
        (None, "Mandeldrink ohne Zucker", "1 l"),        # ... also after "ohne"
        (None, "So\u00dfe zu Braten", "250 ml"),          # ... and after "zu"
        (None, "Blumenstrau\u00df", None),                # \u00df must match (casefold turns it into ss)
        (None, "Ice Tea", "1.5 l"),                      # two words together: "ice-tea"
    ])
    assert g == {"Butterkekse": "sweets", "Kr\u00e4uterbutter": "dairy & eggs", "Filets in Sauce": "meat & fish",
                 "Mandeldrink ohne Zucker": "dairy & eggs", "So\u00dfe zu Braten": "other food",
                 "Blumenstrau\u00df": "non-food", "Ice Tea": "soft drinks"}


def test_brand_and_size_rules():
    milka = [("MILKA", f"Schokolade {i}", "100 g") for i in range(12)]       # a very regular sweets brand (12 of 14)
    g = groups_of(milka + [
        ("MILKA", "Alpenmilch", "100 g"),                # the brand wins over the word "milch"
        ("MILKA", "Schokoladenmilch", "750 ml"),         # ... but never turns a drink into sweets
        ("RITTER SPORT", "Whisky oder Rum", "200 g"),    # alcohol sold in grams = chocolate
        ("VOELKEL DEMETER DIREKTSAFT", "Rote Beete", "700 ml"),   # vegetables in ml + "saft" in the brand = juice
        ("FRESHONA", "Gew\u00fcrzgurken Auslese", "720 ml"),       # ... a jar in ml without "saft" stays a vegetable
        ("DELUXE", "Sahnelik\u00f6r Schokolade", "0.7 l"),  # a 0.7 l bottle = spirits
    ])
    assert g["Alpenmilch"] == "sweets"
    assert g["Schokoladenmilch"] == "dairy & eggs"
    assert g["Whisky oder Rum"] == "sweets"
    assert g["Rote Beete"] == "juice"
    assert g["Gew\u00fcrzgurken Auslese"] == "fruit & vegetables"
    assert g["Sahnelik\u00f6r Schokolade"] == "alcohol"


def test_every_row_gets_a_group():
    g = groups_of([
        ("CORONA", "Extra", "12 x 0.33 l"),              # no word in the name, but one in the brand
        (None, "Etwas ganz Neues", "200 g"),             # no word, no clue -> its own group
        (None, "Neues Getr\u00e4nk XY", "1 l"),            # no word, sold in litres -> other drinks
        (None, None, None),                              # even an empty row gets a group
    ])
    assert g["Extra"] == "alcohol"
    assert g["Etwas ganz Neues"] == "to be defined"
    assert g["Neues Getr\u00e4nk XY"] == "soft drinks"           # "getr\u00e4nk" is a soft-drinks word
    assert None not in g.values()


def test_expensive_without_size():
    g = groups_of([
        (None, "Salzburger Land", None),                       # a trip, not a burger
        (None, "\u00bbMein kleiner Affe Mango\u00ab", None),   # a toy, not a mango
        (None, "Kapselkaffeemaschine Tassimo Style", None),    # a machine, not coffee
    ], price=34.99)
    assert set(g.values()) == {"non-food"}
    assert groups_of([(None, "Rinderfilet am St\u00fcck", None)], price=24.49) == {"Rinderfilet am St\u00fcck": "meat & fish"}
    assert groups_of([(None, "Salzburger Land", None)]) == {"Salzburger Land": "other food"}   # cheap -> the rule stays out

    

def test_wrong_groups_found_in_eda():
    g = groups_of([
        (None, "Bio Gemüsepfanne", "600 g"),                                 # vegetables, not a pan
        ("WAGNER", "Piccolinis Salami", "720 g"),                            # a pizza, not salami
        (None, "Lübzer Premium Pils oder Naturradler Grapefruit", "20 x 0.5 l"),   # beer, not juice
        ("SLIME MART", "Disney Einkaufstasche Dessert", None),              # a bag, not a dessert
    ])
    assert g == {"Bio Gemüsepfanne": "other food", "Piccolinis Salami": "other food",
                 "Lübzer Premium Pils oder Naturradler Grapefruit": "alcohol",
                 "Disney Einkaufstasche Dessert": "non-food"}
    machine = "Kaffeevollautomat Serenity Milk EA402HE0"                    # sold per piece, 22.99 €: not milk
    assert groups_of([(None, machine, "Stück")], price=22.99) == {machine: "non-food"}



def test_validate_likely_range():
    low, high = validate.likely_range(23, 32)                     # Q2: 23 of 32 labels meant a lower price
    assert round(low, 2) == 0.55 and round(high, 2) == 0.84
    assert validate.against_half(23, 32, more=True)[1]            # surely more than half
    assert not validate.against_half(24, 47, more=True)[1]        # Netto dearer in 24 of 47 pairs: not sure yet


def test_checked_by_hand():
    """2026-12-26 hand check of every product: covered in chocolate, pet food brands, config/groups_by_hand.yaml"""
    g = groups_of([
        (None, "Puffreis in Schokolade", "100 g"),     # the word after "in" used to lose -> sweets
        ("MAX'S WORLD", "Pastete", "100 g"),           # a pet food brand, whatever the name says
        ("K-CLASSIC", "Sirup", "0.7 l"),               # a 0.7 l bottle of syrup is no spirit
        (None, "Pizza Salami", "St\u00fcck"),           # by hand: a pizza, not salami
        ("MIKADO", "Sticks", "75 g"),                  # by hand, name + brand: chocolate sticks
    ])
    assert g == {"Puffreis in Schokolade": "sweets", "Pastete": "non-food", "Sirup": "other food",
                 "Pizza Salami": "other food", "Sticks": "sweets"}
    assert groups_of([("MAYKA", "Sticks", "200 g")]) == {"Sticks": "chips & snacks"}   # another brand: the word decides


def test_w53_checked_by_hand():
    """2026-12-29 hand check of the new W53 products: endings, pet food, fireworks"""
    g = groups_of([
        (None, "Chicken Wings oder Drumsticks", "750 g"),                   # "sticks" made it a snack
        ("K-CLASSIC", "Spargelstangen", "330 g"),                          # "stangen" made it bread
        ("K-CLASSIC", "Mini-Windbeutel", "250 g"),                         # "beutel" made it non-food
        ("K-CARINURA", "Ragout in Gelee", "400 g"),                        # Kaufland's pet food brand
        (None, "Giga Shot", None),                                         # fireworks, not a juice shot (by hand)
        ("ECHTER NORDH\u00c4USER", "Echter Nordh\u00e4user Korn Cola", "330 ml"),   # korn + cola = alcohol
    ])
    assert g == {"Chicken Wings oder Drumsticks": "meat & fish", "Spargelstangen": "fruit & vegetables",
                 "Mini-Windbeutel": "sweets", "Ragout in Gelee": "non-food", "Giga Shot": "non-food",
                 "Echter Nordh\u00e4user Korn Cola": "alcohol"}

class FakeBackblaze:
    """a pretend Backblaze bucket for the test: file name -> its bytes; every upload gets a new ETag"""
    def __init__(self):
        self.files, self.etags, self.downloads = {}, {}, []

    def upload(self, name, content):
        self.files[name] = content
        self.etags[name] = '"etag-' + str(len(self.downloads)) + "-" + str(hash(content)) + '"'

    def get_paginator(self, kind):
        bucket = self
        class Pages:
            def paginate(self, Bucket, Prefix):
                return [{"Contents": [{"Key": name, "Size": len(content), "ETag": bucket.etags[name]}
                                      for name, content in bucket.files.items() if name.startswith(Prefix)]}]
        return Pages()

    def download_file(self, bucket, key, path):
        self.downloads.append(key)
        with open(path, "wb") as file:
            file.write(self.files[key])


def test_a_changed_file_with_the_same_size_is_downloaded(tmp_path, monkeypatch):
    """W51 with 11 Penny end dates fixed (2027-05-26 -> 2026-12-19) has the same size -> it is still downloaded"""
    from pipeline import get
    monkeypatch.setattr(get, "RAW", tmp_path)
    s3 = FakeBackblaze()
    s3.upload("weekly/offers_2026-W51.csv", b"week,store,offer_end_date\n2026-W51,penny,2027-05-26\n")
    assert get.download_new(s3, "bucket", "weekly") == 1                      # new -> downloaded
    assert get.download_new(s3, "bucket", "weekly") == 0                      # nothing changed -> not again
    s3.upload("weekly/offers_2026-W51.csv", b"week,store,offer_end_date\n2026-W51,penny,2026-12-19\n")
    assert get.download_new(s3, "bucket", "weekly") == 1                      # same size, new upload -> downloaded
    assert (tmp_path / "weekly" / "offers_2026-W51.csv").read_bytes().endswith(b"2026-12-19\n")
    assert get.download_new(s3, "bucket", "weekly") == 0


def test_a_brand_tie_takes_the_spelling_without_a_stray_space():
    """W53: "TURBO-TWISTER" 3 times and "TURBO -TWISTER" 3 times -> TURBO-TWISTER (the space came from a line break)"""
    spellings = pd.Series(["TURBO-TWISTER"] * 3 + ["TURBO -TWISTER"] * 3)
    assert transform.most_used(spellings) == "TURBO-TWISTER"
    assert transform.most_used(pd.Series(["GEROL-STEINER", "GEROLSTEINER"])) == "GEROLSTEINER"
    assert transform.most_used(pd.Series(["TRÜ FRÜ", "TRÜFRÜ"])) == "TRÜ FRÜ"              # a real space stays


def test_new_w53_products_checked_by_hand():
    """2026-12-30 hand check of the new W53 (real Lidl weekly flyer + the fireworks flyers): no product without a group"""
    g = groups_of([
        (None, "Schofrulade", "130 g"),
        ("MEGGLE", "Streichzart", "400 g"),
        ("MÜLLER'S", "Heidefrühstück", "100 g"),
        ("RIDDER", "Rollator", "Stück"),
        ("NIPPON", "NIPPON", "225 g"),
    ])
    assert g == {"Schofrulade": "sweets", "Streichzart": "dairy & eggs", "Heidefrühstück": "meat & fish",
                 "Rollator": "non-food", "NIPPON": "sweets"}


class FakeAnalysisFolder:
    """a pretend Backblaze folder for upload.py: file name -> its bytes; the ETag is the MD5, like in Backblaze"""
    def __init__(self):
        self.files, self.uploads = {}, 0

    def list_objects_v2(self, Bucket, Prefix):
        import hashlib
        found = [{"Key": name, "ETag": '"' + hashlib.md5(content).hexdigest() + '"'}
                 for name, content in self.files.items() if name.startswith(Prefix)]
        return {"Contents": found} if found else {}          # like Backblaze: no "Contents" when nothing is there

    def upload_file(self, path, bucket, key):
        with open(path, "rb") as file:
            self.files[key] = file.read()
        self.uploads += 1


def test_the_result_is_uploaded_only_when_it_changed(tmp_path):
    """2026-12-31: the table of step 4 goes to Backblaze for machine_learning; the same file is not uploaded again"""
    from pipeline import upload
    s3, path, key = FakeAnalysisFolder(), tmp_path / "offers_transformed.csv", "analysis/offers_transformed.csv"
    path.write_bytes(b"week,store\n2026-W53,lidl\n")
    assert upload.upload_if_changed(s3, "bucket", path, key)              # not in Backblaze yet -> uploaded
    assert not upload.upload_if_changed(s3, "bucket", path, key)          # exactly this file is there -> not again
    path.write_bytes(b"week,store\n2026-W53,penny\n")                    # the same size, another content
    assert upload.upload_if_changed(s3, "bucket", path, key)              # -> uploaded
    assert s3.files[key] == path.read_bytes() and s3.uploads == 2