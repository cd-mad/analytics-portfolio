"""Download an OpenStreetMap extract (.osm.pbf) from Geofabrik.

Geofabrik rebuilds its extracts daily. The file is checked against the MD5
checksum Geofabrik publishes next to it.

Writes data/raw/<region>-latest.osm.pbf.

Usage:
    uv run python scripts/download_geofabrik.py --region north-america/us/pennsylvania
"""

import argparse
import hashlib

import requests

from osm_app.config import RAW_DIR

BASE_URL = "https://download.geofabrik.de"
CHUNK = 1024 * 1024


def download(region: str) -> None:
    name = region.rsplit("/", 1)[-1]
    url = f"{BASE_URL}/{region}-latest.osm.pbf"
    out = RAW_DIR / f"{name}-latest.osm.pbf"
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    with requests.Session() as session:
        expected_md5 = session.get(f"{url}.md5", timeout=60).text.split()[0]

        md5 = hashlib.md5()
        tmp = out.with_suffix(".part")
        with session.get(url, stream=True, timeout=60) as resp:
            resp.raise_for_status()
            total = int(resp.headers.get("Content-Length", 0))
            done = 0
            with tmp.open("wb") as f:
                for chunk in resp.iter_content(CHUNK):
                    f.write(chunk)
                    md5.update(chunk)
                    done += len(chunk)
                    if total and done % (50 * CHUNK) < CHUNK:
                        print(f"  {done / CHUNK:,.0f} / {total / CHUNK:,.0f} MB")

    if md5.hexdigest() != expected_md5:
        tmp.unlink()
        raise RuntimeError(f"MD5 mismatch for {url}")
    tmp.replace(out)
    print(f"Wrote {out} ({out.stat().st_size / CHUNK:,.0f} MB, MD5 OK)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--region", default="north-america/us/pennsylvania", help="Geofabrik path without -latest.osm.pbf"
    )
    download(parser.parse_args().region)
