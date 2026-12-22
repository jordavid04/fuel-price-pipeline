# fuel-price-pipeline
 
🇬🇧 English | [🇧🇷 Português](README.pt-BR.md)
 
![Python](https://img.shields.io/badge/Python-3.x-3776AB?logo=python&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-green)
 
A learning project where I build a data pipeline from scratch, step by step.
It takes the public fuel price survey from Brazil's ANP, loads it into
PostgreSQL, checks its quality, and answers questions like "which state has
the most expensive gasoline this week?" and "where is ethanol worth it?".
 
![Dashboard](docs/dashboard-en.png)
 
## Why I built it
 
I want to move into data engineering. I understood the theory (layers,
idempotency, data quality), but I wanted to build it myself and see where
things break. I wrote the code step by step and used an AI assistant to
explain concepts and review my work.
 
## How it works
 
The ANP publishes the survey as CSV files. The pipeline moves the data
through three layers:
 
| Layer | What it holds | Why |
|-------|---------------|-----|
| **Bronze** | The raw rows, exactly as they come, all stored as text | Nothing is changed, so a load never fails and I can always reprocess |
| **Silver** | Clean data with real types (dates, numbers) | Rows that break a rule go to a quarantine table with the reason, instead of being lost |
| **Gold** | Weekly average price per state and product, and ethanol price as a % of gasoline | Ready for analysis and for the dashboard |
 
A log table (`ops.ingestion_log`) stores the hash of every file I load, so
running the same file twice does nothing.
 
**Silver rules.** A row goes to quarantine if a required field is empty, the
product is unknown, the CNPJ does not have 14 digits, the date is invalid or
in the future, or the price is not a number or is outside a sane range
(ethanol 2 to 10, gasoline 3 to 12). I only reject what is impossible. Prices
that are just unusual are not deleted, because that would hide real data.
 
## What I learned from the data
 
- The file has 16 columns, uses `;` as separator, a decimal comma in prices,
  dates as `dd/mm/yyyy` and a hidden BOM at the start of the file.
- One column (purchase price) is empty in every row, so I drop it in silver.
- The ANP file covers the last 4 weeks and overlaps with the next one, so
  silver updates rows by business key (CNPJ + product + date) instead of
  duplicating them.
- In the latest weeks I loaded, ethanol was below 70% of the gasoline price in
  9 states (MT, MS, SP, PR, GO, AC, DF, AM and MG).
 
## Mistakes that taught me something
 
- Loading the same file twice doubled my rows. That is why I added the
  file hash log.
- Reloading a file with the same name mixed old and new rows when building
  silver. That is why every row now carries the hash of the file it came from.
 
## Project structure
 
    sql/             schemas and tables, run in order (001 to 008)
    src/             load_bronze.py: reads the CSV, loads bronze, builds silver
    scripts/         export_dashboard.sh: exports gold to dashboard/data.js
    dashboard/       index.html (EN/PT), plain HTML + JS, no libraries
    docker-compose.yml   PostgreSQL 16
 
## How to run
 
    docker compose up -d
    pip install -r requirements.txt
    # run the SQL files in sql/ in order (001 to 008)
    python src/load_bronze.py data/raw/<file>.csv
 
To see the dashboard:
 
    bash scripts/export_dashboard.sh
    python -m http.server 8000 --directory dashboard
 
Then open http://localhost:8000. It has an EN/PT switch.
 
## What is next
 
- [ ] Flag price anomalies by state, product and week (flag, not delete)
- [ ] Load the full history (2023 onwards)
- [ ] Rewrite the bronze to silver step in PySpark and compare speed
- [ ] Forecasting model with scikit-learn
- [x] A simple HTML dashboard (EN/PT)
- [ ] Schedule the runs
- [ ] Move the database password to environment variables
 
## Data
 
ANP, Série Histórica de Preços de Combustíveis (open data).
 