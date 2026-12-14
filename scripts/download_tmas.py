"""Download FHWA TMAS hourly traffic volume data from data.transportation.gov.

Writes data/raw/tmas_volume/year=<YYYY>/state_cd=<SS>/month-MM.parquet,
one file per month, with every column kept as the string the API returns.
Re-running skips months already on disk, so an interrupted download resumes.
Typing and cleaning happen in sql/staging/.

Usage:
    uv run python scripts/download_tmas.py --year 2023 --state 13      # Georgia
    uv run python scripts/download_tmas.py --year 2022 --state 13 --state 01

Optional: put SOCRATA_APP_TOKEN=... in .env for higher API rate limits
(free from https://data.transportation.gov/profile/edit/developer_settings).
"""

import argparse
import os
import shutil
import time

import pandas as pd
import requests
from dotenv import load_dotenv

from analytics_portfolio.config import RAW_DIR

# One Socrata dataset per year: "Travel Monitoring Analysis System (TMAS) Traffic Volume <year>"
DATASETS = {
    2015: "gjfe-peac",
    2016: "qjsn-7dw8",
    2017: "354n-8ysa",
    2018: "4z2n-nkpd",
    2019: "2hya-qc6x",
    2020: "ymmm-mwzp",
    2021: "9fns-puia",
    2022: "ytjj-yht4",
    2023: "kv7k-jsg5",
}
BASE_URL = "https://data.transportation.gov/resource/{dataset}.csv"
# One streamed request per month, not offset paging: paging needs `$order=:id`,
# which makes the API re-sort the national table for every page (minutes each).
ROW_LIMIT = 50_000_000  # effectively "no limit" for one state-month
OUT_DIR = RAW_DIR / "tmas_volume"


def fetch_month_csv(
    session: requests.Session, url: str, state: str, month: int, dest, retries: int = 4
) -> None:
    params = {"$where": f"state_cd='{state}' AND month='{month}'", "$limit": ROW_LIMIT}
    for attempt in range(1, retries + 1):
        try:
            with session.get(url, params=params, stream=True, timeout=600) as resp:
                resp.raise_for_status()
                with open(dest, "wb") as f:
                    for chunk in resp.iter_content(chunk_size=1 << 20):
                        f.write(chunk)
            return
        except (requests.ConnectionError, requests.Timeout, requests.HTTPError) as exc:
            if attempt == retries:
                raise
            wait = 15 * attempt
            print(f"  month {month:02d}: attempt {attempt} failed ({exc}); retrying in {wait}s")
            time.sleep(wait)


def download(year: int, state: str, session: requests.Session, force: bool = False) -> int:
    url = BASE_URL.format(dataset=DATASETS[year])
    part_dir = OUT_DIR / f"year={year}" / f"state_cd={state}"
    if force and part_dir.exists():
        shutil.rmtree(part_dir)
    part_dir.mkdir(parents=True, exist_ok=True)

    total = 0
    for month in range(1, 13):
        out = part_dir / f"month-{month:02d}.parquet"
        if out.exists():  # resumable: finished months are skipped unless --force
            n = len(pd.read_parquet(out, columns=["station_id"]))
            print(f"  month {month:02d}: already downloaded ({n:,} rows)")
            total += n
            continue

        tmp_csv = part_dir / f"month-{month:02d}.csv.tmp"
        started = time.monotonic()
        fetch_month_csv(session, url, state, month, tmp_csv)
        df = pd.read_csv(tmp_csv, dtype="string")
        tmp_csv.unlink()
        if len(df) >= ROW_LIMIT:
            raise RuntimeError(f"month {month}: hit ROW_LIMIT, data may be truncated")

        # year/state_cd live in the folder names; drop them so Spark's partition
        # discovery is the single source of those columns.
        df = df.drop(columns=["year", "state_cd"], errors="ignore")
        df.to_parquet(out, index=False)
        total += len(df)
        print(f"  month {month:02d}: {len(df):,} rows in {time.monotonic() - started:.0f}s")
    return total


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--year", type=int, required=True, choices=sorted(DATASETS))
    parser.add_argument(
        "--state", action="append", required=True, help="2-digit state FIPS code, e.g. 13 for Georgia"
    )
    parser.add_argument("--force", action="store_true", help="re-download months that already exist")
    args = parser.parse_args()

    load_dotenv()
    session = requests.Session()
    if token := os.getenv("SOCRATA_APP_TOKEN"):
        session.headers["X-App-Token"] = token

    for state in args.state:
        state = state.zfill(2)
        n = download(args.year, state, session, force=args.force)
        print(f"Done: {args.year} state {state} -> {n:,} rows")


if __name__ == "__main__":
    main()
