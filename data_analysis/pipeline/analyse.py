# analyse.py (step 6 of 9: analyse)
# Reads data/transformed/offers_transformed.csv and answers the 6 questions of questions.md LIKE WITH LIKE
#   -> data/reports/analyse.md   (tried first in notebooks/testing_analyse.ipynb)
# It changes nothing in the data: every table only counts or compares. Every row stays.
#
# eda.py (step 5) gave first answers with the typical price of a whole group. A group mixes cheap and dear
# products, so step 6 compares the SAME product (or the same kind of food) instead.
# The report is short on purpose: per question the question, a short answer, ONE small table, the limits.
# Stores are compared only in "fair weeks" (all 4 stores have offers). "This week" = the newest fair week.
# The details (every product, every pair) stay in the notebook.
#
# Tried and tuned (notebooks/testing_analyse.ipynb):
#   - 2026-12-22: Q1 compares with the WEEK BEFORE: "back from any earlier week" grows with every new week
#     (Kaufland 3 -> 28 -> 45 %), so the weeks could not be compared with each other
#   - 2026-12-22: Q2 and Q3 compare the same product in the same store, not the typical price per kg of a group:
#     eda.md said Thursday-Saturday deals are cheaper in 8 of 11 groups, but the same product mostly costs the same
#   - 2026-12-22: Q3: a store-week is "normal" when most of its offers run Monday-Saturday
#     (Kaufland W51: one date for the whole flyer; W52: Christmas week, Monday-Thursday)
#   - 2026-12-23: app prices: the saved price of an app offer is the price WITHOUT the app (23 offers checked
#     in the flyers, all 4 stores); the app price itself is not saved -> Q4 can only count, Q5 and Q6 compare
#     app offers with their saved price, Q2 leaves them out (their label comes from the app price)
#   - 2026-12-23: over 50 % apart (Q2, Q3, Q5) = probably 2 different products: not counted
#   - 2026-12-23: Q6 "same kind": each store's cheapest price per kg / l / piece; over 3x apart = not the same
#     thing (Manuka vs normal honey), left out
#   - 2026-12-23: the store is read from the product key with split(" | ", regex=False): without regex=False,
#     pandas reads " | " as a pattern ("space or space") and splits at every space
#   - 2026-12-23: the first report was too long (141 lines, tables with 7 columns, 10 lines of Q5 pairs)
#     -> 1-3 short answer lines per question, small tables, the Q5 pairs over 50 % apart only counted
#   - 2026-12-26: the Q3 deal rule and the Q6 same-kind prices are now own functions (deal_days, same_kind_prices),
#     so validate.py (step 7) checks exactly the rules used here

import pandas as pd

from pipeline.eda import QUESTIONS, main_noun, md_table, own_words, percent
from pipeline.storage import REPORTS
from pipeline.transform import read_transformed

VERDICTS = ["cheaper", "same price", "dearer"]
GAPS = ["same price", "up to 10 % apart", "10–50 % apart", "over 50 % apart"]


# ---------- helpers ----------
def section(number, answers, table, limit):
    """one question in the report: the question, the answer, ONE small table, the limit"""
    return [f"## {number} – {QUESTIONS[number].split(':')[0]}", f"*{QUESTIONS[number]}*", "",
            "**Answer:**", *[f"- {a}" for a in answers], *md_table(table), "", f"**Limit:** {limit}", ""]


def share(n, total):
    """'34 of 495 (7%)'"""
    return f"{n} of {total} ({n / total:.0%})" if total else f"{n} of {total}"


def x_of_y(part, whole):
    """share() for a whole column at once"""
    return part.astype(str) + " of " + whole.astype(str) + " (" + (part / whole).map(percent) + ")"


def week_name(week, this_week):
    """'2026-W52' -> 'W52 (this week)'; other names stay as they are"""
    return week.split("-")[-1] + (" (this week)" if week == this_week else "")


def per_store(shares):
    """'penny 34%, netto 25%, ...' (highest first)"""
    return ", ".join(f"{store} {x:.0%}" for store, x in shares.sort_values(ascending=False).items())


def with_total(part, whole, stores):
    """counts per store + an 'all stores' row, as '263 of 703 (37%)'"""
    part, whole = part.reindex(stores, fill_value=0), whole.reindex(stores, fill_value=0)
    part.loc["all stores"], whole.loc["all stores"] = part.sum(), whole.sum()
    return x_of_y(part, whole)


def product_key(fair):
    """same store, brand, name (capitals, spaces and hyphens ignored) and size: 'penny | CHIQUITA | bananen | 1 kg'"""
    name = fair["product_name"].str.casefold().str.replace(r"[\s\-]+", " ", regex=True).str.strip()
    amount = fair["amount"].map(lambda a: "-" if pd.isna(a) else f"{a:g}")
    return (fair["store"] + " | " + fair["brand"].fillna("-") + " | " + name.fillna("-") + " | "
            + amount + " " + fair["unit"].fillna("-"))


def two_sides(offers, product, side, first, second):
    """the same product in the same store on 2 sides (e.g. without / with a label): the change from the first
    to the second side (-0.20 = 20 % cheaper) and a verdict: cheaper / same price / dearer / not tested / left out"""
    price = offers.groupby([product, side])["price_eur"].median().unstack().reindex(columns=[first, second])
    change = price[second] / price[first] - 1
    verdict = pd.Series("not tested", index=price.index)                 # seen on one side only
    verdict[change < 0] = "cheaper"
    verdict[change == 0] = "same price"
    verdict[change > 0] = "dearer"
    verdict[change.abs() > 0.5] = "left out"                             # over 50 % up or down: probably 2 different products
    return change, verdict


def by_store(verdict, stores):
    """per store: products tested, and how many were cheaper / the same / dearer on the second side"""
    tested = verdict.isin(VERDICTS)
    store = verdict.index.str.split(" | ", regex=False).str[0]
    table = pd.crosstab(store[tested], verdict[tested]).reindex(index=stores, columns=VERDICTS, fill_value=0)
    table.loc["all stores"] = table.sum()
    total = table.sum(axis=1)
    table[VERDICTS] = table[VERDICTS].astype(str) + " (" + table[VERDICTS].div(total, axis=0).map(percent) + ")"
    table.insert(0, "tested", total)
    return table


def results(verdict, change, words):
    """'same price 62%, cheaper 15% (usually 11% cheaper), dearer 24% (usually 12% dearer)' in the order of words"""
    n = verdict.value_counts()
    tested = sum(n.get(v, 0) for v in VERDICTS)
    if not tested:
        return "no product could be tested yet"
    parts = []
    for v, word in zip(VERDICTS, words):
        text = f"{word} {n.get(v, 0) / tested:.0%}"
        if v != "same price" and n.get(v, 0):
            text += f" (usually {change[verdict == v].abs().median():.0%} {v})"
        parts.append(text)
    return ", ".join(parts)


def deal_days(fair):
    """the kind of deal of every offer and whether its store-week is normal:
    'week-long' = Monday-Saturday, 'end of week' = starts Thursday-Saturday and lasts 1-3 days, else 'other days';
    normal = most offers of that store-week run Monday-Saturday. Also returns the days most offers run per store-week."""
    days = fair["offer_start_date"].dt.day_name().str[:3] + "–" + fair["offer_end_date"].dt.day_name().str[:3]
    length = (fair["offer_end_date"] - fair["offer_start_date"]).dt.days
    deal = pd.Series("other days", index=fair.index)
    deal[(days == "Mon–Sat") & (length == 5)] = "week-long"
    deal[days.isin(["Thu–Sat", "Fri–Sat", "Sat–Sat", "Fri–Fri"]) & (length <= 2)] = "end of week"
    usual = days.groupby([fair["store"], fair["week"]]).agg(lambda d: d.value_counts().index[0])     # the days most offers run
    normal = pd.Series(pd.MultiIndex.from_arrays([fair["store"], fair["week"]]).isin(usual.index[usual == "Mon–Sat"]),
                       index=fair.index)
    return deal, normal, usual


def same_kind_prices(offers, stores):
    """each store's cheapest price per kg / l / piece for the same kind of food in the same week
    (week + group + main word + Bio or not + unit): one row per kind, one column per store, empty = not on offer"""
    countable = offers["unit"].isin(["kg", "l"]) | ((offers["unit"] == "piece") & (offers["group"] != "non-food"))
    food = (~offers["group"].isin(["non-food", "to be defined"]) & countable
            & offers["noun"].notna() & offers["price_per_unit"].notna())
    bio = offers["product_name"].str.contains(r"(?i)\bbio\b|\bbio-", na=False)
    what = (offers["noun"] + bio.map({True: " (bio)", False: ""})).rename("what")             # "butter", "eier (bio)"
    best = offers[food].groupby(["week", "group", what[food], "unit", "store"])["price_per_unit"].min().unstack()
    return best.reindex(columns=stores)


# ---------- the 6 questions ----------
def q1_returning_deals(fair, product, fair_weeks, this_week, stores):
    by_week = fair.groupby([product, fair["week"]]).agg(price=("price_eur", "min"), app=("app_or_card_price", "max"))
    week_before = dict(zip(fair_weeks[1:], fair_weeks[:-1]))                          # W50 -> W49, ...
    was_there = pd.Series(pd.MultiIndex.from_arrays([product, fair["week"].map(week_before)]).isin(by_week.index),
                          index=fair.index)                                           # on offer the week before?
    now, before = fair["week"] == this_week, (fair["week"] != fair_weeks[0]) & (fair["week"] != this_week)

    key = pd.MultiIndex.from_arrays([product, fair["week"]])
    last = by_week.groupby(level=0).shift().reindex(key).set_axis(fair.index)         # the last week it was on offer
    same_type = last["app"] == fair["app_or_card_price"]                              # app price only vs app price
    price = pd.Series("not back", index=fair.index)
    price[same_type & (last["price"] == fair["price_eur"])] = "same price"
    price[same_type & (last["price"] > fair["price_eur"])] = "cheaper"
    price[same_type & (last["price"] < fair["price_eur"])] = "dearer"
    compared = price.isin(VERDICTS)
    still_marked = now & (price == "same price") & fair["offer_applied"]

    store = fair["store"]
    table = pd.DataFrame({
        "this week": with_total(was_there[now].groupby(store[now]).sum(), now.groupby(store).sum(), stores),
        "earlier weeks": with_total(was_there[before].groupby(store[before]).sum(), before.groupby(store).sum(), stores),
        "same price when back": with_total((price == "same price").groupby(store).sum(), compared.groupby(store).sum(), stores)})

    p = price[compared].value_counts(normalize=True)
    answers = [f"{was_there[now].mean():.0%} of this week's offers were on offer the week before too: "
               + per_store(was_there[now].groupby(store[now]).mean()) + ".",
               f"When a deal comes back, the price is the same {p.get('same price', 0):.0%} of the time "
               f"(lower {p.get('cheaper', 0):.0%}, higher {p.get('dearer', 0):.0%}). "
               f"{still_marked.sum()} of this week's offers are back at the same price and still marked as a deal."]
    table.columns = ["on offer the week before: this week", "earlier weeks", "same price when back"]
    return section("Q1", answers, table, f"only {len(fair_weeks)} weeks: a product that comes back every 6 weeks cannot be seen yet.")


def q2_deal_label(fair, product, stores):
    open_price = ~fair["app_or_card_price"]                       # an app offer is marked because of its app price (not saved)
    o = fair[open_price]
    label = o["offer_applied"].map({True: "with label", False: "without label"})
    change, verdict = two_sides(o, product[open_price], label, "without label", "with label")

    tested = verdict.isin(VERDICTS).sum()
    answers = [f"Same product, same store, with and without a deal label ({tested} products): "
               + results(verdict, change, ["cheaper with the label", "same price", "dearer"]) + "."]
    return section("Q2", answers, by_store(verdict, stores),
                   f"only products seen with AND without a label can be tested ({tested} so far, more every week).")


def q3_best_time(fair, product, this_week, stores):
    deal, normal, usual = deal_days(fair)

    use = normal & ~fair["app_or_card_price"]
    change, verdict = two_sides(fair[use], product[use], deal[use], "week-long", "end of week")
    store = fair.loc[normal, "store"]
    end_of_week = (deal[normal] == "end of week").groupby(store).sum()
    table = by_store(verdict, stores)
    table.insert(0, "end-of-week deals", with_total(end_of_week, store.value_counts(), stores))

    left = usual[usual != "Mon–Sat"].reset_index(name="span").groupby("week")["store"].agg(list)      # weeks not counted
    not_counted = "; ".join(f"{'all stores' if len(s) == len(stores) else ', '.join(s)} {week_name(w, this_week)}"
                            for w, s in left.items())
    answers = [(f"{end_of_week.sum() / normal.sum():.0%} of the offers are end-of-week deals: "
                + per_store(end_of_week / store.value_counts())
                + ".") if normal.any() else "No normal week yet (a week where most offers run Monday-Saturday).",
               f"Same product as an end-of-week and as a week-long deal ({verdict.isin(VERDICTS).sum()} products): "
               + results(verdict, change, ["end of week cheaper", "same price", "dearer"]) + "."]
    return section("Q3", answers, table, f"normal weeks only (not counted: {not_counted or 'none'}).")


def q4_app_price(fair, this_week, stores):
    app = fair["app_or_card_price"]
    table = pd.crosstab(fair["store"], fair["week"], values=app.astype(int), aggfunc="mean").reindex(stores).map(percent)
    table = table.rename(columns=lambda w: week_name(w, this_week))
    table["all weeks"] = with_total(app.groupby(fair["store"]).sum(), fair["store"].value_counts(), stores)

    groups = app.groupby(fair["group"]).agg(["sum", "size", "mean"])
    groups = groups[(groups["size"] >= 50) & ~groups.index.isin(["non-food", "to be defined"])]
    top = groups.sort_values("mean", ascending=False).head(3)
    answers = [f"{app.mean():.0%} of the offers also have a lower app or card price: " + per_store(app.groupby(fair["store"]).mean())
               + f". This week {app[fair['week'] == this_week].mean():.0%}.",
               "Most often on " + ", ".join(f"{g} {x:.0%}" for g, x in top["mean"].items())
               + f"; non-food only {app[fair['group'] == 'non-food'].mean():.0%}."]
    return section("Q4", answers, table, "the app price itself is not saved yet, so how much the app saves is not known.")


def same_product_pairs(fair):
    """every pair of the same branded product, same size, from 2 stores in the same week (the rule of eda.py)"""
    offers = fair.reset_index()                                   # a working copy; "index" = the row in fair
    brand = offers["brand"].fillna("")
    offers["noun"] = [main_noun(n, b) for n, b in zip(offers["product_name"], brand)]            # "Premium Pils" -> pils
    offers["only_brand"] = [not own_words(n, b) for n, b in zip(offers["product_name"], brand)]  # the name is only the brand
    offers["only_brand"] &= offers["product_name"].notna()
    usable = offers["brand"].notna() & (offers["group"] != "to be defined") & offers["product_weight"].notna()
    pairs = offers[usable].merge(offers[usable], on=["week", "brand", "group", "unit"], suffixes=("", "_2"))
    same_noun = pairs["noun"].notna() & (pairs["noun"] == pairs["noun_2"])
    pairs = pairs[(pairs["store"] < pairs["store_2"]) & (pairs["amount"] == pairs["amount_2"])
                  & (same_noun | pairs["only_brand"] | pairs["only_brand_2"])].copy()
    low, high = pairs[["price_eur", "price_eur_2"]].min(axis=1), pairs[["price_eur", "price_eur_2"]].max(axis=1)
    pairs["gap"] = (high - low) / low                                                            # 0.10 = 10 % apart
    pairs["verdict"] = pd.cut(pairs["gap"], [-1, 0, 0.10, 0.50, 100], labels=GAPS).astype(str)
    return offers, pairs


def q5_same_product(pairs, this_week):
    compared = pairs[pairs["verdict"] != "over 50 % apart"]           # over 50 % apart: maybe 2 different products
    same, differs = compared["verdict"] == "same price", compared["gap"] > 0
    euros = (compared["price_eur"] - compared["price_eur_2"]).abs()
    week = compared["week"]
    table = pd.DataFrame({"pairs": week.value_counts(), "same price": same.groupby(week).sum()}).sort_index()
    table.loc["all weeks"] = table.sum()
    table["same price"] = x_of_y(table["same price"], table["pairs"]).str.replace(r" of \d+ ", " ", regex=True)   # '6 (23%)'
    gap, eur = compared["gap"][differs].groupby(week).median(), euros[differs].groupby(week).median()
    gap.loc["all weeks"], eur.loc["all weeks"] = compared["gap"][differs].median(), euros[differs].median()
    gap_text = gap.map(percent) + " (" + eur.map("{:.2f} €".format) + ")"
    table["typical gap when different"] = gap_text.reindex(table.index).fillna("–")
    table = table.rename(index=lambda w: week_name(w, this_week))

    now = week == this_week
    answers = [f"{same.mean():.0%} of the {len(compared)} pairs have exactly the same price; when the price differs, it is "
               f"typically {percent(compared['gap'][differs].median())} ({euros[differs].median():.2f} €) apart.",
               f"This week {percent(same[now].mean())} have the same price (earlier weeks {percent(same[~now].mean())})."]
    return section("Q5", answers, table, f"pair = the same branded product, same size, in 2 stores, same week; only big brands "
                   f"can match; {len(pairs) - len(compared)} pairs over 50 % apart are not counted.")


def q6_cheapest_store(offers, pairs, this_week, stores):
    # a) the same branded product (Q5 pairs): which store was the cheaper one?
    compared = pairs[pairs["verdict"] != "over 50 % apart"]
    store = pd.concat([compared["store"], compared["store_2"]], ignore_index=True)       # every pair counts for both stores
    diff = pd.concat([compared["price_eur"] - compared["price_eur_2"], compared["price_eur_2"] - compared["price_eur"]],
                     ignore_index=True)
    games = store.value_counts()
    cheaper, dearer = (diff < 0).groupby(store).sum(), (diff > 0).groupby(store).sum()

    # b) the same kind of food: each store's cheapest price per kg / l / piece, the cheapest store = 100
    best = same_kind_prices(offers, stores)
    keep = (best.notna().sum(axis=1) >= 2) & (best.max(axis=1) / best.min(axis=1) <= 3)     # in 2+ stores, not over 3x apart
    index = best[keep].div(best[keep].min(axis=1), axis=0) * 100
    kinds, lowest = index.notna().sum(), (index == 100).sum()
    above = index.median() - 100

    table = pd.DataFrame({"same brand: cheaper": x_of_y(cheaper.reindex(stores, fill_value=0), games.reindex(stores, fill_value=0)),
                          "same brand: dearer": x_of_y(dearer.reindex(stores, fill_value=0), games.reindex(stores, fill_value=0)),
                          "same kind: cheapest": x_of_y(lowest, kinds),
                          "same kind: usually above the cheapest": above.map(lambda x: "–" if pd.isna(x) else f"+{x:.0f}%")})

    by_week = ((index == 100).groupby(level="week").sum() / index.notna().groupby(level="week").sum()).idxmax(axis=1)
    answers = ["Same branded product, cheaper than the other store: " + per_store(cheaper / games)
               + f"; dearer most often: {(dearer / games).idxmax()} {(dearer / games).max():.0%}.",
               "Same kind of food: cheapest " + per_store(lowest / kinds)
               + f"; {above.idxmax()} is usually {above.max():.0f} % above the cheapest.",
               "Cheapest store week by week: " + ", ".join(f"{week_name(w, this_week)} {s}" for w, s in by_week.items())
               + (" -> no store is the cheapest every week." if by_week.nunique() > 1 else ".")]
    return section("Q6", answers, table,
                   "flyer prices without the app; \"same kind\" is rough (\"gold\" = Jacobs Gold and Nescafé Gold).")


def main():
    df = read_transformed()
    REPORTS.mkdir(parents=True, exist_ok=True)
    per_week = pd.crosstab(df["week"], df["store"])
    fair_weeks = list(per_week.index[(per_week > 0).all(axis=1)])             # weeks where all stores have offers
    fair = df[df["week"].isin(fair_weeks)]
    this_week = fair_weeks[-1]
    stores = sorted(fair["store"].unique())
    product = product_key(fair)
    offers, pairs = same_product_pairs(fair)

    left_out = sorted(set(df["week"]) - set(fair_weeks))
    checks = ["app or card prices: the saved price is the price WITHOUT the app; the app price is not saved yet (Q4)",
              f"{(pairs['verdict'] == 'over 50 % apart').sum()} Q5 pairs are over 50 % apart (maybe 2 different products): "
              "not counted, see the notebook"]
    questions = [q1_returning_deals(fair, product, fair_weeks, this_week, stores), q2_deal_label(fair, product, stores),
                 q3_best_time(fair, product, this_week, stores), q4_app_price(fair, this_week, stores),
                 q5_same_product(pairs, this_week), q6_cheapest_store(offers, pairs, this_week, stores)]
    report = ["# Analyse - answers to the 6 questions", "",
              f"{len(fair)} offers in the {len(fair_weeks)} weeks where all stores have offers ({fair_weeks[0]} to {this_week})"
              + (f"; not used: {', '.join(left_out)}" if left_out else "") + f". This week = {this_week}.", "",
              "## Things to check", *[f"- {line}" for line in checks], "",
              *[line for q in questions for line in q]]
    (REPORTS / "analyse.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(["things to check:", *[f"- {line}" for line in checks], "", "answers:"]))
    for q in questions:
        start = q.index("**Answer:**") + 1
        print(q[0][3:], *q[start:q.index("", start)], sep="\n")
    print("\nstep 6 analyse: data/reports/analyse.md")