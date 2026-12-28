import hashlib
import os
import sys

import pandas as pd

from db import connect


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def read_csv(path):
    df = pd.read_csv(path, sep=";", encoding="utf-8-sig", dtype=str)
    df["source_file"] = os.path.basename(path)
    return df


def clean_columns(df):
    df.columns = [
        c.lower().replace(" - ", "_").replace(" ", "_")
        for c in df.columns
    ]
    return df


def load_to_bronze(df, conn):
    columns = ", ".join(df.columns)
    # Replace NaN with None so Postgres stores NULL
    rows = df.astype(object).where(df.notna(), None)

    with conn.cursor() as cur:
        with cur.copy(f"COPY bronze.precos_combustiveis ({columns}) FROM STDIN") as copy:
            for row in rows.itertuples(index=False):
                copy.write_row(row)


def already_loaded(conn, sha):
    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM ops.ingestion_log WHERE file_sha256 = %s", (sha,))
        return cur.fetchone() is not None


def log_ingestion(conn, path, sha, n_rows):
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO ops.ingestion_log (source_file, file_sha256, rows_loaded, status) "
            "VALUES (%s, %s, %s, 'success')",
            (os.path.basename(path), sha, n_rows),
        )


def build_silver(conn, sha):
    with conn.cursor() as cur:
        cur.execute("DELETE FROM silver.rejected_rows WHERE file_sha256 = %s", (sha,))
        cur.execute(
            "INSERT INTO silver.rejected_rows "
            "(reject_reason, source_file, file_sha256, cnpj_da_revenda, produto, "
            "data_da_coleta, valor_de_venda) "
            "SELECT coalesce(reject_reason, 'duplicate'), source_file, file_sha256, "
            "cnpj_da_revenda, produto, data_da_coleta, valor_de_venda "
            "FROM silver.v_bronze_checked "
            "WHERE file_sha256 = %s AND (reject_reason IS NOT NULL OR dup_rank > 1)",
            (sha,),
        )
        cur.execute(
            "INSERT INTO silver.precos_combustiveis ("
            "regiao_sigla, estado_sigla, municipio, revenda, cnpj_da_revenda, nome_da_rua, "
            "numero_rua, complemento, bairro, cep, produto, data_da_coleta, valor_de_venda, "
            "unidade_de_medida, bandeira, source_file) "
            "SELECT trim(regiao_sigla), trim(estado_sigla), trim(municipio), trim(revenda), "
            "cnpj_digits, nullif(trim(nome_da_rua), ''), nullif(trim(numero_rua), ''), "
            "nullif(trim(complemento), ''), nullif(trim(bairro), ''), nullif(trim(cep), ''), "
            "produto_clean, data_parsed, preco_parsed, nullif(trim(unidade_de_medida), ''), "
            "nullif(trim(bandeira), ''), source_file "
            "FROM silver.v_bronze_checked "
            "WHERE file_sha256 = %s AND reject_reason IS NULL AND dup_rank = 1 "
            "ON CONFLICT (cnpj_da_revenda, produto, data_da_coleta) DO UPDATE "
            "SET valor_de_venda = EXCLUDED.valor_de_venda, "
            "source_file = EXCLUDED.source_file, loaded_at = now()",
            (sha,),
        )


def main(path):
    """Load one CSV. Returns "loaded" or "skipped" (same file content already loaded)."""
    sha = file_sha256(path)
    with connect() as conn:
        if already_loaded(conn, sha):
            print(f"Skipping {path}: already loaded")
            return "skipped"
        df = clean_columns(read_csv(path))
        df["file_sha256"] = sha
        load_to_bronze(df, conn)
        build_silver(conn, sha)
        log_ingestion(conn, path, sha, len(df))
        return "loaded"


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "data/raw/ultimas-4-semanas-gasolina-etanol.csv"
    main(path)
