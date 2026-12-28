"""Weekly gasoline price forecast: does a model beat the "same as last week" baseline?

Builds a national weekly series from gold.weekly_avg_price and compares:
  1. naive          -> next week = this week
  2. moving average -> next week = mean of the last 4 weeks
  3. ridge          -> linear model on lagged price changes (+ ethanol, month)
  4. gbr            -> gradient boosting on the same features

Evaluation is walk-forward: for each test week the model is re-fitted using only the
past, then predicts the following week. Nothing from the future is used.

Every run also:
  - stores the backtest summary in ops.model_runs,
  - stores the forecast for the next week, for every model, in gold.forecast_log
    (so it can be scored later, see gold.forecast_accuracy),
  - writes dashboard/forecast.js for the dashboard.

Run:  python src/forecast.py
"""
import csv
import json
import warnings
from pathlib import Path

import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from db import ROOT, connect

warnings.filterwarnings("ignore", category=UserWarning)

MIN_STATES = 20   # weeks with fewer states are not a reliable national average
TEST_WEEKS = 52   # last year is the test period
LAGS = [1, 2, 3, 4, 8]
KEYS = ["naive", "ma4", "ridge", "gbr"]
NAMES = {"naive": "naive (same as last week)", "ma4": "moving average (4 weeks)",
         "ridge": "ridge", "gbr": "gradient boosting"}


def ensure_schema(conn) -> None:
    """Create the tracking tables and views if they are not there yet (idempotent)."""
    conn.execute((ROOT / "sql" / "011_forecast_tracking.sql").read_text(encoding="utf-8"))


def load_weekly(conn) -> pd.DataFrame:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT semana, estado_sigla, produto, preco_medio::float8, n_observacoes
            FROM gold.weekly_avg_price
            WHERE produto IN ('GASOLINA', 'ETANOL')
            """
        )
        rows = cur.fetchall()
    return pd.DataFrame(rows, columns=["semana", "estado", "produto", "preco", "n"])


def national_series(df: pd.DataFrame) -> pd.DataFrame:
    """National weekly price = average over states weighted by observations."""
    df["semana"] = pd.to_datetime(df["semana"])
    df["pw"] = df["preco"] * df["n"]
    g = df.groupby(["semana", "produto"]).agg(pw=("pw", "sum"), n=("n", "sum"), states=("estado", "nunique"))
    g["preco"] = g["pw"] / g["n"]
    wide = g["preco"].unstack("produto").rename(columns={"GASOLINA": "gas", "ETANOL": "eta"})
    states = g["states"].unstack("produto").min(axis=1)
    wide = wide[states >= MIN_STATES]
    # continuous weekly axis: dropped weeks become NaN, so a lag never skips over a gap
    full = pd.date_range(wide.index.min(), wide.index.max(), freq="7D")
    return wide.reindex(full)


def make_features(s: pd.DataFrame) -> pd.DataFrame:
    f = pd.DataFrame(index=s.index)
    f["gas"] = s["gas"]
    for k in LAGS:
        f[f"gas_d{k}"] = s["gas"] - s["gas"].shift(k)       # change over the last k weeks
    f["eta_d1"] = s["eta"] - s["eta"].shift(1)
    f["eta_d4"] = s["eta"] - s["eta"].shift(4)
    f["ratio"] = s["eta"] / s["gas"]
    f["month"] = s.index.month
    f["ma4"] = s["gas"].rolling(4).mean()
    f["target_delta"] = s["gas"].shift(-1) - s["gas"]        # what we predict: next week minus this week
    return f


def make_ridge():
    return make_pipeline(StandardScaler(), Ridge(alpha=10.0))


def make_gbr():
    return GradientBoostingRegressor(n_estimators=150, max_depth=2, learning_rate=0.05, random_state=0)


def walk_forward(f: pd.DataFrame, feats: list[str], make_model, test_idx) -> pd.Series:
    preds = {}
    for t in test_idx:
        train = f.loc[: t - pd.Timedelta(days=7)].dropna(subset=feats + ["target_delta"])
        model = make_model()
        model.fit(train[feats], train["target_delta"])
        preds[t] = f.loc[t, "gas"] + model.predict(f.loc[[t], feats])[0]
    return pd.Series(preds)


HISTORY = ROOT / "state" / "forecast_log.csv"
HISTORY_COLS = ["base_week", "target_week", "model", "predicted", "made_at"]


def restore_history(conn, path: Path = HISTORY) -> int:
    """Load saved forecasts into gold.forecast_log (a fresh database, e.g. in CI, starts empty)."""
    if not path.exists():
        return 0
    n = 0
    with conn.cursor() as cur, open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            cur.execute(
                "INSERT INTO gold.forecast_log (base_week, target_week, model, predicted, made_at) "
                "VALUES (%s, %s, %s, %s, %s) ON CONFLICT (base_week, model) DO NOTHING",
                (r["base_week"], r["target_week"], r["model"], r["predicted"], r["made_at"]),
            )
            n += cur.rowcount
    conn.commit()
    return n


def save_history(conn, path: Path = HISTORY) -> int:
    """Write gold.forecast_log to a CSV, so the track record survives between runs."""
    with conn.cursor() as cur:
        cur.execute("SELECT base_week, target_week, model, predicted, made_at FROM gold.forecast_log ORDER BY base_week, model")
        rows = cur.fetchall()
    path.parent.mkdir(exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(HISTORY_COLS)
        w.writerows(rows)
    return len(rows)


def live_track(conn) -> dict:
    """How the forecasts made so far did, now that their weeks have arrived."""
    with conn.cursor() as cur:
        cur.execute("SELECT model, COUNT(*), AVG(abs_error)::float8 FROM gold.forecast_accuracy GROUP BY model")
        scored = {m: {"n": n, "mae": round(mae, 4)} for m, n, mae in cur.fetchall()}
        cur.execute("SELECT MIN(made_at)::date, COUNT(DISTINCT base_week) FROM gold.forecast_log")
        since, total = cur.fetchone()
    return {"since": str(since) if since else None, "made": total or 0, "scored": scored}


def run(conn=None, export: bool = True) -> dict:
    own = conn is None
    conn = conn or connect()
    try:
        ensure_schema(conn)
        restore_history(conn)
        s = national_series(load_weekly(conn))
        f = make_features(s)
        feats = [c for c in f.columns if c not in ("target_delta", "gas")] + ["gas"]

        valid = f.dropna(subset=feats + ["target_delta"])
        test_idx = valid.index[-TEST_WEEKS:]
        actual = (f["gas"] + f["target_delta"]).loc[test_idx]

        preds = {
            "naive": f.loc[test_idx, "gas"],
            "ma4": f.loc[test_idx, "ma4"],
            "ridge": walk_forward(f, feats, make_ridge, test_idx),
            "gbr": walk_forward(f, feats, make_gbr, test_idx),
        }

        print(f"Weeks in series: {s['gas'].notna().sum()} (gaps from low coverage: {s['gas'].isna().sum()})")
        print(f"Train: before {test_idx[0].date()}   Test: {test_idx[0].date()} -> {test_idx[-1].date()} ({len(test_idx)} weeks)\n")
        base_mae = mean_absolute_error(actual, preds["naive"])
        print(f"{'model':28s} {'MAE R$/L':>9s} {'RMSE':>8s} {'vs naive':>9s}")
        metrics = {}
        for key in KEYS:
            mae = mean_absolute_error(actual, preds[key])
            rmse = mean_squared_error(actual, preds[key]) ** 0.5
            metrics[key] = {"mae": round(mae, 4), "rmse": round(rmse, 4), "vs_naive": round(100 * (mae / base_mae - 1), 1)}
            print(f"{NAMES[key]:28s} {mae:9.4f} {rmse:8.4f} {metrics[key]['vs_naive']:+8.1f}%")
        print("\n'vs naive' negative = better than the baseline.")

        # forecast for the week after the last observed one, from every model
        last = f.dropna(subset=feats).index[-1]
        train = f.dropna(subset=feats + ["target_delta"])
        ridge = make_ridge().fit(train[feats], train["target_delta"])
        gbr = make_gbr().fit(train[feats], train["target_delta"])
        x_last = f.loc[[last], feats]
        nxt = {
            "naive": float(f.loc[last, "gas"]),
            "ma4": float(f.loc[last, "ma4"]),
            "ridge": float(f.loc[last, "gas"] + ridge.predict(x_last)[0]),
            "gbr": float(f.loc[last, "gas"] + gbr.predict(x_last)[0]),
        }
        next_week = last + pd.Timedelta(days=7)
        print(f"\nLast observed week: {last.date()}  gasoline R$ {f.loc[last, 'gas']:.3f}/L  "
              f"-> week of {next_week.date()} (ridge): R$ {nxt['ridge']:.3f}/L")

        # persist: run summary + the forecasts (so they can be scored when the real week arrives)
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO ops.model_runs (last_week, n_weeks, test_weeks, mae_naive, mae_ma4, mae_ridge, mae_gbr) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING run_id",
                (last.date(), int(s["gas"].notna().sum()), len(test_idx),
                 *[metrics[k]["mae"] for k in KEYS]),
            )
            run_id = cur.fetchone()[0]
            for key in KEYS:
                cur.execute(
                    "INSERT INTO gold.forecast_log (base_week, target_week, model, predicted, run_id) "
                    "VALUES (%s, %s, %s, %s, %s) "
                    "ON CONFLICT (base_week, model) DO UPDATE "
                    "SET predicted = EXCLUDED.predicted, target_week = EXCLUDED.target_week, "
                    "made_at = now(), run_id = EXCLUDED.run_id",
                    (last.date(), next_week.date(), key, round(nxt[key], 4), run_id),
                )
        conn.commit()
        save_history(conn)
        track = live_track(conn)

        out = {
            "metrics": metrics,
            "test": [
                {"semana": str((t + pd.Timedelta(days=7)).date()), "actual": round(float(actual[t]), 4),
                 **{k: round(float(preds[k][t]), 4) for k in KEYS}}
                for t in test_idx
            ],
            "next": {"semana": str(next_week.date()), "value": round(nxt["ridge"], 4),
                     "from": str(last.date()), "last_price": round(float(f.loc[last, "gas"]), 4)},
            "track": track,
        }
        if export:
            path = ROOT / "dashboard" / "forecast.js"
            path.parent.mkdir(exist_ok=True)
            path.write_text("window.FORECAST = " + json.dumps(out) + ";\n", encoding="utf-8")
            print(f"Wrote {path}")
        return out
    finally:
        if own:
            conn.close()


if __name__ == "__main__":
    run()
