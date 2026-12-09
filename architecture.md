# Supermarket flyer → CSV: architecture

One picture of the whole project (also as architecture.png): when it runs, where the flyers come from, the 8 stages, and where the weekly files end up.

```mermaid
flowchart TD
  subgraph WHEN["1. When it runs"]
    Monday(["Every Monday 07:00<br/>Berlin time"])
    Button(["Run workflow button<br/>can remake an older week"])
    Push(["git push to main"])
  end

  subgraph WEB["2. Store websites (where the flyers come from)"]
    Kaufland{{"Kaufland"}}
    Lidl{{"Lidl"}}
    Netto{{"Netto"}}
    Penny{{"Penny"}}
  end

  subgraph GH["3. GitHub Actions (weekly.yml)"]
    Build["Build<br/>get the code, install packages"]
    QuickTest["Test<br/>quick tests"]

    subgraph RUN["Deliver: python run.py"]
      Ingest["1 ingest<br/>download this week's flyers"]
      Flyers[("Flyer PDFs<br/>one folder per store")]
      Preprocess["2 preprocess<br/>find new weeks, pages to pictures"]
      OCR["3 ocr<br/>text + font + position + boxes"]
      Structure["4 structure<br/>text to offers, own rules per store"]
      Validate["5 validate<br/>clean + check the numbers"]
      Verify["6 verify<br/>repair, sort out, set aside"]
      Load["7 load<br/>good offers into the weekly file"]
      Evaluate["8 evaluate<br/>quality report + offers to check"]
      Cleanup["clean-up<br/>delete the work files"]
    end

    FileTest["Test the new weekly files"]
    Upload["Store the files"]
  end

  subgraph OUT["The weekly files"]
    Offers[/"offers_YYYY-Www.csv<br/>all stores, one row per offer"/]
    Review[/"needs_review_YYYY-Www.csv<br/>offers to check by hand"/]
    Report[/"quality_report.txt"/]
  end

  subgraph KEEP["4. Where the results are kept"]
    B2Weekly[("Backblaze B2<br/>weekly/")]
    B2Review[("Backblaze B2<br/>review/")]
    RunPage[("GitHub run page<br/>files + logs, 14 days")]
  end

  Monday --> Build
  Button --> Build
  Push -.->|"only Build + Test"| Build
  Build --> QuickTest
  QuickTest -->|"all tests pass"| Ingest
  WEB -->|"flyer PDFs"| Ingest

  Ingest --> Flyers --> Preprocess --> OCR --> Structure --> Validate --> Verify --> Load --> Evaluate --> Cleanup --> FileTest --> Upload

  Load -.->|"writes"| Offers
  Evaluate -.->|"writes"| Review
  Evaluate -.->|"writes"| Report

  Upload -->|"offers file"| B2Weekly
  Upload -->|"needs_review file"| B2Review
  Upload -->|"files + logs"| RunPage

  classDef when fill:#fff4d6,stroke:#c9a227,color:#000
  classDef web fill:#e3efff,stroke:#4a78b5,color:#000
  classDef step fill:#e6f5e6,stroke:#3c8c3c,color:#000
  classDef out fill:#f3e8ff,stroke:#7b4fb0,color:#000
  classDef keep fill:#ffe9e0,stroke:#c0623a,color:#000
  class Monday,Button,Push when
  class Kaufland,Lidl,Netto,Penny web
  class Build,QuickTest,Ingest,Preprocess,OCR,Structure,Validate,Verify,Load,Evaluate,Cleanup,FileTest,Upload step
  class Flyers,Offers,Review,Report out
  class B2Weekly,B2Review,RunPage keep
```

## How to read it

| Shape | Colour | Means |
|---|---|---|
| Rounded box | yellow | what starts a run |
| Hexagon | blue | a store website the flyer comes from |
| Rectangle | green | a step that does work |
| Slanted box (and the purple "Flyer PDFs" cylinder) | purple | a file the pipeline makes |
| Cylinder | orange | where the results are kept |
| Dotted arrow | | a push that makes no offers, or a stage writing a file |

## The 8 stages

All paths below are inside the folder `flyers_to_csv/`.

| # | File | What it does |
|---|---|---|
| 1 | `pipeline/ingest.py` | downloads this week's flyer of every store into `data/flyers/<store>/` |
| 2 | `pipeline/preprocess.py` | finds the weeks that are not done yet and turns the flyer pages into pictures |
| 3 | `pipeline/ocr.py` | reads every page: what the text says and how it looks (font, size, position, boxes) |
| 4 | `pipeline/structure.py` | turns the text pieces into offers, one row per product, with each store's own rules |
| 5 | `pipeline/validate.py` | cleans every offer and checks if its numbers make sense |
| 6 | `pipeline/verify.py` | repairs what it can, sorts out what is not an offer, sets aside the rest |
| 7 | `pipeline/load.py` | adds this week's good offers to `data/output/offers_<week>.csv` |
| 8 | `pipeline/evaluate.py` | writes the quality report and `data/review/needs_review_<week>.csv` |

`run.py` runs the stages in this order. At the end, the clean-up deletes the work files and keeps only the weekly files.

## Good to know

- **Every store has its own rules.** Each stage has a function per store: `kaufland()`, `netto()`, `lidl()`, `penny()`.
- **Kaufland is the main store** (the first store in `config/settings.yaml`). With no Kaufland flyer, nothing is made that week. If Netto, Lidl or Penny fails, that store is skipped and the rest goes on.
- **A week that is already done is skipped.** To make a week again, use the Run workflow button with its week number.
- **The Backblaze keys** come from GitHub Secrets, never from the code.