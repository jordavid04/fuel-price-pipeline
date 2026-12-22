# fuel-price-pipeline

🇬🇧 English | [🇧🇷 Português](README.pt-BR.md)

![Python](https://img.shields.io/badge/Python-3.x-3776AB?logo=python&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-green)

A data pipeline I built from scratch, step by step, to learn data engineering.
It takes the public fuel price survey from Brazil's ANP (gasoline, premium
gasoline and ethanol, 2023 to 2026), loads **2.3 million rows** into PostgreSQL,
checks their quality, and serves an interactive dashboard that answers
questions like *"is ethanol worth it in my state this week?"*.

![Dashboard](docs/dashboard-en.png)

## Highlights

- **2.3 million rows** from 48 files (2023 to 2026), loaded and validated in PostgreSQL
- **Safe to re-run**: every file is hashed, so nothing is ever loaded twice
- **Data quality built in**: validation rules and a quarantine table that keeps the reason for every rejected row
- **Measured and fixed a performance problem**: load time went from growing with every file to flat
- **Interactive dashboard** in English and Portuguese, with no libraries, and a pipeline health panel

## Why I built it

I want to move into data engineering. I understood the theory (layers,
idempotency, data quality), but I wanted to build it myself and see where
things break. I wrote the code step by step and used an AI assistant to
explain concepts, review my work and unblock me. Every decision below is
something I can explain.

## The pipeline in numbers

![Pipeline health](docs/pipeline-health.png)

| | |
|---|---|
| Rows loaded (bronze) | 2,338,292 |
| Clean rows (silver) | 2,321,352 |
| Rows in quarantine | 17 |
| Files loaded | 48 (47 monthly files + the 4-week file) |
| Period | 2023-01-02 to 2026-12-18 |

## How it works

    ANP CSV files ──> bronze (raw text) ──> silver (typed, validated) ──> gold (views) ──> dashboard
                                                  │
                                                  └──> quarantine (rejected rows + reason)

| Layer | What it holds | Why |
|-------|---------------|-----|
| **Bronze** | The raw rows, exactly as they come, all stored as text | Nothing is changed, so a load never fails and I can always reprocess |
| **Silver** | Clean data with real types (dates, numbers) | Rows that break a rule go to a quarantine table with the reason, instead of being lost |
| **Gold** | Weekly average price per state and product, and ethanol price as a % of gasoline | Ready for analysis and for the dashboard |

### Design decisions

- **Idempotent loads.** `ops.ingestion_log` stores the SHA-256 hash of every
  file. Running the same file twice does nothing, so I can re-run the whole
  backfill safely.
- **Reject only the impossible.** Silver rules are fixed validity checks
  (required fields, known product, 14-digit CNPJ, real and non-future date,
  numeric price in a sane range). I do not drop rows for being statistically
  unusual: that would hide real data. Anomalies will be flagged later, not
  deleted.
- **Upsert by business key.** ANP files overlap, so silver updates rows by
  CNPJ + product + date instead of duplicating them.
- **Every row remembers its file.** Each row carries the hash of the file it
  came from, so reprocessing one file never touches the others.
- **Quarantine, not deletion.** Rejected rows keep the reason, which is how I
  found the bug described below.

## The dashboard

Plain HTML and JavaScript, no libraries, in English and Portuguese. It reads
`dashboard/data.js`, which is exported from the gold layer.

- Pipeline health: volumes, quarantine by reason, load times.
- Average price per week, for all states or one state, with tooltips.
- "Is ethanol worth it?" over time, with an adjustable threshold. The common
  70% rule of thumb depends on the car, so it is a slider and not a constant.
- Ethanol as a % of gasoline by state, for any week you pick.

## Findings in the data

- The file has 16 columns, uses `;` as separator, a decimal comma in prices,
  dates as `dd/mm/yyyy`, a hidden BOM at the start and CRLF line endings.
- One column (purchase price) is empty in every row, so I drop it in silver.
- The ANP file names are not consistent: one has a typo and one has no
  extension. The backfill script builds clean names from the URL.
- Gasoline went from about R$ 5.2 to R$ 6.6 over the period, in sudden steps
  rather than a smooth climb. Next question: are the steps real price changes?
  (I plan to check it with a matched sample of the same stations.)
- Whether ethanol is "worth it" changes a lot with the threshold you pick, so
  the dashboard lets you move it.

## Challenges and how I solved them

| Challenge | How I solved it | Result |
|-----------|-----------------|--------|
| Loading the same file twice doubled the rows | Stored the SHA-256 hash of every file in `ops.ingestion_log` and check it before loading | Safe re-runs: the whole history can be reloaded without duplicates |
| Files with the same name but different content mixed old and new rows in silver | Every row carries the hash of its file, and silver is built only from the file being loaded | Reprocessing one file never touches the others |
| A price rule that was too strict sent 1,181 valid prices (like `6`, meaning R$ 6,00) to quarantine | The quarantine table showed the pattern. I relaxed the rule and moved the rows with a one-off script (`sql/010`) | 1,181 rows recovered, none lost. A good example of why quarantine beats deleting |
| Load time grew with every file (16 s at file 2, 26 s at file 5) | Found that the duplicate check scanned the whole bronze table. I limited it to the current file and added an index | Flat at about 15 to 23 s per file (download included). The last 40 files loaded in 11.6 minutes |
| ANP files have inconsistent names (a typo, one with no extension) and quirks (BOM, CRLF, decimal comma) | Read with the right encoding and build clean names from the URL in `backfill.py` | 47 files downloaded and loaded with one command |
| Averages can mislead when only a few states report in a week | The dashboard leaves weeks with fewer than 20 states out of the averages and warns in the tooltip | Honest charts even when the source has gaps |

## Project structure

    sql/             schemas, tables and views, run in order (001 to 009)
                     010 is a one-off fix, see "Mistakes"
    src/             load_bronze.py: one file into bronze and silver
                     backfill.py: downloads and loads every file in config/sources.txt
    config/          sources.txt: the list of ANP file URLs
    scripts/         export_dashboard.sh: exports gold + pipeline stats to dashboard/data.js
    dashboard/       index.html (EN/PT), data.js
    docs/            screenshots
    docker-compose.yml   PostgreSQL 16

## How to run

    docker compose up -d
    python -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt

    # create the schemas and tables: run the SQL files in sql/ in order (001 to 009)
    # (010 is only needed if you loaded data with an older version of the price rule)

    python src/load_bronze.py data/raw/<file>.csv     # one file
    python src/backfill.py                            # the whole history (about 15 min)

    bash scripts/export_dashboard.sh
    python -m http.server 8000 --directory dashboard

Open http://localhost:8000.

## Roadmap

- [ ] Flag price anomalies by state, product and week (flag, not delete)
- [ ] Forecasting model with scikit-learn, compared against a naive baseline
- [ ] Rewrite the bronze to silver step in PySpark and compare speed
- [ ] Automated tests for the silver rules
- [ ] Schedule the runs
- [ ] Move the database password to environment variables
- [ ] Older ANP files (before 2023), which may have a different layout
- [x] Load the history from 2023 on
- [x] Interactive HTML dashboard (EN/PT)

## Data

ANP, Série Histórica de Preços de Combustíveis (open data).