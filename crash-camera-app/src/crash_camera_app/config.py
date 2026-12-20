"""Project paths, resolved from the project root so scripts work from any directory."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"  # downloaded Parquet (git-ignored); dbt sources read it
MARTS_DIR = DATA_DIR / "marts"  # dbt marts exported as Parquet, one folder per mart; the app reads them
SEED_DIR = ROOT / "dbt" / "seeds"  # small committed lookups, e.g. geocoded camera intersections
