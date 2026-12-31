# Questions (step 0)

Data: every Monday the flyer pipeline (flyers_to_csv) reads the Magdeburg flyers of
Kaufland, Lidl, Netto and Penny and saves one CSV per week in Backblaze (weekly/).

## Main question
Study project: what do Kaufland, Lidl, Netto and Penny in Magdeburg really offer in their
weekly flyers - are the deals real, when is the best time to shop, and which store is cheapest?

## Questions
| # | Question | Columns used | Needs first |
|---|---|---|---|
| Q1 | Returning deals: do "limited" flyer deals come back? How often does the same product (same name, brand and size) return in a later week, and at the same, a lower or a higher price? | store, week, brand, product_name, product_weight, price_eur, offer_start_date, offer_end_date | - (more weeks make it stronger) |
| Q2 | Deal mark: does a deal mark (old price, -%, AKTION, app price) mean a lower price? | offer_applied, store, brand, product_name, amount, unit, price_eur, group, price_per_unit | step 4; later the details file (printed old price) |
| Q3 | Best time to shop: are the end-of-week deals (Thursday-Saturday) cheaper than the week-long ones (Monday-Saturday), and which stores use them most? | offer_start_date, offer_end_date, store, brand, product_name, amount, unit, price_eur, group, price_per_unit | step 4 |
| Q4 | App lock: which products are only cheaper with the app or card, and do some stores lock more of them? | app_or_card_price, group, store | step 4: group |
| Q5 | Same product, different price: when 2 or more stores sell the same branded product in the same size in the same week, is the price the same, and how big is the gap? | brand, product_name, amount, unit, group, price_eur | step 4: brand, size, group |
| Q6 | Cheapest store: which of the 4 stores is the cheapest place to shop from its flyer - for everyday food (price per kg) and for the same branded product (Q5)? | group, unit, price_per_unit, price_eur | Q5 |

## Limits (what this data can and cannot show)
- Started in November 2026, so the data begins in week 46.
- Missing weeks: Kaufland and Lidl have no W48; Penny starts at W49. All 4 stores only from W49,
  so store comparisons use W49 onwards. Kaufland W46/W47 come from another Kaufland store's flyer
  (it has only Monday-Saturday deals, so Q3 uses W49 onwards too).
- Flyer prices only: the flyer shows the deals, not every price on the shelf.
  "Cheapest" (Q6) means cheapest in the flyer.
- Discounts (Q2): the printed old price and -% are only known from the week the details file
  is added (old flyer PDFs are not kept). Until then Q2 compares the price of the same product
  with and without a mark.
- App prices (Q4): the saved price is the price WITHOUT the app. The app price itself is not
  saved yet, so Q4 can count the app offers but cannot say how much the app saves.
- Same product (Q5, Q6): the same brand, the same size, the same group and the same main word
  in the name (e.g. "Mineralwasser") count as "the same product". Own brands (Lidl MILBONA,
  Kaufland K-CLASSIC) are sold in one chain only, so they never match.
- Same kind of food (Q6): the same main word in the same group (butter, clementines), any brand,
  compared per kg / l / piece. This is rough: "Gold" can be Jacobs Gold or Nescafé Gold.
- One store per chain in one city: results describe these 4 stores, not all of Germany.
- Groups come from keywords. Every product of W46-W53 was checked by hand (26 and 29 Dec 2026): 156 of
  6,403 had a wrong group and were fixed; in W53, 131 offers got a better group. Later weeks are not
  checked by hand yet; the machine_learning check flags the doubtful ones.
- Every result says how many weeks it is based on.
- Why no REWE or EDEKA? Their flyer links change every week for each store, and their
  websites block automatic downloads, so my robot gets the door shut in its face.

## Groups (step 4)
Found by keywords (the last part of the word first) + clues from size and brand (config/groups.yaml).
By hand where no word works (config/groups_by_hand.yaml).
- Food: meat & fish, dairy & eggs, fruit & vegetables, bread & bakery, sweets, chips & snacks,
  coffee & tea (sold dry, in g), other food
- Drinks: alcohol, energy drinks, water, juice, soft drinks, other drinks
- Non-food: one group for now (to split later: household & cleaning, personal care, clothing & shoes,
  home & decoration, electronics & appliances, tools/DIY/garden, toys/books/leisure, plants & flowers, pet supplies)
- to be defined: no word and no clue - the offer stays, it is never removed

## Dropped questions (21 Dec 2026)
- Christmas / New Year change in the flyer mix: too few weeks of data.
- Shrinkflation (smaller pack, same name): a few weeks are too short to see it, and
  products with the same name are often different packs (fresh fruit vs. a can).
- Copying (do the 4 stores push the same brands in the same week?): each store sells mostly its
  own brands, so the overlap is always low and says little (first look: 8.7 % in the same week,
  8.8 % in different weeks). Replaced by Q3 "best time to shop".

## What is new here
Others checked flyers once, by hand, for a few weeks (Verbraucherzentrale Hamburg 2024,
foodwatch Dec 2025 / Jan 2026, an Australian study 2017-18 for discounts).
Here: the same 4 stores, every week, automatically - and the deals themselves are checked:
do they come back, does a deal mark mean a lower price, are the end-of-week deals cheaper,
is the same product cheaper next door.

## Later
- Food brand list: every food brand seen in the flyers, and which brands are new each week.

## Got an idea?
Complaints, ideas, or proof that my code thinks pork neck is a Riesling?
darkspider088@gmail.com(address sounds like a supervillan). Replies may be slow while I compare cucumber prices
across six supermarkets.