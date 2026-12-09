# ETL/ELT del Componente B

Python es la autoridad para homologación, conciliación e indicadores
financieros. Los originales y productos Bronze/Plata/Gold se suministran fuera
de Git mediante `ETL_DATOS_DIR`; dbt proyecta Gold y no redefine sus fórmulas.
Airflow invoca el consumo integrado desde `infra/airflow/`.

## Desarrollo y pruebas

Python 3.12 y uv. Ejecuta desde la raíz del monorepo:

```sh
uv sync --locked --all-packages --group analytics
uv run --package etl etl --help
uv run pytest etl/tests -q
uv run ruff check etl
uv run ruff format --check etl
```

`TEST_DATABASE_URL` activa solo fixtures de integración aisladas; no lo
configures para una base con datos reales. El arranque de Compose no ejecuta
migraciones ni cargas seed. Las migraciones Alembic son explícitas y cualquier
operación sobre una base debe seguir el plan maestro.

## Rutas de datos

La raíz por defecto es `.local/datos` según el `.env` raíz. Puede ser una ruta
absoluta del entorno o relativa a la raíz del repositorio. Debe contener las
fuentes/manifiestos y, para selección histórica, `universo/2025/universo_2025.csv`.
No hay datos incluidos en Git. Usa únicamente archivos entregados por sus
custodios y verifica derechos antes de redistribuirlos.

El código reutilizable vive en `src/etl/`; migraciones en `migrations/`; pruebas
y fixtures sintéticos pequeños en `tests/`. El workspace uv y el lockfile están
en la raíz. El proyecto dbt único permanece en `../analytics/`.

Los notebooks conservan sus celdas de código, pero no publican resultados de
ejecuciones locales. Necesitan las mismas fuentes externas que el ETL; no son
parte del flujo operativo ni del conjunto de pruebas.
