"""Tests for the SQL model runner and the Seattle segment models."""

import datetime as dt

import pytest

from analytics_portfolio.config import SQL_DIR
from analytics_portfolio.models import build_order, discover_models, register_functions
from analytics_portfolio.spark import get_spark, run_sql


def test_build_order_follows_references_not_names(tmp_path):
    for layer in ("staging", "intermediate", "marts"):
        (tmp_path / layer).mkdir()
    (tmp_path / "staging" / "stg_a.sql").write_text("select * from raw_a")
    # alphabetically 'int_daily' sorts before 'int_hourly', but depends on it
    (tmp_path / "intermediate" / "int_daily.sql").write_text("select * from int_hourly")
    (tmp_path / "intermediate" / "int_hourly.sql").write_text("select * from stg_a")
    # a name mentioned only in a comment is not a dependency
    (tmp_path / "marts" / "mart_x.sql").write_text("-- unlike int_hourly\nselect * from int_daily")

    order = build_order(discover_models(tmp_path))

    assert order.index("stg_a") < order.index("int_hourly") < order.index("int_daily") < order.index("mart_x")


def test_project_models_have_a_valid_order():
    order = build_order(discover_models())
    assert order.index("stg_sdot_arterial_volumes") < order.index("int_segment_latest_count")
    assert order.index("dim_street_segment") < order.index("mart_street_corridors")
    assert order.index("stg_sdot_traffic_studies") < order.index("int_seattle_location_hourly")
    assert order.index("stg_sdot_study_hourly") < order.index("int_seattle_location_hourly")
    assert order.index("int_seattle_location_hourly") < order.index("mart_hourly_profile")
    assert order.index("int_philly_location_hourly") < order.index("mart_hourly_profile")
    assert order.index("int_philly_street_segment") < order.index("dim_street_segment")


@pytest.fixture(scope="module")
def spark():
    session = get_spark("tests-models")
    register_functions(session)
    yield session
    session.stop()


def test_latest_count_picks_newest_count_across_layers(spark):
    d = dt.date
    rows = [
        # segment 1: the 2024 layer re-uses the 2023 count -> tie, later layer wins
        (2023, 1, 10, d(2023, 5, 1)),
        (2024, 1, 11, d(2023, 5, 1)),
        # segment 2: the 2023 layer has the newer count; both of its pieces are kept
        (2023, 2, 20, d(2023, 9, 1)),
        (2023, 2, 21, d(2023, 9, 1)),
        (2024, 2, 22, d(2019, 1, 1)),
    ]
    spark.createDataFrame(
        rows, "layer_year int, segment_id int, piece_id int, count_date date"
    ).createOrReplaceTempView("stg_sdot_arterial_volumes")

    result = run_sql(spark, SQL_DIR / "intermediate" / "int_segment_latest_count.sql")
    picked = sorted((r.segment_id, r.layer_year, r.piece_id) for r in result.collect())

    assert picked == [(1, 2024, 11), (2, 2023, 20), (2, 2023, 21)]


def test_street_name_cleanup(spark):
    names = [
        "NE 45TH ST",
        "HOLMAN RD NW",
        "WEST SEATTLE BR EB",
        "MERCER ST",
        "SENECA ST",
        "W EMERSON ST,W EMERSON PL",
    ]
    values = ", ".join(f"('{n}')" for n in names)
    rows = spark.sql(f"select clean_street_name(n) as name from values {values} as t(n)").collect()
    # 'Seneca' must not become 'SEneca': only whole words are upper-cased
    assert [r.name for r in rows] == [
        "NE 45th St",
        "Holman Rd NW",
        "West Seattle Br EB",
        "Mercer St",
        "Seneca St",
        "W Emerson St, W Emerson Pl",
    ]


def test_study_location_name(spark):
    spark.sql(
        "select 1 as study_id, 2023 as year, 'RAINIER AVE S, N/O S ALASKA ST; TOTAL FLOW; CHAgg' as title, "
        "'RAINIER AVE S' as o_street, 'TOTAL' as study_dirflow, 'AGGREGATE' as study_type, "
        "timestamp'2023-07-18 11:45:00' as start_date, 7 as actual_days, 20000 as study_adt"
    ).createOrReplaceTempView("sdot_traffic_studies")

    (row,) = run_sql(spark, SQL_DIR / "staging" / "stg_sdot_traffic_studies.sql").collect()

    assert row.location_name == "Rainier Ave S, N of S Alaska St"
    assert row.street_name == "Rainier Ave S"
    assert row.location_key == "RAINIER AVE S, N/O S ALASKA ST"


def test_location_hourly_counts_each_vehicle_once(spark):
    d = dt.date
    studies = [
        # two-way street: per-direction studies plus their AGGREGATE total -> only the total is used
        (1, "A ST, N/O B ST", "A St", "N", "VOLUME COUNT", d(2024, 3, 1)),
        (2, "A ST, N/O B ST", "A St", "S", "VOLUME COUNT", d(2024, 3, 1)),
        (3, "A ST, N/O B ST", "A St", "TOTAL", "AGGREGATE", d(2024, 3, 1)),
        # a direct TOTAL count on the same day wins over the aggregate
        (4, "A ST, N/O B ST", "A St", "TOTAL", "VOLUME COUNT", d(2024, 3, 1)),
        # one-way street with no TOTAL study: its directional studies are summed
        (5, "C ST, E/O D ST", "C St", "E", "VOLUME COUNT", d(2024, 5, 1)),
        (6, "C ST, E/O D ST", "C St", "E", "VOLUME COUNT", d(2024, 5, 1)),
    ]
    spark.createDataFrame(
        [(i, k, k, n, f, t, day, day.year) for i, k, n, f, t, day in studies],
        "study_id int, location_key string, location_name string, street_name string, "
        "flow_direction string, study_type string, study_date date, count_year int",
    ).createOrReplaceTempView("stg_sdot_traffic_studies")
    vehicles = {1: 10, 2: 20, 3: 30, 4: 31, 5: 5, 6: 7}
    spark.createDataFrame(
        [(i, 2, "Weekday", False, 8, v) for i, v in vehicles.items()],
        "study_id int, day_of_week int, day_type string, is_holiday boolean, hour int, vehicles int",
    ).createOrReplaceTempView("stg_sdot_study_hourly")

    result = run_sql(spark, SQL_DIR / "intermediate" / "int_seattle_location_hourly.sql")

    assert sorted((r.location_key, r.vehicles) for r in result.collect()) == [
        ("A ST, N/O B ST", 31),
        ("C ST, E/O D ST", 12),
    ]


def test_location_hourly_dates_each_day_of_a_study_week(spark):
    # A week-long study starting Thursday 2024-02-29 runs into March; rows carry only a
    # day of week (1 = Sunday), so the calendar date must be rebuilt for the monthly view.
    spark.createDataFrame(
        [(1, "A ST", "A ST", "A St", "TOTAL", "VOLUME COUNT", dt.date(2024, 2, 29), 2024)],
        "study_id int, location_key string, location_name string, street_name string, "
        "flow_direction string, study_type string, study_date date, count_year int",
    ).createOrReplaceTempView("stg_sdot_traffic_studies")
    spark.createDataFrame(
        [(1, dow, "Weekday", False, 8, 10) for dow in range(1, 8)],
        "study_id int, day_of_week int, day_type string, is_holiday boolean, hour int, vehicles int",
    ).createOrReplaceTempView("stg_sdot_study_hourly")

    result = run_sql(spark, SQL_DIR / "intermediate" / "int_seattle_location_hourly.sql")

    days = {r.day_of_week: r.count_day for r in result.collect()}
    assert days[5] == dt.date(2024, 2, 29)  # Thursday: the start date itself
    assert days[1] == dt.date(2024, 3, 3)  # Sunday
    assert days[4] == dt.date(2024, 3, 6)  # Wednesday, the last day of the week


def test_philly_street_names_match_across_sources(spark):
    names = {
        "THIRTYFOURTH ST": "34th St",  # PennDOT spells numbered streets out
        "n 34th st": "34th St",  # DVRPC uses digits and N/S prefixes
        "SEVENTEENTH ST": "17th St",
        "TWENTIETH ST": "20th St",
        "SIXTYSIXTH AV": "66th Ave",
        "SECOND ST": "2nd St",
        "ROOSEVELT BL": "Roosevelt Blvd",
        "ROOSEVELT BOULEVARD EX": "Roosevelt Expy",
        "DELAWARE EX": "Delaware Expy",
        "S BROAD ST": "Broad St",
        "THIRTYFOURTH ST/BK-39261": "34th St",
        "OLD SECOND ST": "Old 2nd St",
    }
    values = ", ".join(f"('{n}')" for n in names)
    rows = spark.sql(
        "select clean_street_name(normalized) as name from "
        f"(select normalize_philly_street(n) as normalized from values {values} as t(n))"
    ).collect()
    assert [r.name for r in rows] == list(names.values())


def test_philly_location_hourly_combines_directions(spark):
    d = dt.date
    counts = [
        # both-direction count plus directional counts on the same day -> the both count wins
        (1, "a|b|c", "both", d(2024, 4, 23)),
        (2, "a|b|c", "north", d(2024, 4, 23)),
        # only directional counts -> summed
        (3, "x|y|z", "north", d(2024, 5, 7)),
        (4, "x|y|z", "south", d(2024, 5, 7)),
    ]
    spark.createDataFrame(
        [(r, k, k, "S", f, day, day.year) for r, k, f, day in counts],
        "record_num int, location_key string, location_name string, street_name string, "
        "flow_direction string, count_date date, count_year int",
    ).createOrReplaceTempView("stg_dvrpc_counts")
    vehicles = {1: 100, 2: 40, 3: 7, 4: 5}
    spark.createDataFrame(
        [(r, d(2024, 7, 4) if r == 1 else d(2024, 5, 8), 3, "Weekday", 8, v) for r, v in vehicles.items()],
        "record_num int, count_day date, day_of_week int, day_type string, hour int, vehicles int",
    ).createOrReplaceTempView("stg_dvrpc_count_hourly")
    spark.createDataFrame(
        [("2024-07-04", "Independence Day")], "holiday_date string, holiday string"
    ).createOrReplaceTempView("us_federal_holidays")

    rows = run_sql(spark, SQL_DIR / "intermediate" / "int_philly_location_hourly.sql").collect()

    assert sorted((r.location_key, r.vehicles, r.is_holiday) for r in rows) == [
        ("a|b|c", 100, True),
        ("x|y|z", 12, False),
    ]
