# Spark + dbt in Linux, where Spark needs none of Hadoop's Windows helpers.
# Project files are mounted at /app at run time (see compose.yaml); the image
# only holds Java, Python and the locked dependencies.
FROM python:3.12-slim-bookworm

RUN apt-get update \
    && apt-get install -y --no-install-recommends default-jre-headless procps \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.13.15 /uv /bin/uv

ENV JAVA_HOME=/usr/lib/jvm/default-java \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    PATH=/opt/venv/bin:$PATH \
    PYTHONPATH=/app/src \
    PYSPARK_PYTHON=/opt/venv/bin/python \
    DBT_PROFILES_DIR=/app/dbt

WORKDIR /app
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project
