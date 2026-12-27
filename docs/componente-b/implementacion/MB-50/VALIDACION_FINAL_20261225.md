# Validación integral del Componente B (25-12-2026)

Todas las comprobaciones se ejecutaron en local sobre `observatorio_local`, sin escribir en Gold ni cambiar credenciales.

## Resultados

| Capa | Comprobación | Resultado |
|---|---|---|
| Lint y formato | `ruff check` / `ruff format --check` sobre `etl api infra analytics` | Sin hallazgos en 224 archivos (los 8 hallazgos del repositorio están en `rag/`, Componente A, que no se modificó) |
| Pruebas | `uv run --no-sync pytest -q` (raíz) | **509 aprobadas**, 21 omitidas por diseño (opt-in) |
| Pruebas de DAGs | `pytest ../infra/airflow/tests` | 5 aprobadas |
| Opt-in ejecutadas hoy | `LEAST_PRIVILEGE_PROBE=1` (propuesta de mínimo privilegio, todo revertido) | Aprobada en tres ejecuciones |
| Alembic | `heads` / `current` | Una cabeza `0037_gold_measure_concept_index`, aplicada |
| dbt | `parse` y `test` | Parse correcto; 3 de 3 pruebas Gold aprobadas |
| Airflow | `verify_dags.py` | `airflow_dags_verified` con 9 DAGs |
| Airflow | `dags test observatorio_gold_consumption` (solo lectura) | Éxito |
| Airflow | `dags test observatorio_inec_context` con `scope=tabulations` | Éxito en 9,6 s; `reem` omitido por scope; artefactos idénticos byte a byte |
| FastAPI | Contrato OpenAPI 1.25 frente al snapshot | Aprobado (`test_contract`) |
| Calidad | `/v1/calidad` | 6 secciones con comando y fecha; vigilancia sin alertas críticas |
| Idempotencia | Tabulados INEC reprocesados | SHA-256 antes igual a después en los 6 artefactos |
| Rendimiento | `measure_api_performance.py --frio` | 176,5 sol./s y p99 157 ms con 8 lectores, 0 errores |
| Portal | Chrome, escritorio y 390 px | 7 vistas sin errores de consola ni violaciones de CSP; sin desplazamiento horizontal |

## Camino reproducible de la fuente oficial al portal

Concepto «uso de servicios en la nube», serie ENESEM TIC 2016–2024:

1. **Fuente oficial.** El INEC publica un ZIP por edición, por ejemplo `https://www.ecuadorencifras.gob.ec/documentos/web-inec/Estadisticas_Economicas/Encuesta_Estructural_Empresarial/2019/2019_ENESEM_Modulo_TIC.zip`. Los siete ZIP están en `crudo/inec/enesem/tic_*` y su SHA-256 coincide con `MANIFEST.csv` (comprobado hoy).
2. **Vigilancia.** `vigilar-fuentes` los detectó como nuevos y propuso `observatorio_inec_context` con `scope=tabulations`. También señaló el cambio de cuestionario: 72 columnas de 2022–2024 ausentes en 2020–2021.
3. **Procesamiento.** El DAG (`dags test`, aprobación explícita) ejecutó `etl historico enesem-tic` y escribió `plata/historico/inec/enesem_tic/serie.json` (SHA-256 `923f634460b0086c…`). La serie registra cada edición con su archivo, su SHA-256 y su validación contra el cuadro oficial 1-A (2016–2018: 15 comparaciones, diferencia máxima 0,000467).
4. **API.** `/v1/contexto/tic/serie?concepto=servicios_nube&dimension=total` devuelve los mismos valores del artefacto: 0,5456 (2016), 0,554, 0,6025, 0,6731, 0,7135, 0,7793, 0,7451, 0,7233 y 0,7121 (2024).
5. **Portal.** La vista TIC, «Evolución 2016–2024», muestra 54,6 · 55,4 · 60,3 · 67,3 · 71,3 · 77,9 · 74,5 · 72,3 · 71,2 %, y distingue las barras de cada cuestionario.

Para repetirlo:

```bash
uv run --no-sync etl historico vigilar-fuentes
docker compose exec airflow airflow dags test observatorio_inec_context \
  -c '{"approve_reprocessing":true,"scope":"tabulations","approved_by":"<operador>","reason":"<motivo de al menos 12 caracteres>"}'
curl -s 'http://127.0.0.1:8001/v1/contexto/tic/serie?concepto=servicios_nube&dimension=total'
```

Después, abrir `http://127.0.0.1:8001/portal#tic`.


## Actualización del 25-12-2026 (tarde): brechas académicas

### Pruebas

| Capa | Comprobación | Antes | Después |
|---|---|---|---|
| Pruebas | `uv run --no-sync pytest -q` | 509 aprobadas, 21 omitidas | **522 aprobadas**, 25 omitidas (opt-in) |
| Pruebas nuevas | cobertura (2), proyección (7), datos abiertos (2), contrato de A (1 sin red y 4 en vivo opt-in), API de proyección (1), mínimo privilegio reforzado (opt-in) | — | Aprobadas |
| Opt-in ejecutadas | `LEAST_PRIVILEGE_PROBE=1` y `CONSUMER_LIVE=1` | — | Aprobadas |
| API | Contrato OpenAPI | 1.25.0 | **1.26.0** (aditivo: `/v1/contexto/tic/proyeccion`) |
| Airflow | `verify_dags.py`; `dags test observatorio_inec_context` con `scope=tabulations` | — | Verificado; éxito en 8,4 s; proyección idéntica byte a byte a la local |
| dbt | `parse` y `test` | 3 de 3 | 3 de 3 (repetido a las 21:58) |
| Alembic | Cabeza | 0037 | 0037 (sin migraciones nuevas) |
| Programaciones | `airflow.dag.is_paused` | — | `observatorio_source_watch` en pausa; los demás son manuales |
| Sintéticos | `publication_release` sin release Gold | 51 | 51 |
| Despliegue | `check_deployment.py --version 1.26.0` | — | 14 de 15 en local (falta HTTPS) |

### Cifras conciliadas

| Indicador | Antes (etiqueta) | Después (definición explícita) |
|---|---|---|
| Historia completa | «5.090 con serie completa 2012–2025» | 5.090 con alguna cifra en los 14 ejercicios (panel común); **4.634** con ventas en los 14; **3.538** con ventas positivas en los 14 |
| Ventas 2012 | 4.676 | 4.676 con ventas (457 en cero, 0 nulas; 4.219 positivas); 5.092 con alguna cifra |
| Diferencias | — | 415 del panel común sin ventas en 2012 (413 empiezan en 2019, 2 en 2018); 1 con ventas en 2012 fuera del panel |
| Huecos | 369 en 222 empresas | Igual; todos entre 2019 y 2024, 361 con otras cifras ese año |
| Años TIC | «2016–2024» | 9 años (2016–2024) en 7 ediciones; la primera reúne 2016–2018 |

### Recorrido reproducible de la fuente al gráfico de proyección

1. ZIP del INEC (SHA-256 del manifiesto verificado).
2. `observatorio_inec_context` con `scope=tabulations`, que ejecuta `enesem-tic`.
3. `serie.json` (`923f6344…`, sin cambios).
4. `proyeccion.json` (`a56cd6db…`, igual en Airflow y en local).
5. `/v1/contexto/tic/proyeccion`.
6. Portal, vista TIC: barras observadas y, aparte, barras rayadas marcadas con asterisco para 2025 y 2026, con la tabla de errores y los límites.

### Incidencias

- **La prueba de mínimo privilegio bloquea a otros lectores.** `ENABLE ROW LEVEL SECURITY` toma `ACCESS EXCLUSIVE` y las consultas concurrentes del API esperan. Ahora tiene `lock_timeout` y la advertencia de ejecutarla sin tráfico.
- **Los cuatro tiempos de espera iniciales** no se reproducen y su causa no se determinó.
- **El runtime ETL de Airflow** es una imagen del 16-12. Los DAGs usan el código del repositorio montado porque `run_etl` fija `PYTHONPATH`; ejecutar el binario sin esa variable usa la copia antigua.
- **El disco** sigue al 95 %, con 14 GB libres. La reconstrucción del API y los 6,3 MB de datos abiertos preparados no lo cambiaron.


## Actualización del 26-12-2026 (tarde): transformación digital, catálogo y pruebas de extremo a extremo

| Capa | Comprobación | Resultado |
|---|---|---|
| Lint y formato | `ruff check` y `ruff format --check` sobre `etl api infra analytics` | Sin hallazgos en 253 archivos (los de `rag/`, Componente A, no se tocaron) |
| Pruebas | `uv run --no-sync pytest -q` (raíz) | **564 aprobadas**, 27 omitidas por diseño |
| Pruebas de DAGs | `pytest ../infra/airflow/tests` | 5 aprobadas |
| Opt-in | `LEAST_PRIVILEGE_PROBE=1 CONSUMER_LIVE=1` | 6 aprobadas (rollback verificado) |
| Alembic | `heads` y `current` | `0037_gold_measure_concept_index`, sin migraciones nuevas |
| dbt | `parse` y `test` | Parse correcto; 3 de 3 pruebas Gold aprobadas |
| Airflow | `verify_dags.py` | `airflow_dags_verified`; `observatorio_bce_context` con tareas `digital_services` e `innovation` |
| Airflow | `dags test` de `digital_services`, `innovation` y `tabulations` | Éxito; huellas de Plata sin cambios. Una traza aislada en la primera ejecución de `tabulations` no se reprodujo al repetirla |
| Idempotencia | Comandos de contexto y `preparar-datos-abiertos` repetidos | Plata y los 31 CSV abiertos con la misma huella, también tras la refactorización de `cli.py` |
| Calidad | `/v1/calidad` | 8 secciones, incluida `fuentes_contexto` (6 fuentes con validaciones y alertas) |
| Datos abiertos | `verificar-publicacion` contra el API local | 12 conjuntos y 24 recursos con SHA-256 correcto; 0 publicados (URL local) |
| Privacidad | `test_personal_data_exposure.py` | 0 coincidencias de correo, documento, teléfono o nombre del recurso MINTEL «2023» en 67 archivos públicos |
| Rendimiento | `measure_api_performance.py --frio` | 8 lectores: 187,7 sol./s, p99 117 ms, 0 errores |
| Portal | Chrome, escritorio y 390 px (marco del mismo origen) | 6 vistas sin desplazamiento horizontal; paneles nuevos con datos; se corrigió el desbordamiento de la serie TIC |
| Gold y operación | Base de datos | Gold activo `cff67994…` (release 1) sin cambios; 51 sintéticos; 0 DAG programados activos; vigilancia en pausa |

**Trazabilidad de una fuente nueva, de extremo a extremo.** Indicador «hogares con acceso a internet», ENEMDU 2025:
1. **Bronce.** `crudo/inec/enemdu_tic/2025/…CSV.zip`, registrado en MANIFEST con su SHA-256.
2. **Plata.** `etl historico enemdu-tic` (o `tabulations` por Airflow) produce `serie.json` (`13e57a11…`).
3. **Validación.** Coincide con la hoja «2. Porcentaje» del tabulado.
4. **API.** `/v1/contexto/tic/hogares-personas?indicador=hogares_internet&anio=2025` devuelve 0,713425 nacional.
5. **Portal.** Vista TIC, panel de hogares y personas: 71,3 %, con mapa provincial.
6. **Descarga.** `/v1/datos-abiertos/inec-enemdu-tic-hogares-personas/enemdu_tic_2022_2025.csv`, verificada por SHA-256.


## Actualización del 26-12-2026 (noche): analítica tecnológica, opt-in y preparación para producción

| Capa | Comprobación | Resultado |
|---|---|---|
| Pruebas | `pytest` (etl y api) | **580 aprobadas**, 28 omitidas por diseño |
| Pruebas opt-in seguras | `SRI_SALES_REAL`, `CONSUMER_LIVE`, `LEAST_PRIVILEGE_PROBE`, `PROFILE_SQL_TESTS`, `GOLD_PROJECTION_SQL_TESTS`, `PUBLIC_LAYOUT_TESTS`, `AIRFLOW_LAYOUT_SQL_TESTS`, `GOLD_POSTGRES_TESTS` (solo la sonda de cancelación) y `TEST_DATABASE_URL` | **599 aprobadas**, 2 omitidas y 1 deseleccionada (detalle abajo) |
| Sin superusuario | `SUPERUSER_PROBE=1 test_superuser_independence.py` | 2 aprobadas; la propuesta se valida en transacción revertida (MB-49 §9) |
| Airflow | `dags test`: `sercop_technology` (contratación más ecosistema, 69 s) y `digital_services` (con gob.ec) | Éxito; huellas sin cambios. Antes se corrigieron dos defectos que la prueba reveló: el scope ausente del enum y la escritura en `docs/` |
| Airflow, estructura | `verify_dags.py` y `infra/airflow/tests` | Verificado; 6 aprobadas, con la nueva prueba de scopes |
| Despliegue | `check_deployment.py` (24 comprobaciones, con todos los endpoints públicos de la 1.32) | 23 de 24; falta HTTPS, propio del servidor |
| Portal | Chrome, 8 vistas en escritorio y a 390 px; auditoría automática de accesibilidad | Sin desplazamiento horizontal, sin errores de carga, sin controles sin nombre ni ids duplicados; se corrigió el índice interno, que cambiaba de vista |
| Gold y operación | Base de datos | Gold activo `cff67994…` sin cambios; 51 sintéticos; 0 DAG programados activos |

**Pruebas opt-in que no se ejecutaron:**
- `test_activation_reuse_and_stale_generation_in_same_database` llama a la activación del puntero Gold dentro de una transacción. Aunque se revierte, toca el Gold activo que la restricción protege.
- `test_model_transition_sql` (2 casos) necesita una base anterior a la migración 0022 y corre en la CI.

## Actualización del 26-12-2026 (cierre): inteligencia empresarial, ACTI, comunicación y auditoría

| Capa | Comprobación | Resultado |
|---|---|---|
| Pruebas | `pytest` en etl, api e `infra/airflow/tests` | **607 aprobadas** (522, 79 y 6) |
| Pruebas opt-in seguras | Las mismas variables que la actualización anterior, sin la sonda de activación Gold | **625 aprobadas** (ETL 533, API 86, Airflow 6). La sonda de mínimo privilegio fallaba según el orden de la suite por el hilo de precalentamiento y se aisló |
| Contrato en vivo | `CONSUMER_LIVE=1 test_consumer_contract.py`, con un recorrido de 31 rutas públicas contra la base real | 6 aprobadas. El recorrido detectó un error de tipos SQL antes de publicar |
| Airflow | `verify_dags.py` después de `reserialize` | Verificado. Se corrigió la tarea duplicada `watch__1` (la verificación la señalaba y un filtro de salida la ocultaba) |
| Catálogo | `preparar-datos-abiertos` y `verificar-publicacion --base-url …/v1/datos-abiertos` | 16 conjuntos y 32 recursos verificados (SHA-256 y filas); 16 paquetes CKAN válidos; 0 publicados |
| Vigilancia remota | `vigilar-fuentes-remotas` | Sin ediciones nuevas ni errores de red |
| Portal | Chrome: 9 vistas a 500 px y con zoom equivalente a 390 px; fallo de red simulado; teclado | Sin desplazamiento horizontal ni errores de consola. El reintento restaura la sección. El enlace para saltar al contenido no cambia la vista |
| Operación | Copia lógica medida en flujo | 1,57 GB, 109 s, índice legible; restauración no ensayada (requiere una segunda base) |
| Gold y programación | Base de datos | Gold activo `cff67994…` sin cambios; 52 versiones de publicación (1 real y 51 sintéticas); 0 DAG programados activos; disco al 95 % (15 GB libres) |

## Actualización del 27-12-2026: scraping ampliado, PDF, SENAE y publicación preparada

| Capa | Comprobación | Resultado |
|---|---|---|
| Pruebas | `pytest` en etl, api e `infra/airflow/tests` | **616 aprobadas** (531, 79 y 6) |
| Pruebas opt-in seguras | Las mismas variables, sin la sonda de activación Gold | **633 aprobadas** (541, 86 y 6) |
| Migración | `alembic upgrade head` | `0038_documents_profile_attrs`: aditiva (CHECK ampliado y columna `atributos`) |
| Descubrimiento | Lote de 1.851 empresas con candidatos de Common Crawl y reintentos | +424 verificadas, 0 verificaciones perdidas, 199 candidatos retenidos por falta de identidad fuerte |
| Captura | 428 dominios nuevos | 1.438 páginas, 1.380 con respuesta 200; ningún dominio sin página válida |
| Catálogo | `verificar-publicacion` y un cliente independiente (`curl` y `sha256sum`) | 17 conjuntos, 38 CSV y 65 Parquet/JSON: 103 de 103 coinciden por SHA-256; 17 paquetes CKAN válidos; 0 publicados |
| Despliegue | `check_deployment.py` (API 1.40) | 23 de 24; falta HTTPS, propio del servidor |
| Rendimiento | `measure_api_performance.py --lectores 4,8` | p99 global de 115 ms con 8 lectores (antes 117); primera ficha en frío entre 0,3 y 0,5 s (`MB-47/RENDIMIENTO_20261227.json`) |
| Airflow | `verify_dags.py`; imagen reconstruida con pypdf | Verificado; tareas `enrich` y `foreign_trade`; 0 programaciones activas |
| Gold | Base de datos | Gold activo `cff67994…` sin cambios; 52 versiones de publicación (1 real y 51 sintéticas) |
