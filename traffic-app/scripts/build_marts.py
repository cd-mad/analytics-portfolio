"""Build all SQL models with Spark (see traffic_app/models.py)."""

from traffic_app.models import build_all
from traffic_app.spark import get_spark


def main() -> None:
    spark = get_spark()
    build_all(spark)
    spark.stop()


if __name__ == "__main__":
    main()
