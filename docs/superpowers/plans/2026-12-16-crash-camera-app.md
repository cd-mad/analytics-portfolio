# crash-camera-app Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Dash app that shows Philadelphia crashes (PennDOT 2006–2025) around the 27 red light camera intersections, before and after each camera's ticket start, next to signalized intersections without cameras.

**Architecture:** Copy of the traffic-app framework: host download scripts (uv) write Parquet to `data/raw/`; a dbt-spark project (session method, in Docker) builds staging views → intermediate views → mart tables exported to `data/marts/<mart>/`; `app/app.py` (Dash 4 + dbc + Plotly) reads the marts.

**Tech Stack:** Python 3.12, uv, pandas, pyarrow, requests, dbt-core + dbt-spark[session] 1.11, PySpark 4, Docker Compose, Dash 4, dash-bootstrap-components, Plotly.

**Spec:** `docs/superpowers/specs/2026-12-16-crash-camera-app-design.md`

**Reference implementation:** `traffic-app/` — copy files from it and adapt; don't rebuild from scratch.

## Global Constraints

- Project folder `crash-camera-app/`, Python package `crash_camera_app`, dbt project and profile `crash_camera`, Docker image `crash-camera-app`.
- SQL: one column per line with leading commas (`, column`), in every model, macro and test.
- Timestamps written to Parquet as microseconds (`coerce_timestamps="us"`); Spark rejects nanoseconds.
- Camera radius is a single dbt var `camera_radius_m: 100` in `dbt_project.yml`; no literal 100 in models.
- Philadelphia = `COUNTY = 67`; a traffic signal = `TCD_TYPE = 2`; crash years 2006–2025.
- Palette: camera sites `#257de0`, second series `#f47230`, context/comparison gray `#b4b4b4`. Every chart has a table view and hover text.
- Numbers labeled in plain units ("crashes", "crashes a year"); data limits stated in text, not hidden in charts.
- Tests are dbt unit tests (given/expect) and generic data tests. No pytest.
- Git: commit as `cd-mad <134568748+cd-mad@users.noreply.github.com>`, commit by path, never push without asking. Leave the untracked `concert-app/` alone.

## Review Focus

1. **Crashes without coordinates** (21% of 2006, under 1% from 2010): left out of distance matching but counted in `mart_data_quality`; the app says how many per year. Test in Task 3 (`nearest_camera_skips_missing_coordinates`) and Task 4 (`data_quality_counts_missing_coordinates`).
2. **A camera intersection with no crashes in a year**: must show 0, not a missing year. Task 4 test `camera_yearly_fills_zero_years`.
3. **A crash within 100 m of two camera intersections** (e.g. neighboring Roosevelt Blvd sites): counted once, at the nearest. Task 3 test `nearest_camera_picks_closest_site`.
4. **Sites that started tickets in 2005** have no before years: every year is labeled `after`, and the app says "no years before the camera in this data" instead of drawing an empty before period. Task 4 test `camera_yearly_labels_periods`.
5. **An intersection name the geocoder can't match**: the geocode script exits non-zero and lists the unmatched names; it never writes a seed with missing rows. Task 1 Step 4 check.

---

### Task 1: Project scaffold, camera data and camera intersections

**Files:**
- Create: `crash-camera-app/` with `pyproject.toml`, `uv.lock`, `Dockerfile`, `compose.yaml`, `.gitignore`, `README.md` (stub), `src/crash_camera_app/__init__.py`, `src/crash_camera_app/config.py` — copied from `traffic-app/`, renamed per Global Constraints. Drop traffic-app-only deps nothing uses (keep `python-dotenv` only if used).
- Create: `crash-camera-app/dbt/dbt_project.yml`, `dbt/profiles.yml`, `dbt/macros/register_raw_sources.sql`, `dbt/macros/export_parquet.sql` — copied; project/profile names changed; `vars: {camera_radius_m: 100, first_crash_year: 2006, last_crash_year: 2025}`.
- Create: `crash-camera-app/scripts/download_cameras.py`, `crash-camera-app/scripts/geocode_cameras.py`
- Create: `crash-camera-app/dbt/seeds/camera_intersections.csv`, `dbt/seeds/_seeds.yml`
- Create: `crash-camera-app/dbt/models/staging/_sources.yml`, `_staging.yml`, `stg_red_light_cameras.sql`
- Create: `crash-camera-app/dbt/models/intermediate/_intermediate.yml`, `int_camera_intersections.sql`
- Create: `crash-camera-app/data/raw/.gitkeep`, `data/marts/.gitkeep`

**Interfaces:**
- Produces: `data/raw/red_light_cameras.parquet` — all CARTO columns except geometry, as strings/ints as served (`site_id`, `intersection`, `site_location`, `warnings`, `citations`, `number_of_approaches`, `sensor_type`).
- Produces: seed `camera_intersections` — `intersection` (string, exactly as in the camera table), `latitude` double, `longitude` double, `ais_name` string.
- Produces: `stg_red_light_cameras` — `site_id`, `intersection`, `site_location`, `warning_start_date` date, `ticket_start_date` date, `number_of_approaches` int, `sensor_type`.
- Produces: `int_camera_intersections` — one row per intersection: `intersection`, `latitude`, `longitude`, `camera_count` int, `first_warning_date` date, `first_ticket_date` date (min over its cameras), `ticket_start_year` int.

- [ ] **Step 1: Copy the framework files and rename**

Copy the files listed above from `traffic-app/`. Run `uv sync` in `crash-camera-app/`; expected: resolves with no errors. `docker compose build`; expected: image `crash-camera-app` built.

- [ ] **Step 2: Write `download_cameras.py`**

`main() -> None`: GET `https://phl.carto.com/api/v2/sql?q=SELECT * FROM red_light_camera_locations&format=json`, drop `cartodb_id`, `the_geom`, `the_geom_webmercator`, write `RAW_DIR / "red_light_cameras.parquet"`. Run it; expected: prints `108 cameras at 27 intersections`.

- [ ] **Step 3: Write `geocode_cameras.py`**

`geocode(session, intersection: str) -> dict | None`: query AIS with the name's `" @ "` replaced by `" and "`; return `{latitude, longitude, ais_name}` from the first feature's point geometry when `ais_feature_type == "intersection"`, else `None`. `main()`: geocode each distinct intersection from the raw camera Parquet; a `MANUAL` dict at the top of the script holds hand-checked overrides keyed by camera-table name; if any name is still unmatched, print them and `sys.exit(1)` without writing; otherwise write `dbt/seeds/camera_intersections.csv` sorted by `intersection`.

- [ ] **Step 4: Run the geocoder and check the result**

Run: `uv run python scripts/geocode_cameras.py`. Expected: 27 rows written, every point inside Philadelphia's bounding box (lat 39.86–40.14, lon −75.29 to −74.95). For any unmatched name, look up the intersection, add it to `MANUAL`, rerun. Check the points by eye: write a throwaway Plotly scatter_map to the scratchpad and screenshot it with headless Chrome; every marker sits on the named crossing.

- [ ] **Step 5: Write the unit test for `int_camera_intersections`**

In `_intermediate.yml`:

```yaml
unit_tests:
  - name: camera_intersections_use_earliest_dates
    model: int_camera_intersections
    given:
      - input: ref('stg_red_light_cameras')
        rows:
          - {site_id: A1, intersection: "A St @ B St", warning_start_date: "2007-01-01", ticket_start_date: "2007-03-01"}
          - {site_id: A2, intersection: "A St @ B St", warning_start_date: "2009-05-01", ticket_start_date: "2009-07-01"}
      - input: ref('camera_intersections')
        rows:
          - {intersection: "A St @ B St", latitude: 40.0, longitude: -75.1, ais_name: "A ST & B ST"}
    expect:
      rows:
        - {intersection: "A St @ B St", camera_count: 2, first_warning_date: "2007-01-01", first_ticket_date: "2007-03-01", ticket_start_year: 2007}
```

Also in `_staging.yml`: a unit test `cameras_parse_dates` giving raw `warnings: "02/23/2005 12:00:00 AM"`, `citations: "06/23/2005 12:00:00 AM"` and expecting `warning_start_date: 2005-02-23`, `ticket_start_date: 2005-06-23`. Data tests: `site_id` unique + not_null; `intersection` in `int_camera_intersections` unique + not_null + `relationships` to the seed.

- [ ] **Step 6: Run to see them fail**

Run: `docker compose run --rm dbt build --select +int_camera_intersections`. Expected: FAIL (models missing).

- [ ] **Step 7: Write `_sources.yml` (source `raw.red_light_cameras`, `meta: {path: red_light_cameras.parquet, partitioned: false}`), `stg_red_light_cameras.sql` (dates via `to_date(warnings, 'MM/dd/yyyy hh:mm:ss a')`), `int_camera_intersections.sql`**

- [ ] **Step 8: Run to see them pass**

Run: `docker compose run --rm dbt build --select +int_camera_intersections`. Expected: all PASS; `int_camera_intersections` has 27 rows.

- [ ] **Step 9: Commit**

```bash
git add -- crash-camera-app
git commit -m "Add crash-camera-app scaffold, red light camera data and geocoded intersections" -- crash-camera-app
```
(`data/raw/*` is git-ignored; the seed CSV is committed.)

---

### Task 2: PennDOT crash download and staging

**Files:**
- Create: `crash-camera-app/scripts/download_crashes.py`
- Modify: `dbt/models/staging/_sources.yml`, `_staging.yml`
- Create: `dbt/models/staging/stg_penndot_crashes.sql`, `stg_penndot_crash_flags.sql`
- Create: `dbt/models/intermediate/int_crashes.sql`

**Interfaces:**
- Produces: `data/raw/penndot_crashes/year=YYYY/data.parquet` — CRASH columns `CRN`, `CRASH_YEAR`, `CRASH_MONTH`, `DEC_LATITUDE`, `DEC_LONGITUDE`, `TCD_TYPE`, `INTERSECT_TYPE`, `COLLISION_TYPE`, `FATAL_COUNT`, `INJURY_COUNT`, `MAX_SEVERITY_LEVEL`, lowercased, rows with `COUNTY == 67` only.
- Produces: `data/raw/penndot_crash_flags/year=YYYY/data.parquet` — `crn`, `running_red_lt`, `signalized_int`, `angle_crash`, `intersection`, `fatal_or_susp_serious_inj`, only CRNs present in the Philadelphia crash rows.
- Produces: `int_crashes` — one row per crash: `crn`, `crash_year` int, `crash_month` int, `latitude` double (null if missing), `longitude` double, `is_traffic_signal` boolean (`tcd_type = 2`), `is_running_red_light`, `is_angle_crash`, `is_signalized_intersection`, `is_fatal_or_serious_injury` booleans (false when no flags row), `has_coordinates` boolean.

- [ ] **Step 1: Write `download_crashes.py`**

`download_year(session, year: int) -> tuple[pd.DataFrame, pd.DataFrame]`: GET `https://gis.penndot.pa.gov/gishub/crashZip/Statewide/Statewide_{year}.zip` into memory, read `CRASH_{year}.csv` and `FLAGS_{year}.csv` with `encoding="latin1"`, `low_memory=False`, `usecols` per Interfaces; filter as above. `main()` takes `--start 2006 --end 2025` (defaults), skips years whose two output files already exist unless `--force`, prints per year `year, crashes, without coordinates, red light running`. Run it; expected: 20 years, 2006 ≈ 11,753 crashes with ≈ 2,514 without coordinates; 2025 ≈ 7,014.

- [ ] **Step 2: Write unit test `crashes_join_flags`** in `_intermediate.yml`

Given `stg_penndot_crashes` rows `{crn: 1, crash_year: 2010, latitude: 40.0, longitude: -75.1, tcd_type: 2}` and `{crn: 2, crash_year: 2010, latitude: null, longitude: null, tcd_type: 0}`, and `stg_penndot_crash_flags` row `{crn: 1, crash_year: 2010, is_running_red_light: true, is_angle_crash: true, is_signalized_intersection: true, is_fatal_or_serious_injury: false}`. Expect crn 1: `is_traffic_signal: true, is_running_red_light: true, has_coordinates: true`; crn 2: `is_traffic_signal: false, is_running_red_light: false, has_coordinates: false`.

Data tests: `crn` unique + not_null on `int_crashes`; and a singular test `tests/crash_years_in_range.sql` returning rows outside `var('first_crash_year')`–`var('last_crash_year')`.

- [ ] **Step 3: Run, expect FAIL** — `docker compose run --rm dbt build --select +int_crashes`.

- [ ] **Step 4: Write the sources (both `partitioned: true`), the two staging models (cast flags `= 1` to boolean; treat a `0` coordinate as null), and `int_crashes` (left join flags on `crn` and `crash_year`)**

- [ ] **Step 5: Run, expect PASS**, and check `select crash_year, count(*) from int_crashes group by 1` matches the download script's per-year printout.

- [ ] **Step 6: Commit** — `git commit -m "Download PennDOT crashes for Philadelphia, 2006-2025, and stage them" -- crash-camera-app`

---

### Task 3: Match crashes to camera intersections

**Files:**
- Create: `dbt/macros/distance_m.sql`
- Create: `dbt/models/intermediate/int_crash_nearest_camera.sql`
- Modify: `dbt/models/intermediate/_intermediate.yml`

**Interfaces:**
- Produces: macro `distance_m(lat1, lon1, lat2, lon2)` — haversine distance in meters (Earth radius 6,371,008.8 m) as a SQL expression.
- Produces: `int_crash_nearest_camera` — one row per crash with coordinates that lies within `var('camera_radius_m')` of at least one camera intersection: `crn`, `crash_year`, `intersection` (nearest), `distance_m` double.

- [ ] **Step 1: Write the unit tests**

```yaml
  - name: nearest_camera_picks_closest_site
    model: int_crash_nearest_camera
    given:
      - input: ref('int_crashes')
        rows:
          # ≈ 44 m from A and ≈ 67 m from B: both within 100 m, A is nearer
          - {crn: 1, crash_year: 2010, latitude: 40.00040, longitude: -75.1, has_coordinates: true}
          # ≈ 222 m from A: outside 100 m
          - {crn: 2, crash_year: 2010, latitude: 40.00200, longitude: -75.1, has_coordinates: true}
      - input: ref('int_camera_intersections')
        rows:
          - {intersection: A, latitude: 40.0000, longitude: -75.1}
          - {intersection: B, latitude: 40.0010, longitude: -75.1}
    expect:
      rows:
        - {crn: 1, intersection: A}
  - name: nearest_camera_skips_missing_coordinates
    model: int_crash_nearest_camera
    given:
      - input: ref('int_crashes')
        rows:
          - {crn: 3, crash_year: 2006, latitude: null, longitude: null, has_coordinates: false}
      - input: ref('int_camera_intersections')
        rows:
          - {intersection: A, latitude: 40.0, longitude: -75.1}
    expect:
      rows: []
```

Data test: `crn` unique in `int_crash_nearest_camera`.

- [ ] **Step 2: Run, expect FAIL** — `docker compose run --rm dbt build --select int_crash_nearest_camera`.

- [ ] **Step 3: Write the macro and the model**

Cross join crashes having coordinates with the 27 intersections, prefilter with a ±0.002° lat/lon box before computing `distance_m`, keep `distance_m <= var('camera_radius_m')`, then `row_number() over (partition by crn order by distance_m, intersection) = 1`.

- [ ] **Step 4: Run, expect PASS.** Sanity check: print crashes matched per intersection; every intersection has at least one crash over 20 years (if one has none, its seed point is wrong — go back to Task 1 Step 4).

- [ ] **Step 5: Commit** — `git commit -m "Match crashes to the nearest red light camera intersection within 100 m" -- crash-camera-app`

---

### Task 4: Marts

**Files:**
- Create: `dbt/models/marts/_marts.yml`, `dim_camera_intersection.sql`, `mart_camera_crashes_yearly.sql`, `mart_crashes_yearly_by_group.sql`, `mart_camera_crash_points.sql`, `mart_data_quality.sql`

**Interfaces (columns; all marts exported to `data/marts/<name>/`):**
- `dim_camera_intersection`: `intersection`, `latitude`, `longitude`, `camera_count`, `first_warning_date`, `first_ticket_date`, `ticket_start_year`, `before_years` int (= years in `first_crash_year`..`ticket_start_year - 1`, min 0), `total_crashes` int.
- `mart_camera_crashes_yearly`: `intersection`, `crash_year`, `period` (`before` | `start year` | `after`), `crashes`, `red_light_running_crashes`, `angle_crashes`, `serious_or_fatal_crashes` — one row for every intersection × every year `first_crash_year`..`last_crash_year`, zeros filled.
- `mart_crashes_yearly_by_group`: `crash_year`, `group` (`camera intersections` | `other signalized intersections`), `crashes`, `red_light_running_crashes`, `crashes_index` double (100 = the group's mean yearly crashes over `first_crash_year`..`last_crash_year - 1`). "Other signalized" = `is_traffic_signal` and crn not in `int_crash_nearest_camera`; crashes without coordinates are excluded from both groups.
- `mart_camera_crash_points`: `crn`, `intersection`, `crash_year`, `period`, `latitude`, `longitude`, `is_running_red_light`, `is_fatal_or_serious_injury`.
- `mart_data_quality`: `crash_year`, `crashes`, `crashes_without_coordinates`, `share_without_coordinates` double (0–1).

- [ ] **Step 1: Write the unit tests** in `_marts.yml`

- `camera_yearly_fills_zero_years`: vars `first_crash_year: 2006`, `last_crash_year: 2008` (via `overrides: {vars: ...}`); one intersection with ticket year 2007 and one crash in 2008 → expect three rows, 2006 `crashes: 0`, 2007 `crashes: 0`, 2008 `crashes: 1`.
- `camera_yearly_labels_periods`: same setup plus an intersection with ticket year 2005 → its 2006–2008 rows are all `after`; the 2007 site has `before`, `start year`, `after`.
- `by_group_excludes_camera_crashes`: two signal crashes, one of them in `int_crash_nearest_camera` → camera group 1, other signalized 1; a non-signal crash not near a camera counts in neither.
- `data_quality_counts_missing_coordinates`: 2006 with 3 crashes, 1 without coordinates → `crashes_without_coordinates: 1`, `share_without_coordinates: 0.3333` (round 4).

Data tests: `dim_camera_intersection.intersection` unique; `mart_camera_crashes_yearly` unique on `intersection, crash_year` (singular test); `period` accepted_values; `group` accepted_values.

- [ ] **Step 2: Run, expect FAIL** — `docker compose run --rm dbt build --select marts`.

- [ ] **Step 3: Write the five models** (year spine from `sequence(var('first_crash_year'), var('last_crash_year'))` exploded).

- [ ] **Step 4: Run the full build, expect PASS** — `docker compose run --rm dbt build`. Then check `data/marts/` has five folders with one Parquet file each, and `mart_camera_crashes_yearly` has 27 × 20 = 540 rows.

- [ ] **Step 5: Commit** — `git commit -m "Add camera intersection and yearly crash marts" -- crash-camera-app`

---

### Task 5: Dash app

**Files:**
- Create: `crash-camera-app/app/app.py`, `app/assets/style.css` (copied from traffic-app, trimmed to what's used), `app/assets/favicon.svg` + `favicon.ico` (a traffic-light icon)

**Interfaces:**
- Consumes: the five marts by name via `pd.read_parquet(MARTS_DIR / "<mart>")`.
- Produces: page at `http://localhost:8050`, title "Philadelphia Crashes and Red Light Cameras".

Page, top to bottom (component ids in parentheses):

1. Header + KPI row: camera intersections (27), crashes within 100 m of them 2006–2025, years of crash data, "camera list last updated 2012" note.
2. **Map** (`camera-map`): `go.Scattermap`, intersections as blue markers sized by `total_crashes`; when an intersection is selected, its crash points from `mart_camera_crash_points` colored by period (before gray `#b4b4b4`, after `#257de0`, start year `#f47230`). Clicking a marker sets the dropdown.
3. **Intersection trend** (`intersection-dropdown`, `intersection-chart`, `intersection-table`): bars of crashes per year for the selected site; dashed vertical line at `first_ticket_date` labeled "Tickets start"; a secondary panel or toggle with the `crashes_index` lines (camera intersections blue vs. other signalized gray) titled "All camera sites vs. other signalized intersections (100 = yearly average)". When `before_years == 0`: text "No years before this camera in the crash data (tickets began {date}; data starts 2006)."
4. **Red light running** (`rlr-chart`, `rlr-table`): red-light-running crashes per year, camera intersections vs. other signalized, as share of each group's crashes, with counts in hover and table.
5. **About the data** note: sources with links, 100 m rule, nearest-site rule, crashes without coordinates per year (from `mart_data_quality`, listing years above 5%), 2025 looks incomplete, camera list ends in 2012, "shows what happened, not what caused it".

Each chart has a "Table" toggle like traffic-app's.

- [ ] **Step 1: Build the page**
- [ ] **Step 2: Run it** — `docker compose up app` (or `uv run python app/app.py`); expected: no callback errors in the console.
- [ ] **Step 3: Screenshot with headless Chrome** at 1440×900 and 390×844 into the scratchpad; check: map shows 27 markers on Philadelphia, selecting "Roosevelt Blvd @ Grant Ave" shows the no-before-years text, a 2010–2012 site shows a tickets-start line with bars on both sides, tables match the charts.
- [ ] **Step 4: Commit** — `git commit -m "Add the crash and red light camera dashboard" -- crash-camera-app`

---

### Task 6: README and portfolio index

**Files:**
- Modify: `crash-camera-app/README.md` (what it shows, sources with links, setup: `uv sync`, `uv run python scripts/download_cameras.py`, `uv run python scripts/download_crashes.py`, `docker compose run --rm dbt build`, `docker compose up app`; data limits; a screenshot)
- Modify: root `README.md` — add a `crash-camera-app` row to the project table.

- [ ] **Step 1: Write both** and follow the README's setup steps from a clean `data/` (delete `data/raw/*` and `data/marts/*`, keep `.gitkeep`); expected: the same marts and page come back.
- [ ] **Step 2: Commit** — `git commit -m "Document crash-camera-app" -- crash-camera-app/README.md README.md`
- [ ] **Step 3: Ask the user before pushing**, naming the unpushed commits.
