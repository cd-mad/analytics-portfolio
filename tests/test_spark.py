"""Smoke test: Spark can read Parquet and run SQL against it."""

import pandas as pd
import pytest

from analytics_portfolio.spark import get_spark, register_parquet_views, run_sql


@pytest.fixture(scope="session")
def spark():
    session = get_spark("tests")
    yield session
    session.stop()


def test_sql_over_parquet(spark, tmp_path):
    pd.DataFrame({"region": ["a", "a", "b"], "amount": [1, 2, 3]}).to_parquet(
        tmp_path / "sales.parquet", index=False
    )
    assert register_parquet_views(spark, tmp_path) == ["sales"]

    result = run_sql(spark, "select region, sum(amount) as total from sales group by region order by region")
    assert [tuple(r) for r in result.collect()] == [("a", 3), ("b", 3)]


def test_partitioned_folder_becomes_view(spark, tmp_path):
    for state, count in [("06", 10), ("13", 5)]:
        part = tmp_path / "volume" / "year=2023" / f"state_cd={state}"
        part.mkdir(parents=True)
        pd.DataFrame({"veh_count": [count]}).to_parquet(part / "part-0000.parquet", index=False)

    assert register_parquet_views(spark, tmp_path) == ["volume"]

    rows = run_sql(spark, "select year, state_cd, veh_count from volume order by state_cd").collect()
    # Partition values stay strings, so leading zeros in FIPS codes survive.
    assert [tuple(r) for r in rows] == [("2023", "06", 10), ("2023", "13", 5)]
