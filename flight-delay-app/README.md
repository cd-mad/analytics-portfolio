# Flight Delay App: How Late Are US Flights, by Airport and Airline?

How often flights leave or arrive late at a US airport, day by day and airline by airline,
January 2024 – October 2026: 20.0 million domestic flights from the Bureau of
Transportation Statistics (BTS). Public data is downloaded to Parquet, modeled with dbt on
Spark SQL (in Docker) and served in a Plotly Dash dashboard: an airport picker, a
departures/arrivals switch, an airline filter and a date range; headline figures; the share
of flights 15+ minutes late each day; airlines compared by average and median minutes late;
and what caused the delays.

![The dashboard for Pittsburgh departures, August–October 2026](docs/dashboard.png)

```mermaid
flowchart TD
    ontime["BTS On-Time Performance<br/>one zip per month, ~600,000 flights each"]
    lookups["BTS lookup tables<br/>L_AIRPORT_ID, L_UNIQUE_CARRIERS"]
    ontime -- "download_ontime.py<br/>34 of 109 columns, as text" --> raw1["data/raw/bts_ontime/<br/>year=YYYY/month=M/data.parquet"]
    lookups -- "download_lookups.py" --> raw2["data/raw/bts_airports.parquet<br/>data/raw/bts_airlines.parquet"]
    raw1 --> stg["staging views<br/>stg_bts_ontime: casts, flags, blanks to null<br/>stg_bts_airports, stg_bts_airlines: names"]
    raw2 --> stg
    stg --> int["int_flights<br/>which delay figures each flight counts in"]
    int --> daily["mart_daily_airport_airline_delay<br/>day x airport x airline, sums and counts"]
    int --> hist["mart_monthly_delay_histogram<br/>month x airport x airline x side x minute"]
    stg --> dims["dim_airport, dim_airline"]
    daily --> app["app/app.py (Dash)"]
    hist --> app
    dims --> app
    subgraph docker ["docker compose run --rm dbt build (dbt-spark in a Linux container)"]
        stg
        int
        daily
        hist
        dims
    end
```

Every mart is written to `data/marts/<mart>/` as one Parquet file by the `export_parquet`
post-hook, and the app reads them with pandas.

| Model | What one row is |
|---|---|
| `stg_bts_ontime` | a scheduled flight: date, airline, origin, destination, delays in whole minutes, flags as booleans, cause minutes (null unless 15+ minutes late) |
| `stg_bts_airports`, `stg_bts_airlines` | a BTS airport ID or airline code with its name |
| `int_flights` | a flight with `is_departed` (counts in departure delay) and `is_arrived` (counts in arrival delay) |
| `mart_daily_airport_airline_delay` | a day × airport × airline: departures (`dep_*`) and arrivals (`arr_*`) as sums and counts |
| `mart_monthly_delay_histogram` | a month × airport × airline × side × minute of delay: how many flights |
| `dim_airport`, `dim_airline` | an airport code or airline in the data, with its name and flight counts |

## Data

- **On-time flights:** BTS [Reporting Carrier On-Time Performance](https://www.transtats.bts.gov/Fields.asp?gnoyr_VQ=FGJ),
  one keyless zip per month at
  `https://transtats.bts.gov/PREZIP/On_Time_Reporting_Carrier_On_Time_Performance_1987_present_{YYYY}_{M}.zip`
  (no leading zero on the month). Each holds one CSV of about 280 MB with 109 columns,
  500,000–635,000 flights a month. October 2026 is the latest month published (checked
  December 2026). `download_ontime.py` keeps 34 columns, all as text, and writes about 10 MB
  of Parquet a month.
- **What the files hold, as found:** quoted fields, and city names with commas
  ("Chicago, IL"). Flags are `"0.00"` / `"1.00"`. Times are local `hhmm` text, and midnight
  can be `"2400"` (the `hhmm_to_minutes` macro makes it 0). `FlightDate` is the scheduled
  departure date in local time. Delays are whole minutes. The five cause columns are filled
  exactly when `ArrDel15` = 1 and blank otherwise; blank stays null, never 0.
- **Exceptions:** 123 cancelled flights in October 2026 still carry a departure delay
  (cancelled flights are left out of delay figures anyway). Across all 20 million flights,
  one flight reached its destination with no arrival time (YX 5859 JFK–MVY, Sept 6, 2025),
  and three late Frontier arrivals have no causes. `int_flights` leaves a flight without a
  recorded delay out of the delay figures, and the test `flown_flights_have_delays` warns
  (it fails only past 100).
- **Names:** TranStats lookup tables, downloaded by `download_lookups.py` from
  `https://www.transtats.bts.gov/Download_Lookup.asp?Y11x72=<key>`. The key is the table
  name with its letters shifted by 13, as the links on the TranStats field pages show:
  `Y_NVecbeg_VQ` is L_AIRPORT_ID ("Pittsburgh, PA: Pittsburgh International") and
  `Y_haVdhR_PNeeVRef` is L_UNIQUE_CARRIERS. The obvious `?Lookup=L_AIRPORT_ID` URL returns
  the TranStats home page. They're kept as raw Parquet, not dbt seeds, because names such as
  "Chicago O'Hare International" have apostrophes, which dbt-spark's session mode doesn't
  escape in seed inserts. Airports are named by their numeric ID; each of the 367 airport
  codes maps to one ID in these years (test `airport_codes_have_one_id`), and all 367 have
  a name.
- **Checked against the raw files:** every month's flights and cancellations in the mart
  equal the raw counts, 20,002,715 flights in all. October 2026: 623,037 flights; PHL
  9,973 departures, 27 cancelled; PIT 3,859 departures, 12 cancelled; 21.1% of arrivals
  into PIT 15+ minutes late; 16.0% of PIT departures arrived 15+ minutes late. The
  histogram median for PIT departures that month is −4 minutes, the same as DuckDB's exact
  median over the raw rows.

### Rules

- **Sides:** departure delay belongs to the airport a flight leaves, arrival delay to the
  airport it arrives at. Each daily mart row carries both sides of an airport for one
  airline (a full outer join), so an airport with only departures or only arrivals for an
  airline that day keeps its row.
- **Days:** `FlightDate`, the scheduled departure date in local time, for both sides.
- **Cancelled flights** count as scheduled flights and cancellations (by reason: airline,
  weather, air traffic system, security), never in delay figures. **Diverted flights**
  count in departure delay but not arrival delay.
- **Measures:** average minutes late with early flights counted as 0 (`DepDelayMinutes`,
  `ArrDelayMinutes`), the share 15+ minutes late (`DepDel15`, `ArrDel15`), and the median
  signed delay (negative = early).
- **Re-aggregation:** the daily mart holds sums and counts only, so the app adds rows over
  any days, airlines and airports and divides at the end. Medians can't be added up, so the
  monthly histogram counts flights per whole minute of delay (−30 to 60; earlier or later
  flights fall in the edge bins), and the app finds the middle flight for the selection. It
  shows the median only when the dates cover whole calendar months.
- **Causes:** BTS splits the delay minutes of each flight that arrived 15+ minutes late
  among five causes. They're summed for both sides: for arrivals, flights that arrived at
  the airport late; for departures, flights that left the airport and arrived late at their
  destination. "Weather" is extreme weather only; ordinary weather counts under the air
  traffic system (NAS) ([BTS definitions](https://www.bts.gov/topics/airlines-and-airports/understanding-reporting-causes-flight-delays-and-cancellations)).

### Limits

- **Reporting airlines only:** airlines with at least 0.5% of US domestic scheduled
  passenger revenue. Regional airlines (SkyWest, Republic, Envoy, PSA, Endeavor) are listed
  under their own names, not the American, Delta or United brands they fly for.
- **The airline mix changes:** Endeavor Air's reports stop after December 2024, Hawaiian
  Airlines' after December 2025 and Spirit's after May 1, 2026.
- **Small groups swing widely:** one late flight on a day with one flight is 100% late. The
  airline comparison leaves out airlines with fewer than 100 flights in the selected dates
  and names them; the daily chart warns when a typical day has fewer than 20 flights.
- **Causes cover only flights 15+ minutes late on arrival.**
- **Big days are real events, not data errors:** the worst big-airport days include July 19,
  2024 (the CrowdStrike outage: 62% of departures nationwide 15+ minutes late), Dec 24,
  2024 at DFW (an American Airlines system outage) and Jan 25, 2026 (46% of flights
  nationwide cancelled).

## Project layout

| Path | What lives there |
|---|---|
| `dbt/` | dbt project: `models/` (staging, intermediate, marts, with docs, data tests and unit tests in the `.yml` files), `macros/` (`to_number`, `to_flag`, `hhmm_to_minutes`, raw-source registration, Parquet export), `tests/`, `profiles.yml` (Spark settings) |
| `scripts/` | `download_ontime.py`, `download_lookups.py` (extract to `data/raw`) |
| `app/` | Dash dashboard, reading `data/marts` |
| `src/flight_delay_app/` | Shared paths (`config.py`) |
| `Dockerfile`, `compose.yaml` | Image with Java 17, Python and the locked dependencies; services `dbt` and `app` |
| `data/raw`, `data/marts` | Local data, git-ignored |

## Setup

Requires [uv](https://docs.astral.sh/uv/) and [Docker Desktop](https://www.docker.com/products/docker-desktop/).
Run everything from this folder (`flight-delay-app/`); it has its own environment and lockfile.

```bash
cd flight-delay-app
uv sync

# 1. Extract: download to data/raw (runs on the host; ~1.1 GB of zips, ~10 minutes, 350 MB kept)
uv run python scripts/download_ontime.py              # Jan 2024 - Oct 2026; --start/--end YYYY-MM, --force
uv run python scripts/download_lookups.py

# 2. Transform: build and test every dbt model (in Docker), exporting marts to data/marts
docker compose run --rm dbt build                     # about 1.5 minutes

# 3. Explore: the dashboard, on the host or in Docker
uv run python app/app.py                    # http://127.0.0.1:8050
docker compose up app                       # same, from the container
```

Other commands:

```bash
docker compose run --rm dbt test                                          # data tests and unit tests only
docker compose run --rm dbt build -s +mart_daily_airport_airline_delay    # one mart and what it depends on
uv run ruff check .      # lint
uv run ruff format .     # format
```

To add a month when BTS publishes it, run `download_ontime.py --end YYYY-MM` (months on disk
are skipped) and rebuild.

## Notes

- **Same framework as [crash-camera-app](../crash-camera-app/):** dbt-spark in session mode
  inside a Linux container, raw Parquet registered as external tables on each run (the
  month folders nest under year folders, and `msck repair table` finds both levels), and
  marts exported as one Parquet file each. `docker volume rm flight-delay-app_warehouse`
  resets Spark's catalog.
- **The app stays quick on 1.4 million daily rows and 4.4 million histogram bins:** it loads
  both marts once, with codes as categories and counts in the smallest integer types, and
  splits them by airport, so each callback touches one airport's rows (ATL, the largest,
  answers in about 0.3 s over the whole period).
- **The page opens on the latest three months.** A daily line over 34 months is too dense to
  read; widen the dates to see back to January 2024.
- **pandas pinned below 3:** PySpark 4.3 doesn't fully support pandas 3 yet.
