"""Tests for the SQL model runner and the Seattle segment models."""

import datetime as dt

import pytest

from analytics_portfolio.config import SQL_DIR
from analytics_portfolio.models import build_order, discover_models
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


@pytest.fixture(scope="module")
def spark():
    session = get_spark("tests-models")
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
    sql = (SQL_DIR / "staging" / "stg_sdot_arterial_volumes.sql").read_text()
    expr = sql[sql.index("regexp_replace") : sql.index("as street_name")]
    names = [
        "NE 45TH ST",
        "HOLMAN RD NW",
        "WEST SEATTLE BR EB",
        "MERCER ST",
        "SENECA ST",
        "W EMERSON ST,W EMERSON PL",
    ]
    values = ", ".join(f"('{n}')" for n in names)
    rows = spark.sql(f"select {expr} as name from values {values} as t(stname_ord)").collect()
    # 'Seneca' must not become 'SEneca': only whole words are upper-cased
    assert [r.name for r in rows] == [
        "NE 45th St",
        "Holman Rd NW",
        "West Seattle Br EB",
        "Mercer St",
        "Seneca St",
        "W Emerson St, W Emerson Pl",
    ]
