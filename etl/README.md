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

## Módulos de `src/etl/`

Un solo flujo, organizado por responsabilidad:

- `fuentes/` — lectura de SCVS, INEC (REEM) y BCE hacia Plata histórica
  (`rankings.py`, `financial_statements.py`, `attributes.py`, `bce.py`,
  `reem.py`, `reem_tabulados.py`), más los catálogos/esquemas compartidos
  (`ranking_schema.py`, `financial_schema.py`).
- `procesamiento/` — cohorte, recuperación, conciliación, indicadores y Gold
  (`selection.py`, `recovery.py`, `audit.py`, `analysis.py`,
  `consolidation.py`, `validation.py`, `gold*.py`).
- `perfiles_empresa/` — pendiente: el piloto de Company Profile (MB-21–31) se
  retiró en la consolidación 2026-12 y se reimplementará sobre esta
  arquitectura, no sobre el layout por año anterior.
- `bd/` — esquema relacional, conexiones y preparación de PostgreSQL.
- `publicacion/` — carga/activación/verificación de Gold en PostgreSQL,
  validación de artefactos dbt e integridad de evidencia histórica.
- `contracts/` — definiciones de contrato (CIIU, financiero, metadata) y
  reglas usadas por fuentes/procesamiento/publicación.
- `commands/`, `cli.py`, `common.py`, `config.py` — entrada Typer única
  (`etl historico ...`), utilidades compartidas y rutas/variables de entorno.

Los notebooks conservan sus celdas de código, pero no publican resultados de
ejecuciones locales. Necesitan las mismas fuentes externas que el ETL; no son
parte del flujo operativo ni del conjunto de pruebas.
