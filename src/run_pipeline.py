"""Run the whole pipeline with one command.

    python src/run_pipeline.py                # fetch new data, load, forecast, export dashboard
    python src/run_pipeline.py --no-download  # skip the download step (use files already in data/raw)
    python src/run_pipeline.py --no-export    # do not rebuild the dashboard data files

Steps
  1. fetch   files missing from data/raw, the "last 4 weeks" file, and this/last month's file
             (these change while the month is open, so they are checked on every run)
  2. load    every fetched file goes through load_bronze (a file with the same content is skipped)
  3. forecast retrain, score, store forecasts (gold.forecast_log), write dashboard/forecast.js
  4. export  rebuild dashboard/data.js (needs the docker compose Postgres)

The run is recorded in ops.pipeline_runs.
"""
import argparse
import hashlib
import os
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

from backfill import HEADER_START, local_name
from db import ROOT, connect
import forecast
import load_bronze

RAW = ROOT / "data" / "raw"
SOURCES = ROOT / "config" / "sources.txt"
BASE = "https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/arquivos/shpc"
# NOTE: confirm this address on the ANP open-data page if the run says it is unavailable.
LATEST_4_WEEKS = (f"{BASE}/qus/ultimas-4-semanas-gasolina-etanol.csv", "ultimas-4-semanas-gasolina-etanol.csv")
# ANP has used three naming styles for the monthly files; a new month is tried with all of them.
MONTH_PATTERNS = [
    "{y}/precos-gasolina-etanol-{m}.csv",
    "{y}/{m}-dados-abertos-precos-{y}-{m}-gasolina-etanol.csv",
    "{y}/{m}-gasolina-etanol.csv",
    "{y}/{m}-dados-abertos-precos-gasolina-etanol.csv",
]


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def looks_like_anp_csv(path: Path) -> bool:
    with open(path, encoding="utf-8-sig", errors="replace") as f:
        return f.readline().startswith(HEADER_START)


def fetch(url: str, dest: Path) -> str:
    """Download url to dest. Returns "new", "changed", "unchanged" or "unavailable"."""
    part = dest.with_suffix(".part")
    # -f: fail on HTTP errors, so an error page is never saved as a CSV
    r = subprocess.run(["curl", "-fsSL", "-o", str(part), url], capture_output=True)
    if r.returncode != 0 or not part.exists() or not looks_like_anp_csv(part):
        part.unlink(missing_ok=True)
        return "unavailable"
    if not dest.exists():
        part.replace(dest)
        return "new"
    if sha(part) == sha(dest):
        part.unlink()
        return "unchanged"
    part.replace(dest)
    return "changed"


def recent_months(n: int = 2):
    d = date.today()
    out = []
    y, m = d.year, d.month
    for _ in range(n):
        out.append((y, m))
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    return out


def plan():
    """List of (label, dest, [candidate urls]) to fetch, in order."""
    urls = [u.strip() for u in SOURCES.read_text().splitlines() if u.strip()] if SOURCES.exists() else []
    known = {local_name(u): u for u in urls}
    items = []
    # 1. files from sources.txt that are not on disk yet (first run / new machine)
    for name, url in known.items():
        if not (RAW / name).exists():
            items.append((name, RAW / name, [url], True))
    # 2. this month and last month: they grow while the month is open
    for y, m in recent_months(2):
        name = f"{y}-{m:02d}.csv"
        if any(i[0] == name for i in items):
            continue
        cands = ([known[name]] if name in known else []) + \
                [f"{BASE}/dsan/" + p.format(y=y, m=f"{m:02d}") for p in MONTH_PATTERNS]
        items.append((name, RAW / name, cands, False))
    # 3. the "last 4 weeks" file: the freshest data
    items.append((LATEST_4_WEEKS[1], RAW / LATEST_4_WEEKS[1], [LATEST_4_WEEKS[0]], False))
    return items


def ingest(no_download: bool) -> dict:
    RAW.mkdir(parents=True, exist_ok=True)
    counts = {"loaded": 0, "skipped": 0, "failed": 0}
    if no_download:
        files = sorted(RAW.glob("*.csv"))
        todo = [(p.name, p, [], False) for p in files]
    else:
        todo = plan()
    for label, dest, cands, required in todo:
        status = "on disk"
        if cands:
            status = "unavailable"
            for url in cands:
                status = fetch(url, dest)
                if status != "unavailable":
                    break
        if status == "unavailable" and not dest.exists():
            if required:
                print(f"  FAILED       {label}: could not download")
                counts["failed"] += 1
            else:
                print(f"  not available {label} (not published yet, or the address changed)")
            continue
        try:
            result = load_bronze.main(str(dest))
        except Exception as e:  # keep going: one bad file must not stop the rest
            print(f"  FAILED       {label}: {e}")
            counts["failed"] += 1
            continue
        counts["loaded" if result == "loaded" else "skipped"] += 1
        if result == "loaded":
            print(f"  loaded       {label} ({status})")
    return counts


def export_dashboard() -> str:
    env = dict(os.environ)
    if os.environ.get("CI"):
        env["USE_LOCAL_PSQL"] = "1"       # a CI runner has psql and the PG* variables, not docker compose
    elif shutil.which("docker") is None:
        return "skipped (docker not found)"
    r = subprocess.run(["bash", str(ROOT / "scripts" / "export_dashboard.sh")], cwd=ROOT, capture_output=True, text=True, env=env)
    return "ok" if r.returncode == 0 else f"FAILED: {r.stderr.strip()[-300:]}"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-download", action="store_true", help="use only the files already in data/raw")
    ap.add_argument("--no-export", action="store_true", help="do not rebuild dashboard/data.js")
    args = ap.parse_args()

    with connect() as conn:
        forecast.ensure_schema(conn)
        conn.commit()
        with conn.cursor() as cur:
            cur.execute("INSERT INTO ops.pipeline_runs DEFAULT VALUES RETURNING run_id")
            run_id = cur.fetchone()[0]
        conn.commit()

    status, notes = "success", []
    print("1/4 Fetch and load")
    counts = ingest(args.no_download)
    print(f"    files loaded: {counts['loaded']}, unchanged: {counts['skipped']}, failed: {counts['failed']}")
    if counts["failed"]:
        status = "partial"
        notes.append(f"{counts['failed']} file(s) failed")

    print("2/4 Forecast")
    try:
        result = forecast.run()
        notes.append(f"next week ridge R$ {result['next']['value']:.3f}")
    except Exception as e:
        status = "partial"
        notes.append(f"forecast failed: {e}")
        print(f"    forecast FAILED: {e}")

    print("3/4 Export dashboard data")
    if args.no_export:
        print("    skipped (--no-export)")
    else:
        out = export_dashboard()
        print(f"    {out}")
        if out.startswith("FAILED"):
            status = "partial"
            notes.append("dashboard export failed")

    with connect() as conn:
        conn.execute(
            "UPDATE ops.pipeline_runs SET finished_at = now(), status = %s, files_loaded = %s, "
            "files_skipped = %s, files_failed = %s, notes = %s WHERE run_id = %s",
            (status, counts["loaded"], counts["skipped"], counts["failed"], "; ".join(notes), run_id),
        )
    print(f"4/4 Done. Status: {status}. Recorded in ops.pipeline_runs (run {run_id}).")
    return 0 if status == "success" else 1


if __name__ == "__main__":
    sys.exit(main())
