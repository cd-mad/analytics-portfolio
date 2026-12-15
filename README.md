# Analytics Portfolio: Seattle Street Traffic

Street-level traffic volumes for Seattle's arterials, from Seattle Department of
Transportation (SDOT) counts taken in 2023–2024. Modeled with Spark SQL over Parquet
and served in a Plotly Dash dashboard with a street map.

```
SDOT Arterial Traffic Volumes (ArcGIS, one service per year)
SDOT Traffic Studies (ArcGIS) + Traffic Count Studies by Hour Bins (Seattle open data)
        │  scripts/download_sdot_volumes.py --year 2023 --year 2024
        │  scripts/download_sdot_studies.py --year 2023 --year 2024
        ▼
data/raw/sdot_arterial_volumes/year=YYYY/   one row per street line piece
data/raw/sdot_traffic_studies/year=YYYY/    one row per count study
data/raw/sdot_study_hourly/year=YYYY/       one row per study and day: 24 hourly totals
        │  scripts/build_marts.py  (Spark SQL, models run in dependency order)
        ▼
sql/functions     clean_street_name           shared street-name formatting (like a dbt macro)
sql/staging       stg_sdot_arterial_volumes   typed, cleaned street names, count vs estimate
                  stg_sdot_traffic_studies    study location, direction, start date
                  stg_sdot_study_hourly       hourly columns unpivoted to (hour, vehicles)
sql/intermediate  int_segment_latest_count    most recent count per segment across yearly layers
                  int_location_hourly         per location and count day, each vehicle counted once
sql/marts         dim_street_segment          one row per segment: volumes, count date, geometry
                  mart_street_corridors       per street and count year: length-weighted sums
                  mart_hourly_profile         per location, year, weekday/weekend, hour: avg vehicles
        │
        ▼
app/app.py  (Dash: street map, traffic by hour, busiest streets, segment table)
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
- **Traffic by hour** comes from SDOT's week-long count studies (about 2,100 a year), each with
  vehicle totals for every hour of every day. A two-way location is usually counted per
  direction *and* as a combined total, so `int_location_hourly` uses the total study and only
  sums directional studies where no total exists (one-way streets). Holidays are left out.
  Street and citywide profiles average the count locations, so each location counts the same.
  As a check, a location's weekday daily total comes out about 5% above SDOT's published
  daily average, which includes weekends.
- **Peak-hour volumes** on the map (`am_peak_volume`, `pm_peak_volume`) are the number of
  vehicles in the busiest morning and evening hour, not times of day.
- **Busiest streets** are weighted by segment length, so one short, busy stretch doesn't
  stand in for a whole street.

## Project layout

| Path | What lives there |
|---|---|
| `src/analytics_portfolio/` | Python package: paths (`config.py`), Spark session and SQL helpers (`spark.py`), dbt-style model runner (`models.py`) |
| `sql/staging`, `sql/intermediate`, `sql/marts` | SQL models; each can refer to other models, raw views and seeds by name |
| `sql/functions` | Reusable SQL functions, registered before the models run |
| `seeds/` | Small committed lookup CSVs (none needed yet) |
| `scripts/` | `download_sdot_volumes.py`, `download_sdot_studies.py` (extract), `build_marts.py` (transform) |
| `app/` | Dash dashboard |
| `data/raw`, `data/marts` | Local data, git-ignored |
| `notebooks/` | Exploration in JupyterLab |
| `tests/` | pytest |

## Setup

Requires [uv](https://docs.astral.sh/uv/) and Java 17 (for Spark).

```bash
uv sync
uv run python scripts/download_sdot_volumes.py --year 2023 --year 2024
uv run python scripts/download_sdot_studies.py --year 2023 --year 2024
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
