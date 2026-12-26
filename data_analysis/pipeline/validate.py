# validate.py (step 7 of 9: validate)
# Reads data/transformed/offers_transformed.csv (+ data/raw/review_all.csv) and checks whether the answers of
# step 6 can be trusted -> data/reports/validate.md   (tried first in notebooks/testing_validate.ipynb)
# It changes nothing in the data. Part A: is the input right? Part B: do the answers hold?
# It uses the functions of analyse.py, so it checks exactly the rules of step 6.
#
# Tried and tuned (notebooks/testing_validate.ipynb):
#   - 2026-12-24: flyer size = offers compared with the store's usual week (the median); under 85 % is listed
#     (W52, the Christmas week, was about 20 % smaller)
#   - 2026-12-24: put aside = rows of review_all.csv, without "not read as an offer" (info pages, texts without a price)
#   - 2026-12-24: dates: a store-week where no offer starts on Monday has wrong dates (Kaufland W51: one date for all)
#   - 2026-12-24: prices: only the cheap side (under a tenth of the group's usual price per kg / l) - it finds pack sizes
#     read wrongly ("12 x 355 l" Corona); the very dear ones (caviar, whisky) were real
#   - 2026-12-24: answers: the same with a stricter and a looser rule (B1), week by week (B2), and a likely range
#     (95 %, Wilson) so that an answer from few products is not trusted too early (B3)

import pandas as pd

from pipeline.analyse import deal_days, product_key, same_kind_prices, same_product_pairs, two_sides, week_name
from pipeline.eda import md_table
from pipeline.storage import RAW, REPORTS
from pipeline.transform import read_transformed


# ---------- helpers ----------
def listing(shares):
    """'lidl W52 80%, netto W52 83%' from shares with a (store, week) index"""
    return ", ".join(f"{store} {week.split('-')[-1]} {x:.0%}" for (store, week), x in shares.items())


def likely_range(k, n, z=1.96):
    """the range the true share lies in with 95 % certainty (Wilson), for k of n"""
    p = k / n
    middle = (p + z**2 / (2 * n)) / (1 + z**2 / n)
    half = z * (p * (1 - p) / n + z**2 / (4 * n**2)) ** 0.5 / (1 + z**2 / n)
    return middle - half, middle + half


def against_half(k, n, more):
    """is the share surely above (more=True) or below half? -> (text, sure)"""
    if not n:
        return "nothing to test yet", False
    low, high = likely_range(k, n)
    return f"{k / n:.0%} of {n}, likely {low:.0%}–{high:.0%}", (low > 0.5) if more else (high < 0.5)


def leader(k, n, lowest=False):
    """is the first store surely ahead of the second one? -> (text, sure)"""
    k, n = k[n > 0], n[n > 0]
    if len(n) < 2:
        return "not enough stores to compare", False
    order = (k / n).sort_values(ascending=lowest).index
    a, b = order[0], order[1]
    (a_low, a_high), (b_low, b_high) = likely_range(k[a], n[a]), likely_range(k[b], n[b])
    text = f"{a} {k[a] / n[a]:.0%} ({a_low:.0%}–{a_high:.0%}) vs {b} {k[b] / n[b]:.0%} ({b_low:.0%}–{b_high:.0%})"
    return text, (a_high < b_low) if lowest else (a_low > b_high)


def both_sides(pairs):
    """every pair counts for both of its stores: store and price difference to the other store"""
    store = pd.concat([pairs["store"], pairs["store_2"]], ignore_index=True)
    diff = pd.concat([pairs["price_eur"] - pairs["price_eur_2"], pairs["price_eur_2"] - pairs["price_eur"]], ignore_index=True)
    return store, diff


# ---------- part A: is the input right? ----------
def input_checks(fair, fair_weeks, this_week, review):
    size = pd.crosstab(fair["store"], fair["week"])
    small = size.div(size.median(axis=1), axis=0).stack()[lambda s: s < 0.85]
    rows = [["flyer size (under 85 % of the store's usual week)", listing(small) or "none", "check" if len(small) else "ok"]]

    if review is None:
        rows.append(["offers put aside by flyers_to_csv", "review_all.csv not found (run step 1)", "check"])
    else:
        offer_rows = ~review["problems"].str.startswith("not read as an offer")      # info pages, texts without a price
        aside = pd.crosstab(review.loc[offer_rows, "store"], review.loc[offer_rows, "week"]).reindex(
            index=size.index, columns=size.columns, fill_value=0)
        found = size + aside
        high = (aside / found).stack()[lambda s: s > 0.05]
        rows.append(["offers put aside by flyers_to_csv (over 5 %)",
                     f"{aside.to_numpy().sum() / found.to_numpy().sum():.0%} in all; " + (listing(high) or "no week over 5 %"),
                     "check" if len(high) else "ok"])

    monday = pd.to_datetime(fair["week"] + "-1", format="%G-W%V-%u")              # the Monday of the flyer week
    starts_monday = (fair["offer_start_date"] == monday).groupby([fair["store"], fair["week"]]).mean()
    no_monday = starts_monday[starts_monday == 0]
    rows.append(["dates (no offer starts on Monday)",
                 ", ".join(f"{s} {week_name(w, this_week)}" for s, w in no_monday.index) or "none",
                 "check" if len(no_monday) else "ok"])

    per_kg = fair["unit"].isin(["kg", "l"]) & ~fair["group"].isin(["non-food", "to be defined"])
    middle = fair["price_per_unit"].where(per_kg).groupby([fair["group"], fair["unit"]]).transform("median")
    too_cheap = per_kg & (fair["price_per_unit"] < middle / 10)                   # under a tenth of the usual price
    worst = (fair["price_per_unit"] / middle)[too_cheap].sort_values().index[:3]
    name = (fair["brand"].fillna("") + " " + fair["product_name"].fillna("")).str.strip()
    examples = "; ".join(f"{fair.at[i, 'store']} \"{name[i]}\" {fair.at[i, 'product_weight']}" for i in worst)
    rows.append(["prices (under a tenth of the group's usual price per kg / l)",
                 f"{too_cheap.sum()} offers" + (f", e.g. {examples}" if examples else ""),
                 "check" if too_cheap.any() else "ok"])

    open_share = (fair["group"] == "to be defined").groupby(fair["week"]).mean()
    others = open_share[open_share.index != this_week] if len(open_share) > 1 else open_share
    rows.append(["groups on the newest week (\"to be defined\")",
                 f"{week_name(this_week, this_week)} {open_share[this_week]:.1%} (other weeks {others.min():.1%}–{others.max():.1%})",
                 "ok" if open_share[this_week] <= others.max() + 0.01 else "check"])
    return pd.DataFrame(rows, columns=["check", "result", "status"]).set_index("check")


# ---------- part B: do the answers hold? ----------
def answer_checks(fair, fair_weeks, this_week):
    stores = sorted(fair["store"].unique())
    product = product_key(fair)
    offers, pairs = same_product_pairs(fair)
    open_price = ~fair["app_or_card_price"]
    label = fair["offer_applied"].map({True: "with label", False: "without label"})
    q2, _ = two_sides(fair[open_price], product[open_price], label[open_price], "without label", "with label")
    deal, normal, _ = deal_days(fair)
    use = normal & open_price
    q3, _ = two_sides(fair[use], product[use], deal[use], "week-long", "end of week")
    best = same_kind_prices(offers, stores)
    in_two, spread = best.notna().sum(axis=1) >= 2, best.max(axis=1) / best.min(axis=1)

    # B1: the same answer with a stricter and a looser rule?
    def cheaper_share(change, limit):
        kept = change[change.abs() <= limit]
        return ((kept < 0).mean(), f"{(kept < 0).mean():.0%} of {len(kept)}") if len(kept) else (None, "–")

    def same_price(limit):
        kept = pairs[pairs["gap"] <= limit]
        return ((kept["gap"] == 0).mean(), f"{(kept['gap'] == 0).mean():.0%} of {len(kept)}") if len(kept) else (None, "–")

    def dearer_most(limit):
        store, diff = both_sides(pairs[pairs["gap"] <= limit])
        dearer = (diff > 0).groupby(store).mean()
        return (dearer.idxmax(), f"{dearer.idxmax()} {dearer.max():.0%}") if len(dearer) else (None, "–")

    def furthest_above(limit):
        kept = best[in_two & (spread <= limit)]
        above = (kept.div(kept.min(axis=1), axis=0) * 100).median() - 100      # per store; empty when nothing to compare
        above = above[above.notna()]
        return (above.idxmax(), f"{above.idxmax()} +{above.max():.0f}%") if len(above) else (None, "–")

    tests = [("Q2 cheaper with a label", "30 / 50 / 100 %", [cheaper_share(q2, x) for x in (0.3, 0.5, 1.0)], lambda v: v > 0.5),
             ("Q3 end of week cheaper", "30 / 50 / 100 %", [cheaper_share(q3, x) for x in (0.3, 0.5, 1.0)], lambda v: v < 0.5),
             ("Q5 same price", "30 / 50 / 100 %", [same_price(x) for x in (0.3, 0.5, 1.0)], lambda v: v < 0.5),
             ("Q6 dearer most often (same brand)", "30 / 50 / 100 %", [dearer_most(x) for x in (0.3, 0.5, 1.0)], lambda v: v),
             ("Q6 furthest above the cheapest (same kind)", "2x / 3x / 5x", [furthest_above(x) for x in (2, 3, 5)],
              lambda v: v)]

    def same_answer(results, conclusion):
        if any(value is None for value, _ in results):
            return "no data"
        return "yes" if len({conclusion(value) for value, _ in results}) == 1 else "NO"

    rules = pd.DataFrame([[name, limits, *[text for _, text in results], same_answer(results, conclusion)]
                          for name, limits, results, conclusion in tests],
                         columns=["answer", "left out over", "stricter", "our rule", "looser", "same answer?"]).set_index("answer")

    # B2: week by week
    seen = set(zip(product, fair["week"]))
    week_before = dict(zip(fair_weeks[1:], fair_weeks[:-1]))
    was_there = pd.Series([(p, week_before.get(w)) in seen for p, w in zip(product, fair["week"])], index=fair.index)
    kinds = best[in_two & (spread <= 3)]
    is_cheapest = kinds.eq(kinds.min(axis=1), axis=0)
    leaders = {"Q1 most deals from the week before": [], "Q4 most app prices": [], "Q6 cheapest most often (same kind)": []}
    same_share = []
    for w in fair_weeks:
        now = fair["week"] == w
        label_w = week_name(w, this_week)
        if w in week_before:
            back = was_there[now].groupby(fair.loc[now, "store"]).mean()
            leaders["Q1 most deals from the week before"].append((label_w, back.idxmax()))
        app = fair.loc[now, "app_or_card_price"].astype(int).groupby(fair.loc[now, "store"]).mean()
        leaders["Q4 most app prices"].append((label_w, app.idxmax()))
        if w in kinds.index.get_level_values("week"):
            cheapest = is_cheapest.xs(w, level="week").sum() / kinds.xs(w, level="week").notna().sum()
            leaders["Q6 cheapest most often (same kind)"].append((label_w, cheapest.idxmax()))
        p = pairs[(pairs["week"] == w) & (pairs["gap"] <= 0.5)]
        same_share.append(f"{label_w} {(p['gap'] == 0).mean():.0%}" if len(p) else f"{label_w} –")
    weekly = [f"{name}: " + (f"{found[0][1]} every week" if len({s for _, s in found}) == 1
                             else "changes: " + ", ".join(f"{w} {s}" for w, s in found))
              for name, found in leaders.items() if found]
    weekly.append("Q5 same price: " + ", ".join(same_share))

    # B3: how sure is each answer?
    now = fair["week"] == this_week
    q2_kept, q3_kept, q5_kept = q2[q2.abs() <= 0.5], q3[q3.abs() <= 0.5], pairs[pairs["gap"] <= 0.5]
    store_2x, diff_2x = both_sides(q5_kept)
    claims = {
        "Q1 the store that repeats the most deals (this week)": leader(was_there[now].groupby(fair.loc[now, "store"]).sum(),
                                                                       fair.loc[now, "store"].value_counts()),
        "Q2 most deal labels mean a lower price": against_half((q2_kept < 0).sum(), len(q2_kept), more=True),
        "Q3 end-of-week deals are usually not cheaper": against_half((q3_kept < 0).sum(), len(q3_kept), more=False),
        "Q4 the store with the most app prices": leader(fair["app_or_card_price"].astype(int).groupby(fair["store"]).sum(),
                                                        fair["store"].value_counts()),
        "Q5 less than half of the pairs have the same price": against_half((q5_kept["gap"] == 0).sum(), len(q5_kept), more=False),
        "Q6 the dearer store most often (same brand)": leader((diff_2x > 0).groupby(store_2x).sum(), store_2x.value_counts()),
        "Q6 the store that is cheapest least often (same kind)": leader(is_cheapest.sum(), kinds.notna().sum(), lowest=True)}
    sure = pd.DataFrame({"numbers (likely range, 95 %)": {c: text for c, (text, _) in claims.items()},
                         "sure?": {c: "yes" if ok else "not yet" for c, (_, ok) in claims.items()}})
    return rules, weekly, sure


def main():
    df = read_transformed()
    REPORTS.mkdir(parents=True, exist_ok=True)
    per_week = pd.crosstab(df["week"], df["store"])
    fair_weeks = list(per_week.index[(per_week > 0).all(axis=1)])             # weeks where all stores have offers
    fair = df[df["week"].isin(fair_weeks)]
    this_week = fair_weeks[-1]
    path = RAW / "review_all.csv"
    review = pd.read_csv(path, keep_default_na=False, na_values=[""]) if path.exists() else None

    inputs = input_checks(fair, fair_weeks, this_week, review)
    rules, weekly, sure = answer_checks(fair, fair_weeks, this_week)
    to_check = (inputs["status"] == "check").sum()
    same, sure_n = (rules["same answer?"] == "yes").sum(), (sure["sure?"] == "yes").sum()
    not_yet = [c for c in sure.index if sure.at[c, "sure?"] != "yes"]
    verdict = (f"input: {to_check} of {len(inputs)} checks to look at; answers: the same with every rule {same} of {len(rules)}, "
               f"sure already {sure_n} of {len(sure)}" + (f" (not yet: {'; '.join(not_yet)})" if not_yet else ""))

    report = ["# Validate - can we trust the answers?", "",
              f"{len(fair)} offers in the {len(fair_weeks)} weeks where all stores have offers ({fair_weeks[0]} to {this_week}). "
              f"This week = {this_week}.", "", f"**Verdict:** {verdict}.", "",
              "## A – Is the input right?", *md_table(inputs), "",
              "## B – Do the answers hold?", "",
              "**B1 – the same answer with a stricter and a looser rule?**", *md_table(rules), "",
              "**B2 – week by week:**", *[f"- {line}" for line in weekly], "",
              "**B3 – how sure is each answer?** (likely range = where the true share is with 95 % certainty)",
              *md_table(sure), "",
              "**Limit:** the details of every check (the full lists) are in notebooks/testing_validate.ipynb.", ""]
    (REPORTS / "validate.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print(f"verdict: {verdict}")
    for check, row in inputs.iterrows():
        print(f"- {row['status']}: {check}: {row['result']}")
    print("\nstep 7 validate: data/reports/validate.md")