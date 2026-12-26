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
        ("VOELKEL", "Rote Beete", "700 ml"),             # vegetables sold in ml = juice
        ("DELUXE", "Sahnelik\u00f6r Schokolade", "0.7 l"),  # a 0.7 l bottle = spirits
    ])
    assert g["Alpenmilch"] == "sweets"
    assert g["Schokoladenmilch"] == "dairy & eggs"
    assert g["Whisky oder Rum"] == "sweets"
    assert g["Rote Beete"] == "juice"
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