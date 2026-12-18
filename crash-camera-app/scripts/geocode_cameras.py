"""Look up the coordinates of each red light camera intersection with the City's AIS geocoder.

Run once after scripts/download_cameras.py. Some names in the camera table are wrong (see
SITE_FIXES): those map to a corrected site name, which is what gets geocoded. Names the
geocoder still can't match go in MANUAL (hand-checked coordinates). If any name is still
unmatched, the script lists it and exits without writing, so the seed never has gaps.

The seed has one row per camera-table name (`camera_intersection`, trimmed) and the site it
belongs to (`intersection`); several names can share one site.

Writes (committed, loaded by `dbt seed`):
    dbt/seeds/camera_intersections.csv

Usage:
    uv run python scripts/geocode_cameras.py
"""

import sys

import pandas as pd
import requests

from crash_camera_app.config import RAW_DIR, SEED_DIR

AIS_URL = "https://api.phila.gov/ais/v1/search/{query}"
# Camera-table names that are wrong -> (site name, AIS query). Checked against each camera's
# site_location: the "35th/36th/37th Street" rows are approaches at 34th St (one per direction).
SITE_FIXES: dict[str, tuple[str, str]] = {
    "35th Street @ Grays Ferry Ave": ("34th Street @ Grays Ferry Ave", "34th St and Grays Ferry Ave"),
    "36th Street @ Grays Ferry Ave": ("34th Street @ Grays Ferry Ave", "34th St and Grays Ferry Ave"),
    "37th Street @ Grays Ferry Ave": ("34th Street @ Grays Ferry Ave", "34th St and Grays Ferry Ave"),
    # its one camera is "WB Walnut St - WB @ S 58th St": an approach at 58th St
    "59th St @ Walnut St": ("58th St @ Walnut St", "58th St and Walnut St"),
    "Broad St @ Hunting Park AveOregon Ave": ("Broad St @ Hunting Park Ave", "Broad St and Hunting Park Ave"),
    "City Hall": ("City Hall (Broad St @ Penn Sq)", "Broad St and Penn Sq"),
}
# Hand-checked points for sites AIS can't match, or matches badly: site name -> (latitude, longitude, note)
MANUAL: dict[str, tuple[float, float, str]] = {
    # Cameras watch both the south (S Penn Sq) and north (N Penn Sq / JFK Blvd) sides, ~150 m apart:
    # center of City Hall, so the camera radius covers both
    "City Hall (Broad St @ Penn Sq)": (39.952370, -75.163580, "CENTER OF CITY HALL (MANUAL)"),
}
# Philadelphia's bounding box, to catch a match in the wrong place
LAT_RANGE, LON_RANGE = (39.86, 40.14), (-75.29, -74.95)


def geocode(session: requests.Session, query: str) -> dict | None:
    """AIS intersection point for a query like 'Roosevelt Blvd and Grant Ave', or None."""
    response = session.get(AIS_URL.format(query=query), timeout=30)
    if response.status_code == 404:
        return None
    response.raise_for_status()
    for feature in response.json().get("features", []):
        if feature.get("ais_feature_type") == "intersection":
            longitude, latitude = feature["geometry"]["coordinates"]
            return {"latitude": latitude, "longitude": longitude, "ais_name": feature["street_address"]}
    return None


def main() -> None:
    raw = pd.read_parquet(RAW_DIR / "red_light_cameras.parquet")["intersection"].str.strip()
    rows, unmatched = [], []
    with requests.Session() as session:
        for name in sorted(raw.unique()):
            site, query = SITE_FIXES.get(name, (name, name.replace(" @ ", " and ")))
            if site in MANUAL:
                latitude, longitude, note = MANUAL[site]
                point = {"latitude": latitude, "longitude": longitude, "ais_name": note}
            else:
                point = geocode(session, query)
            if point is None:
                unmatched.append(name)
                continue
            rows.append({"camera_intersection": name, "intersection": site, **point})
            print(
                f"{name:40} -> {site:32} {point['ais_name']} ({point['latitude']:.5f}, {point['longitude']:.5f})"
            )

    outside = [
        r["intersection"]
        for r in rows
        if not (
            LAT_RANGE[0] <= r["latitude"] <= LAT_RANGE[1] and LON_RANGE[0] <= r["longitude"] <= LON_RANGE[1]
        )
    ]
    if unmatched or outside:
        for name in unmatched:
            print(f"NO MATCH: {name}", file=sys.stderr)
        for name in outside:
            print(f"OUTSIDE PHILADELPHIA: {name}", file=sys.stderr)
        print("Add these to MANUAL and rerun; nothing written.", file=sys.stderr)
        sys.exit(1)

    out = SEED_DIR / "camera_intersections.csv"
    pd.DataFrame(rows).round({"latitude": 6, "longitude": 6}).to_csv(out, index=False)
    sites = len({r["intersection"] for r in rows})
    print(f"{len(rows)} camera-table names, {sites} sites -> {out}")


if __name__ == "__main__":
    main()
