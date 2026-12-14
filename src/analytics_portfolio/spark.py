"""Local Spark session + helpers for running SQL against Parquet files."""

import os
import sys
from pathlib import Path

from pyspark.sql import DataFrame, SparkSession

from analytics_portfolio.config import RAW_DIR


def get_spark(app_name: str = "analytics-portfolio") -> SparkSession:
    """Return a local SparkSession using every core on this machine."""
    # Make Spark's Python workers use this venv's interpreter, not whatever
    # `python` resolves to on PATH (on Windows that can be the Store stub).
    os.environ.setdefault("PYSPARK_PYTHON", sys.executable)
    os.environ.setdefault("PYSPARK_DRIVER_PYTHON", sys.executable)

    return (
        SparkSession.builder.master("local[*]")
        .appName(app_name)
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.shuffle.partitions", "8")  # small local data
        .config("spark.ui.showConsoleProgress", "false")
        .getOrCreate()
    )


def register_parquet_views(spark: SparkSession, directory: Path = RAW_DIR) -> list[str]:
    """Register every `*.parquet` file or folder in `directory` as a temp view
    named after it, so SQL can reference e.g. `orders`."""
    views = []
    for path in sorted(directory.glob("*.parquet")):
        name = path.stem
        spark.read.parquet(str(path)).createOrReplaceTempView(name)
        views.append(name)
    return views


def run_sql(spark: SparkSession, sql_or_path: str | Path) -> DataFrame:
    """Run a SQL string, or the contents of a .sql file."""
    path = Path(sql_or_path)
    sql = path.read_text() if path.suffix == ".sql" and path.exists() else str(sql_or_path)
    return spark.sql(sql)
