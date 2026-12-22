#!/usr/bin/env bash
set -euo pipefail
mkdir -p dashboard
q() { docker compose exec -T postgres psql -U fuel -d fuel -At -c "$1"; }
{
  echo -n "window.WEEKLY = "
  q "SELECT coalesce(json_agg(t ORDER BY semana, estado_sigla, produto), '[]'::json) FROM (SELECT semana, estado_sigla, produto, preco_medio, n_observacoes FROM gold.weekly_avg_price) t;"
  echo ";"
  echo -n "window.RATIO = "
  q "SELECT coalesce(json_agg(t ORDER BY semana, estado_sigla), '[]'::json) FROM (SELECT semana, estado_sigla, pct_etanol_vs_gasolina FROM gold.ethanol_ratio) t;"
  echo ";"
} > dashboard/data.js
echo "dashboard/data.js written"
