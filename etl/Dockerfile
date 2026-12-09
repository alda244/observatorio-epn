FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.5 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY etl/pyproject.toml etl/pyproject.toml
COPY api/pyproject.toml api/pyproject.toml
RUN uv sync --locked --package etl --no-dev --no-install-workspace
COPY etl/alembic.ini etl/alembic.ini
COPY etl/migrations/ etl/migrations/
COPY etl/src/ etl/src/
RUN uv sync --locked --package etl --no-dev
WORKDIR /app/etl
CMD ["uv", "run", "--no-sync", "--package", "etl", "etl", "--help"]
