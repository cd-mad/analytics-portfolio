"""Download Philadelphia's red light camera list (Philadelphia Parking Authority, via the City's CARTO API).

One row per camera approach: site id, intersection name, the approach it watches, the
dates warnings and tickets (citations) began, and the sensor type. The table has no
coordinates; scripts/geocode_cameras.py looks the intersections up once.

Writes:
    data/raw/red_light_cameras.parquet

Usage:
    uv run python scripts/download_cameras.py
"""

import pandas as pd
import requests

from crash_camera_app.config import RAW_DIR

CARTO_URL = "https://phl.carto.com/api/v2/sql"
QUERY = "SELECT * FROM red_light_camera_locations ORDER BY site_id"
DROP = ["cartodb_id", "the_geom", "the_geom_webmercator"]


def main() -> None:
    response = requests.get(CARTO_URL, params={"q": QUERY, "format": "json"}, timeout=60)
    response.raise_for_status()
    cameras = pd.DataFrame(response.json()["rows"]).drop(columns=DROP, errors="ignore")
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    cameras.to_parquet(RAW_DIR / "red_light_cameras.parquet", index=False)
    print(f"{len(cameras)} cameras at {cameras['intersection'].nunique()} intersections")


if __name__ == "__main__":
    main()
