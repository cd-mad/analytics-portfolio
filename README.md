# Analytics Portfolio

Spark SQL over Parquet, served through a Plotly Dash app.

```
raw Parquet ──► Spark SQL (sql/*.sql) ──► marts (Parquet) ──► Dash app
data/raw/        scripts/build_marts.py    data/marts/          app/app.py
```

## Project layout

| Path | What lives there |
|---|---|
| `src/analytics_portfolio/` | Reusable Python package: paths (`config.py`), Spark session and SQL helpers (`spark.py`) |
| `sql/` | One SQL model per file; each becomes `data/marts/<name>.parquet` |
| `scripts/` | Entry points: generate sample data, build marts |
| `app/` | Dash application |
| `data/raw`, `data/marts` | Local data, git-ignored |
| `notebooks/` | Exploration in JupyterLab |
| `tests/` | pytest |

## Setup

Requires [uv](https://docs.astral.sh/uv/) and Java 17 (for Spark).

```bash
uv sync                                     # creates .venv with Python 3.12 + all deps
uv run python scripts/generate_sample_data.py
uv run python scripts/build_marts.py        # runs sql/*.sql with Spark
uv run python app/app.py                    # http://127.0.0.1:8050
```

Other commands:

```bash
uv run pytest            # tests
uv run ruff check .      # lint
uv run ruff format .     # format
uv run jupyter lab       # notebooks
```

## Notes

- **Windows + Spark:** Spark reads Parquet without Hadoop's `winutils.exe`, but
  writing with `df.write` needs it. `build_marts.py` collects results to pandas
  and writes them with pyarrow, so it doesn't need `winutils.exe`.
- **pandas pinned < 3:** PySpark 4.3 doesn't fully support pandas 3 yet.
