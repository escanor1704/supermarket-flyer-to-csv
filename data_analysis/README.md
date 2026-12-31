# Data analysis

This folder is part 2 of the project. Part 1 ([flyers_to_csv](../flyers_to_csv)) reads the weekly flyers of
Kaufland, Lidl, Netto and Penny in Magdeburg every Monday and saves the offers as one CSV file per week in
Backblaze. This part takes those files and answers 6 questions about the deals, for example: does a deal mark
really mean a lower price, and which store is the cheapest?

- The questions, and what the data can and cannot show: [questions.md](questions.md)
- The answers: `data/reports/analyse.md`, and how sure they are: `data/reports/validate.md`
  (both are made when you run the steps)

## How it works

```mermaid
flowchart LR
    A[("Backblaze<br/>one CSV per week")] --> B
    subgraph B["Prepare the data"]
        direction TB
        S1["1 get"] --> S2["2 profile"] --> S3["3 clean"] --> S4["4 transform"]
    end
    B --> C
    subgraph C["Answer the questions"]
        direction TB
        S5["5 EDA"] --> S6["6 analyse"] --> S7["7 validate"]
    end
    C --> D["Reports<br/>data/reports/"]
```

Each step reads what the step before it made and writes a short report. No offer is ever removed: an offer
with a problem stays in the table and gets a note or a label instead.

| Step | File | What it does | Report |
|---|---|---|---|
| 1 get | `pipeline/get.py` | copies the weekly files from Backblaze and joins them into one table | - |
| 2 profile | `pipeline/profile_data.py` | a first look: rows per week, missing values, odd prices and dates | `profile.md` |
| 3 clean | `pipeline/clean.py` | tidy text and the right types (price = number, dates = dates) | `clean.md` |
| 4 transform | `pipeline/transform.py` | adds brand, pack size, price per kg / l and the product group | `transform.md` |
| 5 EDA | `pipeline/eda.py` | a first answer to each question, comparing whole product groups | `eda.md` |
| 6 analyse | `pipeline/analyse.py` | the real answers: compares the same product (like with like) | `analyse.md` |
| 7 validate | `pipeline/validate.py` | checks the input data and how sure each answer is | `validate.md` |

Why both step 5 and step 6? A product group mixes cheap and dear products. Step 5 said end-of-week deals are
cheaper in 7 of 11 groups; step 6 compared the same product and found that it mostly costs the same.

Next: step 8, a dashboard, and step 9, the write-up.

## Weeks in the data

| Week | Stores | Why |
|---|---|---|
| W46, W47 | Kaufland only | the first weekly runs read only Kaufland |
| W48 | - | that week's file has only Netto and never reached Backblaze |
| W49 onwards | Kaufland, Lidl, Netto, Penny | |

Weeks without all 4 stores are not used to compare stores. `flyers_to_csv/data/output` also has W46 and W47
with Lidl and Netto, but from an older run on my PC (3 Dec), and their flyers are deleted (only the last 4 weeks
are kept), so they can't be made again. They are left out, so that every week here comes from the weekly run.

## Run it

Inside this folder:

```bash
pip install -r requirements.txt
cp .env.example .env        # put a read-only Backblaze key into .env (only step 1 needs it)
python run.py               # all steps
python run.py 2             # start at step 2: no download, uses the files already in data/raw/
python -m pytest tests -q   # quick tests, no internet needed
```

## What is where

```
data_analysis/
├── run.py          runs the steps in order; a failed step stops the run
├── questions.md    the 6 questions and the limits of the data
├── pipeline/       one Python file per step (+ storage.py: where the files go)
├── config/         settings.yaml (Backblaze), groups.yaml (the words that decide a product group),
│                   groups_by_hand.yaml (groups set by hand)
├── notebooks/      every step was tried here first
├── tests/          quick checks, one for each decision
└── data/           made by the run: raw/ -> clean/ -> transformed/, and reports/
```

## Notebooks

Every step was tried in a notebook first and only then became a file in `pipeline/`.

| Notebook | Tried for |
|---|---|
| `testing_clean.ipynb` | step 4: pack size and price per kg / l (and a first look at brands) |
| `testing_transform.ipynb` | step 4: brands |
| `testing_groups.ipynb` | step 4: product groups |
| `eda.ipynb` | step 5: EDA |
| `testing_analyse.ipynb` | step 6: analyse |
| `testing_validate.ipynb` | step 7: validate |
