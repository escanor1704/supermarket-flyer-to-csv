# test_quick.py - quick checks for machine_learning (no internet, no data files needed, a few seconds)
# Run inside the machine_learning folder:   python -m pytest tests -q
# Each test is one decision we made. If a change breaks one, the test fails and says what went wrong.

import pandas as pd
import pytest
from botocore.exceptions import ClientError

from pipeline import backblaze, catalogue, check_groups, features


def offers_of(rows):
    """a small offers table like data_analysis step 4 makes (only the columns step 1 uses)"""
    df = pd.DataFrame(rows, columns=["week", "store", "brand", "product_name", "amount", "unit", "group", "price_eur"])
    df["offer_start_date"] = pd.to_datetime("2026-12-21")
    df["group_source"] = "word in the name"
    return df


def test_product_key_same_as_analyse():
    """the key must stay the same as data_analysis analyse.py: 1.0 -> "1", no brand -> "-", capitals/hyphens ignored"""
    df = offers_of([("2026-W52", "penny", "CHIQUITA", "Bananen", 1.0, "kg", "fruit & vegetables", 1.99),
                    ("2026-W52", "lidl", None, "Kräuter-Butter", 0.25, "kg", "dairy & eggs", 1.49),
                    ("2026-W52", "netto", None, None, None, None, "to be defined", 9.99)])
    assert catalogue.product_key(df).tolist() == ["penny | CHIQUITA | bananen | 1 kg",
                                                  "lidl | - | kräuter butter | 0.25 kg",
                                                  "netto | - | - | - -"]


def test_catalogue_one_row_per_product_and_no_offer_lost():
    """the same product in 2 weeks = 1 product with 2 offers; the newest week gives the name; 2 stores = 2 products"""
    df = offers_of([("2026-W51", "penny", "MILKA", "Alpenmilch", 0.1, "kg", "sweets", 1.29),
                    ("2026-W52", "penny", "MILKA", "ALPENMILCH", 0.1, "kg", "sweets", 0.99),
                    ("2026-W52", "lidl", "MILKA", "Alpenmilch", 0.1, "kg", "sweets", 1.19)])
    products = catalogue.build_catalogue(df).set_index("store")
    assert len(products) == 2 and products["offers"].sum() == len(df)
    assert products.loc["penny", "product_name"] == "ALPENMILCH"            # the newest week wins
    assert products.loc["penny", ["price_min", "price_max", "weeks"]].tolist() == [0.99, 1.29, 2]
    assert not products.loc["penny", "new"] and products.loc["lidl", "new"]  # penny was there in W51, lidl is new


def test_features_read_word_endings_and_keep_brands_whole():
    """a new compound word still shares its ending pieces with known words ("Dinkelbutterkekse" -> "kekse"),
    and a brand stays one whole brand ("K-CLASSIC", not "classic")"""
    products = pd.DataFrame({"product_name": ["Butterkekse", "Schokokekse", "Vollmilch", "Frischmilch"],
                             "brand": ["K-CLASSIC", "K-CLASSIC", "WEIHENSTEPHAN", None]})
    translator = features.make_features().fit(features.model_input(products))
    new = features.model_input(pd.DataFrame({"product_name": ["Dinkelbutterkekse"], "brand": ["K-CLASSIC"]}))
    found = translator.get_feature_names_out()[translator.transform(new).toarray().ravel() > 0]
    assert "name__kekse" in found
    assert "brand__brand_K-CLASSIC" in found and features.readable("brand__brand_K-CLASSIC") == "K-CLASSIC"


def test_verdicts_first_fitting_line_wins():
    """agrees / check (80 %+ sure of another group) / unsure / suggest (70 %+) / no clear suggestion / not learned"""
    groups = pd.Series(["sweets", "sweets", "sweets", "to be defined", "to be defined", "energy drinks"])
    chances = pd.DataFrame({"sweets": [0.90, 0.10, 0.25, 0.25, 0.50, 0.10],
                            "non-food": [0.10, 0.90, 0.75, 0.75, 0.50, 0.90]})
    model_group, sure, verdict = check_groups.verdicts(groups, chances, ["non-food", "sweets"], 0.80, 0.70)
    assert verdict.tolist() == ["agrees", "check: model says non-food", "unsure", "suggest non-food",
                                "no clear suggestion", "not learned (too few products)"]
    assert model_group.tolist()[:2] == ["sweets", "non-food"] and sure.tolist()[:2] == [0.90, 0.90]


def test_model_is_two_models_that_vote():
    """2026-12-29: logistic regression + complement naive bayes, chances averaged (11 false alarms instead of 29)"""
    vote = check_groups.make_model().steps[-1][1]
    assert [name for name, model in vote.estimators] == ["lr", "nb"] and vote.voting == "soft"


class FakeBackblaze:
    """a pretend Backblaze bucket for step 1: file name -> its bytes (no internet)"""
    def __init__(self, files):
        self.files = files

    def download_file(self, bucket, key, path):
        if key not in self.files:
            raise ClientError({"Error": {"Code": "404", "Message": "Not Found"}}, "HeadObject")
        with open(path, "wb") as file:
            file.write(self.files[key])


def test_offers_come_from_backblaze(tmp_path):
    """2026-12-31: step 1 downloads the table data_analysis uploaded; not there yet -> a clear stop, not a crash"""
    target = tmp_path / "input" / "offers_transformed.csv"
    table = b"week,store\n2026-W53,lidl\n"
    backblaze.download_offers(FakeBackblaze({"analysis/offers_transformed.csv": table}), target)
    assert target.read_bytes() == table
    with pytest.raises(SystemExit, match="did data_analysis upload it"):
        backblaze.download_offers(FakeBackblaze({}), target)