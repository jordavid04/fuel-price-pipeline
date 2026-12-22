"""Download every monthly ANP file listed in config/sources.txt and load it.

Safe to re-run: files already on disk are not downloaded again, and
load_bronze.py skips files whose hash is already in ops.ingestion_log.
"""
import re
import subprocess
import sys
import time
from pathlib import Path

SOURCES = Path("config/sources.txt")
RAW = Path("data/raw")
HEADER_START = "Regiao - Sigla"


def local_name(url):
    """https://.../2023/precos-gasolina-etanol-01.csv  ->  2023-01.csv
       https://.../2026/04-dados-abertos-...           ->  2026-04.csv"""
    year = re.search(r"/(\d{4})/", url).group(1)
    month = re.search(r"/(\d{2})-", url) or re.search(r"-(\d{2})\.csv$", url)
    return f"{year}-{month.group(1)}.csv"


def download(url, dest):
    if dest.exists() and dest.stat().st_size > 0:
        return "already on disk"
    # -f: fail on HTTP errors (so we never save an error page as a CSV)
    subprocess.run(["curl", "-fsSL", "-o", str(dest), url], check=True)
    return "downloaded"


def looks_like_anp_csv(path):
    with open(path, encoding="utf-8-sig", errors="replace") as f:
        return f.readline().startswith(HEADER_START)


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    urls = [u.strip() for u in SOURCES.read_text().splitlines() if u.strip()]
    failed = []
    t_all = time.time()
    for i, url in enumerate(urls, 1):
        dest = RAW / local_name(url)
        t0 = time.time()
        try:
            how = download(url, dest)
            if not looks_like_anp_csv(dest):
                raise ValueError("unexpected header, not an ANP price file")
            subprocess.run([sys.executable, "src/load_bronze.py", str(dest)], check=True)
        except Exception as e:
            print(f"[{i}/{len(urls)}] FAILED {dest.name}: {e}")
            failed.append(dest.name)
            continue
        print(f"[{i}/{len(urls)}] {dest.name} ({how}) done in {time.time() - t0:.1f}s")
    print(f"\nFinished in {(time.time() - t_all) / 60:.1f} min. Failed: {failed or 'none'}")


if __name__ == "__main__":
    main()