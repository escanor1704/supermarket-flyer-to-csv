# check_groups.py (step 3 of 6: is every product in the right group?)
# A model learns what each group looks like from the products whose group came from a word in their name, then it
# gives its own group to EVERY product. Where it is sure of another group, the product is flagged for a check.
# It changes no group: data/catalogue/group_check.csv only lists what the model thinks (step 6 report shows it).
#
# How it works:
#   1. learn from: products with group_source "word in the name", only groups with 20+ such products
#      (config/settings.yaml, learn: min_products); smaller groups are not learned (energy drinks until W52)
#   2. the model: the features of step 2 + 2 models that vote: logistic regression and complement naive bayes
#      (each gives every group a chance from 0 to 1; the 2 chances are averaged)
#   3. a fair look at the learn products: 5 rounds, each round learns from 4/5 and judges the other 1/5,
#      so no product is judged by a model that has seen it; the same name in 2 stores is always in the same 1/5;
#      this is done 3 times with a different split into fifths, and the 3 chances are averaged
#   4. all other products (group from a brand, the size, "to be defined" ...) are judged by one model that
#      learned from all learn products
#   5. a verdict for every product:
#        agrees                      the model gives the same group
#        check: model says <group>   another group, and the model is at least 80 % sure (learn: flag_if_sure)
#        unsure                      another group, but less than 80 % sure -> not flagged
#        suggest <group>             a "to be defined" product, and the model is 70 %+ sure (learn: suggest_if_sure);
#                                    "no clear suggestion" if not
#        not learned                 the product's group has too few products to learn
#      "sure" is cut, not rounded, to 2 digits (0.797 -> 0.79), so the number in the file is the one that decides
#   6. group_check.csv is sorted by what needs a look: check (surest first), suggest, no clear suggestion, unsure,
#      not learned, agrees
#
# Tried and tuned (2026-12-26, 6,403 products, every flag checked by eye):
#   - fair look: the model gives the same group as the word in the name for 91 % of the 5,410 learn products
#   - one split into fifths: 43, 52 or 47 flags, depending on the split (2 splits differ in 20-22 products);
#     the average of 3 splits: 2 such averages differ in 10 products -> 3 splits, averaged (takes 3x as long)
#   - 46 flagged at 80 %: 17 real group mistakes ("Tortillas ... Chips Red Paprika" in fruit & vegetables, "Sirup" in
#     alcohol), 10 debatable ("Schokodonut": bakery or sweets?), 19 model mistakes (3 of them at 80-81 %:
#     "Sukkulente", "Mini-Waffeleisen", "Toaster") -> the surest first
#   - "to be defined" (112): at 80 % only 2 suggestions; at 70 % 10, of them 8 right ("Cremige Scheiben" -> dairy & eggs),
#     1 debatable, 1 wrong ("Filinchen" is crispbread, not meat & fish) -> suggestions get their own limit, 70 %
#   - alpha 0.2 instead of 0.1 (C=5 instead of 10): fewer flags, but fewer real mistakes found (14);
#     without "balanced": more false alarms
#   - scikit-learn 1.10 renamed C to alpha (alpha = 1/C) -> requirements.txt: scikit-learn>=1.10
#   - energy drinks learned too (limit 19): the model knew all 19, but the words "Energy Drink" already find them,
#     and the flags got worse (11 new ones, mostly wrong; 2 real mistakes lost) -> the limit stays at 20
#
# Tried and tuned (2026-12-29, 7,182 products of W46-W53, all groups checked by hand):
#   - 14 models tried on the groups from before the hand check (which of the 153 wrong groups does it flag?):
#     logistic regression alone 46 flags = 17 real + 29 false alarms; with complement naive bayes (chances averaged)
#     28 flags = 17 real + 11 false alarms, 92 % instead of 91 % right; LinearSVC, SGD, k-nearest neighbours,
#     random forest, extra trees, LightGBM: the same or worse (LightGBM 85 %, 643 flags, 17 minutes for 1 split)
#   - on W46-W53, 150 groups made wrong on purpose (2 times): the mix found 178 of 300 with 29 false alarms,
#     logistic regression alone 183 with 87 -> the mix; flags on the checked data: 19 instead of 40
#   - W53 brought 24 energy drinks grouped by a word -> learned now; leaving them out did not help (20 flags)
#   - also learning from the products set by hand (groups_by_hand.yaml): no better (22 flags), they are the hard
#     exceptions ("Sticks" is sweets only for MIKADO) -> not learned; they are kept to measure the model later

import pandas as pd
from sklearn.ensemble import VotingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedGroupKFold, cross_val_predict
from sklearn.naive_bayes import ComplementNB
from sklearn.pipeline import make_pipeline

from pipeline.catalogue import read_catalogue
from pipeline.features import make_features, model_input
from pipeline.storage import CATALOGUE, settings

SPLITS = [0, 1, 2]            # 3 fixed splits into fifths: the same result every run, and less luck of one split
ORDER = ["check", "suggest", "no clear suggestion", "unsure", "not learned", "agrees"]   # the order in the file
COLUMNS = ["product", "store", "brand", "product_name", "group", "group_source", "model_group", "sure", "verdict",
           "judged_by", "first_week", "last_week", "new"]


def make_model():
    """step 2 features + 2 models that vote (their chances are averaged):
    logistic regression: which name pieces push a product to which group; alpha 0.1 = learn the details (C=10),
    'balanced': a small group counts as much as a big one
    complement naive bayes: how often each name piece is found in each group (alpha 0.3)"""
    vote = VotingClassifier([("lr", LogisticRegression(alpha=0.1, class_weight="balanced", max_iter=3000)),
                             ("nb", ComplementNB(alpha=0.3))], voting="soft")
    return make_pipeline(make_features(), vote)


def learn_products(products, min_products):
    """which products the model learns from, and which groups it learns (20+ products grouped by a word)"""
    by_word = products["group_source"] == "word in the name"
    counts = products.loc[by_word, "group"].value_counts()
    learned = sorted(counts[counts >= min_products].index)
    return by_word & products["group"].isin(learned), learned


def model_chances(products, learn):
    """the chance of each learned group for every product (learn products: 5 rounds x 3 splits, others: full model)"""
    data = model_input(products)
    same_name = data["name"].str.replace(r"[\s\-]+", " ", regex=True).str.strip()
    fair = 0
    for split in SPLITS:
        rounds = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=split)
        fair = fair + cross_val_predict(make_model(), data[learn], products.loc[learn, "group"],
                                        groups=same_name[learn], cv=rounds, method="predict_proba") / len(SPLITS)
    model = make_model().fit(data[learn], products.loc[learn, "group"])
    chances = pd.DataFrame(model.predict_proba(data), index=products.index, columns=model.classes_)
    chances.loc[learn] = fair                                   # a learn product only gets the fair look
    judged_by = learn.map({True: "5 rounds x 3", False: "full model"})
    return chances, judged_by


def verdicts(groups, chances, learned, flag_if_sure, suggest_if_sure):
    """the model's group, how sure it is, and the verdict (the first line that fits wins)"""
    model_group = chances.idxmax(axis=1)
    sure = (chances.max(axis=1) * 100 + 1e-9).astype(int) / 100     # cut, not rounded: 0.797 -> 0.79
    to_define = groups == "to be defined"
    verdict = pd.Series("unsure", index=groups.index).case_when([
        (~groups.isin(learned) & ~to_define, "not learned (too few products)"),
        (to_define & (sure >= suggest_if_sure), "suggest " + model_group),
        (to_define, "no clear suggestion"),
        (model_group == groups, "agrees"),
        (sure >= flag_if_sure, "check: model says " + model_group),
    ])
    return model_group, sure, verdict


def short(verdict):
    """'check: model says sweets' -> 'check', 'suggest sweets' -> 'suggest', 'not learned (...)' -> 'not learned'"""
    return verdict.str.split(" ").str[0].replace({"check:": "check", "no": "no clear suggestion", "not": "not learned"})


def main():
    limits = settings()["learn"]
    products = read_catalogue()
    learn, learned = learn_products(products, limits["min_products"])
    chances, judged_by = model_chances(products, learn)
    model_group, sure, verdict = verdicts(products["group"], chances, learned, limits["flag_if_sure"],
                                          limits["suggest_if_sure"])
    rank = short(verdict).map({kind: i for i, kind in enumerate(ORDER)})
    check = (products.assign(model_group=model_group, sure=sure, verdict=verdict, judged_by=judged_by, rank=rank)
             .sort_values(["rank", "sure"], ascending=[True, False])[COLUMNS])

    CATALOGUE.mkdir(parents=True, exist_ok=True)
    check.to_csv(CATALOGUE / "group_check.csv", index=False)

    others = sorted(set(products["group"]) - set(learned) - {"to be defined"})
    fair_right = (model_group[learn] == products.loc[learn, "group"]).mean()
    flagged = verdict.str.startswith("check:")
    print(f"learned from {learn.sum()} products in {len(learned)} groups; not learned: {', '.join(others) or '-'}")
    print(f"fair look (5 rounds x 3 splits): the model gives the same group as the word in the name for {fair_right:.0%} "
          f"of the {learn.sum()} learn products")
    counts = short(verdict).value_counts()
    print("verdicts: " + ", ".join(f"{kind} {counts.get(kind, 0)}" for kind in ORDER))
    print(f"flagged for a check: {flagged.sum()} products ({(flagged & products['new']).sum()} of them new this week)")
    top = check[check["verdict"].str.startswith("check:")].head(5)          # the file is already sorted, surest first
    for row in top.itertuples():
        print(f'  "{row.product_name}" ({row.brand if pd.notna(row.brand) else "no brand"}): {row.group} -> '
              f"model {row.model_group} ({row.sure:.0%} sure)")
    print("\nstep 3 check_groups: data/catalogue/group_check.csv")