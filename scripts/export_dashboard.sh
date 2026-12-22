#!/usr/bin/env bash
# Exports the gold layer (and a few pipeline stats) to dashboard/data.js
set -euo pipefail
cd "$(dirname "$0")/.."

q() { docker compose exec -T postgres psql -U fuel -d fuel -At -c "$1"; }

{
  printf 'window.WEEKLY = '
  q "SELECT coalesce(json_agg(t), '[]') FROM (SELECT * FROM gold.weekly_avg_price ORDER BY semana, estado_sigla, produto) t"
  printf ';\nwindow.RATIO = '
  q "SELECT coalesce(json_agg(t), '[]') FROM (SELECT * FROM gold.ethanol_ratio ORDER BY semana, estado_sigla) t"
  printf ';\nwindow.HEALTH = '
  q "SELECT json_build_object(
       'bronze_rows',   (SELECT count(*) FROM bronze.precos_combustiveis),
       'silver_rows',   (SELECT count(*) FROM silver.precos_combustiveis),
       'rejected_rows', (SELECT count(*) FROM silver.rejected_rows),
       'files_loaded',  (SELECT count(*) FROM ops.ingestion_log),
       'date_min',      (SELECT min(data_da_coleta) FROM silver.precos_combustiveis),
       'date_max',      (SELECT max(data_da_coleta) FROM silver.precos_combustiveis),
       'rejected_by_reason', (SELECT coalesce(json_object_agg(reject_reason, n), '{}'::json)
                              FROM (SELECT reject_reason, count(*) AS n FROM silver.rejected_rows GROUP BY 1) r)
     )"
  printf ';\n'
} > dashboard/data.js

echo "dashboard/data.js written"
