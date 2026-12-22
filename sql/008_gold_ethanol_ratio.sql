CREATE OR REPLACE VIEW gold.ethanol_ratio AS
SELECT
    e.semana,
    e.estado_sigla,
    ROUND(e.preco_medio / g.preco_medio * 100, 1) AS pct_etanol_vs_gasolina
FROM gold.weekly_avg_price e
JOIN gold.weekly_avg_price g
  ON g.semana = e.semana
 AND g.estado_sigla = e.estado_sigla
 AND g.produto = 'GASOLINA'
WHERE e.produto = 'ETANOL';