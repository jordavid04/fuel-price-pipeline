"""Gold views and the forecast tracking."""
import numpy as np
import pandas as pd
import pytest

import forecast


def cnpj(n: int) -> str:
    d = f"{n:014d}"
    return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}"


def test_weekly_average_groups_by_week_state_and_product(conn, load_rows):
    load_rows([
        {"cnpj": cnpj(1), "data": "02/06/2025", "valor": "5,00"},
        {"cnpj": cnpj(2), "data": "04/06/2025", "valor": "6,00"},     # same week (starts Mon 2 Jun)
        {"cnpj": cnpj(3), "data": "10/06/2025", "valor": "9,00"},     # next week
    ])
    rows = conn.execute("SELECT semana, preco_medio, n_observacoes FROM gold.weekly_avg_price ORDER BY semana").fetchall()
    assert [(str(r[0]), float(r[1]), r[2]) for r in rows] == [("2025-06-02", 5.5, 2), ("2025-06-09", 9.0, 1)]


def test_national_price_is_weighted_by_observations(conn, load_rows):
    load_rows([
        {"estado": "SP", "cnpj": cnpj(1), "valor": "5,00"},
        {"estado": "SP", "cnpj": cnpj(2), "valor": "6,00"},           # SP: avg 5.5 from 2 observations
        {"estado": "RJ", "cnpj": cnpj(3), "valor": "6,40"},           # RJ: 6.4 from 1 observation
    ])
    price = conn.execute("SELECT preco FROM gold.national_weekly_price WHERE produto = 'GASOLINA'").fetchone()[0]
    assert float(price) == pytest.approx((5.5 * 2 + 6.4) / 3, abs=1e-3)   # 5.8, not the plain mean of 5.5 and 6.4


def test_a_forecast_is_scored_when_its_week_arrives(conn, load_rows):
    states = [f"S{i:02d}" for i in range(20)]                          # the view needs >= 20 states
    load_rows([{"estado": s, "cnpj": cnpj(i + 1), "valor": "5,00", "data": "03/06/2025"} for i, s in enumerate(states)])
    conn.execute("INSERT INTO gold.forecast_log (base_week, target_week, model, predicted) "
                 "VALUES ('2025-05-26', '2025-06-02', 'naive', 4.90)")
    row = conn.execute("SELECT actual, abs_error FROM gold.forecast_accuracy").fetchone()
    assert (float(row[0]), float(row[1])) == (5.0, 0.1)


def test_a_forecast_for_a_week_that_has_not_arrived_is_not_scored(conn):
    conn.execute("INSERT INTO gold.forecast_log (base_week, target_week, model, predicted) "
                 "VALUES ('2025-05-26', '2025-06-02', 'naive', 4.90)")
    assert conn.execute("SELECT count(*) FROM gold.forecast_accuracy").fetchone()[0] == 0


def test_forecast_history_survives_a_fresh_database(conn, tmp_path):
    conn.execute("INSERT INTO gold.forecast_log (base_week, target_week, model, predicted) "
                 "VALUES ('2025-05-26', '2025-06-02', 'ridge', 4.9123)")
    conn.commit()
    path = tmp_path / "log.csv"
    assert forecast.save_history(conn, path) == 1
    conn.execute("TRUNCATE gold.forecast_log")
    conn.commit()
    assert forecast.restore_history(conn, path) == 1
    assert forecast.restore_history(conn, path) == 0                   # restoring twice does not duplicate
    assert float(conn.execute("SELECT predicted FROM gold.forecast_log").fetchone()[0]) == 4.9123


def _series(n=40):
    idx = pd.date_range("2025-01-06", periods=n, freq="7D")
    rng = np.random.default_rng(0)
    gas = 5 + np.cumsum(rng.normal(0, 0.05, n))
    return pd.DataFrame({"gas": gas, "eta": 0.7 * gas}, index=idx)


def test_features_never_use_the_future():
    """Changing prices after week t must not change the features of week t."""
    s = _series()
    t = s.index[20]
    before = forecast.make_features(s).loc[t].drop("target_delta")
    s2 = s.copy()
    s2.loc[s2.index > t, ["gas", "eta"]] += 10
    after = forecast.make_features(s2).loc[t].drop("target_delta")
    pd.testing.assert_series_equal(before, after)


def test_target_is_next_weeks_change():
    s = _series()
    f = forecast.make_features(s)
    t = s.index[10]
    assert f.loc[t, "target_delta"] == pytest.approx(s["gas"].iloc[11] - s["gas"].iloc[10])
    assert np.isnan(f["target_delta"].iloc[-1])                         # the last week has no "next week" yet
