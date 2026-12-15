# Traffic App: City Street Traffic (Seattle and Philadelphia)

Street-level traffic volumes for Seattle and Philadelphia from counts taken in 2023–2024,
modeled with dbt on Spark SQL (in Docker) and served in a Plotly Dash dashboard: a street
map colored by daily traffic, traffic by hour of day and by month, the busiest streets, and a
segment table, with a switch between the two cities.

```
Seattle                                          Philadelphia
SDOT Arterial Traffic Volumes (ArcGIS, per year)  PennDOT roadway traffic + roadway segments (ArcGIS)
SDOT Traffic Studies (ArcGIS)                     DVRPC traffic count locations (ArcGIS)
Traffic Count Studies by Hour Bins (open data)    DVRPC traffic-counts API (hourly, per count)
  │ download_sdot_volumes.py --year ...             │ download_philly_traffic.py --year ...
  │ download_sdot_studies.py --year ...             │
  ▼                                                 ▼
data/raw/sdot_arterial_volumes/year=YYYY/         data/raw/penndot_roadway_traffic.parquet
data/raw/sdot_traffic_studies/year=YYYY/          data/raw/penndot_roadway_segments.parquet
data/raw/sdot_study_hourly/year=YYYY/             data/raw/dvrpc_counts/year=YYYY/
                                                  data/raw/dvrpc_count_hourly/year=YYYY/
        │  docker compose run --rm dbt build   (dbt-spark: Spark runs inside dbt, in a Linux container)
        ▼
sources    raw.*                          external tables over data/raw, registered at the start of each run
macros     clean_street_name              street-name casing shared by all models
           normalize_philly_street        PennDOT/DVRPC spellings to one form ('THIRTYFOURTH ST' -> '34TH ST')
seeds      us_federal_holidays            federal holidays 2023-2024
staging    stg_sdot_*, stg_penndot_*, stg_dvrpc_*   one view per source: typed, renamed, cleaned names
intermediate
           int_segment_latest_count       Seattle: most recent count per segment across yearly layers
           int_seattle_street_segment     Seattle segments in the shared segment shape
           int_philly_street_segment      Philadelphia segments named, in the shared segment shape
           int_seattle_location_hourly    per location and count day, each vehicle counted once
           int_philly_location_hourly     same, for DVRPC counts (holidays flagged from the seed)
marts      dim_street_segment             one row per city segment: volumes, count date, geometry
           mart_street_corridors          per city, street and count year: length-weighted sums
           mart_hourly_profile            per city, location, year, weekday/weekend, hour: avg vehicles
           mart_monthly_profile           per city, location, year, month: avg daily vehicles
        │  post-hook export_parquet: each mart written to data/marts/<mart>/
        ▼
app/app.py  (Dash: city switch, street map, traffic by hour and month, busiest streets, segment table)
```

## Data

### Seattle

- **Map:** [SDOT Arterial Traffic Volumes](https://services.arcgis.com/ZOyb2t4B0UYuYNYH/arcgis/rest/services/2024_Arterial_Traffic_Volumes/FeatureServer),
  one ArcGIS feature service per year, about 1,950 arterial flow segments each, with average
  daily traffic (ADT), average weekday traffic (AWDT), and AM and PM peak-hour volumes.
- **Each yearly layer is a snapshot, not that year's counts:** it carries the most recent
  count for every segment, adjusted forward from older years where needed, plus SDOT
  estimates. `int_segment_latest_count` keeps each segment's most recent count across the
  loaded layers; `is_recent_count` marks an actual count taken in 2023–2024: 968 segments,
  284 miles of arterials.
- **Traffic by hour:** SDOT's week-long count studies (about 2,100 a year), with vehicle
  totals for every hour of every day. A two-way location is usually counted per direction
  *and* as a combined total, so the model uses the total and only sums directional studies
  where no total exists (one-way streets). As a check, a location's weekday daily total comes
  out about 5% above SDOT's published daily average, which includes weekends.

### Philadelphia

- **Map:** [PennDOT roadway traffic](https://gis.penndot.pa.gov/gis/rest/services/opendata/roadwaytraffic/MapServer),
  1,820 state-road segments in Philadelphia with PennDOT's current AADT and the date of the
  count behind it. It covers state routes only (Roosevelt Blvd, Broad St, I-95, Market St
  and the like), not city-owned streets. The traffic layer has route numbers only; street
  names come from PennDOT's roadway segments layer, joined on route and segment number.
  On divided roads each direction is its own segment with its own volume, labeled NB, SB,
  EB or WB. 477 segments (262 miles) rest on a count from 2023–2024.
- **Traffic by hour:** [DVRPC traffic counts](https://www.dvrpc.org/webmaps/trafficcounts/)
  (Delaware Valley Regional Planning Commission): about 680 automatic vehicle counts in
  Philadelphia in 2023–2024, each fetched hour by hour from DVRPC's traffic-counts API.
  Partial days are dropped. Directional counts at one spot on the same day are summed
  unless a both-direction count exists. Most counts run two weekdays, so only 48 of 624
  locations have weekend days.
- **Street names differ between sources:** PennDOT spells numbered streets out
  (`THIRTYFOURTH ST`) and abbreviates types (`AV`, `BL`, `EX`); DVRPC uses digits and
  N/S prefixes (`n 34th st`). `normalize_philly_street` brings both to one form so a street
  picked on the map finds its hourly counts. About half of the DVRPC streets are also on the
  PennDOT map; DVRPC has no 2023–2024 counts on Roosevelt Blvd or Broad St.
- **No monthly pattern, and a spring tilt:** almost every DVRPC location was counted once,
  for a day or two, and most counts were taken March–June (271 of 625 in May; 21 in July,
  August, December and January combined). The app explains this instead of drawing a monthly
  chart. The hour-of-day profiles mostly describe spring weekdays. PennDOT's map volumes are
  annual averages, so they're less affected.

### Both cities

- **Geometry:** each line piece's WGS84 coordinates are stored as JSON text (Spark has no
  geometry type) and collected per segment.
- **Holidays** are left out of the hourly profiles (SDOT flags them; for DVRPC a seed of US
  federal holidays does). Street and citywide profiles average the count locations, so each
  location counts the same.
- **Traffic by month** (Seattle) uses only location-years counted in at least 10 months
  (about 20 locations SDOT counts for a week every month). Each month is shown relative to
  that location's own average month, then averaged, so a month's level never reflects which
  places happened to be counted then. The rest of SDOT's locations are counted once.
- **Peak-hour volumes** (`am_peak_volume`, `pm_peak_volume`, Seattle only) are the number of
  vehicles in the busiest morning and evening hour, not times of day.
- **Busiest streets** are weighted by segment length, so one short, busy stretch doesn't
  stand in for a whole street.

## Project layout

| Path | What lives there |
|---|---|
| `dbt/` | dbt project: `models/` (staging, intermediate, marts, with docs, data tests and unit tests in the `.yml` files), `macros/`, `seeds/`, `profiles.yml` (Spark settings) |
| `scripts/` | `download_sdot_volumes.py`, `download_sdot_studies.py`, `download_philly_traffic.py` (extract to `data/raw`) |
| `app/` | Dash dashboard, reading `data/marts` |
| `src/traffic_app/` | Shared paths (`config.py`) |
| `Dockerfile`, `compose.yaml` | Image with Java 17, Python and the locked dependencies; services `dbt` and `app` |
| `data/raw`, `data/marts` | Local data, git-ignored |
| `notebooks/` | Exploration in JupyterLab |

## Setup

Requires [uv](https://docs.astral.sh/uv/) and [Docker Desktop](https://www.docker.com/products/docker-desktop/).
Run everything from this folder (`traffic-app/`); it has its own environment and lockfile.

```bash
cd traffic-app
uv sync

# 1. Extract: download to data/raw (runs on the host)
uv run python scripts/download_sdot_volumes.py --year 2023 --year 2024
uv run python scripts/download_sdot_studies.py --year 2023 --year 2024
uv run python scripts/download_philly_traffic.py --year 2023 --year 2024

# 2. Transform: build and test every dbt model (in Docker), exporting marts to data/marts
docker compose run --rm dbt build

# 3. Explore: the dashboard, on the host or in Docker
uv run python app/app.py                    # http://127.0.0.1:8050
docker compose up app                       # same, from the container
```

Other commands:

```bash
docker compose run --rm dbt test                     # data tests and unit tests only
docker compose run --rm dbt build -s +mart_hourly_profile   # one mart and what it depends on
docker compose run --rm dbt docs generate            # docs site in dbt/target/
uv run ruff check .      # lint
uv run ruff format .     # format
uv run jupyter lab       # notebooks
```

## Notes

- **Why Docker:** on Windows, Spark needs Hadoop's `winutils.exe` and `hadoop.dll` to write
  tables, and Apache doesn't publish Windows builds of them. dbt writes every model, so Spark
  and dbt run in a Linux container instead. Spark's catalog (a Derby Hive metastore) and its
  tables live in the `warehouse` Docker volume; `docker volume rm traffic-app_warehouse`
  resets them.
- **Marts for the app:** each mart is a Spark table, then a post-hook (`export_parquet`)
  writes it as one Parquet file to `data/marts/<mart>/`, which pandas reads as a folder.
- **Street-name macros** expand to plain nested `regexp_replace` calls, so they can be
  combined freely (`clean_street_name(normalize_philly_street('road'))`). Their regexes are
  emitted as Spark raw strings (`r'...'`).
- **pandas pinned below 3:** PySpark 4.3 doesn't fully support pandas 3 yet.
- **Map tiles** come from CARTO's free basemap service and need an internet connection.
