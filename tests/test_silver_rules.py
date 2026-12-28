"""The quality rules of the silver layer, one behaviour per test."""
import pytest


def count(conn, sql, *params):
    return conn.execute(sql, params).fetchone()[0]


def rejections(conn):
    return dict(conn.execute("SELECT reject_reason, count(*) FROM silver.rejected_rows GROUP BY 1").fetchall())


def test_a_valid_row_reaches_silver(conn, load_rows):
    status, _ = load_rows([{}])
    assert status == "loaded"
    assert count(conn, "SELECT count(*) FROM silver.precos_combustiveis") == 1
    assert rejections(conn) == {}


def test_price_without_decimals_is_valid(conn, load_rows):
    """Regression: the first version of the rule rejected prices like '6' (1,181 real rows)."""
    load_rows([{"valor": "6"}])
    assert count(conn, "SELECT valor_de_venda FROM silver.precos_combustiveis") == 6
    assert rejections(conn) == {}


@pytest.mark.parametrize("override, reason", [
    ({"valor": "abc"}, "invalid_price"),
    ({"valor": "5.89"}, "invalid_price"),                       # dot instead of the decimal comma
    ({"produto": "ETANOL", "valor": "11,50"}, "price_out_of_range"),
    ({"produto": "GASOLINA", "valor": "2,50"}, "price_out_of_range"),
    ({"cnpj": "11.222.333/0001"}, "invalid_cnpj"),              # 12 digits
    ({"data": "31/02/2025"}, "invalid_date"),
    ({"data": "01/01/2099"}, "future_date"),
    ({"produto": "DIESEL"}, "unknown_product"),
    ({"municipio": ""}, "missing_required"),
])
def test_bad_rows_go_to_quarantine_with_the_right_reason(conn, load_rows, override, reason):
    load_rows([override])
    assert count(conn, "SELECT count(*) FROM silver.precos_combustiveis") == 0
    assert rejections(conn) == {reason: 1}


def test_ethanol_and_gasoline_have_different_price_ranges(conn, load_rows):
    load_rows([{"produto": "ETANOL", "valor": "2,50"}])          # fine for ethanol (2 to 10)
    assert count(conn, "SELECT count(*) FROM silver.precos_combustiveis") == 1


def test_quarantined_rows_never_stop_the_good_ones(conn, load_rows):
    load_rows([{}, {"valor": "abc", "cnpj": "99.888.777/0001-66"}, {"produto": "ETANOL", "cnpj": "55.444.333/0001-22"}])
    assert count(conn, "SELECT count(*) FROM silver.precos_combustiveis") == 2
    assert rejections(conn) == {"invalid_price": 1}


def test_duplicate_inside_a_file_keeps_one_and_quarantines_the_other(conn, load_rows):
    load_rows([{"valor": "5,89"}, {"valor": "5,95"}])            # same station, product and date
    assert count(conn, "SELECT count(*) FROM silver.precos_combustiveis") == 1
    assert rejections(conn) == {"duplicate": 1}


def test_loading_the_same_file_twice_changes_nothing(conn, load_rows):
    import load_bronze
    status, path = load_rows([{}])
    assert status == "loaded"
    assert load_bronze.main(str(path)) == "skipped"
    assert count(conn, "SELECT count(*) FROM bronze.precos_combustiveis") == 1
    assert count(conn, "SELECT count(*) FROM ops.ingestion_log") == 1


def test_a_later_file_updates_the_price_instead_of_duplicating(conn, load_rows):
    load_rows([{"valor": "5,89"}])
    load_rows([{"valor": "6,10"}])                               # same key, new price (an updated file)
    assert count(conn, "SELECT count(*) FROM silver.precos_combustiveis") == 1
    assert float(count(conn, "SELECT valor_de_venda FROM silver.precos_combustiveis")) == pytest.approx(6.10)
    assert rejections(conn) == {}
    assert count(conn, "SELECT count(*) FROM bronze.precos_combustiveis") == 2   # bronze is append-only


def test_bronze_keeps_every_raw_row_even_the_bad_ones(conn, load_rows):
    load_rows([{}, {"valor": "abc", "cnpj": "99.888.777/0001-66"}])
    assert count(conn, "SELECT count(*) FROM bronze.precos_combustiveis") == 2
