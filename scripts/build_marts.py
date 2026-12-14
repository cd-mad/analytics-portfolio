"""Build all SQL models with Spark (see analytics_portfolio/models.py)."""

from analytics_portfolio.models import build_all
from analytics_portfolio.spark import get_spark


def main() -> None:
    spark = get_spark()
    build_all(spark)
    spark.stop()


if __name__ == "__main__":
    main()
