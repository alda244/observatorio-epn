# Guía operativa del Componente B

Guía para preparar y operar ETL, PostgreSQL, FastAPI y Airflow del Observatorio EPN. Está dirigida al entorno académico local; no configure este stack expuesto a Internet.

## 1. Arquitectura y carpetas

El flujo de B es **fuentes ecuatorianas → ETL Python → Parquet/Gold → PostgreSQL → vistas SQL → FastAPI**. Airflow orquesta tareas operativas, pero no transforma cifras financieras. Python es la autoridad de homologación, conciliación e indicadores. Gold conserva los datos validados y el linaje.

- `etl/src/etl/`: extracción, normalización, reglas, almacenamiento, contratos, CLI y migraciones Alembic.
- `etl/tests/`: pruebas unitarias e integración.
- `etl/src/etl/publicacion/vistas.py`: proyecciones y comprobaciones en PostgreSQL.
- `api/src/api/`: FastAPI, repositorios y rutas por dominio.
- `infra/postgres/init/`: inicialización de roles/esquemas al crear un volumen PostgreSQL nuevo; no vuelve a ejecutarse en un volumen existente.
- `infra/airflow/`: imagen/runtime aislado, DAGs TaskFlow del ETL disponible y verificador de importación/grafo para CI.
- `infra/scripts/prepare_environment.py`: preparación del `.env` de B y autenticación local de Airflow.
- `docker-compose.yml`: único Compose; servicios `db`, `api`, `airflow` y ETL bajo el perfil `operations`.
- `.local/`: configuración privada, datos locales y almacenamiento de publicaciones; está excluida de Git.

Hay una instancia PostgreSQL y una base `observatorio_local`: B usa `public` y la metadata de Airflow usa `airflow`. Los servicios locales de B conectan como `postgres`. La API publica escucha en `127.0.0.1:8001`; Airflow, en `127.0.0.1:8080`.

## 2. Requisitos e instalación de dependencias

Se requiere Git, Docker Engine con Compose, Python 3.12 y `uv`. Desde `componente-b/`:

```bash
uv sync --locked --all-packages
uv run --no-sync ruff check etl api infra/scripts/prepare_environment.py infra/airflow/dags
uv run --no-sync ruff format --check etl api infra/scripts/prepare_environment.py infra/airflow/dags
```

`uv.lock` y `.venv/` son únicos en `componente-b/` para ETL y API. Airflow conserva su intérprete de worker aislado dentro de su imagen porque sus restricciones no son compatibles con el workspace; no es otro entorno local de desarrollo. El runtime de A (`rag/`) es responsabilidad de su integrante y no forma parte de estos comandos.

## 3. Configuración local y datos externos

Cree o actualice el entorno local con:

```bash
uv run python infra/scripts/prepare_environment.py
```

El preparador crea `.env` y `.local/airflow/auth-passwords.json`, aplica permisos privados y no imprime los secretos. Revise los nombres y valores locales editando `.env` con un editor seguro. Mantenga una clave Fernet existente: no la rote en una instalación con conexiones cifradas. En una instalación nueva el preparador genera una clave; en un runtime de Airflow ya existente, importe primero la clave Fernet original a `AIRFLOW_FERNET_KEY` antes de preparar el entorno. `.env.example` es plantilla, no se debe pasar directamente a Compose porque su Fernet está vacía.

Los datos se entregan por un canal autorizado fuera de Git. Por defecto `ETL_DATOS_DIR=.local/datos`; también puede apuntar a un directorio local externo en `.env`. La raíz debe contener, según la operación, `crudo/`, `universo/2025/`, `plata/` y `oro/`. La cohorte esperada se encuentra en `universo/2025/universo_2025.csv`; la API obtiene procedencia de `crudo/MANIFEST.csv`. Bronze, Plata, Gold y archivos de publicación no se descargan al instalar el código. No inicie reprocesamiento hasta verificar manifiestos, licencias, integridad y espacio disponible.

La ejecución de B es independiente del asistente. Para importar la configuración local anterior, consulta el README de B antes de generar las claves.

## 4. Instalación desde cero

Use esta secuencia solo cuando realmente se va a crear un volumen PostgreSQL vacío. Las migraciones no cargan datasets y Compose no ejecuta seeds ni migra automáticamente.

```bash
uv sync --locked --all-packages
uv run python infra/scripts/prepare_environment.py
# Verifique .env, ETL_DATOS_DIR y la clave Fernet antes de continuar.
docker compose config --quiet
docker compose up -d --wait db
docker compose exec db pg_isready -U postgres -d observatorio_local
uv run --package etl alembic -c etl/alembic.ini upgrade head
uv run --package etl etl estado-airflow
docker compose up -d --build api airflow
docker compose ps
```

Si el puerto 8080 está ocupado por otro servicio, defina `AIRFLOW_PORT` (por ejemplo `AIRFLOW_PORT=8081 docker compose up -d airflow`). El portal queda en `http://127.0.0.1:8001/portal` y la documentación del API en `/docs`.

La inicialización de `infra/postgres/init/` crea extensión, roles históricos/esquemas base de B. La migración Alembic lleva B al modelo actual y crea el esquema operativo de Airflow; al primer arranque Airflow instala su metadata en ese esquema. No ejecute manualmente los scripts de inicialización sobre una base existente. En esta instalación vacía, aprovisione datos externos antes de usar ETL o solicitar productos de datos a la API.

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

La revisión de destino es `0039_vistas_sql`. Para actualizar desde `0038_documents_profile_attrs`, verifica el respaldo, detén la API y Airflow y conserva el volumen de PostgreSQL, el almacenamiento y la clave Fernet. El cambio de nombre del rol propietario afecta a la instancia PostgreSQL completa. Usa la instancia dedicada de B. Si partes de una revisión anterior, revisa los requisitos de las migraciones pendientes antes de avanzar.

Para migrar una instalación ya respaldada/actualizada que esté lista para un despliegue normal:

```bash
uv run --package etl alembic -c etl/alembic.ini upgrade head
docker compose up -d --build api airflow
```

`upgrade head` en la revisión actual es idempotente y no carga Gold. No ejecute `docker compose down -v`.

## 6. ETL y reprocesamiento

### Perfiles corporativos y calidad (comandos de solo lectura o reproducibles)

| Comando | Qué hace |
|---|---|
| `etl historico evaluar-perfiles --muestra 150 --semilla observatorio-epn-2026` | Cobertura, calidad semántica, corroboración y muestra de identidad con su herramienta HTML de revisión |
| `etl historico evaluar-perfiles --anotaciones <csv>` | Precisión estricta y amplia con intervalo, desde el CSV exportado por la herramienta |
| `etl historico verificar-idempotencia-perfiles` | Repite extracción, publicación y carga en una transacción revertida y compara huellas |
| `etl historico comparar-descubrimiento --a <csv> --b <csv>` | Cambios por expediente entre dos versiones de `historial/` |
| `etl historico auditar-fuentes-empresa` | Empresas con información aprovechable por fuente |
| `etl historico auditar-calidad-financiera` | Cobertura anual, huecos, duplicados, atípicos y balances del Gold activo |
| `etl historico calcular-variantes-financieras` | Indicadores analíticos complementarios (no oficiales) que lee la ficha ampliada |

Dentro del contenedor de Airflow use `/opt/runtimes/etl-env/bin/etl` con las rutas `/var/lib/observatorio/datos/...`, porque los manifiestos de captura guardan rutas del contenedor.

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
uv run --package etl etl historico verificar-consumo
```

`verificar-consumo` requiere `API_PRIVATE_TOKEN` (del `.env` de B) y la API accesible; es la misma comprobación que ejecuta el DAG `observatorio_gold_consumption`.

El verificador local necesita `--destino` apuntando a `oro/historico`; el verificador PostgreSQL necesita esa misma ruta y admite `--completo`, que compara todos los registros y puede ser costoso. Úselo solo cuando corresponda a la validación aprobada.

La carga completa es una operación pesada y explícita: `etl historico cargar-gold --help` muestra los requisitos de destino, capacidad disponible y ruta de filesystem. No ejecute una carga solo por iniciar servicios. Tras verificar la carga y ejecutar `etl historico construir-vistas-gold`, la activación es explícita y requiere generación esperada, actor y motivo:

```bash
uv run --package etl etl historico activar-gold --help
```

No proporcione hashes manuales como autoridad; el cliente resuelve la huella del release sellado. No active releases sintéticos archivados.

## 8. Vistas de PostgreSQL y CKAN

Alembic instala las 24 vistas de lectura. Las 19 proyecciones de datos Gold se generan a partir del contrato de campos y claves, junto con las vistas de versión y catálogo. SRI, SERCOP y PIB tienen consultas propias. Los cambios de datos se reflejan al consultar las vistas.

Con una versión Gold cargada y validada, antes de activarla, y con la serie BCE completa para el segundo comando, ejecuta desde B:

```bash
uv run etl historico construir-vistas-gold
uv run etl historico construir-vista-pib
```

La construcción de Gold verifica claves, conteos del manifiesto y estados semánticos. Si una comprobación falla se revierte la transacción. Para comprobar la versión sin modificar vistas usa `--solo-pruebas`. El parámetro `--solo-vistas` deja las pruebas pendientes y no activa una versión. El DAG de despliegue realiza la verificación completa antes de solicitar la activación.

Con la API activa y una versión publicada, `uv run etl historico preparar-ckan` comprueba el catálogo privado y prepara el JSON en `ETL_DATOS_DIR/seleccion/ckan/`. Después ejecuta `uv run etl historico validar-catalogo` y `uv run etl historico publicar-catalogo` para ver la simulación. Solo agrega `--aplicar` cuando dispongas de una instancia autorizada, permisos y credenciales configuradas en el `.env` de B.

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

Los DAGs del Componente B son manuales (`schedule=None`), salvo `observatorio_source_watch`, que es de solo lectura, diario y se crea en pausa. `observatorio_gold_consumption` es de solo lectura y verifica el consumo del Gold ya activo. Los DAGs SCVS e INEC aceptan `scope` para reprocesar solo la parte que cambió (SCVS: `financial_statements`, `rankings`, `attributes`; INEC: `reem`, `tabulations`); dentro de cada parte se reprocesan todos los años, porque los comandos ETL no seleccionan por año. BCE reprocesa su rango completo. Los DAGs de materialización, carga y activación están separados para que una ejecución no publique implícitamente un producto. El montaje de `ETL_DATOS_DIR` se comparte con el worker Airflow, que necesita permiso de escritura para los reprocesamientos autorizados.

Antes de operar por primera vez, aprovisione los pools dentro de la metadata Airflow existente:

```bash
docker compose exec airflow airflow pools set etl_io 2 "I/O and bounded verification"
docker compose exec airflow airflow pools set etl_heavy 1 "Memory and disk intensive ETL"
```

Verifique inventario y errores de importación:

```bash
docker compose exec airflow airflow dags list
docker compose exec airflow airflow dags list-import-errors
```

Corridas de fuentes: reemplace operador y motivo por valores reales. La puerta falla cerrada si no se entrega aprobación. Estas operaciones escriben Plata y requieren que los archivos oficiales externos estén preparados y que exista espacio.

```bash
docker compose exec airflow airflow dags trigger observatorio_scvs_silver \
  --conf '{"approve_reprocessing":true,"approved_by":"Nombre del operador","reason":"Reprocesamiento SCVS autorizado y revisado"}'
docker compose exec airflow airflow dags trigger observatorio_inec_context \
  --conf '{"approve_reprocessing":true,"approved_by":"Nombre del operador","reason":"Reprocesamiento REEM autorizado y revisado"}'
docker compose exec airflow airflow dags trigger observatorio_bce_context \
  --conf '{"approve_reprocessing":true,"approved_by":"Nombre del operador","reason":"Reprocesamiento BCE autorizado y revisado"}'
```

Los tres DAGs anteriores requieren todos los insumos que esperan sus comandos ETL. SCVS valida Plata al terminar estados, rankings y atributos. INEC ejecuta microdatos y tabulados en paralelo; sus salidas son productos separados. No se descarga ninguna fuente.

El DAG de cohorte crea su salida en un directorio aislado por `run_id`, sin reemplazar la cohorte canónica. Requiere el baseline externo, los productos Plata actuales y espacio real suficiente para la recuperación histórica completa:

```bash
docker compose exec airflow airflow dags trigger observatorio_cohort_recovery \
  --conf '{"approve_cohort_selection":true,"approve_extraction":true,"approved_by":"Nombre del operador","reason":"Cohorte y recuperación autorizadas luego de revisar el baseline","baseline_file":"/var/lib/observatorio/datos/universo/2025/universo_2025.csv"}'
```

La puerta de extracción compara el espacio libre que reporta el plan con el espacio real del volumen montado. La recuperación se escribe bajo un directorio exclusivo de la corrida. La salida final es una propuesta de consolidación para revisión; el DAG no materializa Gold.

La materialización Gold requiere archivos de cohorte, recuperación, auditoría y propuesta ya generados y revisados, y una aprobación expresa. La ruta de Gold es la ruta canónica de datos montada en el contenedor:

```bash
docker compose exec airflow airflow dags trigger observatorio_gold_materialization \
  --conf '{"approve_materialization":true,"approved_by":"Nombre del operador","reason":"Materialización autorizada tras revisar recuperación y propuesta","cohort_run_id":"<run_id exitoso de observatorio_cohort_recovery>","include_context":true}'
```

Primero debe terminar correctamente `observatorio_cohort_recovery`; el DAG comprueba ese `run_id` en metadata Airflow y deriva de él las rutas. Revise la propuesta resultante antes de autorizar esta segunda corrida. El DAG materializa el release local y verifica manifiesto, hashes y semántica; no lo carga ni activa.

La carga y activación usan otro DAG. Antes de iniciarlo, mida el espacio libre del volumen PostgreSQL y el filesystem del worker ETL; use como `available_storage_bytes` el menor valor de ambos. La tarea compara esa cifra con la planificación y el cargador repite la comprobación en su filesystem local. Las mediciones no reservan capacidad; ejecute la carga solo inmediatamente después de comprobarlas:

```bash
docker compose exec db df -B1 --output=avail /var/lib/postgresql/data
docker compose exec airflow df -B1 --output=avail /
```

Consulte también la generación actual del release activo por la ruta privada API, con el token cargado en el entorno sin imprimirlo:

```bash
set -a
. ./.env
set +a
curl -fsS -H "Authorization: Bearer ${API_PRIVATE_TOKEN}" \
  http://127.0.0.1:8001/v1/privado/gold/releases/activo
```

Si la base no tiene release activo todavía, la generación esperada inicial es `0`; si ya existe, use el `generation` devuelto por API.

```bash
docker compose exec airflow airflow dags trigger observatorio_gold_deployment \
  --conf '{"approve_load":true,"approve_activation":true,"approved_by":"Nombre del operador","reason":"Carga y activación autorizadas luego de revisar el candidato","available_storage_bytes":0,"capacity_path":"/","generation_expected":0,"release_actor":"Nombre del operador","release_reason":"Motivo contractual de publicación","expected_release_id":"<64-caracteres-hex-del-release-sellado>","materialization_run_id":"<run_id exitoso de observatorio_gold_materialization>"}'
```

Sustituya `available_storage_bytes`, `generation_expected`, `expected_release_id` y `materialization_run_id` por valores vigentes verificados. No use los valores de ejemplo. El DAG confirma la corrida exitosa de materialización, planifica esa huella explícita, compara espacio, carga, verifica SQL, crea y comprueba las vistas SQL para la misma huella y solo después pasa por la puerta de activación. Una corrección o discrepancia debe detener la corrida y atenderse antes de reintentar.

Para el DAG de consumo previamente validado:

```bash
docker compose exec airflow airflow dags trigger observatorio_gold_consumption \
  --run-id "manual-$(date -u +%Y%m%dT%H%M%SZ)"
docker compose logs --tail=100 airflow
```

El DAG `observatorio_gold_consumption` no reconstituye datos. Los DAGs históricos pausados son metadata retenida y no se consideran procesos operativos. SRI y SERCOP se integran con `observatorio_scvs_silver` y `registry_only=true`; los perfiles corporativos, con `observatorio_company_profiles`; ENESEM y la serie TIC, con la tarea `tabulations` de `observatorio_inec_context`; la publicación en CKAN es la tarea opcional `publish_catalog` del despliegue Gold (desactivada por defecto). No hay DAGs de adquisición automática ni de ARCOTEL, SEPS o Superintendencia de Bancos.

### Vigilancia de fuentes y propuesta de procesamiento

`observatorio_source_watch` (o `etl historico vigilar-fuentes`) detecta archivos nuevos, modificados o eliminados en `crudo/`, verifica el SHA-256 del manifiesto, la frescura y la calidad, y compara las columnas de cada CSV (también dentro de los ZIP) con la versión anterior o con el archivo equivalente de otro año. No procesa nada. Escribe en `ejecuciones/vigilancia/ultimo.json`:

- `cambios_estructura`: columnas nuevas, ausentes o en otro orden. Una columna o un miembro ausente es una alerta crítica.
- `propuesta_procesamiento`: una entrada por DAG con los archivos afectados, la `conf` sugerida (con `validate_only=true` cuando el DAG lo admite y sin `approved_by` ni `reason`), las dependencias (materialización y activación Gold manuales), el impacto y las validaciones. Si hay columnas ausentes, el estado es `requiere_revision_de_estructura`.

Para seguir la propuesta, ejecute primero la `conf` sugerida en modo validación, revise el resultado y luego autorice con `approve_*=true`, operador y motivo. Ejemplo de lote selectivo validado el 25-12-2026 (tabulados INEC, 9,6 s, artefactos idénticos byte a byte):

```bash
docker compose exec airflow airflow dags trigger observatorio_inec_context \
  --conf '{"approve_reprocessing":true,"scope":"tabulations","approved_by":"Nombre del operador","reason":"Reprocesamiento selectivo tras la propuesta de la vigilancia"}'
```

La primera vigilancia con detección de estructura señaló correctamente el cambio de cuestionario ENESEM TIC (72 columnas de 2022–2024 ausentes en 2020–2021), la ruptura que la serie armonizada ya resuelve por concepto.

Revise el estado en la UI o con el comando Airflow de listados disponible en esa versión. No lance ejecuciones repetidas si una está en curso. El DAG no reconstruye Gold.

**Ediciones nuevas en las fuentes externas.** La tarea `remote` del mismo DAG (o `etl historico vigilar-fuentes-remotas`) consulta solo metadatos: fichas CKAN del catálogo nacional, ficha anual de ventas del SRI y carpeta anual de la ENEMDU TIC. Compara cada recurso con `MANIFEST.csv` por URL, id o nombre de archivo y escribe `ejecuciones/vigilancia/remota.json`. Un error de red queda registrado en su fuente y las demás continúan. Cada fuente declara su modo de actualización:
- **automática:** OpenAlex y gob.ec;
- **detección automática, descarga manual:** MINTEL, SRI, SENADI, ENEMDU y SERCOP;
- **manual:** SCVS, REEM/ENESEM y BCE.

El DAG sigue en pausa.

## 11. Pruebas y CI/CD

Desde `componente-b/`:

```bash
uv run --no-sync ruff check etl api infra/scripts/prepare_environment.py infra/airflow/dags
uv run --no-sync ruff format --check etl api infra/scripts/prepare_environment.py infra/airflow/dags
uv run --no-sync ruff check infra/airflow/verify_dags.py infra/airflow/tests
uv run --no-sync ruff format --check infra/airflow/verify_dags.py infra/airflow/tests
(cd etl && uv run --no-sync pytest ../infra/airflow/tests -q)
(cd etl && uv run --no-sync pytest --cov=etl --cov-report=term-missing)
(cd api && uv run --no-sync pytest tests -q)
uv run --no-sync etl --help
```

Las pruebas de transición son optativas. CI las ejecuta con un PostgreSQL efímero en la revisión 0021 antes de completar la migración. Nunca apuntes las pruebas a un volumen con datos reales.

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

## 13. Reutilización de artefactos y retención

- **Ediciones de fuentes crudas** (SCVS/INEC/BCE): `fuentes/attributes.py::_canonical()` y `fuentes/financial_statements.py::_canonical_edition()` eligen siempre la edición más reciente por fecha en el nombre de archivo, sin reprocesar las anteriores. Antes de borrar una edición superada: compare SHA-256 y cobertura real (no solo tamaño), confirme que ningún archivo activo de un release Gold la referencia por ruta en su `manifest.json["inputs"]`, y anote la comparación (fechas, hashes, conteos) junto al dato en lugar de un documento nuevo. Actualice la nota de `MANIFEST.csv`; no borre la fila.
- **Releases Gold**: un único `oro/historico/releases/<huella>/` activo por `current.json`. Una nueva materialización crea una carpeta nueva; `activar-gold` mueve el puntero atómicamente. Las carpetas de releases anteriores no se borran automáticamente — antes de eliminar una, confirme que no es la activa (`current.json`) y que no es un release sintético pendiente de un retiro formal (`preparar-retiro-modelo`, dos pasos, nunca ad hoc).
- **Artefactos de sesión** (`etl/datos/seleccion/*.json`/`*.log` sueltos en la raíz, fuera de `cohorte/`, `auditoria/`, `analisis/`, `historico/`): son capturas de salida de comandos manuales, no insumos del pipeline. Antes de borrar cualquiera, verifique que su ruta no aparezca en `manifest.json["inputs"]` del release Gold activo.
- **Ejecuciones de Airflow**: todos los DAG son `schedule=None` (solo manuales), así que `dag_run`/`task_instance`/`log` crecen únicamente cuando alguien dispara una corrida. La retención usa el comando nativo de Airflow, sin tablas ni scripts propios:

  ```bash
  # primero en seco, para ver cuántas filas tocaría
  docker compose exec -T airflow airflow db clean --clean-before-timestamp "$(date -d '90 days ago' --iso-8601=seconds)" --dry-run
  # con --skip-archive ausente (por defecto), lo purgado queda en tablas _archive, no se pierde
  docker compose exec -T airflow airflow db clean --clean-before-timestamp "$(date -d '90 days ago' --iso-8601=seconds)" -y
  ```

  No reduzca la ventana por debajo de lo que necesite para auditar una corrida ya cerrada; no use `--skip-archive` salvo que el espacio sea crítico y ya haya exportado lo necesario.

- **Archivos generados por las ejecuciones** (`.local/datos/ejecuciones/<run_id>/`, uno por corrida de `observatorio_cohort_recovery`/`observatorio_gold_materialization`): son datos reales (cohorte, recuperación, auditoría, análisis, propuesta), distintos de los metadatos de Airflow de arriba — `airflow db clean` no los toca. Antes de borrar el directorio de una corrida:
  1. Confirme en Airflow (`airflow dags list-runs observatorio_gold_materialization -o json` / `observatorio_gold_deployment`) que ningún `cohort_run_id`/`materialization_run_id` de una corrida **exitosa** posterior apunta a ese `run_id`.
  2. Confirme que su ruta no aparece en `manifest.json["inputs"]` del release Gold activo.
  3. Conserve por defecto las corridas más recientes (p. ej. las últimas 3) de cada DAG; borre el resto con los pasos 1-2 ya verificados.

No use `docker compose down -v`, no borre volúmenes y no recree PostgreSQL para resolver errores de aplicación.


## 14. Rotación coordinada de credenciales

Comprobado el 25-12-2026 sin mostrar valores: cinco secretos en uso aparecen en commits ya publicados del remoto (`API_PRIVATE_TOKEN`, `API_CURSOR_SECRET`, `AIRFLOW_JWT_SECRET`, `AIRFLOW_WEB_PASSWORD` y `POSTGRES_PASSWORD`); la clave Fernet nunca se publicó. Ningún archivo del Componente A los usa. Antes de cualquier despliegue fuera del equipo local:

| Secreto | Consumidores | Efecto de rotarlo |
|---|---|---|
| `API_PRIVATE_TOKEN` | API (`releases/security.py`), comprobación de consumo (`publicacion/consumption.py`, `commands/gold.py`), preparación del catálogo (`publicacion/ckan.py`), `api/gold_smoke.py` | Los clientes privados necesitan el nuevo token |
| `API_CURSOR_SECRET` | API | Se invalidan los cursores de paginación emitidos |
| `AIRFLOW_JWT_SECRET` | Airflow (API, planificador) | Se cierran las sesiones abiertas |
| `AIRFLOW_WEB_PASSWORD` | Inicio de sesión de Airflow (`.local/airflow/auth-passwords.json`) | Nueva contraseña de la interfaz |
| `POSTGRES_PASSWORD` | `db`, API, Airflow y ETL (`etl/config.py`, `api/config.py`) | Requiere `ALTER ROLE postgres PASSWORD ...` y reinicio coordinado |

Antes de rotar, `uv run python infra/scripts/prepare_environment.py --plan` muestra, sin valores, qué secretos figuran en el historial de los archivos de entorno, sus consumidores, el orden, la verificación y la recuperación. No cambia nada.

Procedimiento:
1. Vaciar los valores publicados en `.env` (la clave Fernet se conserva).
2. Ejecutar `uv run python infra/scripts/prepare_environment.py`, que regenera los secretos que coinciden con valores publicados y escribe `auth-passwords.json`.
3. Para PostgreSQL, ejecutar `ALTER ROLE postgres PASSWORD` con el nuevo valor antes de reiniciar.
4. Ejecutar `docker compose up -d --force-recreate api airflow`.
5. Ejecutar `uv run python infra/scripts/prepare_environment.py --verify`, que debe indicar `environment_consistent`, HTTP 200 con el token y 401 sin él.

### Mínimo privilegio

La propuesta para el API público está en `infra/postgres/least_privilege_proposal.sql` y su validación, en [la validación histórica](https://github.com/alda244/observatorio-epn/blob/61393a9042f92a6d42ebc6091fe3a576b6a2d17c/docs/componente-b/implementacion/MB-49/MINIMO_PRIVILEGIO_20261225.md). Se prueba sin cambiar nada con `LEAST_PRIVILEGE_PROBE=1 uv run --no-sync pytest -q api/tests/test_least_privilege.py`. Como paso intermedio, `API_DB_ROLE=rol_api` hace que cada lectura del API asuma ese rol (`SET LOCAL ROLE`); solo funciona después de aplicar los grants propuestos.

### Ventas y compras del formulario 104 (SRI)

El servidor del SRI no responde a clientes que no sean un navegador. Los CSV de «Ventas - Compras» (`https://www.sri.gob.ec/datasets`) se descargan en el navegador. Después se registran y se procesan:

```bash
uv run --no-sync etl historico registrar-ventas-sri --origen <carpeta> --diccionario <SRI_Diccionario_Ventas.xlsx>
uv run --no-sync etl historico ventas-sri            # o con --anio para algunos años
docker compose exec airflow airflow dags trigger observatorio_bce_context \
  --conf '{"approve_reprocessing":true,"scope":"sri_sales","approved_by":"Nombre","reason":"Serie de ventas del formulario 104"}'
```

`registrar-ventas-sri` no sobrescribe un archivo existente con otro contenido. `ventas-sri` rechaza un esquema incompatible con la edición del diccionario y conserva la última salida válida (`diagnostico.json`).

### Contraste con referencias, SERCOP nacional, MINTEL y catálogo abierto

```bash
uv run --no-sync etl historico contrastar-ventas-sri --referencia <copia de Referencias_MB37_SRI_CCQ>
uv run --no-sync etl historico sercop-nacional        # 12 paquetes OCDS, unos 75 s
uv run --no-sync etl historico mintel-enhd            # solo el CSV 2021 sin datos personales
uv run --no-sync etl historico preparar-datos-abiertos
# Airflow: observatorio_bce_context con scope sri_sales, sercop_national o digital_skills
```

### Transformación digital: hogares, gobiernos locales, economía digital e innovación

```bash
uv run --no-sync etl historico enemdu-tic             # ENEMDU TIC 2022–2025 desde microdatos, unos 7 s
uv run --no-sync etl historico mintel-nmcis           # ciudades inteligentes, 221 GAD
uv run --no-sync etl historico sri-economia-digital   # catastros de servicios digitales, mercados y agregadores
uv run --no-sync etl historico senadi-patentes        # solicitudes de propiedad industrial 2011–2021
uv run --no-sync etl historico preparar-datos-abiertos
uv run --no-sync etl historico verificar-publicacion --base-url http://127.0.0.1:8001/v1/datos-abiertos
uv run --no-sync etl historico publicar-calidad       # incluye la sección fuentes_contexto
# Airflow: observatorio_bce_context con scope digital_services o innovation;
#          observatorio_inec_context con scope tabulations (incluye enemdu-tic si hay ZIP)
```

Los comandos leen solo Bronce ya registrado (no descargan), escriben Plata de forma atómica y son idempotentes. `verificar-publicacion` descarga cada recurso y compara su SHA-256. Solo una URL HTTPS no local cuenta como publicación; con `--dcat` escribe `catalogo.dcat.jsonld` para esa URL.

### Contratación tecnológica, ecosistema, modelos y gobierno digital

```bash
uv run --no-sync etl historico sercop-tecnologia      # OCDS JSON con ítems; ~1 min con 6 procesos
uv run --no-sync etl historico ecosistema-tecnologico # lectura del Gold activo; usa sercop-tecnologia
uv run --no-sync etl historico modelos-predictivos    # validación temporal de 18 series
uv run --no-sync etl historico registrar-gobec        # descarga controlada de gob.ec (~30 min, manual)
uv run --no-sync etl historico gobierno-digital       # procesa la última instantánea
# Airflow: observatorio_bce_context con scope sercop_technology o digital_services
# Si Airflow no toma una edición del DAG: docker compose exec airflow airflow dags reserialize -B dags-folder
```

### IA, inteligencia empresarial, innovación, hallazgos y validación humana

```bash
uv run --no-sync etl historico openalex-ia              # consulta OpenAlex y guarda la respuesta (manual)
uv run --no-sync etl historico observatorio-ia          # IA por dimensiones, sin combinarlas
uv run --no-sync etl historico indices-digitales        # índices exploratorios con sensibilidad
uv run --no-sync etl historico inteligencia-empresarial # rankings SCVS completos + Gold, ~10 s
uv run --no-sync etl historico acti-innovacion          # encuesta ACTI 2012–2014 ya registrada en Bronce
uv run --no-sync etl historico hallazgos                # al final: lee los artefactos anteriores
uv run --no-sync etl historico herramienta-validacion   # HTML para anotar 150 identidades y 358 procesos
uv run --no-sync etl historico evaluar-contratacion --anotaciones <csv exportado>
uv run --no-sync etl historico vigilar-fuentes-remotas  # ediciones nuevas, solo metadatos
# Airflow: observatorio_bce_context, scope innovation (SENADI, ACTI, IA, índices y hallazgos)
#          o sercop_technology (contratación, ecosistema e inteligencia empresarial)
```

Notas:
- `inteligencia-empresarial` solo mide la permanencia desde 2018. Los rankings 2012–2017 casi no registran salidas.
- `hallazgos` omite, sin fallar, los hallazgos cuyo artefacto no exista.
- Copia lógica: en [la medición de respaldo](https://github.com/alda244/observatorio-epn/blob/61393a9042f92a6d42ebc6091fe3a576b6a2d17c/docs/componente-b/implementacion/MB-48/MEDICION_COPIA_LOGICA_20261226.md) están el procedimiento medido en flujo (1,57 GB y 109 s) y la propuesta de retención. No hay copias automáticas.

### Perfiles ampliados, documentos PDF, comercio exterior y talento

```bash
uv run --no-sync etl historico descubrir-sitios-commoncrawl     # candidatos .ec por nombre (lee el grafo en flujo)
ETL_PERFILES_CONCURRENCIA=10 uv run --no-sync etl historico descubrir-dominios-perfiles \
  --universo <lote>/universo.csv --fuentes sitios_commoncrawl.csv --fuentes sitios_exportadores.csv \
  --fuentes sitios_sercop.csv --fuentes etl/seed/dominios.csv --destino <lote>/universo_con_dominios.csv
uv run --no-sync etl historico capturar-perfiles --dominios <lote>/universo_con_dominios.csv --destino <lote>/capturas
uv run --no-sync etl historico extraer-perfiles --manifiesto <lote>/capturas/manifiesto.json --destino <lote>/perfiles.json
uv run --no-sync etl historico cargar-perfiles --perfiles <lote>/perfiles.json
uv run --no-sync etl historico extraer-atributos-perfiles       # sin red; redes, certificaciones, fundación, tecnologías
uv run --no-sync etl historico procesar-documentos-web          # PDF del sitio verificado; reanudable (30 días)
uv run --no-sync etl historico presencia-tecnologica
uv run --no-sync etl historico senae-importaciones [--regimen simplificado]   # en flujo, ~25 min la primera vez
uv run --no-sync etl historico senescyt-oferta                   # CC BY-NC: solo API y portal, no catálogo abierto
# Airflow: observatorio_company_profiles (tarea enrich) y observatorio_bce_context (scope foreign_trade)
```

Notas:
- La concurrencia solo agrega dominios distintos en paralelo; cada dominio mantiene una solicitud a la vez, su intervalo y su `robots.txt`.
- Los candidatos de Common Crawl solo se aceptan con identidad fuerte (RUC, razón social o nombre comercial del SRI en el sitio).
- Los PDF no se guardan; sin capa de texto quedan como `requiere_ocr` porque no hay OCR instalado.
- La migración 0038 debe estar aplicada (`alembic upgrade head`).

`registrar-gobec` no repite la instantánea del día salvo con `--forzar`, y descarta contactos y HTML largo. La muestra de validación de la contratación queda en `plata/historico/sercop/tecnologia/muestra_validacion.csv` con las etiquetas vacías.

Para operar sin superusuario: `infra/postgres/superuser_independence_proposal.sql`, validada con `SUPERUSER_PROBE=1 uv run --no-sync pytest etl/tests/test_superuser_independence.py`. Se aplica solo con autorización y credenciales nuevas.

El recurso «2023» de habilidades digitales del MINTEL contiene datos personales y no se procesa. `etl/tests/test_personal_data_exposure.py` comprueba que sus valores no aparecen en ninguna superficie pública.

`registrar-ventas-sri --revision` guarda una nueva publicación del SRI en `revisiones/` sin reemplazar la vigente.
