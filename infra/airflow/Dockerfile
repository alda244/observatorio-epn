# Runtime Airflow independiente; worker ETL aislado, sin motor dbt adicional.
FROM apache/airflow@sha256:2d3e42b9de0eca948b9a869817068fedcb8a8eac9827b1e6215de3329d59335f
COPY --from=ghcr.io/astral-sh/uv:0.13.5 /uv /usr/local/bin/uv
USER root
RUN mkdir -p /opt/runtimes/etl && chown -R airflow:0 /opt/runtimes
USER airflow
COPY --chown=airflow:0 infra/airflow/constraints-3.4.0-python3.12.txt /opt/runtimes/constraints.txt
RUN pip install --no-cache-dir 'apache-airflow==3.4.0' 'psycopg2-binary==2.9.13' 'asyncpg==0.32.0' --constraint /opt/runtimes/constraints.txt
COPY --chown=airflow:0 pyproject.toml uv.lock /opt/runtimes/workspace/
COPY --chown=airflow:0 etl/pyproject.toml /opt/runtimes/workspace/etl/pyproject.toml
COPY --chown=airflow:0 api/pyproject.toml /opt/runtimes/workspace/api/pyproject.toml
RUN --mount=type=cache,target=/tmp/.cache/uv,uid=50000,gid=0 UV_PROJECT_ENVIRONMENT=/opt/runtimes/etl-env uv sync --project /opt/runtimes/workspace --package etl --locked --no-dev --no-install-workspace
COPY --chown=airflow:0 etl/src /opt/runtimes/workspace/etl/src
RUN --mount=type=cache,target=/tmp/.cache/uv,uid=50000,gid=0 UV_PROJECT_ENVIRONMENT=/opt/runtimes/etl-env uv sync --project /opt/runtimes/workspace --package etl --locked --no-dev
ENV PYTHONDONTWRITEBYTECODE=1 UV_NO_SYNC=1
