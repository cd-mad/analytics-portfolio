"""Convert a Geofabrik .osm.pbf extract to GeoParquet with QuackOSM.

QuackOSM builds full geometries (points, lines, polygons) for nodes, ways and
relations. With no tag filter every tagged feature is kept, with all its tags in
a `tags` MAP column; untagged nodes (pieces of ways) are dropped.

Writes data/raw/<name>.parquet. Intermediate files go to data/cache/.

Usage:
    uv run python scripts/convert_pbf.py --pbf data/raw/pennsylvania-latest.osm.pbf
    uv run python scripts/convert_pbf.py --pbf ... --tags '{"highway": true}' --out pa_highways
"""

import argparse
import json
import time
from pathlib import Path

import quackosm

from osm_app.config import CACHE_DIR, RAW_DIR


def convert(pbf: Path, out_name: str | None, tags: dict | None) -> None:
    name = out_name or pbf.name.removesuffix(".osm.pbf").removesuffix("-latest")
    out = RAW_DIR / f"{name}.parquet"
    start = time.perf_counter()
    quackosm.convert_pbf_to_parquet(
        pbf,
        tags_filter=tags,
        result_file_path=out,
        explode_tags=False,
        working_directory=CACHE_DIR,
        verbosity_mode="verbose",
    )
    minutes = (time.perf_counter() - start) / 60
    print(f"Wrote {out} ({out.stat().st_size / 2**20:,.0f} MB) in {minutes:.1f} min")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--pbf", type=Path, default=RAW_DIR / "pennsylvania-latest.osm.pbf")
    parser.add_argument("--out", help="Output name without .parquet (default: from the PBF name)")
    parser.add_argument(
        "--tags", type=json.loads, help="QuackOSM tags filter as JSON, e.g. '{\"highway\": true}'"
    )
    args = parser.parse_args()
    convert(args.pbf, args.out, args.tags)
