# Analytics Portfolio

Analytics engineering projects. Each lives in its own folder with its own environment,
dependencies and README.

| Project | What it is |
|---|---|
| [traffic-app](traffic-app/) | Street traffic for Seattle and Philadelphia: public count data downloaded to Parquet, modeled with dbt on Spark SQL in Docker (staging, intermediate, marts), and explored in a Plotly Dash dashboard with a street map, hour-of-day and monthly patterns. |
| [crash-camera-app](crash-camera-app/) | Philadelphia crashes around red light camera intersections, 2006–2025: PennDOT crash files and the City's camera list downloaded to Parquet, modeled with dbt on Spark SQL in Docker, and explored in a Plotly Dash dashboard comparing each site before and after tickets began with the city's other traffic signals. |
| [osm-app](osm-app/) | OpenStreetMap for Pennsylvania: a Geofabrik extract converted to GeoParquet with QuackOSM, with a generated HTML preview of feature counts, tags and a sample map. |

## Working on a project

Projects use [uv](https://docs.astral.sh/uv/) for Python, and Docker where a tool needs
Linux (traffic-app runs dbt and Spark in a container). From a project's folder:

```bash
cd traffic-app
uv sync
docker compose run --rm dbt build
```

See each project's README for its data, setup and notes.
