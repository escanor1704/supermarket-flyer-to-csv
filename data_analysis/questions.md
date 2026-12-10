# Questions (step 0)

Data: every Monday the flyer pipeline (flyers_to_csv) reads the Magdeburg flyers of
Kaufland, Lidl, Netto and Penny and saves one CSV per week in Backblaze (weekly/).

## Main question
Study project: from November 2026 to January 2027, what do Kaufland, Lidl, Netto and
Penny in Magdeburg push in their weekly flyers, how big are the discounts, and how
does this change around Christmas and New Year?

## Questions
| # | Question | Columns used | Needs first |
|---|---|---|---|
| Q1 | Week by week, what share of each store's offers is sweets, chips & snacks, alcohol, other food, other drinks and non-food? How does this change before, during and after Christmas and New Year? | week, store, product_name, product_weight, price_eur, brand | step 4: group column |
| Q2 | Are sweets, chips & snacks and alcohol shown with a discount more often, and with bigger discounts, than fruit, vegetables and dairy? | offer_applied, price_eur + old price / discount % | step 4: group column + details file |
| Q3 | Which kinds of products are only cheaper with the app or card, and does that share grow over the weeks? | app_or_card_price, week, store | step 4: group column |

## Limits (what this data can and cannot show)
- Started in November 2026, so the data begins in week 46.
- Missing weeks: Kaufland and Lidl have no W48; Penny starts at W49.
- Discounts (Q2) are only known from the week the details file is added
  (old flyer PDFs are not kept).
- One store per chain in one city: results describe these 4 stores, not all of Germany.
- Groups come from keywords and are not checked by hand, so some products
  will be in the wrong group.
- Every result says how many weeks it is based on.
- Why no REWE or EDEKA? Their flyer links change every week for each store, and their
  websites block automatic downloads, so my robot gets the door shut in its face.

## Groups (step 4, no hand labelling)
Found by keywords (check the end of the word first) + clues from size, price and brand.
- Food: meat & sausage, fish, dairy & eggs, fruit & vegetables, bread & bakery, sweets, chips & snacks, other food
- Drinks: alcohol, energy drinks, water, juice, soft drinks, coffee & tea
- Non-food: household & cleaning, personal care, clothing & shoes, home & decoration,
  electronics & appliances, tools/DIY/garden, toys/books/leisure, plants & flowers, pet supplies

## Holiday weeks
Before: W46-W50 | Christmas: W51-W52 | New Year: W53 (2026 has a week 53) | After: W01-W02 2027

## What is new here
Others checked flyers once, by hand, for a few weeks (Verbraucherzentrale Hamburg 2024,
foodwatch Dec 2025 / Jan 2026, an Australian study 2017-18 for discounts).
Here: the same 4 stores, every week, automatically.

## Later
- Food brand list: every food brand seen in the flyers, and which brands are new each week.

## Got an idea?
Complaints, ideas, or proof that my code thinks pork neck is a Riesling?
darkspider088@gmail.com(address sounds like a supervillan). Replies may be slow while I compare cucumber prices
across six supermarkets.