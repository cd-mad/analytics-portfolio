"""Project paths, resolved from the repo root so scripts work from any directory."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"  # source Parquet files (not committed)
MARTS_DIR = DATA_DIR / "marts"  # query outputs the Dash app reads
SQL_DIR = ROOT / "sql"
SEEDS_DIR = ROOT / "seeds"  # small committed lookup CSVs
SPARK_WAREHOUSE_DIR = ROOT / "spark-warehouse"  # git-ignored; Spark's catalog folder
