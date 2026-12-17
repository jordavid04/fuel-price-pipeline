import os

import pandas as pd
import psycopg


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


def load_to_bronze(df):
    columns = ", ".join(df.columns)
    # Replace NaN with None so Postgres stores NULL
    rows = df.astype(object).where(df.notna(), None)

    with psycopg.connect("host=localhost port=5432 dbname=fuel user=fuel password=fuel") as conn:
        with conn.cursor() as cur:
            with cur.copy(f"COPY bronze.precos_combustiveis ({columns}) FROM STDIN") as copy:
                for row in rows.itertuples(index=False):
                    copy.write_row(row)


df = read_csv("data/raw/ultimas-4-semanas-gasolina-etanol.csv")
df = clean_columns(df)
load_to_bronze(df)
print(df.shape)