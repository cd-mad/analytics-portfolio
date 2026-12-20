# osm-app

OpenStreetMap data for Pennsylvania: a Geofabrik extract converted to GeoParquet with
[QuackOSM](https://github.com/kraina-ai/quackosm), with an HTML preview of what's in it.

## Pipeline

```bash
uv sync
uv run python scripts/download_geofabrik.py   # data/raw/pennsylvania-latest.osm.pbf (~340 MB, MD5 checked)
uv run python scripts/convert_pbf.py          # data/raw/pennsylvania.parquet (~680 MB, ~2 min)
uv run python scripts/build_preview.py        # data/preview/pennsylvania.html
```

On Windows, set `PYTHONUTF8=1` first (`export PYTHONUTF8=1` in Git Bash). QuackOSM's progress
output and DuckDB's tables use characters the default console encoding can't print.

Other regions: `download_geofabrik.py --region north-america/us/new-jersey`. To keep only some
features, pass a QuackOSM tag filter: `convert_pbf.py --tags '{"highway": true}' --out pa_highways`.

## Data

`pennsylvania.parquet` has one row per tagged OSM feature (about 5.9 million):

| Column | Type | Notes |
|---|---|---|
| `feature_id` | string | `node/123`, `way/456` or `relation/789`; append it to `https://www.openstreetmap.org/` |
| `tags` | map&lt;string, string&gt; | every OSM tag on the feature |
| `geometry` | geometry (WGS84) | points for nodes; lines or polygons for ways; (multi)polygons or lines for relations |

Untagged nodes (corner points of ways) are left out; their positions live in the way geometries.

The preview page shows counts by element and geometry type, a map of 4,000 random features, the most
common tag keys and their top values, and 50 sample rows. Open it in a browser; the map loads Leaflet
and Esri basemap tiles from the internet.

## License

OSM data is © OpenStreetMap contributors, under the
[Open Database License](https://www.openstreetmap.org/copyright). Show that attribution wherever the
data appears. A database derived from it that's published must also be ODbL.
