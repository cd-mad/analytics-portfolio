"""Download TMAS station locations (all states) to data/raw/tmas_stations.parquet.

Source: BTS National Transportation Atlas Database (NTAD), "Travel Monitoring
Analysis System Stations", served as a public ArcGIS feature service.

Usage:
    uv run python scripts/download_tmas_stations.py
"""

import pandas as pd
import requests

from analytics_portfolio.config import RAW_DIR

URL = (
    "https://services.arcgis.com/xOi1kZaI0eWDREZv/arcgis/rest/services/"
    "NTAD_Travel_Monitoring_Analysis_System_Stations/FeatureServer/0/query"
)
PAGE_SIZE = 2000  # the service's maxRecordCount


def main() -> None:
    rows, offset = [], 0
    with requests.Session() as session:
        while True:
            resp = session.get(
                URL,
                params={
                    "where": "1=1",
                    "outFields": "Station_Id,functional_class,state,latitude,longitude",
                    "returnGeometry": "false",
                    "orderByFields": "OBJECTID",
                    "resultOffset": offset,
                    "resultRecordCount": PAGE_SIZE,
                    "f": "json",
                },
                timeout=120,
            )
            resp.raise_for_status()
            payload = resp.json()
            if "error" in payload:
                raise RuntimeError(payload["error"])
            page = [f["attributes"] for f in payload.get("features", [])]
            rows.extend(page)
            print(f"  {len(rows):,} stations")
            if not payload.get("exceededTransferLimit") or not page:
                break
            offset += len(page)

    df = pd.DataFrame(rows).rename(columns={"Station_Id": "station_id"})
    df["station_id"] = df["station_id"].astype("string")
    out = RAW_DIR / "tmas_stations.parquet"
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out, index=False)
    print(f"Wrote {len(df):,} stations to {out}")


if __name__ == "__main__":
    main()
