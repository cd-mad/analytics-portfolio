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
