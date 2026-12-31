# transform.py (step 4 of 9: transform)
# Reads data/clean/offers_clean.csv and adds what the analysis needs
#   -> data/transformed/offers_transformed.csv   (+ a short report: data/reports/transform.md)
# EVERY row stays: nothing is dropped. Where nothing is found, the row gets a label instead of a gap.
#
# What it adds (each part was tried in a notebook first):
#   1. brand   (testing_transform.ipynb): one spelling per brand, a missing brand is looked up in the product name
#   2. size    (testing_clean.ipynb): amount + unit (kg, l, piece ...), size_source, price_per_unit
#   3. group   (testing_groups.ipynb + config/groups.yaml): 14 product groups + "other drinks" + "to be defined",
#              and group_source (how the group was decided); config/groups_by_hand.yaml wins over every rule
#   4. check: rows in = rows out, else the run stops
#
# Tried and tuned:
#   - 2026-12-12: brands: "GEROL-STEINER" and "GEROLSTEINER" -> one spelling (the most used one)
#   - 2026-12-14: groups: the LAST word of a German compound decides ("Butterkekse" -> kekse -> sweets);
#     casefold the yaml words too, otherwise words with ß never match (casefold turns ß into ss)
#   - 2026-12-14: offers with no word and no clue get "to be defined" (not empty, not removed)
#   - 2026-12-19: tested on W51, a week the word list had never seen: 72 % found by a word -> +141 words, now 81 %
#   - 2026-12-19: two-word names ("Ice Tea" -> "ice-tea"), "zu" works like "mit" ("Soße zu Braten" -> sauce)
#   - 2026-12-19: a very regular brand wins over the word (Milka "Alpenmilch" -> sweets);
#     alcohol sold in g/kg is chocolate (Ritter Sport "Whisky oder Rum" 200 g -> sweets)
#   - 2026-12-19: brand over word needs 85 % here (notebook: 80 %): with the fixed brands 80 % changed 37 offers,
#     7 of them wrong (Melitta Filtertüten -> coffee); 85 % changes 21, 3 wrong (Grana Padano, Filtertüten, Meggle Baguette)
#   - 2026-12-19: tried and NOT used: automatic plurals (+s/+n/+e) fixed 9 offers but broke 6
#   - 2026-12-19: the size must fit the group (a drink is sold in ml/l, food in g/kg):
#     the brand may not move a drink into a food group (Milka "Schokoladenmilch" 750 ml stays dairy);
#     a 0.7 l bottle is spirits (Deluxe "Sahnelikör Schokolade" 0.7 l -> alcohol, not sweets);
#     a soft drink in grams is a powder (Kaba "Getränkepulver" 400 g -> other food);
#     fruit or vegetables in ml/l is juice (Voelkel "Rote Beete" 700 ml -> juice);
#     no word + sold in ml/l -> new group "other drinks" (22 of 28 such offers were drinks: "Extra" 12 x 0.33 l)
#   - 2026-12-19: a group word in the BRAND helps when the name has none: COCA-COLA "Friendspack" -> soft drinks
#     (35 of 38 right; the 3 wrong were brands ending in "burger" like KATLENBURGER -> words added to groups.yaml)
#   - 2026-12-19: a column "period" (before / christmas / new year / after, from the flyer week) was added
#   - 2026-12-21: "period" removed again: too few weeks of data to answer the Christmas / New Year question
#   - 2026-12-21: tests/test_quick.py found a crash when no offer has a brand AND a group yet
#     (empty brand table) -> the brand part now simply learns nothing in that case
#   - 2026-12-21: tested on W52 (unseen): 72 % found by a word, 8.8 % to be defined -> +136 words, now 82 % and 1.3 %;
#     a food group with no size and 20 € or more is not food (Lidl "Salzburger Land" 319 € = a trip) -> non-food
#   - 2026-12-26: every product of W46-W52 checked by hand (6,403 products): 156 had a wrong group, 85 "to be defined"
#     got one, 27 stay "to be defined" ->
#     +64 words in groups.yaml (5 moved: knusper-minis are Leerdammer cheese crisps, cafeteria is a cake ...);
#     "X in Schokolade / im Schokomantel" -> sweets (the word after "in" was tried last: "Früchte in Schokolade");
#     a 0.7 l bottle turns only sweets and coffee & tea into spirits (K-Classic "Sirup" 0.7 l stays other food);
#     fruit or vegetables in ml/l is juice only with "saft" in the name or brand (jars of Gewürzgurken are in ml too);
#     NEW config/groups_by_hand.yaml: pet food brands (MAX'S WORLD "Pastete" was meat & fish) and single products
#     no word can get right ("Pizza Salami", "Melitta Filtertüten") -> they win over every rule
#   - 2026-12-29: the new products of W53 checked by hand (724, + 56 Lidl fireworks): +58 words in groups.yaml
#     ("drumsticks" was a snack, "windbeutel" non-food, "korn-cola" a soft drink, fireworks "batterie" ...),
#     K-CARINURA = pet food, +54 single products in groups_by_hand.yaml (Netto's fireworks "Giga Shot" was a juice)

import re

import pandas as pd
import yaml

from pipeline.clean import DATES, YES_NO, read_clean
from pipeline.storage import REPORTS, ROOT, TRANSFORMED

# ---------- 1. brand ----------
BRAND_LIST = re.compile(r"^[A-ZÄÖÜ0-9][A-ZÄÖÜ0-9&'’.\- ]*(?:\s*(?:/|,| oder )\s*[A-ZÄÖÜ0-9][A-ZÄÖÜ0-9&'’.\- ]*)+$")


def most_used(spellings):
    """the spelling used most often; if tied, the one with fewer hyphens, then without a space next to a hyphen
    (a line break in the PDF adds them: "GEROL-STEINER", "TURBO -TWISTER"; a real space stays: "TRÜ FRÜ")"""
    counts = spellings.value_counts()
    return min(counts.index, key=lambda s: (-counts[s], s.count("-"), s.count(" -") + s.count("- "), s))

def one_style(brand):
    """several brands always written the same way: 'COCA-COLA, FANTA oder SPRITE' -> 'COCA-COLA / FANTA / SPRITE'"""
    if pd.isna(brand):
        return brand
    parts = [p.strip() for p in re.split(r"\s*(?:/|,|\boder\b)\s*", brand) if p.strip()]
    return " / ".join(sorted(set(parts)))


def fix_brands(df):
    names = df["product_name"].fillna("")
    before = df["brand"].copy()                                                        # only to count the changes
    df["brand"] = df["brand"].str.replace(r"\s*[®™]", "", regex=True).str.strip()     # "LIVARNO®" -> "LIVARNO"
    spelling = df["brand"].copy()                                                      # every spelling, kept for the look-ups
    key = df["brand"].str.casefold().str.replace(r"[\s.\-']", "", regex=True)           # "GEROL-STEINER" -> "gerolsteiner"
    df["brand"] = key.map(df.groupby(key)["brand"].agg(most_used))
    one_spelling = int((before.notna() & (df["brand"] != before)).sum())

    # every spelling of 3+ letters -> its brand; brands written in CAPITALS (4+ letters) separately
    name_of = {s.casefold(): b for s, b in zip(spelling, df["brand"]) if isinstance(s, str) and len(s) >= 3}
    capitals = {s: b for s, b in zip(spelling, df["brand"])
                if isinstance(s, str) and len(s) >= 4 and s == s.upper() and re.search(r"[A-ZÄÖÜ]{3}", s)}
    at_start = re.compile("^(" + "|".join(map(re.escape, sorted(name_of, key=len, reverse=True))) + r")(?= [^\W_]|$)")
    in_caps = re.compile(r"(?<![^\W_])(" + "|".join(map(re.escape, sorted(capitals, key=len, reverse=True)))
                         + r")(?![^\W_])")

    def brand_in_name(name):
        """'Leibniz Choco Kekse' -> LEIBNIZ (start of the name); 'Im Aufsteller NESCAFÉ Classic' -> NESCAFÉ (CAPITALS)"""
        m = at_start.match(name.casefold())
        if m:
            return name_of[m.group(1)]
        m = in_caps.search(name)                  # no casefold: only words really written in CAPITALS count
        return capitals[m.group(1)] if m else None

    missing = df["brand"].isna()
    df["brand"] = df["brand"].fillna(names.map(brand_in_name))
    from_name = int((missing & df["brand"].notna()).sum())

    # a product name that is only a list of brands in CAPITALS -> the whole list is the brand
    # (at least one of them must be a known brand, so a list of plain words is never taken)
    known_inside = names.map(lambda n: any(p.strip().casefold() in name_of for p in re.split(r"\s*(?:/|,| oder )\s*", n)))
    is_list = names.str.match(BRAND_LIST) & known_inside
    df.loc[is_list, "brand"] = df.loc[is_list, "product_name"]
    df["brand"] = df["brand"].map(one_style)
    return [f"one spelling per brand: {one_spelling} rows",
            f"brand found in the product name: {from_name} rows",
            f"product name is a list of brands: {int(is_list.sum())} rows",
            f"offers naming several brands (A / B): {int(df['brand'].str.contains(' / ', na=False).sum())}",
            f"still without a brand: {int(df['brand'].isna().sum())} (stays empty: no brand in the flyer or the name)"]


# ---------- 2. size ----------
WEIGHT = re.compile(r"(?:(\d+)\s*x\s*)?(\d+(?:\.\d+)?(?:\s*[-/]\s*\d+(?:\.\d+)?)*)\s*(kg|g|ml|cl|l)")
WEIGHT_UNITS = {"g": ("kg", 0.001), "kg": ("kg", 1), "ml": ("l", 0.001), "cl": ("l", 0.01), "l": ("l", 1)}
COUNT = re.compile(r"(?:(\d+)\s*x\s*)?(\d+(?:\s*[-/]\s*\d+)*)\s*(Stück|Stk|pieces|piece|Paar|Blatt|WL|m)")
COUNT_UNITS = {"Stück": "piece", "Stk": "piece", "piece": "piece", "pieces": "piece",
               "Paar": "pair", "Blatt": "sheet", "WL": "wash load", "m": "m"}
WORDS = {"stück": "piece", "stk": "piece", "1 piece": "piece", "set": "piece", "topf": "piece",
         "bund": "piece", "packung": "piece", "rolle": "piece", "garnitur": "piece",
         "strauß": "piece", "paar": "pair"}
IN_NAME = re.compile(r"(\d+)\s*(er[\s-]?(?:pack|set)|-?teilig|\s?tlg|\s?nächte)", re.I)


def middle(numbers_text):
    """'190-200' -> 195.0 ; '74/82/89/120' -> 97.0 ; '500' -> 500.0"""
    numbers = [float(n) for n in re.split(r"\s*[-/]\s*", numbers_text)]
    return (min(numbers) + max(numbers)) / 2


def read_size(text):
    """one size text -> (amount, unit) or (None, None)"""
    m = WEIGHT.fullmatch(text)
    if m:
        unit, factor = WEIGHT_UNITS[m.group(3)]
        return round(int(m.group(1) or 1) * middle(m.group(2)) * factor, 4), unit
    m = COUNT.fullmatch(text)
    if m:
        return int(m.group(1) or 1) * middle(m.group(2)), COUNT_UNITS[m.group(3)]
    word = text.replace(" ca", "").strip().lower()
    if word in WORDS:
        return 1.0, WORDS[word]
    return None, None


def read_amount(size_text, name):
    """-> (amount, unit, size_source)"""
    if pd.isna(size_text):                                       # no size in the flyer
        m = IN_NAME.search(name)
        if m:
            unit = "night" if "nächte" in m.group(2).lower() else "piece"
            return float(m.group(1)), unit, "count in name"
        return 1.0, "piece", "no size printed -> 1 piece"
    text = size_text.split(";")[0].strip()                       # "400 g; 4 x 100 g" -> the first option
    text = re.sub(r"^ca\.\s*", "", text)                         # "ca. 750 g" -> "750 g"
    for candidate in [text, text.split("/")[0].strip()]:         # "Stück/Set" -> also try "Stück"
        amount, unit = read_size(candidate)
        if amount is not None:
            return amount, unit, "flyer"
    return None, None, "not understood"


def add_size(df):
    results = [read_amount(s, n) for s, n in zip(df["product_weight"], df["product_name"].fillna(""))]
    df[["amount", "unit", "size_source"]] = pd.DataFrame(results, index=df.index)
    df["amount"] = pd.to_numeric(df["amount"])
    df["price_per_unit"] = df["price_eur"] / df["amount"]       # euro per kg, per l, per piece ... (compare the same unit only)
    return [f"{source}: {n}" for source, n in df["size_source"].value_counts().items()]


# ---------- 3. group ----------
SPLIT = re.compile(r"\s(?:mit|ohne|in|im|für|auf|nach|aus|zu)\s")     # words after these are tried last
DRINKS = ["water", "juice", "soft drinks", "energy drinks", "alcohol", "other drinks"]
SOLID = ["meat & fish", "chips & snacks", "bread & bakery", "fruit & vegetables"]    # never sold in ml or l
NOT_EXPENSIVE = ["dairy & eggs", "fruit & vegetables", "bread & bakery", "sweets", "chips & snacks", "other food",
                 "coffee & tea", "water", "juice", "soft drinks", "energy drinks"]   # never 20 € or more without a size


def add_group(df):
    with open(ROOT / "config" / "groups.yaml", encoding="utf-8") as f:
        groups = yaml.safe_load(f)
    group_of_ending = {w.casefold(): g for g, words in groups.items() for w in words.split()}
    endings = sorted(group_of_ending, key=len, reverse=True)       # the longest ending wins: "reis" before "eis"

    def group_of_name(name):
        name = name.casefold()
        for part in [SPLIT.split(name)[0], name]:
            words = re.findall(r"[^\W\d_]+(?:-[^\W\d_]+)*", part)
            for i in reversed(range(len(words))):                  # last word first
                word = "-".join(words[max(i - 1, 0):i + 1])          # with the word before it: "Ice Tea" -> "ice-tea"
                for e in endings:
                    if word.endswith(e):
                        return group_of_ending[e]
        return None

    df["group"] = df["product_name"].fillna("").map(group_of_name)
    how = pd.Series("word in the name", index=df.index).where(df["group"].notna())

    # covered in chocolate -> sweets ("Puffreis in Schokolade", "Beeren im Schokomantel": the word after "in" comes last)
    coated = df["product_name"].str.contains(r"\b(?:in|im)\s+(?:\w+\s+)?\w*(?:schokolade|schokomantel)", case=False, na=False)
    df.loc[coated, "group"] = "sweets"; how[coated] = "in chocolate"

    unit = df["product_weight"].str.extract(r"(kg|g|ml|cl|l)\b", expand=False)
    grams, litres = unit.isin(["g", "kg"]), unit.isin(["ml", "cl", "l"])

    def fits(group):
        """the size must fit the group: no drink sold in grams, no meat, snacks, bread or fruit sold in ml/l"""
        return ~((group.isin(DRINKS) & grams) | (group.isin(SOLID) & litres))

    # a crate of 20 or 24 bottles (0.33 l or 0.5 l) -> beer
    rest = df["group"].isna() & df["product_weight"].str.fullmatch(r"(?:20|24) x 0\.(?:5|33) l", na=False)
    df.loc[rest, "group"] = "alcohol"; how[rest] = "beer crate"

    # the brand: what group do its other offers have? (only if that group fits the size)
    counts = pd.crosstab(df["brand"], df["group"])
    share = counts.max(axis=1) / counts.sum(axis=1)
    top = counts.idxmax(axis=1) if len(counts) else pd.Series(dtype=object)   # no brand with a group yet -> nothing to learn
    brand_group = df["brand"].map(top[(share >= 0.8) & (counts.sum(axis=1) >= 3)])
    rest = df["group"].isna() & brand_group.notna() & fits(brand_group)                # no group yet -> the brand's group
    df.loc[rest, "group"] = brand_group[rest]; how[rest] = "brand"
    strong = df["brand"].map(top[(share >= 0.85) & (counts.sum(axis=1) >= 5)])
    rest = (how == "word in the name") & strong.notna() & (strong != df["group"]) & fits(strong)   # very regular brand wins,
    rest = rest & ~(litres & (strong == "sweets"))       # but a sweets brand never turns a drink into sweets (Milka "Schokoladenmilch")
    df.loc[rest, "group"] = strong[rest]; how[rest] = "brand over word"

    # no group yet: a group word in the brand ("COCA-COLA" Friendspack -> soft drinks, "NESCAFÉ" Gold -> coffee & tea)
    from_brand = df["brand"].fillna("").map(group_of_name)
    rest = df["group"].isna() & from_brand.notna() & fits(from_brand)
    df.loc[rest, "group"] = from_brand[rest]; how[rest] = "word in the brand"

    # the size must fit the group
    rest = (df["group"] == "alcohol") & grams                                 # Ritter Sport "Whisky oder Rum" 200 g
    df.loc[rest, "group"] = "sweets"; how[rest] = "alcohol in grams"
    rest = df["group"].isin(["water", "juice", "soft drinks", "energy drinks"]) & grams   # Kaba "Getränkepulver" 400 g
    df.loc[rest, "group"] = "other food"; how[rest] = "drink in grams"
    juice_word = (df["product_name"].fillna("") + " " + df["brand"].fillna("")).str.contains("saft", case=False)
    rest = (df["group"] == "fruit & vegetables") & litres & juice_word       # Voelkel "Rote Beete" (DIREKTSAFT) 700 ml
    df.loc[rest, "group"] = "juice"; how[rest] = "fruit in litres"
    rest = df["group"].isin(["sweets", "coffee & tea"]) & (df["product_weight"] == "0.7 l")   # "Sahnelikör Schokolade"
    df.loc[rest, "group"] = "alcohol"; how[rest] = "0.7 l bottle"
    rest = df["group"].isin(NOT_EXPENSIVE) & ~(grams | litres) & (df["price_eur"] >= 20)   # no g or ml printed: "Salzburger Land"
    df.loc[rest, "group"] = "non-food"; how[rest] = "expensive, no weight"   # 319 €, "Kaffeevollautomat ... Milk" (Stück) 22.99 €

    # no group yet: a wine or spirits bottle, sold loose, sold in ml/l, no size printed
    rest = df["group"].isna() & df["product_weight"].isin(["0.7 l", "0.75 l"])
    df.loc[rest, "group"] = "alcohol"; how[rest] = "bottle size"
    rest = df["group"].isna() & df["product_name"].str.contains(r"\blose\b", case=False, na=False)
    df.loc[rest, "group"] = "fruit & vegetables"; how[rest] = "sold loose"
    rest = df["group"].isna() & litres
    df.loc[rest, "group"] = "other drinks"; how[rest] = "sold in ml/l"
    rest = df["group"].isna() & df["product_weight"].isna()
    df.loc[rest, "group"] = "non-food"; how[rest] = "no size"

    # no word and no clue -> a group of its own, to be defined later
    rest = df["group"].isna()
    df.loc[rest, "group"] = "to be defined"; how[rest] = "no clue yet"

    # by hand (config/groups_by_hand.yaml) wins over every rule above: pet food brands, then single products
    with open(ROOT / "config" / "groups_by_hand.yaml", encoding="utf-8") as f:
        by_hand = yaml.safe_load(f)
    if not by_hand:
        raise SystemExit("config/groups_by_hand.yaml is empty: paste its content and save it")
    pets = [b.casefold() for b in by_hand.get("pet food brands") or []]
    if pets:                                  # an empty list would match every name
        pet_in_name = r"(?<!\w)(?:" + "|".join(map(re.escape, pets)) + r")(?!\w)"    # "& MILA'S WORLD Pastete"
        rest = (df["brand"].fillna("").str.casefold().str.split(" / ").map(lambda parts: bool(set(parts) & set(pets)))
                | df["product_name"].fillna("").str.casefold().str.contains(pet_in_name))
        df.loc[rest, "group"] = "non-food"; how[rest] = "pet food brand"

    def key(name, brand):
        """'Pizza Salami' + no brand -> 'pizza salami | ' ; 'Sticks' + MIKADO -> 'sticks | mikado'"""
        return name.casefold().strip() + " | " + brand.casefold().strip()
    known = set(groups) | {"other drinks"}
    names = {}
    for text, group in (by_hand.get("products") or {}).items():
        if group not in known:
            raise SystemExit(f"config/groups_by_hand.yaml: unknown group '{group}' for '{text}'")
        name, _, brand = text.partition(" | ")
        names[key(name, brand)] = group
    row_key = [key(n, b) for n, b in zip(df["product_name"].fillna(""), df["brand"].fillna(""))]
    by_name = pd.Series(row_key, index=df.index).map(names)
    rest = by_name.notna()
    df.loc[rest, "group"] = by_name[rest]; how[rest] = "by hand"
    df["group_source"] = how                  # kept for step 7 (validate): how sure is each group?
    return ([f"{source}: {n}" for source, n in how.value_counts().items()],
            [f"{group}: {n}" for group, n in df["group"].value_counts().items()])


def read_transformed():
    """the transformed table for the next steps, with the right types again (a CSV file only stores text)"""
    return pd.read_csv(TRANSFORMED / "offers_transformed.csv", keep_default_na=False, na_values=[""],
                       parse_dates=DATES, dtype={col: "boolean" for col in YES_NO})


def main():
    df = read_clean()
    rows_in = len(df)
    REPORTS.mkdir(parents=True, exist_ok=True)

    brand_lines = fix_brands(df)
    size_lines = add_size(df)
    how_lines, group_lines = add_group(df)

    # 4. check: no row may get lost
    if len(df) != rows_in:
        raise SystemExit(f"step 4 transform: rows lost ({rows_in} in, {len(df)} out)")

    TRANSFORMED.mkdir(parents=True, exist_ok=True)
    df.to_csv(TRANSFORMED / "offers_transformed.csv", index=False, date_format="%Y-%m-%d")

    report = [
        "# Transform",
        "",
        f"rows in {rows_in} | rows out {len(df)} (every row stays) | new columns: amount, unit, size_source, "
        "price_per_unit, group, group_source",
        "",
        "## 1. Brand", *[f"- {line}" for line in brand_lines],
        "",
        "## 2. Size (size_source)", *[f"- {line}" for line in size_lines],
        "",
        "## 3. Group - how it was decided (group_source)", *[f"- {line}" for line in how_lines],
        "",
        "## 4. Offers per group", *[f"- {line}" for line in group_lines],
    ]
    (REPORTS / "transform.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report[2:]))
    print("\nstep 4 transform: data/transformed/offers_transformed.csv + data/reports/transform.md")