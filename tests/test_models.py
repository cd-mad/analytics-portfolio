"""Tests for the SQL model runner and the station-ID join key."""

import pytest

from analytics_portfolio.models import build_order, discover_models
from analytics_portfolio.spark import get_spark


def test_build_order_follows_references_not_names(tmp_path):
    (tmp_path / "staging").mkdir()
    (tmp_path / "intermediate").mkdir()
    (tmp_path / "marts").mkdir()
    (tmp_path / "staging" / "stg_a.sql").write_text("select * from raw_a")
    # alphabetically 'int_daily' sorts before 'int_hourly', but depends on it
    (tmp_path / "intermediate" / "int_daily.sql").write_text("select * from int_hourly")
    (tmp_path / "intermediate" / "int_hourly.sql").write_text("select * from stg_a")
    # a name mentioned only in a comment is not a dependency
    (tmp_path / "marts" / "mart_x.sql").write_text("-- unlike int_hourly\nselect * from int_daily")

    order = build_order(discover_models(tmp_path))

    assert order.index("stg_a") < order.index("int_hourly") < order.index("int_daily") < order.index("mart_x")


def test_existing_project_models_have_a_valid_order():
    order = build_order(discover_models())
    assert order.index("stg_tmas_volume") < order.index("dim_station")
    assert order.index("stg_tmas_stations") < order.index("dim_station")


@pytest.fixture(scope="module")
def spark():
    session = get_spark("tests-models")
    yield session
    session.stop()


def test_station_key_strips_zero_padding(spark):
    # Same expression as sql/staging/stg_tmas_*.sql
    expr = "coalesce(nullif(regexp_replace(trim(id), '^0+', ''), ''), '0')"
    rows = spark.sql(
        f"select id, {expr} as key from values ('000385'), ('385'), (' 0042 '), ('00R351'), ('000000') as t(id)"
    ).collect()
    assert {r.id: r.key for r in rows} == {
        "000385": "385",
        "385": "385",
        " 0042 ": "42",
        "00R351": "R351",
        "000000": "0",
    }
