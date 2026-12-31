# catalogue.py (step 1 of 6: the product list)
# Gets the offers of data_analysis from Backblaze (analysis/offers_transformed.csv -> data/input/, see backblaze.py)
# and makes a list with ONE row per product -> data/catalogue/products.csv   (tried first in notebooks/testing_catalogue.ipynb)
# It changes nothing in the offers: every offer belongs to exactly one product, no offer is left out.
# Use (inside the machine_learning folder):   python -m pipeline.catalogue   (later: python run.py)
#
# How it works:
#   0. download the newest offers table of data_analysis from Backblaze (backblaze.py)
#   1. product key = store | brand | name (capitals, spaces and hyphens ignored) | size
#      - the same key as data_analysis/pipeline/analyse.py product_key (keep them the same)
#   2. one row per product: the newest week gives name and group; weeks and price range come from all weeks
#   3. new = first seen in the newest week; the list is rebuilt from all weeks on every run,
#      so a fix in data_analysis (e.g. a new group word) reaches the list too
#   4. check: the offers of all products add up to the offers read, else the run stops
#
# Decisions (2026-12-26):
#   - one row per product, not per offer: a product seen in 4 weeks is 4 offers; the model (step 3) must not
#     learn from a product and then be tested on the same product
#   - the same product in 2 stores = 2 products (the store is part of the key)
#   - not imported from data_analysis: both code folders are called "pipeline", so the key is copied here
#   - 2026-12-31: the offers come from Backblaze (data_analysis uploads them), not from the data_analysis folder

import pandas as pd

from pipeline.backblaze import download_offers
from pipeline.storage import CATALOGUE, read_offers

COLUMNS = ["product", "store", "brand", "product_name", "amount", "unit", "group", "group_source", "all_groups",
           "first_week", "last_week", "weeks", "offers", "price_min", "price_max", "new"]


def product_key(offers):
    """same store, brand, name and size: 'penny | CHIQUITA | bananen | 1 kg' (keep it the same as analyse.py)"""
    name = offers["product_name"].str.casefold().str.replace(r"[\s\-]+", " ", regex=True).str.strip()
    amount = offers["amount"].map(lambda a: "-" if pd.isna(a) else f"{a:g}")         # 1.0 -> "1"; no amount -> "-"
    return (offers["store"] + " | " + offers["brand"].fillna("-") + " | " + name.fillna("-") + " | "
            + amount + " " + offers["unit"].fillna("-"))


def build_catalogue(offers):
    """the offers -> one row per product (the newest week wins for name and group)"""
    newest = offers["week"].max()
    products = (offers.assign(product=product_key(offers))
                .sort_values(["week", "offer_start_date"])
                .groupby("product")
                .agg(store=("store", "last"), brand=("brand", "last"), product_name=("product_name", "last"),
                     amount=("amount", "last"), unit=("unit", "last"), group=("group", "last"),
                     group_source=("group_source", "last"),
                     all_groups=("group", lambda g: " / ".join(sorted(set(g)))),     # "dairy & eggs / sweets"
                     first_week=("week", "min"), last_week=("week", "max"), weeks=("week", "nunique"),
                     offers=("week", "size"), price_min=("price_eur", "min"), price_max=("price_eur", "max"))
                .reset_index())
    products["new"] = products["first_week"] == newest
    return products[COLUMNS]


def read_catalogue():
    """products.csv for the next steps (a CSV file only stores text: empty cells become missing again)"""
    return pd.read_csv(CATALOGUE / "products.csv", keep_default_na=False, na_values=[""])


def main():
    download_offers()                        # 0. the newest table of data_analysis, from Backblaze
    offers = read_offers()
    products = build_catalogue(offers)

    # 4. check: every offer belongs to exactly one product
    in_list = products["offers"].sum()
    if in_list != len(offers):
        raise SystemExit(f"step 1 catalogue: offers lost ({len(offers)} read, {in_list} in the product list)")

    CATALOGUE.mkdir(parents=True, exist_ok=True)
    products.to_csv(CATALOGUE / "products.csv", index=False)

    newest = offers["week"].max()
    new_per_store = products.loc[products["new"], "store"].value_counts()
    learn = products["group_source"] == "word in the name"
    mixed = products["all_groups"].str.contains(" / ", regex=False)
    print(f"{len(offers)} offers -> {len(products)} products")
    print(f"new in {newest}: {products['new'].sum()} (" + ", ".join(f"{s} {n}" for s, n in new_per_store.items()) + ")")
    print(f"group from a word in the name (step 3 learns from these): {learn.sum()} products")
    print(f"more than one group over the weeks: {mixed.sum()} products")
    print("\nstep 1 catalogue: data/catalogue/products.csv")


if __name__ == "__main__":
    main()