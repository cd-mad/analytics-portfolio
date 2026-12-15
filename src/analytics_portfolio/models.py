"""dbt-style SQL model runner on Spark.

Models live in sql/staging, sql/intermediate and sql/marts. A model refers to
other models, raw views and seeds by name (`from int_segment_latest_count`); the run
order comes from those references, not from file names. Marts are also written
to data/marts/<name>.parquet.

Seeds are small CSVs in seeds/ (lookup tables), registered as views with every
column as a string; cast them in SQL.

sql/functions/*.sql hold reusable SQL functions (like dbt macros), each a
`create or replace temporary function ...` statement run before any model.
"""

import re
from graphlib import TopologicalSorter
from pathlib import Path

import pyarrow.parquet as pq
from pyspark.sql import SparkSession

from analytics_portfolio.config import MARTS_DIR, SEEDS_DIR, SQL_DIR
from analytics_portfolio.spark import register_parquet_views, run_sql

LAYERS = ("staging", "intermediate", "marts")


def discover_models(sql_dir: Path = SQL_DIR) -> dict[str, Path]:
    models: dict[str, Path] = {}
    for layer in LAYERS:
        for path in sorted((sql_dir / layer).glob("*.sql")):
            if path.stem in models:
                raise ValueError(f"duplicate model name: {path.stem}")
            models[path.stem] = path
    return models


def _strip_comments(sql: str) -> str:
    return re.sub(r"--[^\n]*", "", sql)


def build_order(models: dict[str, Path]) -> list[str]:
    """Order models so each runs after the models it references."""
    graph = {}
    for name, path in models.items():
        sql = _strip_comments(path.read_text())
        graph[name] = {o for o in models if o != name and re.search(rf"\b{re.escape(o)}\b", sql)}
    return list(TopologicalSorter(graph).static_order())


def register_seeds(spark: SparkSession, seeds_dir: Path = SEEDS_DIR) -> list[str]:
    names = []
    for path in sorted(seeds_dir.glob("*.csv")):
        spark.read.option("header", True).csv(str(path)).createOrReplaceTempView(path.stem)
        names.append(path.stem)
    return names


def register_functions(spark: SparkSession, sql_dir: Path = SQL_DIR) -> list[str]:
    names = []
    for path in sorted((sql_dir / "functions").glob("*.sql")):
        spark.sql(path.read_text())
        names.append(path.stem)
    return names


def build_all(spark: SparkSession, marts_dir: Path = MARTS_DIR) -> None:
    print(f"Raw views: {', '.join(register_parquet_views(spark)) or '(none - run a download script)'}")
    print(f"Seeds:     {', '.join(register_seeds(spark)) or '(none)'}")
    print(f"Functions: {', '.join(register_functions(spark)) or '(none)'}")

    models = discover_models()
    marts_dir.mkdir(parents=True, exist_ok=True)
    for name in build_order(models):
        path = models[name]
        layer = path.parent.name
        df = run_sql(spark, path)
        df.createOrReplaceTempView(name)
        if layer == "marts":
            # Collected as Arrow and written with pyarrow: marts are small, and
            # Spark's df.write needs Hadoop's winutils.exe on Windows. Arrow keeps
            # Spark's types (dates, nullable ints) that a pandas hop would turn into floats.
            table = df.toArrow()
            pq.write_table(table, marts_dir / f"{name}.parquet")
            print(f"{layer:<13}{name}: {table.num_rows:,} rows written")
        else:
            print(f"{layer:<13}{name}")
