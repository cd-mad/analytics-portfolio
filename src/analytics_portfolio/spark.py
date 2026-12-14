"""Local Spark session + helpers for running SQL against Parquet files."""

import os
import sys
from pathlib import Path

from pyspark.sql import DataFrame, SparkSession

from analytics_portfolio.config import RAW_DIR, SPARK_WAREHOUSE_DIR


def get_spark(app_name: str = "analytics-portfolio") -> SparkSession:
    """Return a local SparkSession using every core on this machine."""
    # Make Spark's Python workers use this venv's interpreter, not whatever
    # `python` resolves to on PATH (on Windows that can be the Store stub).
    os.environ.setdefault("PYSPARK_PYTHON", sys.executable)
    os.environ.setdefault("PYSPARK_DRIVER_PYTHON", sys.executable)

    # Spark's catalog creates its warehouse folder on first table lookup, and on
    # Windows creating folders through Hadoop needs winutils.exe. Creating it here
    # first means Spark finds it already exists and skips that step.
    SPARK_WAREHOUSE_DIR.mkdir(parents=True, exist_ok=True)

    return (
        SparkSession.builder.master("local[*]")
        .config("spark.sql.warehouse.dir", SPARK_WAREHOUSE_DIR.as_uri())
        .appName(app_name)
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.shuffle.partitions", "8")  # small local data
        .config("spark.ui.showConsoleProgress", "false")
        # Keep partition values like state_cd=06 as strings ("06"), not ints (6).
        .config("spark.sql.sources.partitionColumnTypeInference.enabled", "false")
        .getOrCreate()
    )


def _contains_parquet(path: Path) -> bool:
    return any(path.rglob("*.parquet"))


def read_parquet(spark: SparkSession, path: Path) -> DataFrame:
    """Read a Parquet file or a (partitioned) folder of Parquet files.

    For folders we list the files in Python and pass them explicitly, with
    basePath so `key=value` folder names still become columns. Letting Spark
    list the folder itself fails on Windows without Hadoop's native
    hadoop.dll/winutils.exe (UnsatisfiedLinkError: NativeIO$Windows.access0).
    """
    if path.is_file():
        return spark.read.parquet(str(path))
    files = sorted(str(p) for p in path.rglob("*.parquet"))
    return spark.read.option("basePath", str(path)).parquet(*files)


def register_parquet_views(spark: SparkSession, directory: Path = RAW_DIR) -> list[str]:
    """Register each Parquet dataset in `directory` as a temp view named after it.

    A dataset is either a single `name.parquet` file or a folder of Parquet files,
    optionally Hive-partitioned (`name/year=2023/state_cd=13/part-0000.parquet`),
    in which case the partition keys become columns.
    """
    views = []
    for path in sorted(directory.iterdir()):
        is_file = path.is_file() and path.suffix == ".parquet"
        is_dataset_dir = path.is_dir() and _contains_parquet(path)
        if not (is_file or is_dataset_dir):
            continue
        name = path.stem
        read_parquet(spark, path).createOrReplaceTempView(name)
        views.append(name)
    return views


def run_sql(spark: SparkSession, sql_or_path: str | Path) -> DataFrame:
    """Run a SQL string, or the contents of a .sql file."""
    path = Path(sql_or_path)
    sql = path.read_text() if path.suffix == ".sql" and path.exists() else str(sql_or_path)
    return spark.sql(sql)
