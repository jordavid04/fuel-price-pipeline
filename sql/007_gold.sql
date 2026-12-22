CREATE OR REPLACE VIEW gold.weekly_avg_price AS
SELECT
    date_trunc('week', data_da_coleta)::date AS semana,
    estado_sigla,
    produto,
    ROUND(AVG(valor_de_venda), 3) AS preco_medio,
    COUNT(*)                      AS n_observacoes
FROM silver.precos_combustiveis
GROUP BY 1,2,3