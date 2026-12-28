# fuel-price-pipeline

🇬🇧 English | [🇧🇷 Português](README.pt-BR.md)

[![tests](https://github.com/jordavid04/fuel-price-pipeline/actions/workflows/tests.yml/badge.svg)](https://github.com/jordavid04/fuel-price-pipeline/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/Python-3.x-3776AB?logo=python&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![scikit-learn](https://img.shields.io/badge/scikit--learn-forecast-F7931E?logo=scikitlearn&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-green)

A data pipeline I built from scratch, step by step, to learn data engineering.
It takes the public fuel price survey from Brazil's ANP (gasoline, premium
gasoline and ethanol, 2023 to 2026), loads **2.3 million rows** into PostgreSQL,
checks their quality, forecasts next week's gasoline price, and serves an
interactive dashboard that answers questions like *"is ethanol worth it in my
state this week?"*.

**[Open the live dashboard](https://jordavid04.github.io/fuel-price-pipeline/dashboard/)**

![Dashboard](docs/dashboard-en.png)

## Highlights

- **2.3 million rows** from 48 files (2023 to 2026), loaded and validated in PostgreSQL
- **One command runs everything**: `python src/run_pipeline.py` fetches new data, loads it, retrains the model, scores past forecasts and refreshes the dashboard
- **Safe to re-run**: every file is hashed, so nothing is ever loaded twice
- **Data quality built in**: validation rules and a quarantine table that keeps the reason for every rejected row
- **Forecast with an honest baseline**: walk-forward validation against "same as last week". The best model wins by only 5%, and the dashboard says so
- **Forecasts are scored when the real week arrives**, so the model has a live track record
- **24 automated tests** run on GitHub Actions at every push
- **Measured and fixed a performance problem**: load time went from growing with every file to flat
- **Interactive dashboard** in English and Portuguese, with no libraries, a pipeline health panel and flags for unusual price moves
- **Weekly automatic update** with GitHub Actions: new data, retrained model, refreshed dashboard

## Why I built it

I want to move into data engineering. I understood the theory (layers,
idempotency, data quality), but I wanted to build it myself and see where
things break. I wrote the code step by step and used an AI assistant to
explain concepts, review my work and unblock me. Every decision below is
something I can explain.

## The pipeline in numbers

![Pipeline health](docs/pipeline-health-en.png)

| | |
|---|---|
| Rows loaded (bronze) | 2,367,580 |
| Clean rows (silver) | 2,350,641 |
| Rows in quarantine | 16 |
| Files loaded | 48 (47 monthly files + the 4-week file) |
| Period | 2023-01-02 to 2026-12-18 |
| Automated tests | 24 |

## How it works

    ANP CSV files ──> bronze (raw text) ──> silver (typed, validated) ──> gold (views) ──> dashboard
                                                  │                           │
                                                  └──> quarantine             └──> forecast ──> forecast_log ──> scored
                                                       (rejected rows                                          against the
                                                        + reason)                                              real price

| Layer | What it holds | Why |
|-------|---------------|-----|
| **Bronze** | The raw rows, exactly as they come, all stored as text | Nothing is changed, so a load never fails and I can always reprocess |
| **Silver** | Clean data with real types (dates, numbers) | Rows that break a rule go to a quarantine table with the reason, instead of being lost |
| **Gold** | Weekly average price per state and product, ethanol as a % of gasoline, national series, price anomaly flags, forecast accuracy | Ready for analysis, the model and the dashboard |

### Design decisions

- **Idempotent loads.** `ops.ingestion_log` stores the SHA-256 hash of every
  file. Running the same file twice does nothing, so I can re-run the whole
  backfill safely.
- **Reject only the impossible.** Silver rules are fixed validity checks
  (required fields, known product, 14-digit CNPJ, real and non-future date,
  numeric price in a sane range). I do not drop rows for being statistically
  unusual: that would hide real data. Unusual moves are only flagged, in a
  gold view, never deleted.
- **Upsert by business key.** ANP files overlap, so silver updates rows by
  CNPJ + product + date instead of duplicating them.
- **Every row remembers its file.** Each row carries the hash of the file it
  came from, so reprocessing one file never touches the others.
- **Quarantine, not deletion.** Rejected rows keep the reason, which is how I
  found the price-rule bug described below.
- **Honest forecasting.** The model predicts next week's change and is judged
  with walk-forward validation (re-fitted every week using only the past)
  against the naive rule "next week = this week". Weeks with fewer than 20
  states are left out of the national series.
- **Forecasts are kept and scored.** Every run saves its forecasts in
  `gold.forecast_log`. When the real week arrives, `gold.forecast_accuracy`
  compares what was predicted with what happened. The history is also saved
  in `state/forecast_log.csv`, so it survives the temporary database of the
  weekly job.
- **No secrets in the code.** The database settings come from environment
  variables (`.env`, which is git-ignored).

## The dashboard

Plain HTML and JavaScript, no libraries, in English and Portuguese. It reads
`dashboard/data.js` and `dashboard/forecast.js`, which the pipeline exports.
It shows when the data ends and when the pipeline last ran.

- Pipeline health: volumes, quarantine by reason, load times.
- Average price per week, for all states or one state, with tooltips.
- Gasoline forecast for next week, with the models compared against the baseline and the live track record.
- Unusual weekly price moves per state (robust z-score of 4 or more).
- "Is ethanol worth it?" over time, with an adjustable threshold. The common
  70% rule of thumb depends on the car, so it is a slider and not a constant.
- Ethanol as a % of gasoline by state, for any week you pick.

## Findings in the data

- The file has 16 columns, uses `;` as separator, a decimal comma in prices,
  dates as `dd/mm/yyyy`, a hidden BOM at the start and CRLF line endings.
- One column (purchase price) is empty in every row, so I drop it in silver.
- The ANP file names are not consistent: they changed several times, and one
  has a typo and one has no extension. The pipeline builds clean names and
  tries every known naming style for a new month.
- Gasoline went from about R$ 5.2 to R$ 6.6 over the period, in sudden steps
  rather than a smooth climb. Next question: are the steps real price changes?
  (I plan to check it with a matched sample of the same stations.)
- **Source files can change after you download them.** The first copy I
  downloaded of ANP's August 2023 file ended on 16 August, with no rows from
  the 17th to the 31st (I checked the raw CSV, so it was not a loading
  problem). The copy the weekly job downloaded later is complete. Because every
  file is hashed, a changed file is detected and loaded again. The dashboard
  also leaves weeks with too few states out of the national averages, so a
  gap like that never shows up as a fake price drop.
- **Forecasting weekly gasoline is hard to improve on.** Over the last 52
  weeks, the best model (Ridge regression) had a mean error of R$ 0.0214 per
  litre against R$ 0.0226 for "same as last week", only 5% better, which could
  be luck. A 4-week moving average was much worse (+114%) and gradient
  boosting was also worse (+32%). The RMSE is nearly twice the mean error, so
  most of the error comes from a few weeks with big price jumps. Those depend
  on things the model does not see (refinery pricing, taxes, exchange rates).
- Whether ethanol is "worth it" changes a lot with the threshold you pick, so
  the dashboard lets you move it.

## Challenges and how I solved them

| Challenge | How I solved it | Result |
|-----------|-----------------|--------|
| Loading the same file twice doubled the rows | Stored the SHA-256 hash of every file in `ops.ingestion_log` and check it before loading | Safe re-runs: the whole history can be reloaded without duplicates |
| Files with the same name but different content mixed old and new rows in silver | Every row carries the hash of its file, and silver is built only from the file being loaded | Reprocessing one file never touches the others |
| A price rule that was too strict sent 1,181 valid prices (like `6`, meaning R$ 6,00) to quarantine | The quarantine table showed the pattern. I relaxed the rule and moved the rows with a one-off script (`sql/010`) | 1,181 rows recovered, none lost. A good example of why quarantine beats deleting. A test now guards this case |
| Load time grew with every file (16 s at file 2, 26 s at file 5) | Found that the duplicate check scanned the whole bronze table. I limited it to the current file and added an index | Flat at about 15 to 23 s per file (download included). The last 40 files loaded in 11.6 minutes |
| ANP files have inconsistent names and quirks (BOM, CRLF, decimal comma) | Read with the right encoding, build clean names from the URL, and try every known naming style for new months | 47 files downloaded and loaded with one command |
| Averages can mislead when only a few states report in a week | The dashboard and the model leave weeks with fewer than 20 states out of the national numbers | Honest charts and a model that is not trained on shaky weeks |
| A source file changed after I downloaded it (my copy of August 2023 stopped on the 16th, the new one is complete) | Every file is hashed, so a changed file is detected and loaded again, and silver updates rows by business key | The weekly job, which builds from a clean database, has the complete data. Re-checking older files on a schedule is on the roadmap |
| The weekly job runs on a temporary database, which would erase the forecast history | Saved the forecasts in `state/forecast_log.csv`, restored at the start of every run | The live track record survives between runs |

## Project structure

    sql/             schemas, tables and views (001 to 009, 011); 010 is a one-off fix
    src/
      db.py              database connection from environment variables
      init_db.py         creates the whole schema on an empty database
      load_bronze.py     one file into bronze and silver
      backfill.py        downloads and loads every file in config/sources.txt
      forecast.py        forecast, walk-forward evaluation, forecast log
      run_pipeline.py    runs everything: fetch, load, forecast, export
    tests/           24 tests of the silver rules, gold views and the forecast
    config/          sources.txt: the list of ANP file URLs
    scripts/         export_dashboard.sh: exports gold + stats to dashboard/data.js
    dashboard/       index.html (EN/PT), data.js, forecast.js
    state/           forecast_log.csv: history of forecasts
    .github/workflows/   tests.yml (every push), weekly-update.yml (every Monday)
    docs/            screenshots
    docker-compose.yml   PostgreSQL 16

## How to run

    cp .env.example .env                 # set PGPASSWORD (the same one docker-compose uses)
    docker compose up -d
    python -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt

    python src/init_db.py                # creates schemas, tables and views
    python src/run_pipeline.py           # first run loads the whole history (about 15 min),
                                         # later runs fetch only what is new
    python -m http.server 8000 --directory dashboard

    pip install -r requirements-dev.txt
    pytest -q                            # runs against a throw-away test database

Open http://localhost:8000.

## Roadmap

- [x] Load the history from 2023 on
- [x] Interactive HTML dashboard (EN/PT)
- [x] Forecasting model with scikit-learn, compared against a naive baseline
- [x] Flag price anomalies by state, product and week (flag, not delete)
- [x] Automated tests for the silver rules and the forecast
- [x] Schedule the runs (GitHub Actions, weekly)
- [x] Move the database password to environment variables
- [ ] Rewrite the bronze to silver step in PySpark and compare speed
- [ ] Check whether the gasoline price steps are real with a matched sample of stations
- [ ] Add outside variables to the forecast (oil price, exchange rate)
- [ ] Re-check older monthly files for republished versions (today only the last two months and the 4-week file are refreshed)
- [ ] Older ANP files (before 2023), which may have a different layout

## Data

Source: ANP, Levantamento de Preços de Combustíveis (LPC), "Série Histórica de
Preços de Combustíveis" open data, at the gas station level. Weekly survey run
by a company hired by ANP.
https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/serie-historica-de-precos-de-combustiveis
