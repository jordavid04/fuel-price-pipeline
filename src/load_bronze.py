import os
import hashlib

import pandas as pd
import psycopg

def file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024* 1024), b""):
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


def main(path):
    sha = file_sha256(path)
    with psycopg.connect("host=localhost port=5432 dbname=fuel user=fuel password=fuel") as conn:
        if already_loaded(conn, sha):
            print(f"Skipping {path}: already loaded")
            return
        df = clean_columns(read_csv(path))
        load_to_bronze(df, conn)
        log_ingestion(conn, path, sha, len(df))
        print(f"Loaded {len(df)} rows from {path}")


if __name__ == "__main__":
    main("data/raw/ultimas-4-semanas-gasolina-etanol.csv")