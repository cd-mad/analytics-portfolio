"""Download Philadelphia traffic volumes: PennDOT road segments and DVRPC hourly counts.

Three sources:
- PennDOT roadway traffic (ArcGIS): state-road segments in Philadelphia County
  (county code 67) with current AADT, count date and geometry. A current
  snapshot, not per year. On divided roads each direction is its own segment.
- PennDOT roadway segments (ArcGIS): street names for those segments, joined on
  county, route and segment number (the traffic layer has route numbers only).
- DVRPC traffic counts (Delaware Valley Regional Planning Commission): vehicle
  count locations (ArcGIS), and each count's hour-by-hour volumes from DVRPC's
  traffic-counts API, one request per count.

Writes:
    data/raw/penndot_roadway_traffic.parquet
    data/raw/penndot_roadway_segments.parquet
    data/raw/dvrpc_counts/year=<YYYY>/data.parquet
    data/raw/dvrpc_count_hourly/year=<YYYY>/data.parquet

Usage:
    uv run python scripts/download_philly_traffic.py --year 2023 --year 2024
"""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import requests

from analytics_portfolio.config import RAW_DIR

PENNDOT = "https://gis.penndot.pa.gov/gis/rest/services/opendata"
TRAFFIC_URL = f"{PENNDOT}/roadwaytraffic/MapServer/0/query"
SEGMENTS_URL = f"{PENNDOT}/roadwaysegments/MapServer/0/query"
PHILADELPHIA = "67"  # PennDOT county code
DVRPC_COUNTS_URL = (
    "https://arcgis.dvrpc.org/portal/rest/services/transportation/trafficcounts/FeatureServer/0/query"
)
DVRPC_HOURLY_URL = "https://cloud.dvrpc.org/api/traffic-counts/v2/volume/hourly/{record}"
# Automatic vehicle counts that come with hourly volumes. Manual class and
# turning-movement counts last only a few hours; bike and pedestrian counts are out of scope.
VEHICLE_COUNT_TYPES = ("15 min Volume", "Class")
TRAFFIC_FIELDS = [
    "RMSTRAFFIC_LRS_KEY",
    "ST_RT_NO",
    "SEG_BGN",
    "SEG_END",
    "SIDE_IND",
    "DIR_IND",
    "CUR_AADT",
    "VOL_CNT_DATE",
    "TYPE_OF_CNT",
    "SEG_LNGTH_FEET",
]
COUNT_FIELDS = ["recordnum", "setdate", "setyear", "road", "cntdir", "fromlmt", "tolmt", "type", "volume"]


def arcgis_query(session: requests.Session, url: str, params: dict) -> list[dict]:
    """All features of a query, paging past the server's record limit."""
    features, offset = [], 0
    while True:
        payload = session.get(url, params={**params, "resultOffset": offset, "f": "json"}, timeout=120).json()
        if "error" in payload:
            raise RuntimeError(f"{url}: {payload['error']}")
        page = payload.get("features", [])
        features += page
        if not payload.get("exceededTransferLimit") or not page:
            return features
        offset += len(page)


def download_penndot(session: requests.Session) -> None:
    traffic = arcgis_query(
        session,
        TRAFFIC_URL,
        {
            "where": f"CTY_CODE = '{PHILADELPHIA}'",
            "outFields": ",".join(TRAFFIC_FIELDS),
            "outSR": 4326,
            "orderByFields": "OBJECTID",
        },
    )
    rows = []
    for f in traffic:
        row = {k.lower(): v for k, v in f["attributes"].items()}
        row["paths_json"] = json.dumps(f["geometry"]["paths"]) if f.get("geometry") else None
        rows.append(row)
    df = pd.DataFrame(rows).astype({"cur_aadt": "Int64", "seg_lngth_feet": "float64"})
    df.to_parquet(RAW_DIR / "penndot_roadway_traffic.parquet", index=False)

    names = arcgis_query(
        session,
        SEGMENTS_URL,
        {
            "where": f"CTY_CODE = '{PHILADELPHIA}'",
            "outFields": "ST_RT_NO,SEG_NO,STREET_NAME",
            "returnGeometry": "false",
            "orderByFields": "OBJECTID",
        },
    )
    names_df = pd.DataFrame([{k.lower(): v for k, v in f["attributes"].items()} for f in names])
    names_df.to_parquet(RAW_DIR / "penndot_roadway_segments.parquet", index=False)
    print(f"PennDOT: {len(df):,} traffic segments, {len(names_df):,} named road segments")


def download_dvrpc_year(session: requests.Session, year: int) -> None:
    types = ", ".join(f"'{t}'" for t in VEHICLE_COUNT_TYPES)
    features = arcgis_query(
        session,
        DVRPC_COUNTS_URL,
        {
            "where": f"co_name LIKE 'Philadelphia%' AND setyear = {year} AND type IN ({types})",
            "outFields": ",".join(COUNT_FIELDS),
            "orderByFields": "recordnum",
        },
    )
    counts = pd.DataFrame(
        [{**f["attributes"], "lon": f["geometry"]["x"], "lat": f["geometry"]["y"]} for f in features]
    )
    counts = counts.astype({"recordnum": "int64", "setyear": "int64", "volume": "Int64"})
    counts["setdate"] = pd.to_datetime(counts["setdate"], unit="ms", utc=True)

    def hourly(record: int) -> list[dict]:
        resp = session.get(DVRPC_HOURLY_URL.format(record=record), timeout=60)
        if resp.status_code == 404:
            return []
        resp.raise_for_status()
        body = resp.json()
        skip = set(body.get("suppressed_dates") or [])  # partial or faulty days
        return [
            {"recordnum": record, "hour_start": ts, "vehicles": v}
            for ts, v in (body.get("counts") or {}).items()
            if ts[:10] not in skip
        ]

    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = [r for batch in pool.map(hourly, counts["recordnum"]) for r in batch]
    hours = pd.DataFrame(rows, columns=["recordnum", "hour_start", "vehicles"]).astype(
        {"recordnum": "int64", "vehicles": "Int64"}
    )
    # Local clock times with no zone; stored as naive timestamps read as-is in UTC Spark
    hours["hour_start"] = pd.to_datetime(hours["hour_start"])

    for name, df in (("dvrpc_counts", counts), ("dvrpc_count_hourly", hours)):
        out = RAW_DIR / name / f"year={year}"
        out.mkdir(parents=True, exist_ok=True)
        df.to_parquet(out / "data.parquet", index=False, coerce_timestamps="us")
    print(
        f"DVRPC {year}: {len(counts):,} counts, {hours['recordnum'].nunique():,} with hourly data, "
        f"{len(hours):,} hours"
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--year", type=int, action="append", required=True, help="e.g. 2024 (repeatable)")
    args = parser.parse_args()
    with requests.Session() as session:
        download_penndot(session)
        for year in args.year:
            download_dvrpc_year(session, year)


if __name__ == "__main__":
    main()
