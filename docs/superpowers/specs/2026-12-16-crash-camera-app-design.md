# crash-camera-app: Philadelphia crashes and red light cameras

Approved 2026-12-16.

## Intent

A third portfolio app showing the download → dbt-spark in Docker → Parquet marts → Dash
pattern (copied from `traffic-app/`) on a question people actually ask: do Philadelphia's
red light cameras go with fewer crashes at their intersections? The app shows the evidence
and states its limits plainly; it does not claim cause.

## Goals

1. A map of the camera intersections and the crashes within ~100 m of each.
2. For a selected intersection: crashes per year, with a marker at the ticket start date,
   next to a gray comparison trend for signalized intersections without cameras.
3. A 2018–2024 view of crashes flagged as red light running, at camera vs. non-camera
   intersections.
4. A plain-language note on data limits.

## Non-goals / anti-goals

- No causal claim or statistical "effect size" headline; correlation only, said so on the page.
- No hidden filling of gaps: missing years or missing "before" periods are shown or noted,
  not interpolated (see plain-metrics convention).

## Data (verified 2026-12-16)

- **Cameras**: city CARTO table `red_light_camera_locations` — 108 camera approaches at
  27 intersections; columns `site_id`, `intersection`, `site_location`, `warnings`
  (warning start date), `citations` (ticket start date), `number_of_approaches`,
  `sensor_type`. **No geometry.** Newest ticket start is 2012-12-18; the list is likely
  out of date (PPA has added sites since).
- **Crashes 2007–2017**: CARTO `crash_data_collision_crash_2007_2017` — PennDOT crash
  records in city limits, `dec_lat`/`dec_long`, `crash_year`, `crash_month`, `tcd_type`,
  `intersect_type`, `collision_type`, severity counts. No cause flags.
- **Crashes 2018–2024**: ArcGIS FeatureServer layers `collision_crash_2018_2022`,
  `collision_crash_2020_2024` (city org `fLeGjb7u4uXqeF9q`) — same base fields plus ~140
  flags incl. `running_red_lt`, `signalized_int`, `angle_crash`. Overlapping years are
  deduplicated on `crn`.
- **Limit**: cameras started 2005–2012 but crash data starts 2007, so early sites have no
  "before" years and most have only a few.

## Approaches considered

- **Reuse the traffic-app framework (picked)**: same Dockerfile, compose, dbt-spark profile,
  `register_raw_sources()` and `export_parquet()` macros, Dash + dbc styling. Consistent
  portfolio, proven on this machine.
- dbt-duckdb + spatial extension: simpler spatial joins, but breaks the "SQL on Spark" goal.
- A standalone HTML/Leaflet page like osm-app: lighter, but the user wants a Dash app.

## Design

- Folder `crash-camera-app/`, own uv env, row in the root README index.
- `scripts/download_cameras.py`, `scripts/download_crashes.py` → `data/raw/*.parquet`
  (crashes Hive-partitioned by year).
- Camera coordinates: geocode the 27 intersections once (city AIS geocoder, manual fallback),
  checked by eye on a map, stored as a dbt seed `camera_intersections.csv`.
- dbt: staging per source; `int_crashes` unions both crash eras on a shared column set;
  a haversine macro for distance; `int_camera_crashes` = crashes within 100 m of a camera
  intersection. Marts: camera intersection dim (with first ticket date), crashes per
  intersection per year, comparison trend (crashes at signalized intersections — `tcd_type`
  traffic signal — more than 100 m from any camera, per year), red-light-running counts
  2018–2024 camera vs. non-camera.
- Dash page with the four parts above, fixed palette (`#257de0`, `#f47230`, gray `#b4b4b4`),
  table view per chart, notes in plain units.

## Calls left to the builder (marked as Claude's calls)

- 100 m radius as a single constant (macro var) so it can be changed.
- Comparison trend shown as an index (first year = 100) so camera sites and the citywide
  comparison share a scale; raw counts in the table view.
- Folder name `crash-camera-app`.
