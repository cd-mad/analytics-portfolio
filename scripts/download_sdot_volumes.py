"""Download SDOT Arterial Traffic Volumes (Seattle) for one or more years.

Each year is a separate ArcGIS feature service published by Seattle DOT. A
year's layer is a snapshot of the *latest available count* for every arterial
flow segment, so it mixes counts from that year with older (normalized) counts
and estimates; sql/ models pick the most recent count per segment.

Writes data/raw/sdot_arterial_volumes/year=<YYYY>/data.parquet, one row per
line piece (a flow segment can have several), with its WGS84 coordinates
stored as a JSON string in `paths_json`.

Usage:
    uv run python scripts/download_sdot_volumes.py --year 2023 --year 2024
"""

import argparse
import json

import pandas as pd
import requests

from analytics_portfolio.config import RAW_DIR

SERVICE_URL = "https://services.arcgis.com/ZOyb2t4B0UYuYNYH/arcgis/rest/services/{year}_Arterial_Traffic_Volumes/FeatureServer"
FIELDS = [
    "FID",
    "FLOWSEGID",
    "COMPKEY",
    "STNAME_ORD",
    "DOWNTOWN",
    "START_DATE",
    "ADT",
    "AWDT",
    "AMPK",
    "PMPK",
    "DATAQUALIT",
    "Shape__Length",
]
OUT_DIR = RAW_DIR / "sdot_arterial_volumes"


def layer_url(session: requests.Session, year: int) -> str:
    """Services don't all use layer 0 (2023's is 3), so look it up."""
    service = SERVICE_URL.format(year=year)
    meta = session.get(service, params={"f": "json"}, timeout=60).json()
    if "error" in meta:
        raise RuntimeError(f"{year}: {meta['error']}")
    (layer,) = meta["layers"]
    return f"{service}/{layer['id']}"


def download_year(session: requests.Session, year: int) -> int:
    url = layer_url(session, year) + "/query"
    rows, offset = [], 0
    while True:
        payload = session.get(
            url,
            params={
                "where": "1=1",
                "outFields": ",".join(FIELDS),
                "outSR": 4326,  # WGS84 lat/lon; the source is WA state plane (feet)
                "orderByFields": "FID",
                "resultOffset": offset,
                "resultRecordCount": 2000,
                "f": "json",
            },
            timeout=120,
        ).json()
        if "error" in payload:
            raise RuntimeError(f"{year}: {payload['error']}")
        features = payload.get("features", [])
        for f in features:
            row = {k.lower(): v for k, v in f["attributes"].items()}
            row["paths_json"] = json.dumps(f["geometry"]["paths"]) if f.get("geometry") else None
            rows.append(row)
        if not payload.get("exceededTransferLimit") or not features:
            break
        offset += len(features)

    df = pd.DataFrame(rows).rename(columns={"shape__length": "length_ft"})
    df = df.astype(
        {
            "fid": "Int64",
            "flowsegid": "Int64",
            "adt": "Int64",
            "awdt": "Int64",
            "ampk": "Int64",
            "pmpk": "Int64",
            "length_ft": "float64",
            "compkey": "string",
            "stname_ord": "string",
            "downtown": "string",
            "dataqualit": "string",
            "paths_json": "string",
        }
    )
    # ArcGIS returns dates as epoch milliseconds (UTC); store a real timestamp
    df["start_date"] = pd.to_datetime(df["start_date"], unit="ms", utc=True)
    out = OUT_DIR / f"year={year}"
    out.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out / "data.parquet", index=False, coerce_timestamps="us")  # Spark reads ms/us, not ns
    return len(df)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--year", type=int, action="append", required=True, help="e.g. 2024 (repeatable)")
    args = parser.parse_args()
    with requests.Session() as session:
        for year in args.year:
            print(f"{year}: {download_year(session, year):,} line pieces")


if __name__ == "__main__":
    main()
