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
    assert order.index("stg_sdot_traffic_studies") < order.index("int_location_hourly")
    assert order.index("stg_sdot_study_hourly") < order.index("int_location_hourly")
    assert order.index("int_location_hourly") < order.index("mart_hourly_profile")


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

    result = run_sql(spark, SQL_DIR / "intermediate" / "int_location_hourly.sql")

    assert sorted((r.location_key, r.vehicles) for r in result.collect()) == [
        ("A ST, N/O B ST", 31),
        ("C ST, E/O D ST", 12),
    ]
