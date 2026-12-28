"""Test setup. Tests run against their own throw-away database (fuel_test), never the real one."""
import os
import sys
from pathlib import Path

import psycopg
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import db  # noqa: E402
import init_db  # noqa: E402

TEST_DB = "fuel_test"
HEADER = ("Regiao - Sigla;Estado - Sigla;Municipio;Revenda;CNPJ da Revenda;Nome da Rua;Numero Rua;"
          "Complemento;Bairro;Cep;Produto;Data da Coleta;Valor de Venda;Valor de Compra;"
          "Unidade de Medida;Bandeira")


def _admin_connection():
    db._load_dotenv()
    return psycopg.connect(
        host=os.environ.get("PGHOST", "localhost"), port=int(os.environ.get("PGPORT", "5432")),
        user=os.environ.get("PGUSER", "fuel"), password=os.environ["PGPASSWORD"],
        dbname="postgres", autocommit=True,
    )


@pytest.fixture(scope="session", autouse=True)
def database():
    previous = os.environ.get("PGDATABASE")
    with _admin_connection() as admin:
        admin.execute(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)")
        admin.execute(f"CREATE DATABASE {TEST_DB}")
    os.environ["PGDATABASE"] = TEST_DB
    with db.connect() as conn:
        init_db.apply_all(conn)
    yield
    if previous is None:
        os.environ.pop("PGDATABASE", None)
    else:
        os.environ["PGDATABASE"] = previous
    with _admin_connection() as admin:
        admin.execute(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)")


@pytest.fixture(autouse=True)
def empty_tables():
    with db.connect() as conn:
        conn.execute("TRUNCATE bronze.precos_combustiveis, silver.precos_combustiveis, silver.rejected_rows, "
                     "ops.ingestion_log, ops.model_runs, gold.forecast_log RESTART IDENTITY CASCADE")
    yield


@pytest.fixture
def conn():
    with db.connect() as c:
        yield c


DEFAULTS = dict(regiao="SE", estado="SP", municipio="SAO PAULO", revenda="POSTO TESTE",
                cnpj="11.222.333/0001-81", produto="GASOLINA", data="02/06/2025", valor="5,89")


def make_row(**kw) -> str:
    r = {**DEFAULTS, **kw}
    return (f"{r['regiao']};{r['estado']};{r['municipio']};{r['revenda']};{r['cnpj']};RUA A;1;;CENTRO;"
            f"88000000;{r['produto']};{r['data']};{r['valor']};;R$ / litro;BANDEIRA X")


@pytest.fixture
def load_rows(tmp_path):
    """load_rows([row dicts]) -> writes an ANP-style CSV (BOM, CRLF, ';') and loads it. Returns the load status."""
    import load_bronze
    counter = {"n": 0}

    def _load(rows):
        counter["n"] += 1
        path = tmp_path / f"file{counter['n']}.csv"
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            f.write(HEADER + "\r\n")
            for kw in rows:
                f.write(make_row(**kw) + "\r\n")
        return load_bronze.main(str(path)), path

    return _load
