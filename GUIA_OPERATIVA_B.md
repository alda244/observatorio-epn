# Guía operativa del Componente B

Guía para preparar y operar ETL, PostgreSQL, dbt, FastAPI y Airflow del Observatorio EPN. Está dirigida al entorno académico local; no configure este stack expuesto a Internet.

## 1. Arquitectura y carpetas

El flujo de B es **fuentes ecuatorianas → ETL Python → Parquet/Gold → PostgreSQL → dbt → FastAPI**. Airflow orquesta tareas operativas, pero no transforma cifras financieras. Python es la autoridad de homologación, conciliación e indicadores. Gold conserva los datos validados y el linaje.

- `etl/src/etl/`: extracción, normalización, reglas, almacenamiento, contratos, CLI y migraciones Alembic.
- `etl/tests/`: pruebas unitarias e integración.
- `analytics/`: el único proyecto dbt y su perfil PostgreSQL.
- `api/src/api/`: FastAPI, repositorios y rutas por dominio.
- `infra/postgres/init/`: inicialización de roles/esquemas al crear un volumen PostgreSQL nuevo; no vuelve a ejecutarse en un volumen existente.
- `infra/airflow/`: imagen, configuración de conexión y DAG `observatorio_gold_consumption`.
- `infra/scripts/prepare_environment.py`: preparación del `.env` raíz y autenticación local de Airflow.
- `docker-compose.yml`: único Compose; servicios `db`, `api`, `airflow` y ETL bajo el perfil `operations`.
- `.local/`: configuración privada, datos locales y almacenamiento de publicaciones; está excluida de Git.

Hay una instancia PostgreSQL y una base `observatorio_local`: B usa `public` y la metadata de Airflow usa `airflow`. Los servicios locales de B conectan como `postgres`. La API publica escucha en `127.0.0.1:8001`; Airflow, en `127.0.0.1:8080`.

## 2. Requisitos e instalación de dependencias

Se requiere Git, Docker Engine con Compose, Python 3.12 y `uv`. Desde la raíz:

```bash
uv sync --locked --all-packages --group analytics
uv run --no-sync ruff check etl api infra/scripts/prepare_environment.py infra/airflow/dags
uv run --no-sync ruff format --check etl api infra/scripts/prepare_environment.py infra/airflow/dags
```

`uv.lock` y `.venv/` son únicos en la raíz para ETL, API y dbt. Airflow conserva su intérprete de worker aislado dentro de su imagen porque sus restricciones no son compatibles con el workspace; no es otro entorno local de desarrollo. El runtime de A (`rag/`) es responsabilidad de su integrante y no forma parte de estos comandos.

## 3. Configuración local y datos externos

Cree o actualice el entorno local con:

```bash
uv run python infra/scripts/prepare_environment.py
```

El preparador crea `.env` y `.local/airflow/auth-passwords.json`, aplica permisos privados y no imprime los secretos. Revise los nombres y valores locales editando `.env` con un editor seguro. Mantenga una clave Fernet existente: no la rote en una instalación con conexiones cifradas. En una instalación nueva el preparador genera una clave; en un runtime de Airflow ya existente, importe primero la clave Fernet original a `AIRFLOW_FERNET_KEY` antes de preparar el entorno. `.env.example` es plantilla, no se debe pasar directamente a Compose porque su Fernet está vacía.

Los datos se entregan por un canal autorizado fuera de Git. Por defecto `ETL_DATOS_DIR=.local/datos`; también puede apuntar a un directorio local externo en `.env`. La raíz debe contener, según la operación, `crudo/`, `universo/2025/`, `plata/` y `oro/`. La cohorte esperada se encuentra en `universo/2025/universo_2025.csv`; la API obtiene procedencia de `crudo/MANIFEST.csv`. Bronze, Plata, Gold y archivos de publicación no se descargan al instalar el código. No inicie reprocesamiento hasta verificar manifiestos, licencias, integridad y espacio disponible.

Las rutas locales requeridas por A se documentan en el README principal. Coordine su provisión directamente con el responsable de A; esta guía no las cambia ni las instala automáticamente.

## 4. Instalación desde cero

Use esta secuencia solo cuando realmente se va a crear un volumen PostgreSQL vacío. Las migraciones no cargan datasets y Compose no ejecuta seeds ni migra automáticamente.

```bash
uv sync --locked --all-packages --group analytics
uv run python infra/scripts/prepare_environment.py
# Verifique .env, ETL_DATOS_DIR y la clave Fernet antes de continuar.
docker compose config --quiet
docker compose up -d db
docker compose exec db pg_isready -U postgres -d observatorio_local
uv run --package etl alembic -c etl/alembic.ini upgrade head
uv run --package etl etl estado-airflow
docker compose up -d api airflow
docker compose ps
```

La inicialización de `infra/postgres/init/` crea extensión, roles históricos/esquemas base y el rol de A. La migración Alembic lleva B al modelo actual y crea el esquema operativo de Airflow; al primer arranque Airflow instala su metadata en ese esquema. No ejecute manualmente los scripts de inicialización sobre una base existente. En esta instalación vacía, aprovisione datos externos antes de usar ETL o solicitar productos de datos a la API.

## 5. Operación sobre una base existente

No elimine ni recree el volumen para “reiniciar” la aplicación. Primero confirme servicios y revisión:

```bash
docker compose ps
uv run --package etl alembic -c etl/alembic.ini current
docker compose exec db psql -U postgres -d observatorio_local -c \
  "SELECT current_database(), current_schema(), version_num FROM public.etl_alembic_version"
uv run --package etl etl estado-airflow
uv run --package etl etl historico estado-conexiones
```

La instalación validada está en `0027_airflow_layout`. Si el estado es anterior, no aplique a ciegas `upgrade head`: las migraciones de retiro requieren evidencia, archivos y autorizaciones específicas. Detenga el despliegue y siga el procedimiento y gates registrados para esa transición. En la base existente, preserve `.env`, la Fernet, `.local/airflow/`, el volumen `datos_postgres` y el volumen `almacenamiento`.

Para migrar una instalación ya respaldada/actualizada que esté lista para un despliegue normal:

```bash
uv run --package etl alembic -c etl/alembic.ini upgrade head
docker compose up -d api airflow
```

`upgrade head` en la revisión actual es idempotente y no carga Gold. No ejecute `docker compose down -v`.

## 6. ETL y reprocesamiento

Consulte primero las opciones vigentes, sin procesar datos:

```bash
uv run --package etl etl --help
uv run --package etl etl historico --help
uv run --package etl etl historico gold --help
```

El comando histórico agregado procesa los insumos disponibles de SCVS, ranking y atributos, BCE, REEM y sus tabulados:

```bash
uv run --package etl etl historico todo
```

También se pueden ejecutar pasos por separado:

```bash
uv run --package etl etl historico financieros
uv run --package etl etl historico ranking
uv run --package etl etl historico atributos
uv run --package etl etl historico bce
uv run --package etl etl historico reem
uv run --package etl etl historico reem-tabulados
```

Estos son pasos de reprocesamiento y escriben productos locales. No forman parte del arranque ni son necesarios para servir un Gold que ya está cargado. Antes de ejecutarlos, verifique que los archivos de origen correctos y autorizados estén presentes, confirme las rutas de salida y estime espacio. Para validar Plata existente sin regenerarla:

```bash
uv run --package etl etl historico validar-plata
```

La preparación de un nuevo Gold requiere, en orden, cohorte aprobada, recuperación histórica, auditoría de recuperación, análisis de variables, propuesta de consolidación y materialización. Los comandos `seleccionar`, `recuperar-cohorte`, `auditar-recuperacion`, `analizar-variables`, `plan-consolidacion` y `gold` muestran argumentos requeridos con `--help`; use las rutas de entrada y los artefactos producidos por la ejecución que se esté aprobando. `gold --plan` solo planifica; sin `--plan`, materializa. No repita esta cadena para el Gold validado de la cohorte actual.

## 7. Verificación, carga y activación de Gold

Las siguientes comprobaciones leen el Gold local o PostgreSQL y no regeneran datos:

```bash
uv run --package etl etl historico verificar-gold --help
uv run --package etl etl historico estado-postgres-gold
uv run --package etl etl historico verificar-proyecciones-gold
uv run --package etl etl historico verificar-modelo --help
```

El verificador local necesita `--destino` apuntando a `oro/historico`; el verificador PostgreSQL necesita esa misma ruta y admite `--completo`, que compara todos los registros y puede ser costoso. Úselo solo cuando corresponda a la validación aprobada.

La carga completa es una operación pesada y explícita: `etl historico cargar-gold --help` muestra los requisitos de destino, capacidad disponible y ruta de filesystem. No ejecute una carga solo por iniciar servicios. Tras verificar la carga y ejecutar `etl historico construir-vistas-gold`, la activación es explícita y requiere generación esperada, actor y motivo:

```bash
uv run --package etl etl historico activar-gold --help
```

No proporcione hashes manuales como autoridad; el cliente resuelve la huella del release sellado. No active releases sintéticos archivados.

## 8. dbt

El proyecto y perfil únicos están en `analytics/`; la configuración procede del `.env` raíz. Con Gold cargado y activación válida, ejecute:

```bash
uv run --package etl etl historico construir-vistas-gold
```

El comando coordina el proyecto dbt, entrega el contrato de contenido, crea las proyecciones y ejecuta sus pruebas. `dbt parse` valida el proyecto sin consultar ni construir modelos, por ejemplo desde la raíz:

```bash
DBT_SEND_ANONYMOUS_USAGE_STATS=false uv run python - <<'PY'
import json
from dbt.cli.main import dbtRunner
from etl.warehouse.gold_schema import CONTRACT
result = dbtRunner().invoke([
    "parse", "--project-dir", "analytics", "--profiles-dir", "analytics",
    "--vars", json.dumps({"gold_content_contract": CONTRACT}),
])
if not result.success:
    raise SystemExit(1)
PY
```

## 9. FastAPI

Compose mantiene la API en `http://127.0.0.1:8001`; la documentación interactiva está en `/docs`. Rutas públicas comunes:

```bash
curl -fsS 'http://127.0.0.1:8001/v1/empresas?limit=5'
curl -fsS 'http://127.0.0.1:8001/v1/datasets'
```

Las rutas privadas bajo `/v1/privado/` requieren Bearer con `API_PRIVATE_TOKEN` de `.env`; no escriba el token en documentación, terminal compartida ni historial de comandos. La API devuelve información financiera Decimal sin convertirla a `float`. Desarrollo en host, con `.env` listo:

```bash
uv run --package observatorio-api uvicorn api.main:app --reload --host 127.0.0.1 --port 8001
```

En operación cotidiana use el servicio permanente de Compose, no inicie dos servidores en el mismo puerto.

## 10. Airflow

La interfaz está en `http://127.0.0.1:8080`; usuario `admin` y contraseña configurada por `AIRFLOW_WEB_PASSWORD`. El preparador sincroniza el archivo local de autenticación. Airflow usa PostgreSQL `observatorio_local`, esquema `airflow`, y la Fernet persistente del `.env`.

Compruebe importaciones y DAGs:

```bash
docker compose exec airflow airflow dags list
docker compose exec airflow airflow dags list-import-errors
```

El DAG existente `observatorio_gold_consumption` es manual y verifica consumo de Gold; requiere Gold activo. Para ejecutarlo deliberadamente:

```bash
docker compose exec airflow airflow dags trigger observatorio_gold_consumption \
  --run-id "manual-$(date -u +%Y%m%dT%H%M%SZ)"
docker compose logs --tail=100 airflow
```

Revise el estado en la UI o con el comando Airflow de listados disponible en esa versión. No lance ejecuciones repetidas si una está en curso. El DAG no reconstruye Gold.

## 11. Pruebas y CI/CD

Desde la raíz:

```bash
uv run --no-sync ruff check etl api infra/scripts/prepare_environment.py infra/airflow/dags
uv run --no-sync ruff format --check etl api infra/scripts/prepare_environment.py infra/airflow/dags
(cd etl && uv run --no-sync pytest --cov=etl --cov-report=term-missing)
(cd api && uv run --no-sync pytest tests -q)
uv run --no-sync etl --help
```

Las pruebas de transición completa de migraciones son opt-in y exigen una base desechable independiente; no use `observatorio_local`:

```bash
TEST_DATABASE_URL='postgresql+psycopg://postgres:postgres@127.0.0.1:5432/observatorio_ci' \
MODEL_TRANSITION_SQL_TESTS=1 uv run --no-sync pytest etl/tests/test_model_transition_sql.py -v
```

La configuración de CI usa servicios PostgreSQL efímeros. El workflow `.github/workflows/etl.yml` corre para Pull Requests hacia `main` y pushes a `main` que cambien rutas de B; también se puede iniciar manualmente. No se requiere una ejecución por el evento `push` de cada rama de PR. Una rama de funcionalidad se publica mediante PR; los cambios se integran a `main` tras revisión y CI verde. No mezcle commits locales privados ni datos en la rama de publicación.

## 12. Logs, errores, parada y reinicio

```bash
docker compose ps
docker compose logs --tail=100 db api airflow
docker compose logs -f --tail=100 api
```

- Si Compose informa una variable faltante, ejecute el preparador y verifique `.env`; no use `.env.example` como entorno activo.
- Si API responde 503, revise primero disponibilidad PostgreSQL y configuración del `.env`.
- Si Airflow no descifra conexiones, detenga el servicio y restaure la Fernet original; no genere una nueva clave para reemplazarla.
- Si un DAG tiene error de importación, consulte `airflow dags list-import-errors` y logs antes de reintentar.
- Si una migración se detiene en un gate, preserve la base y los datos, capture el mensaje completo sin secretos y resuelva el pre-requisito correspondiente. No elimine el gate ni ejecute SQL manual para forzarlo.

Parada/reinicio seguros, conservando volúmenes:

```bash
docker compose stop
docker compose start
# Reiniciar solo un servicio tras revisar sus logs:
docker compose restart api
docker compose restart airflow
```

No use `docker compose down -v`, no borre volúmenes y no recree PostgreSQL para resolver errores de aplicación.
