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
3. A 2006–2025 view of crashes flagged as red light running, at camera vs. non-camera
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
- **Crashes 2006–2025 (switched 2026-12-16, user approved)**: PennDOT statewide yearly zips
  `https://gis.penndot.pa.gov/gishub/crashZip/Statewide/Statewide_<YYYY>.zip` (~25 MB each;
  2005 and earlier return 404). Each holds `CRASH_<YYYY>.csv` (`CRN`, `COUNTY`, `CRASH_YEAR`,
  `CRASH_MONTH`, `DEC_LATITUDE`, `DEC_LONGITUDE`, `TCD_TYPE`, `INTERSECT_TYPE`,
  `COLLISION_TYPE`, `FATAL_COUNT`, `INJURY_COUNT`, `MAX_SEVERITY_LEVEL`) and
  `FLAGS_<YYYY>.csv` (`CRN`, `RUNNING_RED_LT`, `SIGNALIZED_INT`, `ANGLE_CRASH`,
  `INTERSECTION`, `FATAL_OR_SUSP_SERIOUS_INJ`), same names 2006–2025. Philadelphia is
  `COUNTY = 67` (~7–12k crashes a year). `TCD_TYPE = 2` is a traffic signal.
- Rejected: the city's crash tables (OpenDataPhilly). Their "2007–2017" table really starts in
  2011 (only 4 of 27 sites would have a before year), flags exist only from 2019, and
  overlapping layers disagree on counts.
- **Limits**: cameras started 2005–2012, crash data starts 2006: the 3 sites from 2005 have no
  before years, the rest 1–6. In 2006, 21% of Philadelphia crashes have no coordinates
  (under 1% from 2010). 2025 looks incomplete (7,014 crashes vs ~11k in earlier years).
- Camera geocoding: the city AIS API (`https://api.phila.gov/ais/v1/search/<A and B>`, no key)
  returns intersection points.

## Approaches considered

- **Reuse the traffic-app framework (picked)**: same Dockerfile, compose, dbt-spark profile,
  `register_raw_sources()` and `export_parquet()` macros, Dash + dbc styling. Consistent
  portfolio, proven on this machine.
- dbt-duckdb + spatial extension: simpler spatial joins, but breaks the "SQL on Spark" goal.
- A standalone HTML/Leaflet page like osm-app: lighter, but the user wants a Dash app.

## Design

- Folder `crash-camera-app/`, own uv env, row in the root README index.
- `scripts/download_cameras.py`, `scripts/download_crashes.py` (PennDOT zips, Philadelphia rows only) → `data/raw/`
  (crashes Hive-partitioned by year).
- Camera coordinates: geocode the 27 intersections once (city AIS geocoder, manual fallback),
  checked by eye on a map, stored as a dbt seed `camera_intersections.csv`.
- dbt: staging per source; `int_crashes` joins each crash to its flags on `CRN`;
  a haversine macro for distance; `int_camera_crashes` = crashes within 100 m of a camera
  intersection. Marts: camera intersection dim (with first ticket date), crashes per
  intersection per year, comparison trend (crashes at signalized intersections — `tcd_type`
  = 2 — more than 100 m from any camera, per year), red-light-running counts
  2006–2025 camera vs. non-camera, and a per-year data-quality mart (crashes without coordinates).
- Dash page with the four parts above, fixed palette (`#257de0`, `#f47230`, gray `#b4b4b4`),
  table view per chart, notes in plain units.

## Calls left to the builder (marked as Claude's calls)

- 100 m radius as a single constant (macro var) so it can be changed.
- Comparison trend shown as an index (100 = the group's yearly average over 2006–2024, so a zero
  year cannot break it; 2025 left out of the base as incomplete) so camera sites and the citywide
  comparison share a scale; raw counts in the table view.
- Folder name `crash-camera-app`.
