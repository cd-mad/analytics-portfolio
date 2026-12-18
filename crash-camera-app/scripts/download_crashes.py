"""Download PennDOT crash records for Philadelphia, one year at a time.

PennDOT publishes a statewide zip per year (2006 onward) with one CSV per table. Two are
kept, filtered to Philadelphia (county code 67):
- CRASH: one row per crash, with when, where (decimal latitude/longitude), the traffic
  control at the spot, and injury counts.
- FLAGS: one row per crash, with yes/no flags such as red light running and interstate.
The zip (~25 MB) is read in memory and not kept.

Writes:
    data/raw/penndot_crashes/year=<YYYY>/data.parquet
    data/raw/penndot_crash_flags/year=<YYYY>/data.parquet

Usage:
    uv run python scripts/download_crashes.py                 # 2006-2025, skipping years already downloaded
    uv run python scripts/download_crashes.py --start 2024 --end 2025 --force
"""

import argparse
import io
import zipfile

import pandas as pd
import requests

from crash_camera_app.config import RAW_DIR

ZIP_URL = "https://gis.penndot.pa.gov/gishub/crashZip/Statewide/Statewide_{year}.zip"
PHILADELPHIA = 67  # PennDOT county code
ATTEMPTS = 4  # the server sometimes drops a download partway
CRASH_COLUMNS = [
    "CRN",
    "COUNTY",
    "CRASH_YEAR",
    "CRASH_MONTH",
    "DEC_LATITUDE",
    "DEC_LONGITUDE",
    "TCD_TYPE",
    "INTERSECT_TYPE",
    "COLLISION_TYPE",
    "FATAL_COUNT",
    "INJURY_COUNT",
    "MAX_SEVERITY_LEVEL",
]
FLAG_COLUMNS = [
    "CRN",
    "RUNNING_RED_LT",
    "SIGNALIZED_INT",
    "ANGLE_CRASH",
    "INTERSECTION",
    "FATAL_OR_SUSP_SERIOUS_INJ",
    "INTERSTATE",  # crashes on interstates, e.g. I-676 passing under Broad & Vine, are left out of site counts
]
CRASH_DIR = RAW_DIR / "penndot_crashes"
FLAGS_DIR = RAW_DIR / "penndot_crash_flags"


def read_table(archive: zipfile.ZipFile, name: str, columns: list[str]) -> pd.DataFrame:
    return pd.read_csv(archive.open(name), usecols=columns, encoding="latin1", low_memory=False)


def download_year(session: requests.Session, year: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Philadelphia's crashes and their flags for one year."""
    for attempt in range(1, ATTEMPTS + 1):
        try:
            response = session.get(ZIP_URL.format(year=year), timeout=300)
            response.raise_for_status()
            break
        except (requests.ConnectionError, requests.exceptions.ChunkedEncodingError):
            if attempt == ATTEMPTS:
                raise
            print(f"{year}: connection dropped, retrying ({attempt}/{ATTEMPTS - 1})")
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        crashes = read_table(archive, f"CRASH_{year}.csv", CRASH_COLUMNS)
        flags = read_table(archive, f"FLAGS_{year}.csv", FLAG_COLUMNS)
    crashes = crashes[crashes["COUNTY"] == PHILADELPHIA].drop(columns="COUNTY")
    flags = flags[flags["CRN"].isin(crashes["CRN"])]
    return crashes.rename(columns=str.lower), flags.rename(columns=str.lower)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--start", type=int, default=2006)
    parser.add_argument("--end", type=int, default=2025)
    parser.add_argument("--force", action="store_true", help="download years that already exist again")
    args = parser.parse_args()

    print(f"{'year':>4} {'crashes':>8} {'no coords':>9} {'red light':>9}")
    with requests.Session() as session:
        for year in range(args.start, args.end + 1):
            crash_file = CRASH_DIR / f"year={year}" / "data.parquet"
            flags_file = FLAGS_DIR / f"year={year}" / "data.parquet"
            if crash_file.exists() and flags_file.exists() and not args.force:
                crashes, flags = pd.read_parquet(crash_file), pd.read_parquet(flags_file)
            else:
                crashes, flags = download_year(session, year)
                for frame, path in ((crashes, crash_file), (flags, flags_file)):
                    path.parent.mkdir(parents=True, exist_ok=True)
                    frame.to_parquet(path, index=False)
            missing = crashes["dec_latitude"].isna() | (crashes["dec_latitude"] == 0)
            red_light = int((flags["running_red_lt"] == 1).sum())
            print(f"{year:>4} {len(crashes):>8,} {int(missing.sum()):>9,} {red_light:>9,}")


if __name__ == "__main__":
    main()
