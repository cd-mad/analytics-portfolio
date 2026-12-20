"""Download BTS Reporting Carrier On-Time Performance data, one month at a time.

The Bureau of Transportation Statistics publishes one zip per month (about 30 MB) holding
one CSV (about 280 MB, 109 columns, roughly 600,000 flights): every domestic flight by the
airlines that report on-time data. The zip is saved to a temporary folder, the CSV read
with DuckDB, and only the columns the dashboard needs are kept, as text exactly as BTS
wrote them (dbt's staging model casts them). Nothing else is kept.

Writes:
    data/raw/bts_ontime/year=<YYYY>/month=<M>/data.parquet

Usage:
    uv run python scripts/download_ontime.py                       # Jan 2024 - Oct 2026, skipping months on disk
    uv run python scripts/download_ontime.py --start 2026-09 --end 2026-10 --force
"""

import argparse
import tempfile
import time
import zipfile
from pathlib import Path

import duckdb
import requests

from flight_delay_app.config import RAW_DIR

ZIP_URL = (
    "https://transtats.bts.gov/PREZIP/"
    "On_Time_Reporting_Carrier_On_Time_Performance_1987_present_{year}_{month}.zip"  # month without a leading zero
)
ATTEMPTS = 4  # large zips have dropped partway before
OUT_DIR = RAW_DIR / "bts_ontime"
COLUMNS = [
    "FlightDate",  # scheduled departure date, local time
    "Reporting_Airline",
    "Tail_Number",
    "Flight_Number_Reporting_Airline",
    "OriginAirportID",
    "Origin",
    "OriginCityName",
    "OriginState",
    "DestAirportID",
    "Dest",
    "DestCityName",
    "DestState",
    "CRSDepTime",  # local hhmm
    "DepTime",  # local hhmm; midnight can be "2400"
    "DepDelay",  # minutes, negative = early
    "DepDelayMinutes",  # minutes, early = 0
    "DepDel15",
    "TaxiOut",
    "TaxiIn",
    "CRSArrTime",
    "ArrTime",
    "ArrDelay",
    "ArrDelayMinutes",
    "ArrDel15",
    "Cancelled",
    "CancellationCode",  # A carrier, B weather, C NAS, D security
    "Diverted",
    "AirTime",
    "Distance",
    "CarrierDelay",  # cause minutes: filled only when ArrDel15 = 1
    "WeatherDelay",
    "NASDelay",
    "SecurityDelay",
    "LateAircraftDelay",
]


def month_range(start: str, end: str) -> list[tuple[int, int]]:
    y, m = map(int, start.split("-"))
    end_y, end_m = map(int, end.split("-"))
    months = []
    while (y, m) <= (end_y, end_m):
        months.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return months


def download(session: requests.Session, url: str, path: Path) -> None:
    for attempt in range(1, ATTEMPTS + 1):
        try:
            with session.get(url, stream=True, timeout=300) as response:
                response.raise_for_status()
                with path.open("wb") as fh:
                    for chunk in response.iter_content(chunk_size=1 << 20):
                        fh.write(chunk)
            return
        except (requests.ConnectionError, requests.exceptions.ChunkedEncodingError, requests.Timeout):
            if attempt == ATTEMPTS:
                raise
            print(f"  connection dropped, retrying ({attempt}/{ATTEMPTS - 1})")
            time.sleep(10 * attempt)


def download_month(session: requests.Session, year: int, month: int, out_file: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="bts_ontime_") as tmp:
        zip_path = Path(tmp) / "month.zip"
        download(session, ZIP_URL.format(year=year, month=month), zip_path)
        with zipfile.ZipFile(zip_path) as archive:
            csv_names = [n for n in archive.namelist() if n.lower().endswith(".csv")]
            if len(csv_names) != 1:
                raise RuntimeError(f"{year}-{month}: expected one CSV in the zip, found {csv_names}")
            csv_path = Path(archive.extract(csv_names[0], tmp))
        out_file.parent.mkdir(parents=True, exist_ok=True)
        select = ",\n".join(f'"{c}" as {c.lower()}' for c in COLUMNS)
        con = duckdb.connect()
        # Every column as text: flags come as "1.00", times as "hhmm", blanks mean missing.
        con.execute(
            f"""
            copy (
                select {select}
                from read_csv(?, header = true, all_varchar = true, quote = '"')
            ) to '{out_file.as_posix()}' (format parquet, compression zstd)
            """,
            [csv_path.as_posix()],
        )
        con.close()


def summary(con: duckdb.DuckDBPyConnection, path: Path) -> tuple[int, int, int]:
    return con.execute(
        """
        select
            count(*)
            , count(*) filter (where cancelled = '1.00')
            , count(distinct origin)
        from read_parquet(?)
        """,
        [path.as_posix()],
    ).fetchone()


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--start", default="2024-01", help="first month, YYYY-MM")
    parser.add_argument("--end", default="2026-10", help="last month, YYYY-MM (the latest BTS has published)")
    parser.add_argument("--force", action="store_true", help="download months that already exist again")
    args = parser.parse_args()

    con = duckdb.connect()
    total = 0
    print(f"{'month':>7} {'flights':>9} {'cancelled':>9} {'airports':>8}")
    with requests.Session() as session:
        for year, month in month_range(args.start, args.end):
            out_file = OUT_DIR / f"year={year}" / f"month={month}" / "data.parquet"
            if args.force or not out_file.exists():
                download_month(session, year, month, out_file)
            flights, cancelled, airports = summary(con, out_file)
            total += flights
            print(f"{year}-{month:02d} {flights:>9,} {cancelled:>9,} {airports:>8,}", flush=True)
    print(f"{total:,} flights in {len(month_range(args.start, args.end))} months")


if __name__ == "__main__":
    main()
