# MB-10 — API financiera y consumo de releases

**Estado al cierre 08-12-2026 — §22:** FastAPI1.6 desplegada; smoke Gold HTTP aprobado con19 datasets/14.080 empresas, precisión Decimal, linaje y respuesta401 anónima. Rendimiento concurrente sostenido sigue pendiente. [Estado central](../../PLAN_MAESTRO_OBSERVATORIO_EPN.md).

**Corte previo a la ejecución manual — 08-12-2026.** La nota inferior registra
el despliegue pendiente antes del corte; queda superada por el smoke FastAPI1.6
confirmado en §22. Las rutas de corte no deben repetirse.

> Continuidad 07-12-2026: API permanente sobre public: directorio 14.080 y smoke privado de 19 productos aprobados. Estado vigente en [§20 del plan maestro](../../PLAN_MAESTRO_OBSERVATORIO_EPN.md). El resto conserva la entrega histórica.

**Estado: implementado y comprobado localmente.** Se extendió FastAPI para consumir releases congelados de MB-09 mediante un índice PostgreSQL de solo lectura. Se preservaron las rutas existentes, los tres releases SCVS privados, la cohorte y el piloto. **No se inició MB-11 ni se desplegaron cambios en los servicios existentes.**

## Estado comprobado y resultado

Se confirmó el release privado activo `209cd002-718a-5ab8-b7aa-beeaf49d87a3`, resuelto mediante `publication.active`, no por fecha. Su input es el Silver `4a2eed93-5c9e-4168-bd43-e6edae5a7fe4`, SHA256 `e9a1711e7ed1a8dee13df61f7c95baad06a09b1d9d2a86b8b398813912bf9ea4`.

Los **tres releases financieros reales** permanecen conservados y privados. Cada uno contiene 14.029 empresas; se indexaron separadamente sin mezclar snapshots. El archivo fuente de 154.904 filas no se convirtió en una ampliación del universo analítico. Los 500 integrantes del piloto y las categorías TEC/G/C/M/K se mantienen.

El smoke HTTP recorrió **141 páginas y concilió las 14.029 empresas** con el Parquet congelado: claves únicas, categoría, ejercicio, piloto, procedencia, 25 cuentas con estados y cuatro indicadores. No hubo duplicados ni conversiones monetarias a float. La API histórica conservó listado de 14.029 empresas y detalle comprobado con 14 ejercicios.

SCVS continúa con `publication_eligible=false`: **cero punteros y cero distribuciones públicos reales**. Las comprobaciones públicas utilizan únicamente fixtures de autoría propia en `observatorio_mb05_tests`.

## Cambios realizados

| Archivos | Implementación |
|---|---|
| `etl/migrations/versions/0007_serving.py`, `sql/0007_serving.sql` | Índice inmutable de releases, registros, índices y ocho vistas protegidas por canal |
| `etl/migrations/versions/0008_serving_pages.py`, `sql/0008_serving_pages.sql` | Dos funciones SQL de paginación indexada, con permisos y canal fijos |
| `etl/src/etl/releases/serving.py` | Construcción transaccional/idempotente del índice desde distribuciones verificadas por MB-09; Decimal → texto exacto y rechazo de floats |
| `api/src/api/releases/` | Autenticación privada, cursores firmados, modelos, repositorio SQL, rutas y lectura de objetos verificada |
| `api/src/api/main.py` | Registro de rutas nuevas, versión 1.1.0 y errores estandarizados sin exponer excepciones internas |
| `api/tests/test_releases.py`, `etl/tests/test_releases.py` | Seguridad, contratos, integración SQL/API, precisión, cambios de valores, rollback, cursores, corrupción y errores de almacenamiento |
| `api/contracts/openapi-mb10-v1.1.0.json`, `api/README.md` | OpenAPI generado de la implementación de B y guía de consumo |
| `infra/scripts/prepare_mb10.py`, `promote_mb10_fixture.py`, `verify_mb10.py`, `check_mb10_container.py` | Preparación aislada, promoción exclusiva de fixtures, smoke/conciliación/benchmark y contenedor temporal de solo lectura |
| `infra/scripts/check_mb05_db.py`, `infra/postgres/init/01-esquemas.sh` | Preparación del grupo de lectura privado para entornos aislados/nuevos |
| `.github/workflows/etl.yml` | Lint de scripts MB-10; los tests PostgreSQL de releases incluyen los nuevos casos serving |

No se instalaron dependencias ni se alteraron locks. No se cambiaron los modelos dbt ni las tablas históricas de la API. El diff contra Git HEAD incluye avances previos sin commit y no representa únicamente MB-10.

## Arquitectura de lectura

```mermaid
flowchart LR
    F[Release MB-09 congelado y validado] --> V[Verificación de manifiestos y hashes]
    V --> I[Índice SQL inmutable por release]
    A[publication.active + historial de promociones] --> P[Vistas por canal]
    I --> P
    P --> R[FastAPI: pools SQL de lectura]
    R --> J[JSON con decimales exactos]
    R --> D[Descarga de versión explícita]
    O[LocalStore montado solo lectura] --> D
```

`index_release()` reutiliza `_verify_frozen()` de MB-09: valida el release, artefactos y objetos antes de indexar el Parquet. El procesamiento completo del archivo ocurre **una vez en preparación**, no dentro de una solicitud API. La reejecución comprueba hash/conteo y devuelve `indexed=false`.

Alembic administra `serving.release_index` y `serving.record`. La primera tiene PK/FK release y hash Parquet; la segunda tiene PK `(release_id,entity_id,fiscal_year)` e índices adicionales por categoría y piloto. Los triggers impiden UPDATE/DELETE. Los importes se guardan en el payload como cadenas decimales, preservando escala y estado; los identificadores/años y booleanos mantienen sus tipos. Las relaciones apuntan al release inmutable, no a tablas dbt mutables.

Las vistas `v_public_*` y `v_private_*` separan versiones, punteros, registros y distribuciones. **Una versión indexada sin promoción previa en ese canal no es visible.** La versión privada anterior no activada se conserva, pero no se enumera ni descarga por conocer su UUID. El canal público exige además autorización y distribuciones exports; el privado utiliza sus objetos artifacts.

La primera medición mostró que la barrera de seguridad de la vista provocaba lectura/ordenación del release completo. Se conservaron las barreras y se incorporaron `page_public()`/`page_private()`: SQL estático, `STABLE`, `SECURITY DEFINER`, `search_path` fijo, autorización interna por canal y límite máximo 101 para sobrelectura de una fila. Se revocó EXECUTE de PUBLIC y se concedió únicamente al rol correspondiente. No aceptan nombres de relaciones ni SQL del cliente. No contienen escrituras.

El EXPLAIN del cuerpo de lectura confirma **`Index Scan` sobre `record_pkey`, 50 filas devueltas**. La consulta API muestra el Function Scan esperado. Las páginas sin filtros usan el conteo inmutable del índice; los conteos filtrados se calculan en SQL. No se carga ni recorre Parquet para listar empresas o indicadores.

La secuencia operativa debe ser **congelar → indexar → promover**. Si alguien promueve un release aún no indexado, la API falla cerrada como versión no disponible; no mezcla la versión anterior con la nueva. La promoción MB-09 sigue siendo independiente de sus futuros consumidores.

## Endpoints implementados

Las siguientes rutas tienen versión pública `/v1/...` y versión restringida `/v1/privado/...`:

| Ruta relativa | Resultado |
|---|---|
| `/datasets` | Catálogo de productos con puntero activo visible |
| `/datasets/{dataset}/versiones` | Versiones previamente promovidas, con paginación por UUID |
| `/datasets/{dataset}/metadatos` | Metadata del puntero activo o de `release_id` explícito |
| `/datasets/{dataset}/versiones/{version}` | Metadata de una versión autorizada |
| `/datasets/{dataset}/datos` | Registros tipados por el producto, versión fijada por solicitud |
| `/datasets/{dataset}/versiones/{version}/datos` | Registros de una versión explícita |
| `/datasets/{dataset}/finanzas` | 25 cuentas y cuatro indicadores por empresa |
| `/datasets/{dataset}/indicadores` | Proyección de indicadores por empresa |
| `/empresas/{expediente}/finanzas` | Información financiera de la empresa dentro del release SCVS |
| `/datasets/{dataset}/versiones/{version}/descargas/{formato}` | CSV, Parquet, dictionary o methodology íntegros |
| `/datasets/{dataset}/versiones/{version}/diccionario` | Diccionario JSON verificado |
| `/datasets/{dataset}/versiones/{version}/metodologia` | Metodología JSON verificada |

Se conservaron `/v1/empresas`, `/v1/empresas/{expediente}`, sus operationId y sus modelos/respuestas existentes, incluido el histórico 2012–2025. El producto financiero nuevo tiene cobertura detallada 2025; no se inventaron observaciones para otros ejercicios.

Filtros de datos/finanzas: `periodo`, `poblacion`, `release_id`, `grupo`, `en_piloto`, `limit` 1–100 y `cursor`. Las consultas de metadata/descarga tienen un modelo de parámetros distinto: no anuncian filtros financieros que no se apliquen al archivo completo. Los parámetros desconocidos, incluido `channel`, se rechazan.

La paginación de registros utiliza clave ordenada y cursor HMAC que fija dataset, periodo, población, release, canal, filtros, tamaño y última clave. Una promoción posterior no cambia las páginas del cursor anterior. Se rechaza alterar el cursor o reutilizarlo con otro filtro/versión/canal. La lista de versiones usa su propio cursor; puede reflejar nuevas promociones entre solicitudes y no se presenta como una instantánea de todo el catálogo.

Las respuestas financieras incluyen release, generación, periodo, población, moneda, 25 medidas con `value/status/unit`, cuatro indicadores con `value/reason/unit`, edición, ejecución, recurso y hash de origen. **Los valores nuevos son cadenas decimales exactas o null**, no números binarios float. Los ceros observados siguen siendo ceros; no reportado, faltante y no aplicable conservan sus estados. Las respuestas antiguas no se transformaron.

La metadata conserva institución, URL oficial, IDs de procedencia, SHA256, versión de contrato/build, moneda/unidad y estado/licencia. Nunca devuelve el root del filesystem, credenciales ni rutas físicas. La representación decimal coincide con el comportamiento documentado de [Pydantic](https://pydantic.dev/docs/validation/latest/api/pydantic/standard_library_types/).

## Autorización y descargas

El prefijo privado exige Bearer opaco de alta entropía y comprobación de tiempo constante. El dataset privado permitido se configura en el servidor; por defecto solo `scvs.financial.cohort`. No hay parámetro que permita elegir arbitrariamente el canal. Los cursores no sustituyen a la credencial y no autorizan objetos por sí mismos.

Hay pools separados: `rol_api` para legado/público y `rol_api_privado` para consumo privado. Este último hereda solo `rol_serving_private` y tiene lectura por defecto. SQL confirma ausencia de permisos INSERT en datos serving, lectura de tablas crudas, lectura del canal opuesto y UPDATE del puntero. Las vistas/funciones tienen propietarios técnicos; FastAPI no administra ni promueve releases.

Configuración privada: `API_PRIVATE_DATABASE_URL`, `API_PRIVATE_TOKEN_FILE` o secreto de entorno, `API_CURSOR_SECRET_FILE` o secreto de entorno, y `API_RELEASE_STORAGE_ROOT`. El pool público de releases admite `API_RELEASE_DATABASE_URL`; si no se define usa el pool existente. En las pruebas se usó la base de fixtures para el público y la copia aislada real para el privado/legado. No se guardaron secretos en archivos versionables.

Las descargas usan UUID/formato validados y descriptores SQL del canal autorizado. El adaptador abre exclusivamente en lectura, impide claves inseguras/enlaces, comprueba tamaño y SHA256 **sobre el mismo descriptor** antes de emitir la respuesta y transmite en bloques de 64 KiB. Devuelve Content-Length, tipo, ETag y `X-Checksum-SHA256`; el nombre del archivo contiene UUID/formato, no rutas. El coste de leer el archivo para comprobar su integridad es deliberado y se limita a descargas.

Los errores 400/401/404/503 mantienen `application/problem+json`. Se probaron identificadores inválidos, credenciales/cursor no ASCII, versiones inexistentes/no promovidas, cursores manipulados, corrupción de un archivo sintético y errores de almacenamiento. Los fallos de almacenamiento no muestran paths internos. Una falla de dispositivo después de comenzar el stream puede interrumpir la transferencia: el cliente debe comprobar tamaño/hash; no se anuncia atomicidad de red ni soporte Range.

Además del smoke host se ejecutó un contenedor efímero con la imagen local existente, código y almacenamiento bind-mounted **solo lectura**, UID 1000, raíz read-only, capabilities eliminadas y no-new-privileges. La consulta privada devolvió 14.029 empresas y los intentos de abrir raíz/objeto para escritura fueron denegados. Se detuvo y eliminó el contenedor de prueba; no se sustituyó el servicio Docker existente.

## Versionado, promoción y rollback comprobados

Los fixtures tienen valores distintos, no únicamente hashes diferentes:

- A: valores 10, 11 y 12.
- B: valores 20, 21 y 22.
- C: valores 30, 31 y 32, indexado pero nunca promovido; su consulta devuelve 404.

Después de promover B, una consulta nueva devolvió B/20. El cursor anterior siguió devolviendo A/11. Después del rollback, una consulta nueva volvió a A/10. Las descargas de A mantuvieron su tamaño/hash y el release privado SCVS permaneció independiente. Las operaciones de promoción se ejecutaron mediante el servicio MB-09 con credenciales técnicas, nunca por FastAPI ni con su rol.

La API financiera pública no tiene actualmente un release SCVS autorizado y devuelve 404. Las rutas públicas genéricas, metadata, versiones y descargas se comprobaron con los fixtures autorizados; la forma financiera y sus 25 medidas se comprobó con datos reales restringidos y fixtures de serialización. No se etiquetó el fixture genérico como una observación financiera SCVS.

## Pruebas y rendimiento

| Verificación | Resultado real |
|---|---|
| ETL con PostgreSQL aislado | **323 aprobadas, cero omitidas** |
| API, contrato e integración real | **25 aprobadas, cero omitidas**; un aviso Starlette/httpx preexistente |
| HTTP de red | 14.029 empresas conciliadas, 141 páginas, 25 cuentas y cuatro indicadores; cero duplicados |
| Piloto | 500 integrantes preservados |
| Seguridad HTTP | Anónimo privado 401, token erróneo 401, SCVS público/versión privada 404, versión no promovida 404, canal del cliente 400 |
| Descargas | Tamaño/tipo/SHA256 comprobados; corrupción y almacenamiento no disponible rechazados |
| Migraciones | Upgrade/downgrade/upgrade en base de ensayo aislada, sin afectar datos públicos de ensayo |
| Ruff/formato | Correctos; 114 archivos |
| Base original | 14.029 empresas y 118.803 cifras; sin serving/publication/control |
| OpenAPI | JSON generado 1.1.0, pruebas de igualdad con la implementación y compatibilidad del legado |

Medición final por HTTP loopback real, un worker, concurrencia 1, cliente estándar sin pool de conexiones, tres warmups y veinte muestras por endpoint. La memoria se leyó del proceso Uvicorn con `/proc`, excluyendo cliente y PostgreSQL. La línea base se tomó después de la conciliación, por lo que describe un proceso ya caliente, no el arranque frío.

| Endpoint | Mediana | p95 |
|---|---:|---:|
| Finanzas, página de 50 | 7,82 ms | 8,93 ms |
| Empresa financiera | 3,48 ms | 4,26 ms |
| Metadata | 2,52 ms | 3,19 ms |
| Descarga Parquet privado, 2.210.289 bytes | 28,12 ms | 29,88 ms |

RSS/HWM: **83.595.264 bytes** en la línea base y **83.673.088 bytes** al final. Son medidas de esta ejecución local caliente; no son SLA ni estimaciones de concurrencia, producción o red externa. RENDIMIENTO.json conserva todos los valores y los planes SQL, incluido el Index Scan de 50 registros.

## Contrato y evidencias

El [OpenAPI 1.1.0](../../../../api/contracts/openapi-mb10-v1.1.0.json) pertenece a la implementación de B y está preparado para frontend, CKAN y A. **No se modificó `contracts/`, ningún ADR ni un acuerdo compartido.** La adopción como contrato compartido sigue requiriendo revisión conjunta; no se presenta esa aprobación como realizada.

- [API_REAL.json](evidencias/API_REAL.json): conciliación, legado, piloto y descarga privada.
- [CONTRATO_OPENAPI.json](evidencias/CONTRATO_OPENAPI.json): ruta, versión y SHA256 del contrato.
- [SEGURIDAD_PERMISOS.json](evidencias/SEGURIDAD_PERMISOS.json): roles, respuestas negativas, ausencia de publicación SCVS y contenedor read-only.
- [VERSIONADO_ROLLBACK.json](evidencias/VERSIONADO_ROLLBACK.json): valores A/B, cursor fijado y rollback.
- [RENDIMIENTO.json](evidencias/RENDIMIENTO.json): muestras, memoria y planes SQL.
- [REGRESION.json](evidencias/REGRESION.json): pruebas y preservación de la original.
- [CONTENEDOR_LECTURA.json](evidencias/CONTENEDOR_LECTURA.json): smoke adicional sin root/escritura.

Los logs están en `.local/mb10/checks/`; credenciales y contexto en `.local/mb10/` con permisos privados. Las evidencias JSON no contienen tokens, DSN, filas empresariales ni rutas físicas de objetos. La configuración y dataset names de los fixtures se distinguen de los productos reales.

## Reproducción y preparación para MB-11

Desde la raíz, con los servicios y objetos MB-05–MB-09 conservados:

```bash
PYTHONDONTWRITEBYTECODE=1 etl/.venv/bin/python infra/scripts/check_mb05_db.py
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=etl/src etl/.venv/bin/python infra/scripts/prepare_mb10.py
API_MB10_CONTEXT="$PWD/.local/mb10/context.json" api/.venv/bin/python -m pytest api/tests -q
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=etl/src etl/.venv/bin/python infra/scripts/verify_mb10.py
PYTHONDONTWRITEBYTECODE=1 etl/.venv/bin/python infra/scripts/check_mb10_container.py
```

Los helpers operan exclusivamente sobre las bases aisladas; crean/promueven fixtures declarados y no amplían la cohorte. El smoke inicia y detiene servidores temporales. No se dejaron servicios nuevos escuchando ni se reconstruyeron/desplegaron imágenes. Para una ejecución persistente posterior deberá utilizarse la configuración de roles/secrets y mounts de solo lectura demostrada, sin trasladar credenciales de migración a FastAPI.

**Implementado y comprobado:** rutas financieras/release, acceso restringido, lectura SQL indexada, precisión, cursores y descargas por versión, OpenAPI, cambios de valores/rollback, regresiones y mediciones reales.

**Preparado:** MB-11 puede construir la vista financiera sobre Metadata/FinancialPage/IndicatorPage y descargar una versión explícita junto con diccionario/metodología. La interfaz pública SCVS debe seguir indicando indisponibilidad mientras no exista autorización; puede desarrollarse con fixtures. No debe presentar las cifras como población nacional ni inferir historia desde los atributos de 2025.

**Pendiente por alcance posterior:** frontend, aceptación del contrato compartido, autenticación institucional/gestión multiusuario para un despliegue externo, pruebas de carga concurrente y operación persistente. El Bearer local no se presenta como IAM institucional. No se implementaron CKAN, nuevas fuentes, Company Profiles, AWS, S3 ni Airflow. No se repitieron benchmarks Polars ni auditorías generales.

Sin commits, pushes, tickets o despliegues. **MB-10 completada dentro del alcance autorizado; ejecución detenida antes de MB-11.**


### Continuidad 08-12-2026 — modelo consolidado aprobado

API 1.6 implementa análisis privado de cohorte por concepto/alcance/unidad/panel; preserva Decimal y procedencia sin recalcular. Compatibilidad pública y pruebas HTTP aprobadas. Host ASGI: 16 solicitudes/8 lectores, p95 105,56 ms. API permanente sigue en 1.5.0 y 14.080 empresas; despliegue pendiente.

Estado central y evidencia reproducible: §21 del plan maestro y clave
`storage_refactor_20261208` en la evidencia MB-20 existente.
