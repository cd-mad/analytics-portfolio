# Analytics Portfolio

Analytics engineering projects. Each lives in its own folder with its own environment,
dependencies and README.

| Project | What it is |
|---|---|
| [traffic-app](traffic-app/) | Street traffic for Seattle and Philadelphia: public count data downloaded to Parquet, modeled in dbt-style Spark SQL layers (staging, intermediate, marts), and explored in a Plotly Dash dashboard with a street map, hour-of-day and monthly patterns. |

## Working on a project

Projects use [uv](https://docs.astral.sh/uv/). From a project's folder:

```bash
cd traffic-app
uv sync
uv run pytest
```

See each project's README for its data, setup and notes.
