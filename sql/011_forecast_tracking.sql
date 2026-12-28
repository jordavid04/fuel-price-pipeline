-- Tracking for the forecasting model, plus the national series and anomaly flags.
-- Idempotent: safe to run many times.

-- One row per execution of the forecasting step (how good were the models on the backtest).
CREATE TABLE IF NOT EXISTS ops.model_runs (
    run_id      BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_week   DATE        NOT NULL,   -- last week with enough data
    n_weeks     INT         NOT NULL,   -- weeks in the series
    test_weeks  INT         NOT NULL,   -- weeks used in the walk-forward backtest
    mae_naive   NUMERIC(8,4),
    mae_ma4     NUMERIC(8,4),
    mae_ridge   NUMERIC(8,4),
    mae_gbr     NUMERIC(8,4)
);

-- One row per execution of the whole pipeline.
CREATE TABLE IF NOT EXISTS ops.pipeline_runs (
    run_id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    started_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at    TIMESTAMPTZ,
    status         TEXT NOT NULL DEFAULT 'running',
    files_loaded   INT,
    files_skipped  INT,
    files_failed   INT,
    notes          TEXT
);

-- Every forecast the system made, kept forever, so it can be scored when the real price arrives.
-- Key = (base_week, model): re-running with the same data updates the row instead of duplicating it.
CREATE TABLE IF NOT EXISTS gold.forecast_log (
    base_week   DATE        NOT NULL,   -- last observed week when the forecast was made
    target_week DATE        NOT NULL,   -- the week being predicted
    model       TEXT        NOT NULL,
    predicted   NUMERIC(8,4) NOT NULL,
    made_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    run_id      BIGINT REFERENCES ops.model_runs (run_id),
    PRIMARY KEY (base_week, model)
);

-- National average per week and product (average of states weighted by observations).
CREATE OR REPLACE VIEW gold.national_weekly_price AS
SELECT semana,
       produto,
       ROUND(SUM(preco_medio * n_observacoes) / SUM(n_observacoes), 4) AS preco,
       COUNT(DISTINCT estado_sigla)                                    AS n_estados
FROM gold.weekly_avg_price
GROUP BY semana, produto;

-- Forecasts whose week has already arrived, with the real price and the error.
CREATE OR REPLACE VIEW gold.forecast_accuracy AS
SELECT f.base_week, f.target_week, f.model, f.predicted,
       a.preco                              AS actual,
       ROUND(ABS(f.predicted - a.preco), 4) AS abs_error
FROM gold.forecast_log f
JOIN gold.national_weekly_price a
  ON a.semana = f.target_week AND a.produto = 'GASOLINA' AND a.n_estados >= 20;

-- Unusual weekly moves per state and product.
-- robust_z = (change - median change) / (1.4826 * MAD): like a z-score, but a few big jumps
-- do not distort it. Only weeks with >= 10 observations, and only consecutive weeks, are compared.
-- Nothing is deleted: this only flags.
CREATE OR REPLACE VIEW gold.price_anomalies AS
WITH w AS (
    SELECT semana, estado_sigla, produto, preco_medio, n_observacoes,
           preco_medio - LAG(preco_medio) OVER (PARTITION BY estado_sigla, produto ORDER BY semana) AS delta,
           semana      - LAG(semana)      OVER (PARTITION BY estado_sigla, produto ORDER BY semana) AS gap_days
    FROM gold.weekly_avg_price
    WHERE n_observacoes >= 10
),
d AS (SELECT * FROM w WHERE delta IS NOT NULL AND gap_days = 7),
med AS (
    SELECT estado_sigla, produto, PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY delta) AS m
    FROM d GROUP BY 1, 2
),
mad AS (
    SELECT d.estado_sigla, d.produto,
           PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY ABS(d.delta - med.m)) AS mad
    FROM d JOIN med USING (estado_sigla, produto) GROUP BY 1, 2
)
SELECT d.semana, d.estado_sigla, d.produto, d.preco_medio, d.n_observacoes,
       ROUND(d.delta, 3) AS delta,
       ROUND(((d.delta - med.m) / NULLIF(1.4826 * mad.mad, 0))::numeric, 2) AS robust_z
FROM d
JOIN med USING (estado_sigla, produto)
JOIN mad USING (estado_sigla, produto);
