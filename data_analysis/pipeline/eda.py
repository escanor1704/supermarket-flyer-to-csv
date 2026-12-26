# eda.py (step 5 of 9: explore the data)
# Reads data/transformed/offers_transformed.csv and gives a FIRST ANSWER to each of the 6 questions of questions.md
#   -> data/reports/eda.md   (tried first in notebooks/eda.ipynb)
# It changes nothing in the data: every table only counts or compares. Every row is used.
#
# The report is short on purpose:
#   things to check (read this first) - offers per week and store - what is in a flyer
#   then per question: the question, the answer (numbers from the data), ONE table, the limits
# Stores are compared only in "fair weeks" (weeks where all stores have offers; W46/W47 are Kaufland only).
# Step 6 (analyse) builds on these first answers.
#
# Tried and tuned (notebooks/eda.ipynb):
#   - 2026-12-21: shares are shown with the counts behind them, "17% (28 of 164)":
#     "93 %" alone was read as "93 % of Kaufland's offers are food"
#   - 2026-12-21: Q3: all 678 Kaufland offers of W51 have the same dates (Thu-Sat) -> very likely one date for the
#     whole flyer -> a store-week counts as "normal" only when most of its offers run Monday-Saturday
#   - 2026-12-21: Q5: the same brand is not enough (Milram "Reibekäse" vs "Käsescheiben") -> the main noun must
#     match too; the size is compared as an amount (5 x 34 g = 170 g); the price never decides if 2 offers are
#     the same product (that is what we measure): over 50 % apart is only a flag to check, not counted
#   - 2026-12-21: Q1 does NOT use the main noun: inside one store it joined Johnnie Walker Red, Black and
#     Gold Label ("whisky") -> Q1 uses the store's own name (capitals and hyphens ignored)
#   - 2026-12-21: a typical price (median) from fewer than 10 offers says little -> "too few offers"
#   - 2026-12-22: the first version only counted (how many offers have a mark, ...) -> now every question
#     is answered as it is asked in questions.md (e.g. Q2: is the price per kg lower WITH a mark?)
#   - 2026-12-22: the report was too long to read (324 lines) -> one table per question, short limits;
#     the group checks (prices per group, group_source) stay in the notebook (cells 4 and 5)
#   - 2026-12-26: Q4 said "need the app or card", but the saved price IS the price without the app (found in step 6):
#     an app offer has an extra, lower app price that is not saved -> "also have a lower app or card price"
#   - 2026-12-26: Q2 no longer says HOW to compare (step 5 compares groups, step 6 the same product)

import re

import pandas as pd

from pipeline.storage import REPORTS
from pipeline.transform import DRINKS, read_transformed

QUESTIONS = {   # the same words as in questions.md
    "Q1": "Returning deals: do \"limited\" flyer deals come back? How often does the same product (same name, brand "
          "and size) return in a later week, and at the same, a lower or a higher price?",
    "Q2": "Deal mark: does a deal mark (old price, -%, AKTION, app price) mean a lower price?",
    "Q3": "Best time to shop: are the end-of-week deals (Thursday-Saturday) cheaper than the week-long ones "
          "(Monday-Saturday), and which stores use them most?",
    "Q4": "App lock: which products are only cheaper with the app or card, and do some stores lock more of them?",
    "Q5": "Same product, different price: when 2 or more stores sell the same branded product in the same size in "
          "the same week, is the price the same, and how big is the gap?",
    "Q6": "Cheapest store: which of the 4 stores is the cheapest place to shop from its flyer - for everyday food "
          "(price per kg) and for the same branded product (Q5)?",
}
GAPS = ["same price", "up to 10 % apart", "10–50 % apart", "over 50 % apart (maybe another variant, not counted)",
        "app/card price on one side (not counted)"]
FILLER = {"sorte", "sorten", "classic", "original", "extra", "edition", "premium", "style", "sortiment",
          "auswahl", "spezialität", "spezialitäten", "packung", "stück", "aufsteller"}
NOUN = re.compile(r"(?<![\w-])(?:Bio-)?([A-ZÄÖÜ][a-zß\u00e0-\u00ff]{3,}(?:-[^\W\d_]+)*)")   # German nouns start with a capital


# ---------- helpers ----------
def md_table(table):
    """a table -> markdown lines (the row names become the first column)"""
    head = ["", *map(str, table.columns)]
    lines = ["", "| " + " | ".join(head) + " |", "|" + "---|" * len(head)]          # an empty line first: a table must start a block
    for name, row in table.iterrows():
        cells = [str(name), *map(str, row)]
        lines.append("| " + " | ".join(c.replace("|", "/") for c in cells) + " |")   # a "|" in a name would break the table
    return lines


def percent(x):
    return "–" if pd.isna(x) else f"{x:.0%}"


def signed(x):
    """0.25 -> '+25 %', -0.37 -> '-37 %'"""
    return "–" if pd.isna(x) else f"{x:+.0%}".replace("%", " %")


def per_store(share):
    """'penny 89%, netto 82%, kaufland 73%, lidl 61%' (highest first)"""
    return ", ".join(f"{store} {x:.0%}" for store, x in share.sort_values(ascending=False).items())


def kind_of(group):
    """food / drinks / non-food / to be defined (coffee & tea is food: it is sold dry, in g)"""
    return group.where(group.isin(["non-food", "to be defined"]), group.isin(DRINKS).map({True: "drinks", False: "food"}))


def per_kg(offers):
    """food and drinks sold per kg or l: the offers whose price per kg / l can be compared"""
    return offers[offers["unit"].isin(["kg", "l"]) & ~offers["group"].isin(["non-food", "to be defined"])]


def compare_prices(offers, split, names):
    """typical price per kg / l per group for the 2 sides of 'split' (e.g. without / with a deal mark):
    only groups where both sides have 10+ offers"""
    typical = offers.pivot_table(index=["group", "unit"], columns=split, values="price_per_unit", aggfunc="median")
    counts = pd.crosstab([offers["group"], offers["unit"]], split)
    typical, counts = typical.reindex(columns=names), counts.reindex(columns=names, fill_value=0)   # a missing side -> 0 offers
    first, second = names
    keep = (counts[first] >= 10) & (counts[second] >= 10)
    typical, counts = typical[keep], counts[keep]
    change = typical[second] / typical[first] - 1
    table = pd.DataFrame({f"{first} €": typical[first].map("{:.2f}".format),
                          f"{second} €": typical[second].map("{:.2f}".format),
                          "difference": change.map(signed),
                          "offers": counts[first].astype(str) + " / " + counts[second].astype(str)})
    table.index = change.index = [f"{group} (per {unit})" for group, unit in table.index]
    return table, change


def gap_line(change, lower_word, higher_word):
    """'cheaper in 9 of 11 groups (most: other food (per kg) -39 %), dearer in 1 (alcohol (per l) +61 %), ...'"""
    lower, higher = change[change < -0.02].sort_values(), change[change > 0.02].sort_values(ascending=False)
    text = f"{lower_word} in {len(lower)} of {len(change)} groups"
    if len(lower):
        text += f" (most: {lower.index[0]} {signed(lower.iloc[0])})"
    text += f", {higher_word} in {len(higher)}"
    if len(higher):
        text += " (" + ", ".join(f"{g} {signed(x)}" for g, x in higher.items()) + ")"
    return text + f", about the same in {len(change) - len(lower) - len(higher)}"


def own_words(name, brand):
    """words of 4+ letters that are not the brand or a filler word: 'Rama mit Butter' -> {'butter'}, 'PERWOLL' -> set()"""
    brand_words = set(re.findall(r"[^\W\d_]+", str(brand).casefold()))
    return set(re.findall(r"[^\W\d_]{4,}", str(name).casefold())) - brand_words - FILLER


def main_noun(name, brand):
    """WHAT the product is: the last noun before 'mit / oder / im ...', not the brand, not 'Bio-'
    'Clementinen im Jutesack' -> clementinen, 'Gerolsteiner Mineralwasser medium' -> mineralwasser"""
    first_part = re.split(r"\s(?:mit|ohne|in|im|für|auf|nach|aus|zu|oder)\s|/", str(name))[0]
    brand_words = set(re.findall(r"[^\W\d_]+", str(brand).casefold()))
    nouns = [n.casefold() for n in NOUN.findall(first_part)]
    nouns = [n for n in nouns if n not in FILLER and not set(n.split("-")) <= brand_words]
    return nouns[-1] if nouns else None


def section(number, answers, title, table, limits):
    """one question in the report: the question, the answer, one table, the limits"""
    return [f"## {number} – {QUESTIONS[number].split(':')[0]}", "", f"*{QUESTIONS[number]}*", "",
            "**Answer:**", *[f"- {a}" for a in answers], "", f"*{title}*", *md_table(table), "",
            "**Limits:** " + " ".join(limits), ""]


# ---------- the 6 questions ----------
def q1_returning_deals(fair, weeks_text):
    name = fair["product_name"].str.casefold().str.replace(r"[\s\-]+", " ", regex=True).str.strip()   # "Jumbo-Kiwi" = "jumbo kiwi"
    product = [fair["store"], fair["brand"], name, fair["amount"], fair["unit"]]                   # 1 kg = 1000 g
    weeks = fair.groupby(product, dropna=False)["week"].nunique()             # in how many weeks was it on offer?
    came_back = (weeks >= 2).groupby(level="store").mean()

    open_offers = fair[~fair["app_or_card_price"]]                           # app/card prices are not compared (Q4)
    same_product = [part[open_offers.index] for part in product]
    per_week = open_offers.groupby(same_product + [open_offers["week"]], dropna=False)["price_eur"].min()
    before = per_week.groupby(level=[0, 1, 2, 3, 4], dropna=False).shift()   # the price the last time it was on offer
    back, before = per_week[before.notna()], before[before.notna()]
    change = pd.Series("same price", index=back.index)
    change[back < before] = "cheaper"
    change[back > before] = "dearer"
    share = change.value_counts(normalize=True)

    table = pd.DataFrame({"products": weeks.groupby(level="store").size(),
                          "came back": (weeks >= 2).groupby(level="store").sum()})
    table.loc["all stores"] = table.sum()
    table["came back"] = table["came back"].astype(str) + " (" + (table["came back"] / table["products"]).map(percent) + ")"
    price = pd.crosstab(change.index.get_level_values("store"), change, normalize="index", margins=True,
                        margins_name="all stores").reindex(columns=["same price", "cheaper", "dearer"], fill_value=0)
    table = table.join(price.map(percent).add_prefix("back at: "))

    answers = [f"{(weeks >= 2).sum()} of {len(weeks)} products ({(weeks >= 2).mean():.0%}) came back in another week: "
               + per_store(came_back) + ".",
               f"When a product came back ({len(change)} times), the price was the same {share.get('same price', 0):.0%}, "
               f"lower {share.get('cheaper', 0):.0%} and higher {share.get('dearer', 0):.0%} of the time"
               + (": a returning deal is usually the same price again." if share.get("same price", 0) >= 0.5 else ".")]
    limits = [f"Only {weeks_text}, so a product that returns every 6 weeks cannot be seen yet.",
              "App/card prices are left out of the price check."]
    return section("Q1", answers, "Products that came back, and their price compared with the last time", table, limits)


def q2_deal_mark(fair):
    mark = fair["offer_applied"]
    offers = per_kg(fair)
    side = offers["offer_applied"].map({True: "with mark", False: "without mark"})
    table, change = compare_prices(offers, side, ["without mark", "with mark"])
    by_store = offers.pivot_table(index=["store", "group", "unit"], columns="offer_applied",
                                  values="price_per_unit", aggfunc=["median", "size"])
    by_store = by_store[(by_store["size"][False] >= 5) & (by_store["size"][True] >= 5)]
    cheaper = (by_store["median"][True] < by_store["median"][False]).sum()

    answers = [f"{mark.mean():.0%} of all offers carry a deal mark: " + per_store(mark.groupby(fair["store"]).mean()) + ".",
               "Price per kg / l with a mark compared with no mark: " + gap_line(change, "cheaper", "dearer") + ".",
               f"Inside one store, marked offers are cheaper in {cheaper} of {len(by_store)} groups: a mark "
               + ("often, but not always," if cheaper >= len(by_store) / 2 else "less often than not") + " means a lower price."]
    limits = ["The printed old price is not saved yet (details file), so we cannot say if the old price was real.",
              "A typical price mixes products (marked alcohol is often spirits and champagne)."]
    return section("Q2", answers, "Typical price per kg or l, without and with a deal mark (offers without / with)",
                   table, limits)


def q3_best_time(fair):
    days = fair["offer_start_date"].dt.day_name().str[:3] + "–" + fair["offer_end_date"].dt.day_name().str[:3]
    most_common = days.groupby([fair["store"], fair["week"]]).agg(lambda d: d.value_counts().index[0])
    normal_weeks = most_common.index[most_common == "Mon–Sat"]                  # most offers run Monday-Saturday
    normal = pd.MultiIndex.from_arrays([fair["store"], fair["week"]]).isin(normal_weeks)
    left_out = most_common[most_common != "Mon–Sat"]

    thursday = (days[normal] == "Thu–Sat").groupby(fair.loc[normal, "store"]).mean()
    offers = per_kg(fair[normal & days.isin(["Mon–Sat", "Thu–Sat"])])
    table, change = compare_prices(offers, days[offers.index], ["Mon–Sat", "Thu–Sat"])
    answers = [f"In normal weeks, {(days[normal] == 'Thu–Sat').mean():.0%} of the offers run Thursday-Saturday: "
               + per_store(thursday) + ".",
               "Price per kg / l of Thursday-Saturday deals compared with week-long ones: "
               + gap_line(change, "cheaper", "dearer") + ".",
               "Left out (most offers not Monday-Saturday): "
               + ("; ".join(f"{store} {week} ({span})" for (store, week), span in left_out.items()) or "none") + "."]
    limits = ["A typical price mixes products; groups with fewer than 10 offers on a side are not shown."]
    return section("Q3", answers, "Typical price per kg or l, week-long and Thursday-Saturday (offers Mon–Sat / Thu–Sat)",
                   table, limits)


def q4_app_lock(fair):
    app = fair["app_or_card_price"]
    groups = app.groupby(fair["group"]).agg(["sum", "size", "mean"])
    groups = groups[(groups["size"] >= 50) & ~groups.index.isin(["non-food", "to be defined"])]
    groups = groups.sort_values("mean", ascending=False)
    by_store = pd.crosstab(fair["group"], fair["store"], values=app, aggfunc="mean")
    table = by_store.loc[groups.index].map(percent)
    table.insert(0, "all stores", groups["mean"].map(percent) + " (" + groups["sum"].astype(str) + " of "
                 + groups["size"].astype(str) + ")")
    table.loc["all offers"] = [f"{app.mean():.0%} ({app.sum()} of {len(app)})",
                               *app.groupby(fair["store"]).mean().reindex(by_store.columns).map(percent)]
    answers = [f"{app.mean():.0%} of all offers also have a lower app or card price: "
               + per_store(app.groupby(fair["store"]).mean()) + ".",
               "Most often on " + ", ".join(f"{g} {x:.0%}" for g, x in groups["mean"].head(3).items())
               + f"; non-food only {app[fair['group'] == 'non-food'].mean():.0%}."]
    limits = ["The saved price is the price without the app; the app price itself is not saved yet, "
              "so we see how often, not how much the app saves."]
    return section("Q4", answers, "Share of offers with an app or card price (food and drink groups with 50+ offers)",
                   table, limits)


def match_offers(fair):
    """how every offer can be matched + every pair of the same product, same size from 2 stores (same week)"""
    offers = fair.reset_index()           # a working copy ("index" = row number in fair); fair stays as it is
    offers["noun"] = [main_noun(n, b) for n, b in zip(offers["product_name"], offers["brand"].fillna(""))]
    offers["only_brand"] = [not own_words(n, b) for n, b in zip(offers["product_name"], offers["brand"].fillna(""))]
    offers["only_brand"] &= offers["product_name"].notna()               # no name at all: we cannot tell what it is
    offers["bio"] = offers["product_name"].str.contains(r"(?i)\bbio\b|\bbio-", na=False)
    usable = (offers["group"] != "to be defined") & offers["product_weight"].notna()

    # same product: every pair of offers from 2 different stores with the same week, brand, group, unit and main noun
    branded = offers[usable & offers["brand"].notna()]
    pairs = branded.merge(branded, on=["week", "brand", "group", "unit"], suffixes=("", "_2"))
    pairs = pairs[pairs["store"] < pairs["store_2"]]
    same_noun = pairs["noun"].notna() & (pairs["noun"] == pairs["noun_2"])
    same = pairs[(pairs["amount"] == pairs["amount_2"]) & (same_noun | pairs["only_brand"] | pairs["only_brand_2"])].copy()

    # same kind (for step 6): same week, group, main noun, Bio or not and unit in 2+ stores, any brand
    countable = offers["unit"].isin(["kg", "l", "wash load"]) | ((offers["unit"] == "piece") & (offers["group"] != "non-food"))
    kind = offers[usable & countable & offers["noun"].notna()]
    kind_stores = kind.groupby(["week", "group", "noun", "bio", "unit"])["store"].transform("nunique")
    matched = set(same["index"]) | set(same["index_2"])
    same_kind = len(set(kind.loc[kind_stores >= 2, "index"]) - matched)

    low = same[["price_eur", "price_eur_2"]].min(axis=1)
    same["gap"] = (same[["price_eur", "price_eur_2"]].max(axis=1) - low) / low     # 0.10 = 10 % apart
    same["check"] = pd.cut(same["gap"], [-1, 0, 0.10, 0.50, 100], labels=GAPS[:4]).astype(str)
    same["check"] = same["check"].where(~(same["app_or_card_price"] | same["app_or_card_price_2"]), GAPS[4])
    return same, len(matched), same_kind


def q5_same_product(fair, same, matched, same_kind):
    counted = same[same["check"].isin(GAPS[:3])]
    differs = counted[counted["gap"] > 0]
    euros = (differs["price_eur"] - differs["price_eur_2"]).abs()
    table = same["check"].value_counts().reindex(GAPS, fill_value=0).to_frame("pairs")
    table["share"] = (table["pairs"] / table["pairs"].sum()).map(percent)
    answers = [f"{len(same)} pairs of the same product were on offer in 2 stores in the same week. Only {matched / len(fair):.0%} "
               f"of all offers can be matched this way; {same_kind / len(fair):.0%} more are the same kind of product "
               "(e.g. clementines, butter) and are compared per kg in step 6.",
               f"Of the {len(counted)} pairs compared, {(counted['gap'] == 0).mean():.0%} have exactly the same price; "
               f"when the price differs, it is typically {differs['gap'].median():.0%} ({euros.median():.2f} €) apart."]
    limits = ["Only big brands can match: own brands (Lidl MILBONA, Kaufland K-CLASSIC) are sold in one chain only."]
    return section("Q5", answers, "Pairs of the same product, same size: how far apart are the prices?", table, limits)


def q6_cheapest_store(fair, same):
    def compared(x):
        if pd.isna(x):
            return "too few offers"
        if x == 0:
            return "cheapest"
        return "about the same" if x < 0.02 else f"+{x:.0%}"

    # a) everyday food: typical price per kg / l
    food = per_kg(fair)
    typical = food.pivot_table(index=["group", "unit"], columns="store", values="price_per_unit", aggfunc="median")
    offers = pd.crosstab([food["group"], food["unit"]], food["store"])
    typical = typical.where(offers >= 10)                                 # under 10 offers: too few to judge
    typical = typical[typical.notna().sum(axis=1) >= 2]                   # only groups that 2+ stores can be compared in
    cheapest = typical.min(axis=1)
    table = (typical.div(cheapest, axis=0) - 1).map(compared)
    wins = (table == "cheapest").sum().sort_values(ascending=False)
    table.insert(0, "cheapest", cheapest.map("{:.2f} €".format))
    table.index = [f"{group} (per {unit})" for group, unit in table.index]

    # b) the same branded product (Q5 pairs that were compared): which store was the cheaper one?
    counted = same[same["check"].isin(GAPS[:3])]
    store = pd.concat([counted["store"], counted["store_2"]], ignore_index=True)
    diff = pd.concat([counted["price_eur"] - counted["price_eur_2"], counted["price_eur_2"] - counted["price_eur"]],
                     ignore_index=True)
    cheaper, dearer = (diff < 0).groupby(store).sum(), (diff > 0).groupby(store).sum()
    order = (cheaper - dearer).sort_values(ascending=False).index

    answers = [f"Everyday food (typical price per kg / l): {wins.index[0]} is the cheapest in {wins.iloc[0]} of "
               f"{len(table)} groups (" + ", ".join(f"{s} {n}" for s, n in wins.items()) + ").",
               f"The same branded product ({len(counted)} pairs, times cheaper / dearer than the other store): "
               + ", ".join(f"{s} {cheaper[s]} / {dearer[s]}" for s in order) + ".",
               ("Both point to the same store." if wins.index[0] == order[0] else
                f"So {wins.index[0]} advertises the cheapest kinds of food, but {order[0]} sells the same brands cheaper.")]
    limits = ["Flyer prices only. A typical price compares what each store advertises (whisky and beer are both alcohol);",
              "only stores with 10+ offers in a group count."]
    return section("Q6", answers, "Everyday food: how much more the other stores cost per kg or l", table, limits)


def main():
    df = read_transformed()
    REPORTS.mkdir(parents=True, exist_ok=True)
    per_week = pd.crosstab(df["week"], df["store"], margins=True, margins_name="all")
    fair_weeks = [w for w in per_week.index if w != "all" and (per_week.loc[w] > 0).all()]
    fair = df[df["week"].isin(fair_weeks)]
    weeks_text = f"{len(fair_weeks)} weeks ({fair_weeks[0]} to {fair_weeks[-1]})"
    same, matched, same_kind = match_offers(fair)

    # things to check
    checks = []
    left_out = sorted(set(df["week"]) - set(fair_weeks))
    if left_out:
        checks.append(f"weeks without all stores (not used to compare stores): {', '.join(left_out)}")
    dates = fair["offer_start_date"].astype(str) + " to " + fair["offer_end_date"].astype(str)
    one_date = dates.groupby([fair["store"], fair["week"]]).agg(["nunique", "size", "first"])
    for (store, week), r in one_date[(one_date["nunique"] == 1) & (one_date["size"] >= 50)].iterrows():
        checks.append(f"{store} {week}: all {r['size']} offers have the same dates ({r['first']}) - one date for the whole flyer?")
    checks.append(f"groups: {(fair['group_source'] == 'word in the name').mean():.0%} found by a word in the name, "
                  f"{(fair['group'] == 'to be defined').sum()} offers still \"to be defined\"")
    for r in same[same["check"] == GAPS[3]].itertuples():
        checks.append(f"Q5 maybe another variant: {r.brand} {r.week}: {r.store} \"{r.product_name}\" {r.price_eur:.2f} € "
                      f"vs {r.store_2} \"{r.product_name_2}\" {r.price_eur_2:.2f} €")

    questions = [q1_returning_deals(fair, weeks_text), q2_deal_mark(fair), q3_best_time(fair), q4_app_lock(fair),
                 q5_same_product(fair, same, matched, same_kind), q6_cheapest_store(fair, same)]
    flyer = pd.crosstab(kind_of(fair["group"]), fair["store"], normalize="columns", margins=True, margins_name="all stores")
    report = [
        "# EDA - first answers to the 6 questions",
        "",
        f"{len(df)} offers from {df['week'].min()} to {df['week'].max()}. Stores are compared in {weeks_text}, "
        f"{len(fair)} offers.",
        "",
        "## Things to check", *[f"- {line}" for line in checks],
        "",
        "## Offers per week and store", *md_table(per_week),
        "",
        "## What is in a flyer (share of each store's offers)", *md_table(flyer.map(percent)),
        "",
        *[line for q in questions for line in q],
    ]
    (REPORTS / "eda.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(["things to check:", *[f"- {line}" for line in checks], "", "answers:"]))
    for q in questions:
        start = q.index("**Answer:**") + 1
        print(q[0][3:], *q[start:q.index("", start)], sep="\n")
    print("\nstep 5 eda: data/reports/eda.md")