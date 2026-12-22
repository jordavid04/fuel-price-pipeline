# fuel-price-pipeline

🇬🇧 English | [🇧🇷 Português](README.pt-BR.md)

A learning project where I build a data pipeline from scratch, step by step.
It takes the public fuel price survey from Brazil's ANP, loads it into
PostgreSQL, checks its quality, and answers questions like "which state has
the most expensive gasoline this week?".

## Why I built it

I want to move into data engineering. I understood the theory (layers,
idempotency, data quality), but I wanted to build it myself and see where
things break. I wrote the code step by step and used an AI assistant to
explain concepts and review my work.

## How it works

The ANP publishes the survey as CSV files. The pipeline moves the data
through three layers:

1. **Bronze**: the raw rows, exactly as they come, all stored as text. Nothing
   is changed here, so a load never fails and I can always reprocess.
2. **Silver**: clean data with real types (dates, numbers). Rows that break a
   rule go to a quarantine table with the reason, instead of being lost.
3. **Gold**: weekly average price per state and product, ready for analysis.

A log table (`ops.ingestion_log`) stores the hash of every file I load, so
running the same file twice does nothing.

## What I learned from the data

- The file has 16 columns, uses `;` as separator, a decimal comma in prices,
  dates as `dd/mm/yyyy` and a hidden BOM at the start of the file.
- One column (purchase price) is empty in every row, so I drop it in silver.
- The ANP file covers the last 4 weeks and overlaps with the next one, so
  silver updates rows by business key (CNPJ + product + date) instead of
  duplicating them.

## Mistakes that taught me something

- Loading the same file twice doubled my rows. That is why I added the
  file hash log.
- Reloading a file with the same name mixed old and new rows when building
  silver. That is why every row now carries the hash of the file it came from.

## How to run

    docker compose up -d
    pip install -r requirements.txt
    # run the SQL files in sql/ in order (001 to 007)
    python src/load_bronze.py data/raw/<file>.csv

## What is next

- [ ] Flag price anomalies by state, product and week (flag, not delete)
- [ ] Load the full history
- [ ] Rewrite the bronze to silver step in PySpark and compare speed
- [ ] Forecasting model with scikit-learn
- [ ] A simple HTML dashboard
- [ ] Schedule the runs