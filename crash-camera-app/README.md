# Crash Camera App: Philadelphia Crashes and Red Light Cameras

Crashes around Philadelphia's red light camera intersections, 2006–2025, before and after
each camera began ticketing, next to crashes at the city's other traffic signals. Public
data is downloaded to Parquet, modeled with dbt on Spark SQL (in Docker) and served in a
Plotly Dash dashboard: a map of the camera sites and their crashes, crashes per year at a
site with the date tickets began, camera sites vs. other signals, and red light running.

![The dashboard with Broad St @ Vine St selected](docs/dashboard.png)

```
City of Philadelphia (CARTO)               PennDOT statewide crash files (one zip per year)
red_light_camera_locations                 CRASH_<year>.csv + FLAGS_<year>.csv, 2006-2025
  │ download_cameras.py                      │ download_crashes.py  (Philadelphia only, county 67)
  │ geocode_cameras.py  (City AIS geocoder)  │
  ▼                                          ▼
data/raw/red_light_cameras.parquet         data/raw/penndot_crashes/year=YYYY/
dbt/seeds/camera_intersections.csv         data/raw/penndot_crash_flags/year=YYYY/
        │  docker compose run --rm dbt build   (dbt-spark: Spark runs inside dbt, in a Linux container)
        ▼
sources    raw.*                          external tables over data/raw, registered at the start of each run
seeds      camera_intersections           each camera-table name -> corrected site name and point
macros     distance_m                     haversine distance in meters
           crash_years                    one row per year of crash data
staging    stg_red_light_cameras          one row per camera approach, dates parsed
           stg_penndot_crashes            one row per crash; a 0 coordinate means not located
           stg_penndot_crash_flags        flags as booleans (red light running, interstate, ...)
intermediate
           int_camera_intersections       one row per camera site: point, cameras, first ticket date
           int_crashes                    each crash with its flags
           int_crash_nearest_camera       crashes within 100 m of a site, at the nearest site
marts      dim_camera_intersection        per site: before years, crashes nearby
           mart_camera_crashes_yearly     per site and year (zeros filled): crashes, before/after
           mart_crashes_yearly_by_group   per year: crashes at signals, camera sites vs. other signals
           mart_camera_crash_points       each matched crash's point, for the map
           mart_data_quality              per year: crashes, and how many have no coordinates
        │  post-hook export_parquet: each mart written to data/marts/<mart>/
        ▼
app/app.py  (Dash: camera site picker, map, crashes per year, trends, red light running, notes)
```

## Data

- **Red light cameras:** the City's [red light camera locations](https://opendataphilly.org/datasets/red-light-cameras/)
  (Philadelphia Parking Authority), one row per camera approach with the dates warnings and
  tickets began. It has **no coordinates**, and it ends with cameras that began ticketing in
  December 2012; newer cameras aren't in it.
- **The camera list names 27 intersections but holds 23 sites.** Three "35th/36th/37th
  Street @ Grays Ferry Ave" rows are approaches at 34th St and "59th St @ Walnut St" is an
  approach at 58th St (their `site_location` says so; the dbt test
  `camera_sites_match_camera_locations` checks every site this way), one name has a typo ("Hunting Park AveOregon Ave"), and "City Hall" is Broad St at Penn Sq.
  `scripts/geocode_cameras.py` maps each name to its site and looks the site up with the
  City's [AIS geocoder](https://github.com/CityOfPhiladelphia/ais); City Hall's point is the building's
  center, since its cameras watch both its north and south sides about 150 m apart. The
  result is the committed seed `camera_intersections.csv`, checked by eye on a map.
- **Crashes:** PennDOT's statewide crash files (`Statewide_<year>.zip`, see the
  [data dictionary](https://gis.penndot.pa.gov/gishub/crashZip/Crash_Data_Dictionary_2026.pdf)),
  2006–2025, kept to Philadelphia: about 7,000–12,000 crashes a year, 209,870 in all. Files
  before 2006 aren't published. The City's own crash tables on OpenDataPhilly were the first
  choice, but their "2007–2017" table starts in 2011, which would leave almost no years before
  the cameras.
- **Matching:** a crash counts for a site when PennDOT's point for it is within 100 m of the
  site (dbt var `camera_radius_m`), at the nearest site if two are close. Interstate crashes
  are left out: I-676 runs under Broad & Vine, and its crashes made up 251 of that site's 578
  until the INTERSTATE flag excluded them. 4,656 crashes fall within 100 m of a site.
- **Camera sites vs. other signals:** both groups count only crashes PennDOT coded at a
  traffic signal (`TCD_TYPE` 2), so mid-block crashes near a camera don't inflate one side.
  Each group is shown as an index, 100 = its own average year.

### Limits

- **Correlation, not cause.** Sites were chosen because they had many crashes, and crashes at
  such places tend to fall back toward normal on their own. Crashes also fell citywide; each
  site's summary puts its change next to the change at other signals over the same years.
- **Short before periods:** tickets began 2005–2012 and the crash data starts in 2006. The 3
  sites from 2005 have no before years; the rest have 1–6.
- **Crashes without coordinates** can't be matched: 21% in 2006 (2,514 of 11,753), under 2% a
  year from 2008 on. `mart_data_quality` has every year.
- **Fewer crashes reported after 2021:** about 7,000–9,000 a year, down from about 11,000.

## Project layout

| Path | What lives there |
|---|---|
| `dbt/` | dbt project: `models/` (staging, intermediate, marts, with docs, data tests and unit tests in the `.yml` files), `macros/`, `seeds/`, `tests/`, `profiles.yml` (Spark settings) |
| `scripts/` | `download_cameras.py`, `geocode_cameras.py`, `download_crashes.py` (extract to `data/raw` and the seed) |
| `app/` | Dash dashboard, reading `data/marts` |
| `src/crash_camera_app/` | Shared paths (`config.py`) |
| `Dockerfile`, `compose.yaml` | Image with Java 17, Python and the locked dependencies; services `dbt` and `app` |
| `data/raw`, `data/marts` | Local data, git-ignored |

## Setup

Requires [uv](https://docs.astral.sh/uv/) and [Docker Desktop](https://www.docker.com/products/docker-desktop/).
Run everything from this folder (`crash-camera-app/`); it has its own environment and lockfile.

```bash
cd crash-camera-app
uv sync

# 1. Extract: download to data/raw (runs on the host; the crash files are ~25 MB a year)
uv run python scripts/download_cameras.py
uv run python scripts/download_crashes.py             # 2006-2025; --start/--end/--force to change
# uv run python scripts/geocode_cameras.py            # only to rebuild the committed seed

# 2. Transform: build and test every dbt model (in Docker), exporting marts to data/marts
docker compose run --rm dbt build

# 3. Explore: the dashboard, on the host or in Docker
uv run python app/app.py                    # http://127.0.0.1:8050
docker compose up app                       # same, from the container
```

Other commands:

```bash
docker compose run --rm dbt test                                # data tests and unit tests only
docker compose run --rm dbt build -s +mart_camera_crashes_yearly   # one mart and what it depends on
docker compose run --rm dbt build --vars '{camera_radius_m: 150}'  # try another radius
uv run ruff check .      # lint
uv run ruff format .     # format
```

## Notes

- **Same framework as [traffic-app](../traffic-app/):** dbt-spark in session mode inside a
  Linux container (Spark can't write tables on Windows without Hadoop's native helpers),
  raw Parquet registered as external tables on each run, and marts exported as one Parquet
  file each for the app. Spark's catalog lives in the `warehouse` Docker volume;
  `docker volume rm crash-camera-app_warehouse` resets it.
- **Map tiles** come from Esri and need an internet connection. The gray canvas stops at
  tile level 16 and the street map at 19; past those Esri serves "Map data not yet
  available" images. The map style (`BASEMAP_STYLE` in `app/app.py`) tells the map where
  each stops, so it enlarges the last real tiles instead, and switches to the street map,
  turned gray, when zoomed in past the canvas.
- **pandas pinned below 3:** PySpark 4.3 doesn't fully support pandas 3 yet.
