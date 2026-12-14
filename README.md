# Analytics Portfolio: US Traffic Volume

Hourly vehicle counts from FHWA's Travel Monitoring Analysis System (TMAS), modeled
with Spark SQL over Parquet and served in a Plotly Dash dashboard. Currently covers
Georgia, January–February 2023.

```
data.transportation.gov API              BTS NTAD ArcGIS service        seeds/*.csv
  │ scripts/download_tmas.py               │ download_tmas_stations.py     state_fips, cities
  ▼                                        ▼
data/raw/tmas_volume/year=/state_cd=/    data/raw/tmas_stations.parquet
        │  scripts/build_marts.py  (Spark SQL, run in dependency order)
        ▼
sql/staging       stg_tmas_volume        typed + labeled, one row per station/direction/lane/hour
                  stg_tmas_stations      station lat/lon, state abbr -> FIPS, normalized station key
sql/intermediate  int_station_hourly     station totals per hour (lane-0 aware, no double counting)
                  int_station_daily      station totals per day + hours reported / complete-day flag
sql/marts         dim_station            one row per station: road type, location, nearest city
                  mart_hourly_profile    per station: weekday vs weekend hourly sums
                  mart_monthly_volume    per station: monthly sums on complete days
                  mart_station_coverage  per station: completeness and typical volume
        │
        ▼
app/app.py  (Dash: city / road type / area filters, station map, charts, tables)
```

## Data

- **Source:** [FHWA TMAS hourly traffic volume](https://data.transportation.gov/resource/kv7k-jsg5)
  (one dataset per year, 2015–2023; IDs are listed in `scripts/download_tmas.py`).
- **Grain:** station × direction × lane × day × hour, counted by permanent roadside counters
  and reported by state DOTs.
- **Station locations:** [BTS NTAD TMAS Stations](https://geodata.bts.gov/datasets/usdot::travel-monitoring-analysis-system-stations-table/about)
  (8,060 stations nationwide). Its IDs aren't zero-padded (`385` vs `000385`) and it uses state
  abbreviations, so both are normalized in staging. For Georgia, 209 of 222 stations are located,
  and the two sources agree on road classification for 98% of them (`dim_station.location_class_matches`).
- **Cities:** `seeds/cities.csv` gives each city a center and radius. A station belongs to the
  nearest city whose radius it falls within (40 km for Atlanta metro, 10–25 km elsewhere).
- **Completeness:** counters drop out. Averages use **complete days only** (all 24 hours
  reported), and sums are stored next to counts (`total_volume`, `station_days`), so
  averages re-aggregate correctly across filters.

## Project layout

| Path | What lives there |
|---|---|
| `src/analytics_portfolio/` | Python package: paths (`config.py`), Spark session and SQL helpers (`spark.py`) |
| `src/analytics_portfolio/models.py` | dbt-style runner: finds models, orders them by their references, writes marts |
| `sql/staging`, `sql/intermediate`, `sql/marts` | SQL models; each can refer to other models, raw views and seeds by name |
| `seeds/` | Small committed lookup CSVs (state FIPS codes, cities) |
| `scripts/` | `download_tmas.py`, `download_tmas_stations.py` (extract), `build_marts.py` (transform) |
| `app/` | Dash dashboard |
| `data/raw`, `data/marts` | Local data, git-ignored |
| `notebooks/` | Exploration in JupyterLab |
| `tests/` | pytest |

## Setup

Requires [uv](https://docs.astral.sh/uv/) and Java 17 (for Spark).

```bash
uv sync
uv run python scripts/download_tmas.py --year 2023 --state 13   # Georgia, ~month at a time, resumable
uv run python scripts/download_tmas_stations.py                 # station locations, all states
uv run python scripts/build_marts.py
uv run python app/app.py                                        # http://127.0.0.1:8050
```

More states or years: repeat `--state` (2-digit FIPS code) or change `--year`. Optionally put
`SOCRATA_APP_TOKEN` in `.env` (see `.env.example`) for higher API rate limits.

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
- **Download strategy:** one streamed CSV request per state and month. Offset paging needs a
  sort on the full national table and took minutes per 50k-row page.
- **pandas pinned below 3:** PySpark 4.3 doesn't fully support pandas 3 yet.
