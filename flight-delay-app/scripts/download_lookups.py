"""Download the BTS lookup tables that name airports and airlines.

TranStats serves each lookup as a two-column CSV (Code, Description). Its download links
use a scrambled table name (letters shifted by 13, as on the TranStats field pages):
- L_AIRPORT_ID: airport ID -> "City, ST: Airport Name", e.g. "Pittsburgh, PA: Pittsburgh International"
- L_UNIQUE_CARRIERS: airline code -> name, e.g. "WN" -> "Southwest Airlines Co."
They are kept as raw Parquet rather than dbt seeds: some names hold apostrophes, which
dbt-spark's session mode doesn't escape in seed inserts.

Writes:
    data/raw/bts_airports.parquet   (code = the numeric airport ID, as text)
    data/raw/bts_airlines.parquet

Usage:
    uv run python scripts/download_lookups.py
"""

import io
import time

import pandas as pd
import requests

from flight_delay_app.config import RAW_DIR

LOOKUP_URL = "https://www.transtats.bts.gov/Download_Lookup.asp?Y11x72={key}"
LOOKUPS = {
    "bts_airports": "Y_NVecbeg_VQ",  # L_AIRPORT_ID
    "bts_airlines": "Y_haVdhR_PNeeVRef",  # L_UNIQUE_CARRIERS
}
ATTEMPTS = 4


def fetch(session: requests.Session, key: str) -> pd.DataFrame:
    for attempt in range(1, ATTEMPTS + 1):
        try:
            response = session.get(LOOKUP_URL.format(key=key), timeout=120)
            response.raise_for_status()
            break
        except (requests.ConnectionError, requests.exceptions.ChunkedEncodingError, requests.Timeout):
            if attempt == ATTEMPTS:
                raise
            print(f"{key}: connection dropped, retrying ({attempt}/{ATTEMPTS - 1})")
            time.sleep(5 * attempt)
    if not response.text.startswith("Code,Description"):
        raise RuntimeError(f"{key}: expected a Code,Description CSV, got {response.text[:80]!r}")
    return pd.read_csv(io.StringIO(response.text), dtype=str, keep_default_na=False).rename(columns=str.lower)


def main() -> None:
    with requests.Session() as session:
        for name, key in LOOKUPS.items():
            frame = fetch(session, key)
            if frame["code"].duplicated().any():
                raise RuntimeError(f"{name}: duplicate codes")
            frame.to_parquet(RAW_DIR / f"{name}.parquet", index=False)
            print(f"{name}: {len(frame):,} codes")


if __name__ == "__main__":
    main()
