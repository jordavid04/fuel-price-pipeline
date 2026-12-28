"""Create the whole schema on an empty database, in the right order.

    python src/init_db.py

The order matters: 006 adds the file_sha256 column that the view in 005 uses.
010 is a one-off fix for data that was already loaded, so it is not part of a fresh setup.
"""
from db import ROOT, connect

ORDER = [
    "001_schema.sql", "002_bronze.sql", "003_ops.sql", "004_silver.sql", "006_file_hash.sql",
    "005_silver_rules.sql", "007_gold.sql", "008_gold_ethanol_ratio.sql", "009_indexes.sql",
    "011_forecast_tracking.sql",
]


def apply_all(conn) -> None:
    for name in ORDER:
        conn.execute((ROOT / "sql" / name).read_text(encoding="utf-8"))
    conn.commit()


if __name__ == "__main__":
    with connect() as conn:
        apply_all(conn)
    print("Schema ready.")
