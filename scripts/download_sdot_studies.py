"""Download SDOT traffic count studies and their hour-by-hour counts (Seattle).

Two sources, joined on study_id:
- Traffic Studies (ArcGIS): one row per count study: location, flow direction,
  start date, study type. A two-way location is usually counted per direction
  plus an AGGREGATE study that totals both directions.
- Traffic Count Studies by Hour Bins (Seattle open data, g32r-fjzp): one row per
  study per day of the week, with vehicle totals for each of the 24 hours
  (hr01_total = midnight-1 AM ... hr24_total = 11 PM-midnight).

Writes, per study year:
    data/raw/sdot_traffic_studies/year=<YYYY>/data.parquet
    data/raw/sdot_study_hourly/year=<YYYY>/data.parquet

Usage:
    uv run python scripts/download_sdot_studies.py --year 2023 --year 2024
"""

import argparse

import pandas as pd
import requests

from analytics_portfolio.config import RAW_DIR

STUDIES_URL = (
    "https://services.arcgis.com/ZOyb2t4B0UYuYNYH/arcgis/rest/services/Traffic_Studies/FeatureServer/0/query"
)
HOURLY_URL = "https://data.seattle.gov/resource/g32r-fjzp.json"
STUDY_FIELDS = [
    "STUDY_ID",
    "TITLE",
    "START_DATE",
    "ACTUAL_DAYS",
    "STUDY_TYPE",
    "STUDY_DIRFLOW",
    "STUDY_ADT",
    "SEG_COMPKEY",
    "O_STREET",
    "X_STREET",
    "DIR_FROM_CROSS_STREET",
]
HOUR_COLS = [f"hr{h:02d}_total" for h in range(1, 25)]
HOURLY_FIELDS = ["statistic_id", "study_id", "weekday", "holiday_yn", "total", *HOUR_COLS]
IDS_PER_REQUEST = 300  # keeps the $where clause well under URL length limits


def download_studies(session: requests.Session, year: int) -> pd.DataFrame:
    rows, offset = [], 0
    while True:
        payload = session.get(
            STUDIES_URL,
            params={
                "where": f"STDY_YEAR = {year}",
                "outFields": ",".join(STUDY_FIELDS),
                "returnGeometry": "false",
                "orderByFields": "OBJECTID",
                "resultOffset": offset,
                "resultRecordCount": 2000,
                "f": "json",
            },
            timeout=120,
        ).json()
        if "error" in payload:
            raise RuntimeError(f"{year}: {payload['error']}")
        features = payload.get("features", [])
        rows += [{k.lower(): v for k, v in f["attributes"].items()} for f in features]
        if not payload.get("exceededTransferLimit") or not features:
            break
        offset += len(features)

    df = pd.DataFrame(rows).astype(
        {
            "study_id": "Int64",
            "actual_days": "Int64",
            "study_adt": "Int64",
            "seg_compkey": "Int64",
            "title": "string",
            "study_type": "string",
            "study_dirflow": "string",
            "o_street": "string",
            "x_street": "string",
            "dir_from_cross_street": "string",
        }
    )
    # Epoch milliseconds holding the local start time; stored as a timestamp
    df["start_date"] = pd.to_datetime(df["start_date"], unit="ms", utc=True)
    return df


def download_hourly(session: requests.Session, study_ids: list[int]) -> pd.DataFrame:
    rows = []
    for i in range(0, len(study_ids), IDS_PER_REQUEST):
        batch = ",".join(str(s) for s in study_ids[i : i + IDS_PER_REQUEST])
        resp = session.get(
            HOURLY_URL,
            params={
                "$select": ",".join(HOURLY_FIELDS),
                "$where": f"study_id in ({batch})",
                "$order": "statistic_id",
                "$limit": 50_000,
            },
            timeout=120,
        )
        resp.raise_for_status()
        rows += resp.json()
    df = pd.DataFrame(rows, columns=HOURLY_FIELDS)
    ints = {c: "Int64" for c in HOURLY_FIELDS if c != "holiday_yn"}
    # Socrata returns numbers as strings
    df = df.astype({c: "float64" for c in ints}).astype(ints).astype({"holiday_yn": "string"})
    return df


def write(df: pd.DataFrame, dataset: str, year: int) -> None:
    out = RAW_DIR / dataset / f"year={year}"
    out.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out / "data.parquet", index=False, coerce_timestamps="us")  # Spark reads ms/us, not ns


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--year", type=int, action="append", required=True, help="e.g. 2024 (repeatable)")
    args = parser.parse_args()
    with requests.Session() as session:
        for year in args.year:
            studies = download_studies(session, year)
            hourly = download_hourly(session, sorted(studies["study_id"].dropna().astype(int).unique()))
            write(studies, "sdot_traffic_studies", year)
            write(hourly, "sdot_study_hourly", year)
            print(
                f"{year}: {len(studies):,} studies, {len(hourly):,} study-days "
                f"({hourly['study_id'].nunique():,} studies with hourly counts)"
            )


if __name__ == "__main__":
    main()
