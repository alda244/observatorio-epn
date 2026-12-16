FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.5 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY etl/pyproject.toml etl/pyproject.toml
COPY api/pyproject.toml api/pyproject.toml
RUN uv sync --locked --package observatorio-api --no-dev --no-install-workspace
COPY api/src/ api/src/
RUN uv sync --locked --package observatorio-api --no-dev
CMD ["uv", "run", "--no-sync", "--package", "observatorio-api", "uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8001"]
COPY portal-datos/index.html portal-datos/index.html
