# features.py (step 2 of 6: product -> numbers)
# Turns each product of data/catalogue/products.csv into numbers a model can read.
# Step 3 (check_groups) and step 4 (clusters) use these features; run alone (python run.py 2) it only shows
# what the model reads - it saves nothing.
#
# How it works:
#   1. name: pieces of 3 to 5 letters ("butterkekse" -> "but", "utt", ..., "kekse"): German puts the kind of product
#      at the END of a long word, and the pieces still match when a word is new ("Dinkelbutterkekse")
#   2. brand: the whole brand as one feature, written as in the flyer ("K-CLASSIC", "DR. OETKER"); no brand = "no brand"
#   Each name piece gets a weight (tf-idf): a piece found in only a few names counts more than a piece found
#   in almost every name.
#
# Tried and tuned (2026-12-26): 5,410 products grouped by a word in the name, 13 groups, 5-fold cross-check,
# the same name in 2 stores always on the same side of the check, 3 different splits:
#   - whole words: 83 % right; pieces of 3-5 letters: 89 %; pieces + brand: 90 %
#   - pieces of 2-5 letters: no better and slower
#   - brand split into words ("K-CLASSIC" -> "classic"): only 0.2 % more, less than the difference between the
#     splits -> the whole brand is kept, so a brand stays a brand (brands are in capitals: one brand, one spelling)
#   - the unit (kg, l, piece) was left out after step 3: 86 % of the products sold per piece are non-food, so the
#     model called unknown food sold per piece "non-food" (Kaki, Doppelschrippe); without the unit, step 3 found
#     17 real group mistakes instead of 15 and gave 16 false alarms instead of 21 (all 46 + 17 flags checked by eye)

import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import OneHotEncoder

from pipeline.catalogue import read_catalogue


def model_input(products):
    """the 2 columns the model reads: name in small letters, brand as written ('no brand' if missing)"""
    return pd.DataFrame({"name": products["product_name"].fillna("").str.casefold(),
                         "brand": products["brand"].fillna("no brand")}, index=products.index)


def make_features():
    """a new, empty translator product -> numbers; it learns its name pieces and brands when step 3 or 4 fits it"""
    return ColumnTransformer([
        ("name", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True, min_df=2), "name"),
        ("brand", OneHotEncoder(handle_unknown="ignore"), ["brand"]),     # a brand never seen before = all 0
    ], sparse_threshold=1.0)          # always a sparse table: almost every number is 0, only the non-zero ones are stored


def readable(feature):
    """'name__ekse ' -> '"ekse_"' (_ = start or end of a word), 'brand__brand_K-CLASSIC' -> 'K-CLASSIC'"""
    part, value = feature.split("__", 1)
    if part == "name":
        return f'"{value.replace(" ", "_")}"'
    return value.removeprefix("brand_")


def main():
    products = read_catalogue()
    data = model_input(products)
    features = make_features().fit(data)
    numbers = features.transform(data).tocsr()
    names = features.get_feature_names_out()               # "name__kekse", "brand__brand_MILKA"
    part = pd.Series(names).str.split("__").str[0]
    sizes = part.value_counts()
    no_name = (numbers[:, (part == "name").to_numpy()].getnnz(axis=1) == 0).sum()

    print(f"{len(products)} products -> {numbers.shape[1]} numbers each: {sizes.get('name', 0)} name pieces, "
          f"{sizes.get('brand', 0)} brands")
    print(f"products with no name piece (the model sees only the brand): {no_name}")

    example = data["name"].str.contains("kekse", regex=False)
    row = example.to_numpy().argmax() if example.any() else 0          # a product with "kekse" in its name, else the first
    weights = numbers[row].toarray().ravel()
    top = [i for i in weights.argsort()[::-1][:8] if weights[i] > 0]
    print(f'example: "{products["product_name"].iloc[row]}" ({products["brand"].iloc[row]})'
          f" -> strongest numbers: " + ", ".join(readable(names[i]) for i in top) + "  (_ = start or end of a word)")
    print("\nstep 2 features: nothing saved (step 3 and step 4 use these features)")