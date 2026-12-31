# Supermarket Flyer to CSV

![Weekly run](https://github.com/escanor1704/supermarket-flyer-to-csv/actions/workflows/weekly.yml/badge.svg)

**An end-to-end data project:** an automated pipeline that turns the weekly PDF flyers of four German
supermarkets into clean data every Monday, and an analysis that checks whether the flyer deals are real.

- **Automated:** every Monday GitHub Actions downloads the flyers of Kaufland, Lidl, Netto and Penny (Magdeburg),
  extracts about 1,600-1,800 offers, tests them and stores one CSV file in the cloud. No manual step.
- **Data:** 7,571 offers so far (November-December 2026), growing every week.
- **Analysis:** 6 questions, answered like with like (the same product in the same store, or in two stores in
  the same week).

```mermaid
flowchart LR
    A["Store websites<br/>Kaufland, Lidl, Netto, Penny"] -->|"PDF flyers"| B["flyers_to_csv<br/>reads every product and price<br/>every Monday"]
    B -->|"one CSV per week"| C[("Backblaze B2")]
    C --> D["data_analysis<br/>cleans, groups, compares"]
    D --> E["Answers to<br/>the 6 questions"]
```

## Results at a glance

As of 24 Dec 2026: 4 weeks (W49-W52, 6,792 offers), one of them the short Christmas week, so this is a first look.

| Question | Answer |
|---|---|
| Do "limited" deals come back? | Often: in W52, 20 % of the offers were also on offer the week before (Kaufland 37 %). Deals that come back have the same price 83 % of the time. |
| Does a deal mark (old price, -%, AKTION) mean a lower price? | Mostly: for the same product, 72 % were cheaper with the mark (usually 20 %), 25 % had the same price (32 products). |
| Are end-of-week deals (Thu-Sat) cheaper? | Usually not: for the same product, 62 % had the same price, 15 % were cheaper, 24 % dearer (34 products). |
| Which deals need the app or card? | 8 % of the offers have an extra app price, Penny the most (15 %). |
| Same product, same week, 2 stores: same price? | 38 % of 94 pairs have the same price; otherwise they are usually 12 % (0.20 €) apart. |
| Which store is cheapest? | No store is cheapest every week. Netto is most often the dearer one. |

## What this project shows

| Skill | Where |
|---|---|
| **Data extraction from PDFs** | PyMuPDF reads text plus font, size, colour and position; each store has its own rules. I also tested Docling and Tesseract OCR: both were far less accurate. |
| **Data quality** | Every price is checked against the unit price printed on the flyer. Offers that fail a check are set aside (usually 1-3 % a week), not guessed. |
| **Automation (CI/CD)** | GitHub Actions every Monday: build → tests → run → test the new files → upload. |
| **Cloud storage** | Backblaze B2 (S3 API). Keys live only in GitHub Secrets and a local `.env`, never in the code. |
| **Cleaning and feature engineering** | pandas: brand, pack size, price per kg / l, and 15 product groups from over 1,300 keywords. No row is ever deleted; problems are noted in a column. |
| **Analysis** | Every step is tried in a notebook first, then becomes one Python file: get → profile → clean → transform → EDA → analyse → validate. |
| **Testing** | pytest in both parts; the weekly run stops if a test fails. |

## How I made sure the answers are right

- **Like with like.** My first look compared the typical price of whole groups and said end-of-week deals are
  cheaper in 7 of 11 groups. Comparing the *same product* showed they mostly cost the same: the groups were
  mixing cheap and dear products.
- **A validation step.** It found weeks with wrong dates (Kaufland W51 and W53) and pack sizes read wrongly
  ("355 l" of beer). Both came from the flyer pipeline and were fixed there (29 Dec); no answer changed.
- **Honest limits.** 4 weeks so far, flyer prices only, one city. Every result says what it is based on.

## Tech stack

Python · pandas · PyMuPDF · PyYAML · pytest · Jupyter · GitHub Actions · Backblaze B2 (S3) · boto3

## Run it

```bash
cd flyers_to_csv
pip install -r requirements.txt
python run.py            # new weeks -> flyers_to_csv/data/output/offers_<week>.csv
```

```bash
cd data_analysis
pip install -r requirements.txt
cp .env.example .env     # then put a read-only Backblaze key into .env
python run.py            # all steps -> data_analysis/data/reports/
```

## Project layout

- `flyers_to_csv/` - flyers in, one CSV file per week out ([architecture.md](architecture.md) has the full picture)
- `data_analysis/` - the analysis ([questions.md](data_analysis/questions.md) has the questions and their limits)
- `.github/workflows/weekly.yml` - the Monday run

## Status and next

- Done: the weekly pipeline, analysis steps 1-7 (step 7 checks the input data and how sure each answer is), and a
  machine-learning check of the product groups (machine_learning/, step 3).
- Next: the rest of the machine-learning part, a dashboard, the write-up, saving the printed old price and the app price, more stores.
- Why no REWE or EDEKA? Their flyer links change every week for each store, and their websites block automatic
  downloads, so my robot gets the door shut in its face.

## Got an idea?
Complaints, ideas, or proof that my code thinks pork neck is a Riesling?
darkspider088@gmail.com(address sounds like a supervillan). Replies may be slow while I compare cucumber prices
across six supermarkets.

## Why I built this
I wanted to learn how a data pipeline really works, from start to end, with live data instead of a ready-made
practice dataset. Supermarket flyers change every week, so they are a good real-world source: the pipeline has
to download new data, read it, check it, store it and analyse it, every week on its own.

The flyers are the weekly offers that Kaufland, Lidl, Netto and Penny publish on their own websites. This is a
learning project only: it is not commercial, it is not connected to any of these stores, and the prices are what
my pipeline read from the flyers, so they can contain reading errors.