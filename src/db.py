"""One place for the database connection, so no password lives in the code.

Settings come from environment variables (PGHOST, PGPORT, PGDATABASE, PGUSER,
PGPASSWORD). For local work, put them in a .env file at the repo root (it is
git-ignored; copy .env.example to start).
"""
import os
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv() -> None:
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        # real environment variables win over the file
        os.environ.setdefault(key.strip(), value.strip().strip("'\""))


def connect() -> psycopg.Connection:
    _load_dotenv()
    password = os.environ.get("PGPASSWORD")
    if not password:
        raise SystemExit("PGPASSWORD is not set. Copy .env.example to .env and fill it in.")
    return psycopg.connect(
        host=os.environ.get("PGHOST", "localhost"),
        port=int(os.environ.get("PGPORT", "5432")),
        dbname=os.environ.get("PGDATABASE", "fuel"),
        user=os.environ.get("PGUSER", "fuel"),
        password=password,
    )
