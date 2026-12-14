"""Run every sql/*.sql file with Spark against data/raw Parquet and write
each result to data/marts/<name>.parquet for the Dash app to read.

Results are collected to pandas before writing. That keeps marts small and
avoids needing Hadoop's winutils.exe, which Spark requires to *write* files on
Windows. Reading Parquet with Spark works without it.
"""

from analytics_portfolio.config import MARTS_DIR, SQL_DIR
from analytics_portfolio.spark import get_spark, register_parquet_views, run_sql


def main() -> None:
    spark = get_spark()
    views = register_parquet_views(spark)
    print(f"Registered views: {', '.join(views) or '(none - run generate_sample_data.py)'}")

    MARTS_DIR.mkdir(parents=True, exist_ok=True)
    for sql_file in sorted(SQL_DIR.glob("*.sql")):
        pdf = run_sql(spark, sql_file).toPandas()
        out = MARTS_DIR / f"{sql_file.stem}.parquet"
        pdf.to_parquet(out, index=False)
        print(f"{sql_file.name}: {len(pdf):,} rows -> {out}")

    spark.stop()


if __name__ == "__main__":
    main()
