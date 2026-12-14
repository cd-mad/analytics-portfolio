# Analytics Portfolio: Seattle Street Traffic

Street-level traffic volumes for Seattle's arterials, from Seattle Department of
Transportation (SDOT) counts taken in 2023–2024. Modeled with Spark SQL over Parquet
and served in a Plotly Dash dashboard with a street map.

```
SDOT ArcGIS feature services (one per year)
        │  scripts/download_sdot_volumes.py --year 2023 --year 2024
        ▼
data/raw/sdot_arterial_volumes/year=2023|2024/data.parquet      (one row per line piece)
        │  scripts/build_marts.py  (Spark SQL, models run in dependency order)
        ▼
sql/staging       stg_sdot_arterial_volumes   typed, cleaned street names, count vs estimate
sql/intermediate  int_segment_latest_count    most recent count per segment across yearly layers
sql/marts         dim_street_segment          one row per segment: volumes, count date, geometry
                  mart_street_corridors       per street and count year: length-weighted sums
        │
        ▼
app/app.py  (Dash: street map, busiest streets, segment table)
```

## Data

- **Source:** [SDOT Arterial Traffic Volumes](https://services.arcgis.com/ZOyb2t4B0UYuYNYH/arcgis/rest/services/2024_Arterial_Traffic_Volumes/FeatureServer),
  one ArcGIS feature service per year, about 1,950 arterial flow segments each.
- **Measures per segment:** average daily traffic (ADT), average weekday traffic (AWDT), and
  AM and PM peak-hour volumes.
- **Each yearly layer is a snapshot, not that year's counts:** it carries the most recent
  count for every segment, adjusted forward from older years where needed, plus SDOT
  estimates. In the 2024 layer, about half of the segments were counted in 2023–2024.
  `int_segment_latest_count` keeps each segment's most recent count across the loaded layers,
  and `dim_street_segment.is_recent_count` marks the dashboard's scope: an actual count
  taken in 2023–2024. That's 968 segments, or 284 miles of arterials.
- **Geometry:** a segment can have several line pieces. Each piece's WGS84 coordinates are
  stored as JSON text (Spark has no geometry type) and collected per segment.
- **Busiest streets** are weighted by segment length, so one short, busy stretch doesn't
  stand in for a whole street.

## Project layout

| Path | What lives there |
|---|---|
| `src/analytics_portfolio/` | Python package: paths (`config.py`), Spark session and SQL helpers (`spark.py`), dbt-style model runner (`models.py`) |
| `sql/staging`, `sql/intermediate`, `sql/marts` | SQL models; each can refer to other models, raw views and seeds by name |
| `seeds/` | Small committed lookup CSVs (none needed yet) |
| `scripts/` | `download_sdot_volumes.py` (extract), `build_marts.py` (transform) |
| `app/` | Dash dashboard |
| `data/raw`, `data/marts` | Local data, git-ignored |
| `notebooks/` | Exploration in JupyterLab |
| `tests/` | pytest |

## Setup

Requires [uv](https://docs.astral.sh/uv/) and Java 17 (for Spark).

```bash
uv sync
uv run python scripts/download_sdot_volumes.py --year 2023 --year 2024
uv run python scripts/build_marts.py
uv run python app/app.py                    # http://127.0.0.1:8050
```

Other commands:

```bash
uv run pytest            # tests
uv run ruff check .      # lint
uv run ruff format .     # format
uv run jupyter lab       # notebooks
```

## Notes

- **Spark on Windows without Hadoop binaries:** Spark can open a single file on Windows, but
  listing a folder, creating its catalog folder, or calling `df.write` needs Hadoop's
  `winutils.exe` and `hadoop.dll`. To avoid them, `read_parquet()` lists files in Python and
  passes them with `basePath` set (so partition columns are still discovered), `get_spark()`
  pre-creates `spark-warehouse/`, and marts are written through pandas/pyarrow.
- **pandas pinned below 3:** PySpark 4.3 doesn't fully support pandas 3 yet.
- **Map tiles** come from CARTO's free basemap service and need an internet connection.
