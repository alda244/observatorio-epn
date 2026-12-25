# Auditoría técnica integral — Componente B

> **Documento histórico.** Su matriz de 50 historias (corte 30-11-2026) está superada. El estado vigente único está en la §34 de [PLAN_MAESTRO_OBSERVATORIO_EPN.md](PLAN_MAESTRO_OBSERVATORIO_EPN.md).

**Cierre vigente 08-12-2026:** §22 del plan maestro acredita por reporte operativo confirmado la ejecución de 0022–0027, public30/airflow60, dbt, FastAPI1.6 y DAG de consumo Gold. La comprobación acotada halló tres DAGs previos pausados con código en metadata, pero sin archivos ejecutables en el contenedor; se preserva historial. El cuerpo inferior es la auditoría histórica, no el estado actual.

**Publicación GitHub: bloqueada hasta depurar historial.** Rama local `fix-implementacion-airflow`, HEAD `8435f6915ddea1af193125b7787fd0b1ea995a9f`, 13 commits adelante de `origin/main` local y cero atrás; no existe rama remota homónima. GitHub se consultó en modo lectura: `main` remoto está en `f5dc1fdc72d00afc87f2401b64500d101464e520` y no aparece la rama de trabajo. El repositorio remoto es público.

**Dependencias revisadas estáticamente:** Python `>=3.12,<3.13`; workspace uv raíz con ETL/API, un `uv.lock` y grupo `analytics` fijado a dbt Core1.12.7/dbt-postgres1.11.0. `api/uv.lock` ya no existe en el branch. Airflow sigue en runtime Docker separado y con sus constraints; no se mezcla en el `.venv` raíz. El build dbt/API/Airflow informado exitoso acredita consumo de esas dependencias en la ejecución indicada; no se corrió `uv lock --check` ni se modificó resolución durante esta auditoría.

El pack local ocupa ~1.30 GiB. Los 13 commits exclusivos contienen 67 blobs >10 MB; el mayor es un CSV REEM de 6.488.560.476 bytes. HEAD registra563 rutas bajo datos/evidencias; `origin/main` registra164 rutas de esas categorías y un libro SCVS de 18.087.337 bytes es su único blob >10 MB. Hay microdatos REEM, rankings/balances SCVS, Parquet y CSV de cobertura. Los blobs grandes no están en la punta remota verificada, pero el libro SCVS de 18 MB sí está publicado en `main`. `.env`, `.local/` y `.venv/` están ignorados; `.env.example` es una plantilla. La inspección de rutas del historial no encontró `.env`, llaves/certificados ni dumps de base; no se escanearon los valores de los blobs, así que no se puede certificar ausencia de secretos.

**Riesgo central:** el push de la rama actual añadiría al remoto la historia con esos67 blobs grandes, además de enviar todos sus13 commits exclusivos. `main` remoto ya contiene el libro SCVS de18 MB; excluirlo por completo requiere decidir si los datos fuente salen también del árbol del nuevo branch y cómo se suministrarán localmente. La rama de trabajo además tiene23 cambios sin commit (código, configuración, informes/evidencia); no está lista para push. No hay upstream local ni rama remota homónima.

**Plan de publicación recomendado, todavía no ejecutado:** no publicar el branch actual ni cherry-pickear sus13 commits completos. Crear un worktree separado desde el SHA remoto verificado, transferir por allowlist solo código B/configuración y documentación curada mediante parches excluyendo nuevas rutas `etl/datos/`, Parquet/CSV de empresa, evidencia extensa, `.local/`, `.env`, `.venv`, archivos generados y contratos compartidos; mantener `rag/` y `widget/` byte por byte como están en la base aprobada. Antes de llamarlo publicable, decidir cómo sacar también los archivos de datos heredados del árbol del branch —incluido el libro ranking de18 MB— sin borrar las copias locales y cómo proveerlos al ETL fuera de Git. Ejecutar escaneo de secretos con redacción y revisión completa de los blobs antes de aprobar commits y push. Si se exige eliminar datos del historial remoto, requiere autorización/coordinar con A y todas las personas consumidoras; no hacer `filter-repo`, reset, force-push ni borrados en esta ronda.

**Comandos de inspección previos a una futura aprobación** (solo lectura):

```bash
git status --short --branch
git branch -vv
git remote -v
git rev-list --left-right --count origin/main...fix-implementacion-airflow
git rev-list --objects origin/main..fix-implementacion-airflow | git cat-file --batch-check='%(objecttype) %(objectsize) %(rest)' | awk '$1=="blob" && $2>10000000 {print $2, $3}' | sort -nr
git ls-tree -r -l origin/main | awk -F '\t' '{split($1,a," "); if(a[4]+0>10000000) print a[4],$2}' | sort -nr
```

**Preparación propuesta de un branch aislado (no ejecutada; requiere aprobación).**
No crea commits ni hace push. El allowlist omite `etl/datos/`, evidencias CSV/JSON
extensas, contratos compartidos, ADR y rutas A. Parte del `main` remoto verificado.

```bash
cd /home/miguel/Documents/EPN/Tesis/observatorio-epn
git fetch origin --prune
git worktree add --detach ../observatorio-epn-publicacion origin/main
git -C ../observatorio-epn-publicacion switch -c refactor/componente-b-0027

git diff --binary origin/main...fix-implementacion-airflow -- .dockerignore .env.example .github/workflows/etl.yml .gitignore README.md conftest.py docker-compose.yml pyproject.toml uv.lock api analytics etl/pyproject.toml etl/src etl/migrations etl/tests infra docs/componente-b/PLAN_MAESTRO_OBSERVATORIO_EPN.md docs/componente-b/implementacion/MB-04/INFORME_MB-04.md docs/componente-b/implementacion/MB-05/INFORME_MB-05.md docs/componente-b/implementacion/MB-06/INFORME_MB-06.md docs/componente-b/implementacion/MB-09/INFORME_MB-09.md docs/componente-b/implementacion/MB-10/INFORME_MB-10.md docs/componente-b/implementacion/MB-12/INFORME_MB-12.md docs/componente-b/implementacion/MB-20/INFORME_MB-20.md | git -C ../observatorio-epn-publicacion apply
git diff --binary fix-implementacion-airflow -- .dockerignore .env.example .github/workflows/etl.yml .gitignore README.md conftest.py docker-compose.yml pyproject.toml uv.lock api analytics etl/pyproject.toml etl/src etl/migrations etl/tests infra docs/componente-b/PLAN_MAESTRO_OBSERVATORIO_EPN.md docs/componente-b/implementacion/MB-04/INFORME_MB-04.md docs/componente-b/implementacion/MB-05/INFORME_MB-05.md docs/componente-b/implementacion/MB-06/INFORME_MB-06.md docs/componente-b/implementacion/MB-09/INFORME_MB-09.md docs/componente-b/implementacion/MB-10/INFORME_MB-10.md docs/componente-b/implementacion/MB-12/INFORME_MB-12.md docs/componente-b/implementacion/MB-20/INFORME_MB-20.md | git -C ../observatorio-epn-publicacion apply

git -C ../observatorio-epn-publicacion diff --check
git -C ../observatorio-epn-publicacion status --short
git -C ../observatorio-epn-publicacion diff --stat
```

La propuesta evita que el nuevo branch incorpore los67 blobs exclusivos >10 MB,
pero hereda `main`, que ya contiene al menos un libro de ranking de18 MB y otros
archivos de datos menores. Para sacar también esos datos del árbol versionado y
su historia, hace falta aprobar una política de ubicación externa y una operación
coordinada de limpieza de historia; no se ejecuta ni se fuerza en este plan.
Antes de commits/push aún faltan revisión de cada ruta transferida, escaneo de
secretos redactado, pruebas en el worktree y decisión sobre el ranking heredado.

**Estado vigente: §22 del plan maestro.** Los hallazgos que comienzan después de esta nota corresponden a cortes anteriores y se conservan como historial, no como comandos operativos actuales.

**Corte diagnóstico: 07-12-2026, antes de la refactorización.**

La refactorización fue aprobada y hay bloques implementados y probados. Estado
operativo posterior: [plan maestro §17](PLAN_MAESTRO_OBSERVATORIO_EPN.md#17-refactorización-incremental-aplicada--ejecución-manual-pendiente)
y [único informe MB-20](implementacion/MB-20/INFORME_MB-20.md).
Continuidad comprobada: API 1.5.0 desplegada; build dbt completo y smoke Gold
acreditados. La simplificación local PostgreSQL está preparada, pendiente de
reiniciar clientes/aplicar 0018; detalles vigentes en §19 del plan maestro. Directorio de 14.080 probado por HTTP
temporal; grafo dbt alternativo y workers anteriores retirados.

Los hallazgos siguientes conservan la evidencia del corte auditado; no son un
segundo informe de implementación ni instrucciones para repetir aquella auditoría.

El Gold relacional está cargado y tiene evidencia de igualdad exacta e idempotencia.
La integración de consumo está incompleta: PostgreSQL/dbt funcionan, pero el
contenedor HTTP sigue en **1.3.0**, sin la ruta Gold del código **1.4.0**. El
directorio público sigue sirviendo **14.029** empresas. No procede declarar toda
la plataforma migrada ni cerrar las historias de API/orquestación/publicación.

Este diagnóstico vigente sustituye las conclusiones operativas de la auditoría
30-11-2026, conservada íntegra más abajo como evidencia histórica. No cambia
acuerdos compartidos, migraciones aplicadas, datos ni infraestructura.

## Evidencia, método y límites

Inventario recursivo con `rg --files --hidden`, análisis AST de Python, imports,
búsquedas de consumidores, lectura de SQL/dbt/DDL/Compose/CLI/contratos/tests y
artefactos de ejecución. **508 archivos** visibles: ETL 181, API 36, analytics 52,
infra 48, docs 183, portal 1, contratos 1 y cinco archivos/configuraciones raíz.
Incluye `.github` (1). El listado excluye A (`rag/`, `widget/`), `.git`, `.local`,
venvs y `etl/datos`; esas áreas generadas se revisan solo mediante artefactos
seleccionados. No equivale a revisar línea por línea cada evidencia o binario.
No se inspecciona el contenido de secretos. El inventario y sus imports se
incorporan al JSON de evidencia ya existente de MB-20, clave
`component_b_architecture_audit_20261207`.

Se ejecutaron consultas **READ ONLY**, con timeout de cinco segundos, sobre
catálogos, tablas pequeñas y un empresa-año indexado. No se repitieron COPY,
conteos completos Gold, comparación masiva, dbt build, migraciones o campañas.
Los conteos exactos proceden de la ejecución manual y de su verificador; las
estadísticas actuales `reltuples` son estimaciones, no una segunda certificación
exacta. Los scripts con efectos de escritura solo se leyeron.

### Validación funcional

| Comprobación | Resultado real y alcance |
|---|---|
| Gold completo | `gold_carga.json`: 30.144.987 filas, 19 datasets; 1.059,577 s; mínimo observado 16.449.007.616 bytes libres. No se repitió |
| Igualdad SQL/Parquet | `gold_validacion_sql.json`: `validated_relational_gold_exact`, 30.144.987 filas comparadas, 113 artefactos y 21 tablas; conservación exacta de valores/tokens/alertas/procedencia según el verificador ejecutado |
| Idempotencia | `gold_idempotencia.json`: `reused:true`, mismo fingerprint. Es evidencia de reejecución previa; no nuevo COPY durante esta auditoría |
| SQL actual | Revisión `0016_local_gold`; un release validado, `release_key=1`, fingerprint `cff679948720a8a05f966e659cf3a97b2b703c1e92d69a5efef91a7a124d9cd3`; cero restricciones Gold no validadas |
| dbt | Ocho vistas reales, propiedad `rol_dbt`, comentario `dbt:32982f3b-4002-466d-97a9-ff5c266f06a7`; manifest y run_results comparten esa invocación. Ocho modelos `success`, dos tests `pass`, cero fallos |
| Coste dbt observado | Tests `gold_release_counts`: 92,497 s; `gold_semantic_states`: 186,659 s. No son pruebas ligeras para repetir en cada solicitud |
| Permisos | `rol_api_privado`: SELECT de `analytics.gold_indicador`, sin USAGE/SELECT/INSERT Gold crudo, `default_transaction_read_only=on`. `rol_api` y `rol_asistente` sin acceso Gold. `rol_dbt`: lectura cruda, sin INSERT de indicadores. Ningún rol de aplicación consultado es superuser/createrole/createdb |
| Lectura real desde contenedor API | Con `API_PRIVATE_DATABASE_URL`: BD `observatorio_local`, rol `rol_api_privado`, expediente 2/año 2012, 20 filas; valores no nulos devueltos como Decimal. Demuestra conexión SQL, **no endpoint Gold HTTP** |
| Rendimiento SQL acotado | `EXPLAIN ANALYZE BUFFERS`: 0,400 ms ejecución, 0,192 ms planificación, 457 bloques hit, cero lecturas/temp/escrituras; usa `indicador_pkey`. Muestra única con caché caliente, sin concurrencia: no p95 ni capacidad productiva |
| HTTP desplegado | `/openapi.json`: 1.3.0; `/v1/empresas?limit=1`: 200, total 14.029; ruta Gold: 404. El 404 es ruta ausente, no prueba de autenticación correcta |
| Estado de servicios | Stack principal: db saludable, api/airflow activos, etl exited(0). Solo BD empresarial `observatorio_local`, metadata `airflow_metadata` y BD administrativa `postgres`; no otra BD empresarial actual |
| Contaminación legacy | `publication.release`: 51 releases, **todos sintéticos**; hay punteros activos sintéticos. No se eliminan. No son los releases SHA de Gold |
| Pruebas nuevas | ETL seleccionadas 148 pass/7 skip; API completa 27 pass/8 skip. La deprecación Starlette/httpx permanece; TestClient terminó fuera del sandbox, sin bloqueo |

Los siete skips ETL son: uno opt-in de cancelación (aprobado en el corte anterior,
no repetido ahora), tres rutas de datos legacy ausentes y tres integraciones que
exigen aislamiento SQL. Los ocho API dependen del contexto privado de fixtures
MB-10. No habilitarlos contra datos reales para obtener una suite artificialmente
verde. No se ejecutó toda la suite ETL, cuyos tests SQL tienen otros efectos.

SHA256 dbt: manifest `b31895975b66cc98f1afcb56dcc898eed335e3ddceebbc1827616f53c5b52911`;
run_results `4e8fef22279ec065ce31828c1040d3cd45acd04aeab4300a9a360c764cec5840`.
Las evidencias de carga están en `etl/datos/seleccion/gold_{carga,idempotencia,validacion_sql,dbt,permisos_api}.json`.

## Hallazgos priorizados con referencias

**F01 · Alta · Hecho: despliegue y código difieren.** El código incluye la ruta
Gold y versión 1.4 ([main.py:11](../../api/src/api/main.py#L11),
[router:38](../../api/src/api/routers/gold.py#L38)); HTTP solo anuncia 1.3 y no la
ruta. Falta construir/desplegar y hacer el smoke real. No regenerar ni recargar
para resolver un despliegue pendiente.

**F02 · Alta · Hecho: dos superficies financieras y dos cohortes consumibles.**
[companies.py:7](../../api/src/api/repositories/companies.py#L7) y sus FIGURES leen
`public.v_empresa/v_cifras_anuales`, no Gold; SQL confirma 14.029 empresas.
[bd/schema.py:59](../../etl/src/etl/bd/schema.py#L59) conserva importes Float;
Gold usa NUMERIC y exact tokens. No sobrescribir legacy con Gold ni borrar esas
vistas: la API pública depende de ellas y A puede depender de sus contratos.
Proponer adaptación compatible, con explícita versión/cohorte/procedencia y
revisión compartida donde corresponda.

**F03 · Alta · Hecho/riesgo operativo: Compose sigue arrancando el cargador seed.**
[docker-compose.yml:36](../../docker-compose.yml#L36) ejecuta Alembic head y `etl bd
--seed`; API depende del éxito de ese servicio (:40). Ese cargador hace upsert de
public desde `etl/seed` ([load.py:107](../../etl/src/etl/pipeline/load.py#L107)).
No se ha demostrado una corrupción nueva; existe el riesgo verificable de volver
a escribir datos legacy al usar `compose up` con dependencias. Separar tareas
operativas de migración/carga del arranque HTTP, manteniendo un solo Compose.

**F04 · Alta · Hecho: la autoridad de transformación no está unificada en todas
las rutas.** Gold Python calcula indicadores
[gold_indicators.py:87](../../etl/src/etl/pipeline/historical/gold_indicators.py#L87).
Las ocho vistas Gold dbt solo proyectan. Sin embargo,
[macros/ratios.sql:1](../../analytics/macros/ratios.sql#L1),
[mart_company_financial.sql:1](../../analytics/models/financial/mart_company_financial.sql#L1)
y [history_growth.sql:1](../../analytics/models/historical/history_growth.sql#L1)
calculan ratios/crecimiento legacy. El modo Gold los desactiva, pero
[dbt_project.yml:12](../../analytics/dbt_project.yml#L12) deja Gold false y legacy
true por defecto. [pipeline.py:255](../../etl/src/etl/orchestration/pipeline.py#L255)
fuerza `gold_enabled:false` en la orquestación existente. Hay duplicación
semántica y una vía operativa todavía activa; no duplicación de cálculo durante
el build Gold comprobado. Migrar consumidores y retirar fórmulas legacy después
de pruebas de equivalencia de contrato, no de igualdad ingenua de conceptos.

**F05 · Alta · Hecho: publicación Gold y publicación legacy no están conectadas.**
[releases/repository.py:61](../../api/src/api/releases/repository.py#L61) resuelve
UUID en `serving.v_*_active`; [gold.py:67](../../etl/src/etl/warehouse/gold.py#L67)
resuelve `current.json` local y pide un SHA, mientras las vistas SQL fijan un SHA.
`gold.release.integration_state='validated'` no significa publicado/activo.
Las 51 filas sintéticas no deben participar en la selección automática Gold.
No escoger «último timestamp» ni convertir SHA a UUID truncado.

**F06 · Media · Hecho: cobertura HTTP Gold muy limitada.** Solo indicadores por
empresa-año, no empresas, balances/candidatas, cuentas adicionales lazy,
ratios oficiales, agregados o contexto REEM/BCE. Los operand IDs se conservan,
pero no hay un endpoint Gold de navegación de su procedencia/alertas.
[gold_indicators.py:101](../../etl/src/etl/pipeline/historical/gold_indicators.py#L101)
bloquea operandos con calidad y conserva reason; el API no devuelve las alertas
originales del balance. Eso no es pérdida SQL; sí capacidad de explicación HTTP
pendiente. No añadir `quality_flags` inventados a cada indicador.

**F07 · Media · Hechos de seguridad y riesgos delimitados.** El token usa
comparación constante y longitud mínima
[security.py:17](../../api/src/api/releases/security.py#L17), SQL parametrizado,
validaciones Pydantic y errores SQL saneados. Secretos del contenedor tienen
longitud >=32, sin imprimir valores; no demuestra entropía/rotación. Gold 200 no
establece `Cache-Control: private,no-store`, a diferencia del router legacy
[router.py:61](../../api/src/api/releases/router.py#L61). Tampoco declara respuestas
401/404/503/problem en su decorador (:38), aunque handlers existen; contratos
incompletos respecto del comportamiento. Hay connect_timeout pero no presupuesto
SQL por petición en [private_engine:12](../../api/src/api/releases/repository.py#L12).
Recomendar timeout y política de caché explícita; no afirmar ataque/exposición
ocurrida. API usa un token compartido, no autorización por empresa/usuario.
Puertos del Compose son loopback; no hay TLS/rate limiting de borde acreditado.

**F08 · Media · Hecho: verificación física incompleta ante futuras derivas.**
[gold_verify.py:45](../../etl/src/etl/warehouse/gold_verify.py#L45) compara columnas,
tipos/nullability y restricciones no validadas/triggers deshabilitados, pero no
comprueba el inventario/definición esperado de PK/FK/CHECK/guards: una restricción
eliminada no aparece como «no validada». También exige head exacto 0016 (:89),
lo que rechazará futuras migraciones compatibles. El ensayo DDL offline y las FK
actuales son útiles; no implican que exista hoy una pérdida de integridad.
Arrays `operand_ids/candidate_ids` no tienen FK por elemento; esa integridad es
semántica Python, no relacional automática.

**F09 · Media · Hecho: pruebas/CI no cubren aún el vertical Gold completo.**
[workflow:143](../../.github/workflows/etl.yml#L143) ejecuta integración legacy,
pero no lista los tests `test_gold_*` en el job PostgreSQL ni build Gold fixture.
El job general sí los descubre como pruebas offline; no confundirlo con COPY
real. Los tests dbt Gold revisan dos conteos y estados seleccionados, no cada
columna de las ocho vistas ni las 19 tablas. La comparación exacta SQL/Parquet
complementa el build, no debe duplicarse como otro cálculo de negocio.
[gold_smoke.py:41](../../api/src/api/gold_smoke.py#L41) espera 20 indicadores: el
contrato aprobado enumera 21 incluyendo HHI por categoría; no es inconsistencia
por sí misma, pero el literal merece derivarse del contrato.

**F10 · Media · Hecho: complejidad y responsabilidad mezclada.** AST: reconcile
872 líneas ([history_reconcile.py:38](../../etl/src/etl/financial/history_reconcile.py#L38)),
ingest 438 ([bootstrap.py:41](../../etl/src/etl/identity/bootstrap.py#L41)), stage
309 ([backfill.py:226](../../etl/src/etl/financial/backfill.py#L226)), freeze 227
(:537), source_adapter 218 ([gold_measures.py:200](../../etl/src/etl/pipeline/historical/gold_measures.py#L200)).
CLI de más de 600 líneas mezcla grupos; make_router 232 líneas contiene closures
relacionadas, no 232 líneas de una única operación. Priorizar separación de
adaptación, validación, IO y reporte en las dos funciones más grandes, sin crear
repositorios/interfaces por cada función. Paths MB-17/18 en código de ingestión
acoplan negocio y evidencia; argumentos de destino funcional deben reemplazarlos.

**F11 · Media · Riesgo de rendimiento acotado.** El plan indexado observado repite
113 búsquedas en indicador por el orden de join de artifact (113 filas); tarda
0,4 ms hoy, no justifica un índice nuevo. Medir más muestras antes de cambiarlo.
Listado legacy cuenta con LATERAL y usa offset
[companies.py:145](../../api/src/api/repositories/companies.py#L145); coste en
páginas profundas por medir. Adaptadores usan collect streaming pero conservan
el resultado completo seleccionado en memoria
[gold_measures.py:250](../../etl/src/etl/pipeline/historical/gold_measures.py#L250):
streaming no equivale a memoria constante de todo el flujo. No hubo OOM probado.
La idempotencia vuelve a verificar manifiestos y contar tablas
[gold_load.py:50](../../etl/src/etl/warehouse/gold_load.py#L50): no usarla como healthcheck.

**F12 · Media · Hecho: documentación vieja sigue presentándose como actual.** La
cabecera y §9/15 del plan aún decían carga pendiente; auditoría 30-11 decía que
no había dbt/DAGs; `etl/docs/database-contents.md:3` refleja 23-11 y
[api/config.py:4](../../api/src/api/config.py#L4) tiene fallback a BD `observatorio`.
El fallback está sobreescrito en Compose, no prueba una segunda BD en ejecución.
Se actualizan este informe y el plan; las guías legacy quedan candidatas a
consolidación aprobada, sin regenerar documentos desde datos.

**F13 · Media · Hecho: identidad dbt anclada a tamaños antiguos.**
[identity_reconciliation.sql:2](../../analytics/tests/identity/identity_reconciliation.sql#L2)
exige exactamente 14.029 empresas y 500 de piloto;
[dim_company_identity.sql:1](../../analytics/models/identity/dim_company_identity.sql#L1)
une core con public. Por tanto, conservar sin cambios la familia identity no
resuelve la identidad de la cohorte nueva. Extraer expectativas de la membresía
versionada y mantener el piloto como atributo independiente, no sustituir 14029
por otro literal. Esta familia está deshabilitada en el build Gold verificado.

**F14 · Media · Hecho: gates de calidad legacy no son el contrato Gold.**
[financial_integrity.sql:5](../../analytics/tests/financial/financial_integrity.sql#L5)
falla por cualquier balance fuera de tolerancia o totales ausentes, mientras
Gold conserva inconsistencias legítimas con alertas/elegibilidad. Aplicar ese
gate sin adaptación al histórico nuevo contradiría la política aprobada. Mantener
controles de conservación/alertas y separar validez para ratios de existencia de
la observación; no eliminar balances ni relajar todos los tests. Es una
incompatibilidad de reutilización futura, no un fallo del build Gold ejecutado.

## Inventario de conservación y retirada condicionada

«Eliminar» significa **candidato tras aprobación y cumplimiento de la condición**,
no autorización de borrado. No se ha demostrado un módulo muerto por no tener
imports directos: `from etl.pipeline import ...`, Typer, `python -m`, DAGs y
notebooks son consumidores reales. El barrido de archivos textuales >100 bytes
no encontró duplicados byte a byte; sí responsabilidades repetidas.

| Elemento | Clasificación | Consumidores/evidencia y condición | Riesgo |
|---|---|---|---|
| `pipeline/historical/{selection,recovery,financial_statements,attributes,rankings,reem,reem_tabulados,bce}.py` | Conservar | CLI historico, Gold y pruebas; Bronze/Plata/recuperación sellados | Alto si se retiran |
| `pipeline/historical/gold*.py`, consolidation | Conservar/refactorizar | CLI, warehouse adapter, fixtures; única autoridad de nuevas reglas | Alto; preservar contratos/resultados |
| `warehouse/gold{,_load,_schema,_verify,_monitor,_audit,_storage,_probe,_dbt}.py` | Conservar/consolidar | CLI y tests; posible agrupar en subpaquete funcional sin segunda implementación | Medio; imports públicos/CLI |
| `analytics/models/gold/*`, tests/gold | Conservar | dbt build real 8+2 y API privada; solo proyecciones | Alto |
| `analytics/models/{financial,historical,history_trial}` + tests correspondientes + `macros/ratios.sql` | Consolidar → eliminar fórmulas tras reemplazo | orchestration/pipeline.py:222 y financial/backfill.py ejecutan el grafo; CI ratio_fixtures/negative_financial dependen de ellos | Alto; no son archivos huérfanos |
| `analytics/models/identity`, tests/identity | Investigar/conservar provisionalmente | identity/verify.py y core.*; semántica temporal útil no cubierta íntegramente por las 8 vistas Gold | Alto si se confunde identidad con finanzas |
| `pipeline/{universe,financials,consolidate,load,ranking,verify}.py` | Consolidar | CLI normal/todo, notebooks, seed, public API, identity bootstrap y migraciones | Alto; migrar consumidores antes de retirada |
| `bd/schema.py`, API tables SQLAlchemy legacy | Consolidar | Alembic env, pipeline/load, documentar, API/public y tests_schema_consistency | Alto; no retirar por existir gold_schema |
| `etl/migrations/versions/*`, `migrations/sql/*` | Conservar íntegros | Cadena 0001→0016, SQL frozen; 0001 «gold» creó oro legacy, no es un duplicado borrable de 0016 | Crítico; cambios futuros aditivos |
| `gold_relational_v1.json` y metadata Gold | Conservar | Contrato lógico carga/DDL offline; SQLAlchemy deriva tipos y refs normalizadas | Alto; añadir control de deriva, no fusionar con OpenAPI |
| `contracts/README.md` | Conservar/investigar con A | Solo README; `openapi.yaml` compartido no existe. Rutas sin /v1 prometidas no son snapshot API | Compartido; sin cambios unilaterales |
| `api/contracts/openapi-v1.{1,2,3,4}.0.json` | Conservar | 1.4 comprobado por test_releases, 1.3 por despliegue; otros son snapshots históricos, no implementaciones paralelas | Contrato; no borrar historial sin política |
| `api/src/api/releases/*` | Consolidar | UUID/publication/serving, router y tests; reutilizar seguridad/cursors/exports donde aplique, evitando depender de 25 cuentas | Alto; publicación/derechos difieren de validación |
| `api/src/api/routers/gold.py` + schemas embebidos | Refactorizar | main incluye ruta; separar DTO a schemas/gold solo si facilita pruebas y contrato | Bajo; no capa extra de servicio trivial |
| `infra/compose/mb05.yml` | Eliminar condicionado | Solo referencias históricas y plan; referencia `../check_mb05_storage.py` inexistente. Scripts MB10 requieren su entorno; verificar abandono antes de retirada | Medio; no borrar imágenes/volúmenes |
| `infra/compose/mb12.yml` | Eliminar condicionado | Proyecto/BD metadata y red mb05 duplicados; informes MB12 y plan lo consumen históricamente; stack actual usa raíz | Medio; inspeccionar consumidores externos antes |
| `infra/scripts/prepare_mb10.py` | Consolidar a fixtures → eliminar | CI lint; verify_mb10 y contexto/API tests; crea/prepara dos BD viejas y releases sintéticos | Alto si se ejecuta tal cual |
| `infra/scripts/promote_mb10_fixture.py` | Consolidar a fixture transaccional → eliminar | API test_releases.py:210 y verify_mb10.py:73 lo invocan; no huérfano | Alto; sustituir ambos consumidores |
| `infra/scripts/verify_mb10.py` | Consolidar a pruebas/smoke → eliminar | informe MB10, CI lint; inicia servidor y promueve fixtures: no herramienta readonly general | Medio; conservar resultados históricos |
| `infra/scripts/enrich_mb18_evidence.py` | Consolidar reporte y fixtures → eliminar | CI :92; módulos history_store; escribe DB y evidencia específica MB18 | Medio |
| `infra/scripts/trigger_historical_backfill.py` | Refactorizar/consolidar | CI :97, specs/DAG histórico, evidencia MB19. Identificar comando Typer funcional equivalente antes de retirar | Medio |
| `infra/scripts/prepare_environment.py` | Conservar | AGENTS/README/infra y entorno actual; solo preparación recurrente justificada | Bajo |
| `identity/bootstrap.py`, `financial/history_reconcile.py` | Refactorizar | CLI identidad/historico-real, pruebas y evidencias; rutas MB-NN y funciones 438/872 líneas | Alto; conservar reglas temporales útiles |
| `storage/backup.py`, `releases/backup.py` | Consolidar, sin ejecutar backups | tests_storage:95 y tests_releases:236; dos formatos/validadores con diferencias de límites/streaming. Reutilizar primitive de objetos segura con compatibilidad | Medio; no borrar evidencia ni backups |
| `etl/notebooks/*.ipynb` | Conservar como evidencia/investigar ejecución futura | Importan módulos pipeline; no consumidor productivo probado. No eliminarlos por tamaño ni reejecutarlos | Histórico |
| `etl/universo/seleccionar_universo.py` | Investigar propiedad; fuera de retirada automática | Reproduce cohort/piloto antiguo, sin consumidor operacional B encontrado; pyproject lo identifica como origen de A | Compartido/A potencial; no tocar |
| pandas, Scrapling, trafilatura, extruct, pdfplumber, rapidfuzz, calamine | Conservar | Imports en pipeline legacy y perfiles; no son inútiles por usar Polars en Gold | Medio; separar extras solo tras mapear ejecutores |
| ipykernel/nbclient/nbformat/matplotlib dev | Investigar/aislar opcionalmente | Entorno notebooks histórico; no import productivo directo demostrado. No prueba de que puedan borrarse todos | Bajo runtime, medio reproducibilidad |
| `pipeline/document.py` + `etl/docs/database*.md` | Consolidar | CLI documentar y guías; describen public/Gold viejo, no el nuevo modelo | Bajo; preservar corte histórico |
| `portal-datos/README.md` | Conservar/actualizar después | Único archivo; no frontend ni CKAN implementados | Bajo |
| evidencias MB01–20 y archivos crudo/plata/oro | Conservar | Trazabilidad/cortes anteriores; no eliminar por no tener imports | Crítico |

## Evaluación pragmática y arquitectura objetivo

Separación útil ya presente: entornos ETL/API/dbt aislados; adapters con SQL
parametrizado, metadatos normalizados y COPY; indicadores Decimal con elegibilidad;
funciones puras de scraping y control de robots. No se requiere cambiar de stack,
crear otro backend, un service mesh, otro warehouse ni clases por cada dataset.

SOLID: buena segregación de runtime y contrato; SRP débil en bootstrap/reconcile
que mezclan parseo, consulta, persistencia, subprocess y reporte. DRY: reglas
financieras legacy repetidas y backup/reportado repetido; compartir primitivas,
no forzar un parser universal para fuentes semánticamente distintas. KISS/YAGNI:
conservar LocalStore sin S3 nuevo; eliminar entornos por historia una vez migrados
sus consumidores. Cohesión: agrupar CLI por tarea; acoplamiento: quitar rutas MB,
fallback de BD vieja y defaults que seleccionan el flujo incorrecto.

Árbol actual resumido (el inventario completo de archivos acompaña la evidencia):

```text
etl/src/etl/
  cli.py                       # grupos + comandos antiguos/nuevos
  bd/schema.py                 # public legacy
  pipeline/*.py                # ranking/perfiles/carga legacy
  pipeline/historical/         # selección/recuperación/Gold vigente
  financial/                   # contratos/backfill/reportes previos
  warehouse/gold*.py           # adaptación Gold a PostgreSQL
  identity/ control/ storage/ releases/ orchestration/
etl/migrations/{versions,sql}/ # cadena única 0001–0016
analytics/{models,tests}/
  gold/ financial/ historical/ history_trial/ identity/
analytics/macros/ratios.sql
api/src/api/{routers,repositories,schemas,releases}/
infra/compose/{mb05,mb12}.yml
infra/scripts/*mb*.py + prepare_environment.py
infra/airflow/{dags,specs}/
docker-compose.yml             # stack principal, arranque seed legacy
contracts/README.md            # acuerdo compartido por concretar
api/contracts/openapi-v1.*.json
portal-datos/README.md
```

Árbol objetivo **propuesto, no aplicado**; los movimientos deben ser graduales,
con aliases temporales cuando haya consumidores legítimos:

```text
etl/src/etl/
  cli.py                       # ensamblaje Typer; mismo entrypoint etl
  commands/                    # wrappers pequeños agrupados por responsabilidad
  pipeline/historical/         # fuentes/selección/recuperación existentes
  pipeline/historical/gold*.py # conservar módulos actuales; mover solo si aporta
  warehouse/gold/              # schema, load, verify, monitor, dbt, audit
  identity/ control/ storage/ releases/ orchestration/
  crawling.py site.py           # políticas reutilizadas; enriquecimiento posterior
etl/migrations/{versions,sql}/  # historial intacto + futuras revisiones aditivas
etl/tests/                     # fixtures aisladas en observatorio_local
analytics/
  models/gold/ tests/gold/      # proyecciones; sin fórmulas financieras SQL
  models/identity/              # solo si cubre necesidad temporal no redundante
api/src/api/
  routers/ repositories/ schemas/
  releases/                    # promoción/derechos/cursors, sin otro motor Gold
api/contracts/                 # snapshots propios versionados
infra/airflow/{dags,specs}/     # tareas llaman CLI; cero transformaciones
infra/scripts/prepare_environment.py
infra/postgres/init/            # roles iniciales; no reemplaza Alembic
docker-compose.yml             # único; arranque HTTP sin seed implícito
contracts/                     # mantenido con revisión de ambos componentes
docs/componente-b/              # este informe, plan y evidencias históricas
```

Una sola autoridad por responsabilidad: Python transforma; Gold Parquet sellado
es la línea base; PostgreSQL replica su forma física normalizada sin recalcular;
Alembic versiona DDL; SQLAlchemy consulta/representa tipos (no create_all ni
autogenerate global sobre solo public); dbt proyecta; FastAPI valida/autoriza y
consume; Airflow agenda y llama el mismo flujo. JSON lógico, DDL y OpenAPI no son
intercambiables: validar coherencia entre ellos, no imponer un único mega-schema.

### Release activo sin hashes repetitivos

Reutilizar el `current.json` atómico local para la CLI y conservar `--huella` como
override auditable; resolver una vez al inicio y fijar ese SHA durante toda la
ejecución. Validar manifest/estado compatible sin convertir healthcheck en
verificación de todos los Parquet. Separar `resolve_current` barato de
`verify_release` exhaustivo. Hoy integration_plan ya admite fingerprint None,
pero `verify_current` hace verificación y el CLI exige huella en cada comando.

Para consumo SQL, reutilizar el concepto existente de promoción de
`publication.active`, con una futura relación explícita UUID↔Gold SHA y canal/
generación validada. Esa metadata no duplica las 30 millones de filas; NO copiar
Gold a `serving.record.payload`. Requiere diseño/migración **aditiva futura** y
pruebas; no alterar 0016 ni elegir simplemente `MAX(created_at)`. API resuelve
activo una vez por petición y devuelve fingerprint; las rutas fijadas conservan
reproducibilidad. dbt debe permitir proyección por release y filtrar activo en
consumo, o tener promoción coordinada del SHA compilado: hoy cambiar el SHA
compilado deja las versiones anteriores fuera de las vistas, aun conservadas en
Gold. Resolver esta limitación antes de prometer API multiversión.

## Plan incremental sometido a aprobación

| Prioridad | Incremento | Pruebas y aceptación |
|---|---|---|
| P0 | Resolver despliegue/API 1.4 y revisar contrato privado/Cache-Control/timeout | OpenAPI desplegado coincide con snapshot; anónimo/incorrecto 401, válido 200, inexistente 404, errores 503 saneados; Decimal/linaje iguales. Sin repetir cargas |
| P0 | Aislar fixtures de releases y desactivar el camino seed implícito en arranque | Conteos/fingerprints/estado empresarial antes/después iguales; rollback completo; API reinicia sin ejecutar ETL; no limpiar 51 releases sin autorización separada |
| P1 | Resolver current local + promoción SQL unificada | Reejecución fija SHA, concurrencia generación CAS, no promover incompleto, rollback conserva consultas fijadas; fixtures transaccionales misma BD |
| P1 | Adaptar consumidores empresariales y financieros a Gold | 14.080/123.439 a nivel datos; categorías/valores/alertas compatibles; prueba de empresas altas/bajas y cambio de cohorte explícito; revisar con A cualquier ruptura pública |
| P1 | Consolidar dbt/orquestación hacia proyecciones Gold | Grafo esperado, cero fórmulas duplicadas, resultados exactos/semántica preservada; retirar legacy solo sin consumidores, sin ejecutar campañas Airflow ahora |
| P1 | Reforzar verificador de esquema y CI | Test de FK/guard ausente detectado, futura revisión compatible aceptada; COPY pequeño, rollback/permisos/idempotencia; dbt fixture Gold y rutas HTTP contra la misma BD aislada por transacción |
| P2 | Dividir bootstrap/reconcile y CLI, compartir backup/IO seguro | Fixtures comparan salidas/contratos y fallos; imports/DAGs siguen funcionando; ninguna nueva capa sin consumidor |
| P2 | Retirar candidatos obsoletos y consolidar guías | Repetir búsqueda de referencias; CI sin rutas retiradas; conservar evidencia/locks necesarios; aprobación explícita antes de borrar |
| P3 | Ampliar API/portal/perfiles/publicación y orquestación | Solo con alcance autorizado, licencias/unidades y endpoints contractuales; no condicionar la refactorización a crear CKAN o scraping |

Comandos de ejecución manual y condiciones están consolidados en §16 del plan
maestro. No ejecutados aquí: reconstrucción API, smoke HTTP Gold, dbt build,
comparación masiva o pruebas con escrituras. No reabrir cargas terminadas.

**Punto de aprobación:** diagnóstico y orden de refactorización. Ninguna retirada,
refactorización, migración, promoción ni despliegue queda ejecutado por este informe.

---

# Evidencia histórica conservada — corte 30-11-2026

El texto siguiente refleja ese corte. Sus afirmaciones sobre ausencia de dbt,
DAGs, PostgreSQL o cohorte no describen el estado vigente de 07-12-2026.

# Auditoría de alineación y progreso — Observatorio TIC EPN

Fecha: 30-11-2026. Alcance: Componente B, revisión acotada de código, planes, historial y pruebas. No se modificaron código de producto, datos, infraestructura ni tickets. Este archivo es el único entregable nuevo de la revisión. Se conserva el stack seleccionado; no se vuelve a investigar su catálogo de versiones.

## 1. Resumen ejecutivo y veredicto

**Veredicto: parcialmente desviado, principalmente en prioridades y ejecución; la visión arquitectónica sigue alineada.** Existe una base útil de ETL/API con datos, validaciones y migraciones. La plataforma profesional descrita sigue siendo mayoritariamente propuesta: no hay proyecto dbt, DAG Airflow, catálogo CKAN, frontend analítico ni publicación de las cuentas detalladas existentes en las rutas inspeccionadas.

El commit sigue siendo `f5dc1fdc72d00afc87f2401b64500d101464e520`, del 23-11-2026. El trabajo posterior comprobable se concentra en auditoría, conservación, recuperación, conciliación y documentación. Aporta reproducibilidad, pero no equivale a nuevas funciones de producto. `git diff --stat` muestra solo dos archivos rastreados modificados (.gitignore e índice ADR); hay además plan, ADR009 e informes sin seguimiento Git. El diff de rastreados por sí solo no representa todo el trabajo local.

No se justifica reemplazar el monorepo ni sus entornos. Se requiere detener la expansión documental, corregir el gate H01 y construir un producto financiero vertical con Airflow y dbt. Las solicitudes históricas no bloquean esa ruta.

**MB-01:** cerrado localmente por instrucción del usuario para inventario/línea base, con reserva histórica expresa. No cumple literalmente el criterio original «no pérdida de los 312 recursos»: 310 son originales exactos y dos son revisiones distintas. No debe declararse restauración íntegra. El seguimiento externo y las limitaciones documentadas permanecen. **MB-02:** borrador suspendido, todavía sin decisión aprobada; el cierre local permite retomar su revisión, no lo convierte automáticamente en aceptado ni autoriza cambios compartidos.

## 2. Evidencia y límites de esta revisión

### Comprobaciones nuevas

- `git log -3`, `git status --short`, `git diff --stat`: HEAD sin nuevos commits desde baseline; cambios recientes mayormente documentales.
- Lectura local de Parquet: **14.029 empresas**, **500 en piloto**, **118.803 cifras**, años **2012–2025**; Silver financiero 2025: **154.904 filas y 37 columnas**. Esas filas pertenecen al archivo amplio SCVS: no son 154.904 empresas incorporadas a la cohorte.
- Lectura del piloto: 259 registros URL (58 `si`, 52 `revisar`, 149 `no_encontrada`); 57 fichas (21 `completo`, 33 `parcial`, tres `pendiente`). `completo` se refiere al contrato antiguo de tres campos, no al perfil exigido.
- ETL: `PYTHONDONTWRITEBYTECODE=1 ETL_BASE_DE_DATOS= PYTHONPATH=etl/src etl/.venv/bin/python -m pytest etl/tests -p no:cacheprovider --basetemp=/tmp/auditoria-alineacion-etl -q`: **152 passed, 5 skipped**. Los cinco omitidos no acreditan integración PostgreSQL actual.
- API: `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=api/src timeout 35s api/.venv/bin/python -m pytest api/tests -p no:cacheprovider -q`: **8 passed**, una advertencia de deprecación Starlette/TestClient-httpx. Los repositorios se simulan en estas pruebas (E14): no es un smoke de API+BD real. La ejecución inicial quedó detenida en sandbox; se interrumpió y la repetición autorizada fuera de sandbox pasó.
- `etl/.venv/bin/ruff check etl/src etl/tests api/src api/tests --no-cache`: **All checks passed**. No se afirma un nuevo check de formato ni compatibilidad del stack futuro.
- Reproducción H01: todas las etapas sustituidas por mocks, URL/web por corutinas vacías, `verify.ejecutar` devuelve una falla; `cli.todo(anio=2025, limite=None, con_bd=True)` llama a `load.ejecutar` **una vez**. Sin red, BD ni carga real. Confirma que el defecto persiste aunque la suite pase.

### Base de datos: consulta intentada, sin resultado actual

Se intentó por conector `SELECT current_database(), current_user, current_setting('server_version'), to_regclass('public.empresa'), to_regclass('public.cifras_anuales')`: respuesta `terminating connection due to idle-session timeout`. Se intentó también conexión local con rol API, dentro y fuera de sandbox, en transacción `READ ONLY` y timeout de consulta de cinco segundos: `OperationalError` antes de obtener resultados. No se arrancó ni modificó ningún servicio para esta revisión.

Consultas preparadas: conteos de `public.empresa`/`public.cifras_anuales`, min/max de año, inventario `information_schema.tables` y `has_table_privilege` SELECT/INSERT. **No se obtuvieron resultados nuevos:** no se certifican disponibilidad, permisos o conteos actuales de PostgreSQL. Las verificaciones SQL anteriores conservan su fecha y alcance (E02); los conteos nuevos de este documento son de archivos locales. El entorno DB debe verificarse antes de migrar o demostrar el vertical; no es razón para detener correcciones puras y contratos.

### Registro de evidencia navegable

| Ref. | Fuente y ubicación | Qué demuestra |
| --- | --- | --- |
| E01 | [Informe MB-01](implementacion/MB-01/INFORME_MB-01.md), [estado](implementacion/MB-01/evidencias/ESTADO_MB01_ACTUAL.json), [cierre local](implementacion/MB-01/evidencias/CIERRE_LOCAL_MB01.json) | Alcance del cierre, reservas, seguimiento y ausencia de implementación MB-02 |
| E02 | [Restauración](implementacion/MB-01/evidencias/PRUEBA_RESTAURACION_20261130.json), [disposición 860](implementacion/MB-01/evidencias/DISPOSICION_860_CIERRE_LOCAL.csv), [evidencia anterior](../../artifacts/mb-01/evidencia-anterior-20261125/DATABASE_EVIDENCE.json) | Recuperación y verificaciones históricas; artefactos ignorados requieren copia persistente |
| E03 | [ADR009](../adr/0009-arquitectura-hibrida-componente-b.md#L5), [MB-02](implementacion/MB-02/INFORME_MB-02.md#L3) | Borrador suspendido y acuerdos no aprobados |
| E04 | [ADR006](../adr/0006-bloque2-company-profile-en-b.md#L15), [ADR008](../adr/0008-infraestructura.md#L21), [AGENTS](../../AGENTS.md) | Fronteras compartidas, hosting previo, cohorte/piloto/años |
| E05 | [Configuración](../../etl/src/etl/config.py#L17), [universo](../../etl/src/etl/pipeline/universe.py#L45), [consolidación](../../etl/src/etl/pipeline/consolidate.py#L102) | Cohorte y categorías, filtros de tamaño y atributos 2025 |
| E06 | [Procedencia API](../../api/src/api/repositories/provenance.py#L9), [manifiesto](../../etl/datos/crudo/MANIFEST.csv) | Fuente desde CSV externo, no por release de datos |
| E07 | [CLI](../../etl/src/etl/cli.py#L145), [todo](../../etl/src/etl/cli.py#L180) | Verificar individual sí comprueba fallas; todo ignora resultado |
| E08 | [CI ETL](../../.github/workflows/etl.yml#L5), [integración CI](../../.github/workflows/etl.yml#L49), [tests API](../../api/tests/test_companies.py#L14) | Existe CI ETL y job PostgreSQL configurado; falta ejecución de API/contrato en workflow propio |
| E09 | [Compose](../../docker-compose.yml#L1), [API config](../../api/src/api/config.py#L4) | PG/ETL seed/API; credenciales locales y etiquetas sin digest; no CKAN/Airflow/objetos |
| E10 | [Esquema](../../etl/src/etl/bd/schema.py#L25), [carga](../../etl/src/etl/pipeline/load.py#L102), [transacción](../../etl/src/etl/pipeline/load.py#L142), [migraciones](../../etl/migrations/versions/0002_public_schema.py) | Modelo en public y carga transaccional existentes; no control/release del diseño futuro |
| E11 | [Cuentas](../../etl/src/etl/pipeline/financials.py#L37), [carga seleccionada](../../etl/src/etl/pipeline/load.py#L127) | 25 cuentas seleccionadas; falta publicación de balances detallados |
| E12 | [ETL dependencias](../../etl/pyproject.toml#L7), [API dependencias](../../api/pyproject.toml#L6), [árbol de producto](../../etl/src/etl) | pandas/Scrapling actuales; no proyectos de DAG/dbt/outbox en rutas inspeccionadas |
| E13 | [Consolidación](../../etl/src/etl/pipeline/consolidate.py#L192), [ranking](../../etl/src/etl/pipeline/ranking.py#L140) | Archivos escritos secuencialmente y cero/faltante heurístico |
| E14 | [Rutas API](../../api/src/api/routers/companies.py#L20), [perfil API](../../api/src/api/routers/companies.py#L97), [contratos](../../contracts/README.md#L3) | Listado/detalle; FastAPI autogenera esquema, pero falta OpenAPI compartido |
| E15 | [Portal](../../portal-datos/README.md#L5) | Solo README y decisión aún marcada pendiente |
| E16 | [Plan: stack](PLAN_MAESTRO_OBSERVATORIO_EPN.md#L258), [historias](PLAN_MAESTRO_OBSERVATORIO_EPN.md#L583), [ajustes](PLAN_MAESTRO_OBSERVATORIO_EPN.md#L650), [hitos](PLAN_MAESTRO_OBSERVATORIO_EPN.md#L671) | Propuestas, dependencias y contradicciones; no ejecución |
| E17 | [CIIU auditado](../../artifacts/mb-01/evidencia-anterior-20261125/CIIU_MAPPING.csv), [reglas](../../etl/src/etl/pipeline/universe.py#L45) | Investigación de concordancia; no integración versionada |
| E18 | [Completitud](../../etl/src/etl/pipeline/profile.py#L344), [modelo ficha](../../etl/src/etl/bd/schema.py#L87), [fuentes perfil API](../../api/src/api/routers/companies.py#L100) | Tres campos para completo; cobertura limitada de evidencia |
| E19 | [Verificación RUC](../../etl/src/etl/pipeline/urls.py#L160) | Elimina separadores de todos los dígitos del texto, riesgo de falso positivo |
| E20 | [Reintento](../../etl/src/etl/pipeline/web.py#L347), [reglas](../../etl/src/etl/crawling.py#L45), [texto](../../etl/src/etl/pipeline/profile.py#L52) | Exclusión por empresa en manifiesto; controles éticos útiles; filtro fundador |
| E21 | [Bancos](implementacion/MB-01/evidencias/SOLICITUD_BANCOS_ENVIADA.json), [SERCOP](implementacion/MB-01/evidencias/SOLICITUD_SERCOP_CHAT.json), [impacto SERCOP](implementacion/MB-01/evidencias/IMPACTO_SERCOP_20261130.json) | Consulta enviada/chat sin ticket y diferencias de edición; usuario informó envío adicional de formulario Bancos, sin número aportado |

## 3. Visión frente a implementación

| Eje | Implementado/comprobado | Propuesto/pendiente | Juicio |
| --- | --- | --- | --- |
| ETL/ELT profesional | CLI modular, Pandera/pandas, Parquet, Alembic y pruebas | Airflow, dbt, Polars, control incremental y releases | Base aprovechable; producción no demostrada |
| Bronze/Silver/Gold | Crudo/plata/oro en disco | Objetos S3, versiones inmutables, catálogo y publicación coordinada | Capas conceptuales existen, operación futura falta |
| Multifuente Ecuador | SCVS integrado; otros recursos investigados y preservados | REEM/ENESEM/BCE/SRI/SERCOP/ARCOTEL/SEPS/SB en productos reales | Descarga no equivale a integración |
| CKAN híbrido | Diseño y ADR borrador | Catálogo real, publicador y plataforma propia | Alineado como intención; sin producto |
| Company Profile | Descubrimiento/captura y 57 fichas básicas | Misión, visión, valores, historia, logos/documents verificados y evidencia por campo | Obligatorio, incompleto; conservar piloto de 500 |
| API/analítica | Dos rutas principales, validación y respuesta de problemas | Cuentas/ratios, indicadores, documentos, dashboard y contrato compartido | API básica útil; no API analítica completa |
| Operación | Logs, robots, CI ETL y configuración Docker | Observabilidad, backup operativo, seguridad y despliegue probado | No listo para producción |

Se conservan TEC J61/J62/J63/J582, G, C, M y K. Toda J no equivale a TEC. La selección histórica de la cohorte 2025 no representa el universo nacional de cada año; los filtros de tamaño son distintos para TEC y otras categorías (E05). No cambiar categorías ni incorporar empresas de REEM a la cohorte sin decisión explícita. AGENTS conserva publicación 2012–2025 y piloto 500. Priorizar comparación 2016–2025 no elimina 2012–2015; ampliar a 2006–2011 continúa siendo propuesta metodológica y de alcance.

## 4. Matriz de las 50 historias

Estados al corte de esta revisión. «Parcial» puede ser funcionalidad previa o investigación; no significa historia aceptada. Ninguna historia de plataforma se declara terminada por documentación o unit tests. Dependencias son las del plan; los ajustes de sección 6 acotan qué bloquea el cierre y qué permite trabajo independiente. Referencias E apuntan al registro anterior.

| ID | Historia | Estado real | Evidencia | Criterios cumplidos | Pendientes | Dependencias del plan | Bloqueos reales | Próxima acción |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| MB-01 | Inventario, línea base y copia duradera de evidencia; registrar commit, hashes y ubicaciones | Cierre local con reserva histórica | E01, E02 | Inventario y restauración de recuperación; 310 originales exactos | Dos originales y seguimiento; árbol temporal no certificado íntegramente | — | Solo recuperación histórica depende del productor | Separar seguimiento externo del trabajo operativo |
| MB-02 | ADR híbrido, propiedad de esquemas y revisión ADR0006/0008; documentar cohortes y años | Borrador suspendido; sin aprobación | E03, E04 | ADR híbrido redactado | Aprobación, responsabilidades y actualización de estados | MB-01 | Revisión de decisiones compartidas; capacidad institucional para despliegue | Reactivar revisión documental, sin instalar todavía |
| MB-03 | Contrato de fuente/edición, licencias, población, unidades y catálogo CIIU inicial | Parcial: manifiestos y reglas previas | E05, E06 | Manifiesto SCVS y cinco categorías | Contrato por fuente/edición, licencias, unidades y catálogo versionado | MB-01 | Licencia solo para redistribuir el recurso afectado | Definir contrato mínimo SCVS 2025 |
| MB-04 | CI temprano y fixtures financieros pequeños; conservar suite y contrato existentes | Parcial: CI ETL; H01 abierto | E07, E08 | Suite ETL y CI con integración previstos en workflow | Gate H01, fixtures financieros y CI API/contrato | MB-01 | Ninguno externo | Corregir gate y probar cero cargas ante fallo |
| MB-05 | Entorno mínimo PG16/API/objetos y secretos; fijar imágenes y probar S3 | Parcial: Compose PG/ETL/API | E09 | Configuración local y volúmenes | S3 probado, imágenes fijadas y separación seed/producto | MB-02 | Validación local BD pendiente; decisiones MB-02 | Probar entorno mínimo y PUT/GET/hash |
| MB-06 | Migraciones `control` y manifiestos; Alembic y roles sin recrear volumen | Parcial: Alembic previo en public | E10 | Migraciones y transacción de carga existentes | control, fuentes, ejecuciones, watermark aceptado y roles nuevos | MB-03, MB-05 | MB-03 y MB-05 | Migración aditiva con ensayo de upgrade y permisos |
| MB-07 | Adaptar cuentas SCVS 2025 existentes a contrato Silver Polars/Pandera | Parcial: Silver pandas existente | E11 | Balances tipados y controles; archivo disponible | Contrato Polars/Pandera, selección cohorte y publicación trazable | MB-04, MB-06 | MB-04 y MB-06 | Adaptar cuentas existentes sin descargar todo otra vez |
| MB-08 | Modelos dbt financieros y fórmulas; cuentas originales y unidades | Pendiente; sin proyecto dbt | E12 | Fórmulas propuestas en plan | Modelos, tests y build reales | MB-07 | MB-07 | Crear modelos financieros mínimos y denominadores nulos |
| MB-09 | Release aislado, exports inmutables, puntero y recuperación | Pendiente; carga SQL transaccional previa | E10, E13 | Transacción SQL; no release común | Exports inmutables, release, puntero y rollback probado | MB-08 | MB-08 | Construir publicación de un producto financiero |
| MB-10 | Endpoints financieros y OpenAPI compatible con consumidores actuales | Parcial: API básica previa | E14 | Listado y detalle /v1/empresas | Cuentas/ratios, release y contrato compartido | MB-09 | MB-09 para nueva API financiera | Añadir endpoints compatibles y pruebas SQL/fixture |
| MB-11 | Vista financiera mínima propia y descarga con metodología | Pendiente | E15 | README de portal | Vista propia financiera y descarga contextualizada | MB-10 | MB-10 | Implementar una pantalla verificable |
| MB-12 | Airflow aislado con constraints, DAG SCVS y pools; invocar paquete | Pendiente | E12, E16 | DAG descrito; no ejecutable | Airflow aislado, DAG, pools, fallo/retry/backfill | MB-09 | MB-09 para cierre; entorno y DAG pueden comenzar antes | Incluirlo en aceptación de H1 |
| MB-13 | Prueba CKAN/Solr/Redis/extensiones y versiones/digests; resolver compatibilidad | Pendiente | E09, E15 | Diseño híbrido | CKAN/Solr/Redis, extensiones y persistencia probados | MB-02, MB-05 | MB-02 y MB-05 | PoC acotada sin replicar datos analíticos |
| MB-14 | Esquema metadata, licencia por recurso y DCAT/scheming | Pendiente | E16 | Metadatos propuestos | Schema CKAN/DCAT, licencia y distribuciones | MB-03, MB-13 | MB-03 y MB-13 | Validar metadata de un dataset financiero |
| MB-15 | Outbox y sincronización idempotente; enlaces inmutables, sin DataStore total | Pendiente | E12, E16 | Diseño de outbox | Publicador Action API, idempotencia y recuperación | MB-09, MB-14 | MB-09 y MB-14 | Publicar enlace a export inmutable |
| MB-16 | Integración visual/enlaces y búsqueda catálogo/plataforma | Pendiente | E15, E16 | Diseño de navegación | Enlaces cruzados catálogo/plataforma y contexto | MB-11, MB-15 | MB-11 y MB-15 | Integrar ficha y dataset |
| MB-17 | Concordancia SCVS/INEC y revisión de códigos excepcionales | Parcial: reglas y catálogos auditados | E05, E17 | TEC/G/C/M/K; discrepancias documentadas | Concordancia versionada y casos ambiguos revisados | MB-03 | MB-03; no requiere nuevas descargas masivas | Codificar y probar J582 y excepciones K |
| MB-18 | Inventario de años/cuentas financieros disponibles y plan de backfill | Parcial: balance 2025 y plan histórico | E11, E16 | Cuentas 2025 identificadas | Matriz por año, cuentas, edición y disponibilidad | MB-07, MB-17 | MB-07 y MB-17 | Comprobar un año adicional |
| MB-19 | Backfill financiero comparable 2016–2025, primero año adicional | Pendiente para cuentas detalladas | E11, E12 | Rankings históricos no equivalen a balances históricos | Backfill financiero y cambios contables | MB-12, MB-18 | MB-12 y MB-18 | Ejecutar un backfill controlado tras inventario |
| MB-20 | Conservar/conciliar 2012–2015 y evaluar extensión 2006–2011 | Parcial: ranking 2012–2015 conservado | E05, E13 | Serie previa en archivos | Conciliación contable y extensión 2006–2011 justificada | MB-19 | MB-19 para extensión financiera; no para conservar serie actual | Preservar 2012–2025; evaluar extensión aparte |
| MB-21 | Modelo tipado, afirmación/evidencia, estados y completitud versionada | Parcial: ficha básica | E18 | Modelo de ficha y tres fuentes textuales | Afirmaciones/evidencia por campo, historial y completitud | MB-02, MB-06 | MB-02 y MB-06 | Definir modelo de perfil completo obligatorio |
| MB-22 | Corregir identidad, RUC/contexto, dominios compartidos y TTL; fixtures negativos | Pendiente; identidad defectuosa | E19 | Heurística de candidatos existente | RUC contextual, dominio compartido, TTL y negativos | MB-21 | MB-21 para persistencia; corrección pura puede adelantarse | Eliminar aceptación por dígitos concatenados |
| MB-23 | Cola/reintentos por recurso y política común HTTPX/Scrapy | Parcial: política ética existente | E20 | Robots, límites y backoff declarados | Reintentos por recurso, actualización y transporte común | MB-22 | MB-22; sin bloqueo de Bancos/SERCOP | Sustituir exclusión permanente por estado/fecha |
| MB-24 | JSON-LD robusto, texto institucional y procedencia por campo | Parcial: extracción básica | E18, E20 | JSON-LD, metadatos y texto | @graph/listas, historia y citas por campo | MB-21, MB-23 | MB-21 y MB-23 | Fixtures locales y extracción trazable |
| MB-25 | PDF/activos/logos con límites y derechos; almacenamiento privado/público | Pendiente del contrato completo | E18, E20 | Campos de enlaces/logo candidatos | Descarga/verificación de PDF y activos, derechos y permisos | MB-05, MB-24 | MB-05 y MB-24 | Probar un PDF/logo autorizado de extremo a extremo |
| MB-26 | Revisión de dominio y muestra de 50 del piloto, diez por categoría | Pendiente | E16, E19 | Piloto de 500 existente | Muestra estratificada 50 y revisión documentada | MB-24 | MB-24 | Revisar diez por categoría dentro del piloto |
| MB-27 | Misión/visión/valores/historia/servicios/ubicaciones y afirmaciones verificables | Pendiente del perfil completo | E18 | 57 fichas básicas; completo antiguo solo tres campos | Misión/visión/valores/historia y demás bloques con evidencia | MB-25, MB-26 | MB-25 y MB-26 | Publicar estados de ausencia; no inventar texto |
| MB-28 | Campaña de las 500, revisión focalizada y baseline de completitud/frescura | Pendiente; cobertura parcial previa | E18, E20 | 259 búsquedas y 57 fichas en archivos | Contabilizar 500, reintentos y cobertura/frescura por campo | MB-27, MB-12 | MB-27 y MB-12 | Campaña acotada tras corregir identidad |
| MB-29 | API/ficha pública de perfiles, evidencias e historial | Parcial: profile básico en detalle | E14, E18 | Perfil básico consultable en código | Todos los bloques, evidencias e historial público filtrado | MB-10, MB-27 | MB-10 y MB-27 | Exponer perfil completo y procedencia |
| MB-30 | Evaluación opcional IA contra extracción tradicional con corpus separado | Pendiente opcional | E16 | Diseño de evaluación | Corpus separado, precisión/recall/costo y abstención | MB-26, MB-27 | MB-26 y MB-27; no bloquea perfil determinista | Evaluar solo después del baseline tradicional |
| MB-31 | Plan operativo para 14.029 y presupuesto de revisión/almacenamiento | Propuesto; no validado por campaña | E16 | Escenarios de recursos descritos | Proyección medida y autorización para ampliar recolección | MB-28 | MB-28; AGENTS limita a 500 | Reestimar con mediciones reales del piloto |
| MB-32 | Contrato/schema drift, UTF16 y cuarentena del duplicado 2006–2011 | Investigado/descargado; sin conector productivo | E02, E17 | Microdatos y diferencias de esquema auditados | Contrato REEM, UTF16, cuarentena y claves | MB-17, MB-06 | MB-17 y MB-06 | Usar recurso preservado y fixture pequeño |
| MB-33 | Agregados 2016–2025 y diccionario nacional, DAG y release | Pendiente | E12, E16 | Cobertura investigada | Agregados nacionales, DAG y release | MB-32, MB-12 | MB-32 y MB-12 | Reproducir un agregado con universo explícito |
| MB-34 | Backfill 2006–2015 y establecimientos con comparabilidad documentada | Investigado; no integrado | E02, E16 | Origen anterior a 2012 conservado según auditoría | Backfill, establecimientos y rupturas DPA | MB-33 | MB-33; extensión fuera del alcance operativo vigente requiere acuerdo | Separar propuesta histórica de publicación actual |
| MB-35 | Armonizar cuestionarios/TIC 2016–2024 y diseño muestral | Investigado; no productivo | E02, E16 | Módulos y vínculo anónimo evaluados | Armonización, diseño y límites de dominio | MB-03, MB-17 | MB-03 y MB-17 | Definir indicador TIC explícito comparable |
| MB-36 | Estimadores, validación cuadro oficial y política de precisión/difusión | Pendiente | E12, E16 | Perfiles previos, no estimadores publicados | Ponderación, precisión y comparación oficial | MB-35, MB-12 | MB-35 y MB-12 | Reproducir un tabulado y política de supresión |
| MB-37 | Parser de dos esquemas y agregados de ventas/movimientos | Descargado; sin integración | E02, E16 | Cambios de encoding/schema identificados | Parser, agregados, DAG y publicación | MB-03, MB-12 | MB-03 y MB-12 | Conector acotado a un producto de ventas |
| MB-38 | Series macro con revisiones, precios/unidades y puente de actividad | Descargado; sin integración | E02, E16 | Libros y revisiones investigados | Series tipadas, precios/unidades y puente de actividad | MB-03, MB-12 | MB-03 y MB-12 | Publicar un contexto macro sin inferencia empresarial |
| MB-39 | Cargas de tablas y claves, estado de adjudicación y enlace RUC | Descargado; sin integración | E02, E21 | Exportaciones y ocho tablas examinadas | Claves, vínculo RUC y agregación sin doble conteo | MB-06, MB-12 | MB-06 y MB-12; solicitud histórica bloquea solo certificar edición 25-11 | Elegir edición conservada y versionarla explícitamente |
| MB-40 | Parser de recursos irregulares, frescura y contexto telecom | Investigado; parser productivo pendiente | E02, E16 | Recursos y defectos de formato identificados | Parser/cuaren­tena, frescura y caso dlt verificable | MB-03, MB-12 | MB-03 y MB-12; API paginada debe verificarse antes de conector | Implementar dlt en metadata paginada y conservar Bronze |
| MB-41 | Plan de cuentas/períodos y agregados por régimen | Descargado; sin integración | E02, E16 | Recursos financieros y cambios identificados | Plan de cuentas, agregados y no doble suma | MB-03, MB-12 | MB-03 y MB-12 | Aislar régimen SEPS y un periodo reproducible |
| MB-42 | Resolver acceso oficial moderno y cerrar disponibilidad real | Parcial: acceso investigado y consulta | E21 | Portales/documentos inspeccionados | Disponibilidad moderna de balances comprobada | MB-03 | Acceso oficial al recurso requerido; no toda la plataforma | Separar solicitud HTML de acceso a balances |
| MB-43 | Ingesta de años obtenibles y contexto regulado | Pendiente | E16, E21 | Datos históricos investigados | Ingesta verificable de periodos disponibles | MB-42, MB-12 | MB-42 y MB-12 | Implementar solo años realmente obtenibles |
| MB-44 | Discovery acotado SENAE/SENADI/ACTI y criterios go/no-go | Propuesta de discovery | E16 | Portadas/oportunidades documentadas | Variables, licencia, grano y decisión de integración | MB-03 | MB-03; sin dependencia del primer vertical | No repetir discovery hasta priorizar producto |
| MB-45 | API series/comparaciones con población, definición y release | Pendiente del alcance analítico | E14, E16 | API de cifras básicas | Series comparables, población y release | MB-19, MB-33, MB-36, MB-38 | MB-19/33/36/38 solo para familias correspondientes | Entregar por familia; no esperar todas las fuentes |
| MB-46 | Dashboard financiero/territorial/TIC y cobertura de perfiles | Pendiente | E15, E16 | Mock conceptual en plan | Dashboard financiero, territorial, TIC y perfiles | MB-45, MB-29, MB-16 | MB-45/29/16 según panel; financiero básico tras MB-10 | Liberar panel financiero antes del dashboard completo |
| MB-47 | Métricas Prometheus/Grafana, frescura y alertas accionables | Pendiente | E09, E12 | Logs y healthcheck DB básicos | Prometheus/Grafana, frescura y alertas probadas | MB-12, MB-15 | Instrumentación empieza con MB-06/12; CKAN solo sus métricas | Alertar fallo de gate y ejecución atrasada |
| MB-48 | Backup/restauración y recuperación de releases/catálogo/objetos | Parcial: respaldo de investigación | E01, E02 | Backup documental/recursos restaurado | Backup operativo PG/objetos/CKAN, restore y RPO/RTO | MB-15, MB-06 | MB-06 para BD; MB-15 solo catálogo | Ensayar backup del primer servicio antes de producción |
| MB-49 | Acceso mínimo, SSRF, secretos, privacidad y revisión de publicación | Parcial: controles previos | E09, E20 | API lectura configurada, robots y acceso local limitado | SSRF, secretos por entorno, revisión privacidad/licencias | MB-23, MB-15 | Aplicar desde MB-05/06/23; no esperar MB-15 | Pruebas de permisos y URLs en cada componente |
| MB-50 | Evaluación académica, documentación, guía de usuario y transferencia | Pendiente | E16 | Plan de evidencia académica | Objetivos formales, demo, documentación y transferencia reales | MB-28, MB-46, MB-47, MB-48, MB-49 | Incrementos relevantes de MB-28/46/47/48/49 | Confirmar objetivos formales y capturar evidencias por incremento |

## 5. Desviaciones, contradicciones y riesgos

| ID | Evidencia | Desviación / impacto | Gravedad | Causa probable | Corrección acotada |
| --- | --- | --- | --- | --- | --- |
| D01 | E07; reproducción nueva H01: `load` llamado una vez con falla | Puede cargar datos que el propio verificador rechaza; las pruebas verdes no cubren el contrato de publicación | Alta | Gate duplicado: comando verificar sí falla y todo no revisa resultado | MB-04: gate común, falla/éxito/excepción probados; exigirlo también al DAG y a cualquier vía de publicación |
| D02 | E01, E03, E16: plan línea 661 mantiene reapertura; informe MB-01 ya cierra localmente | Estado contradictorio, bloqueo administrativo de tareas independientes; no está cumplido literalmente el criterio original de preservación | Alta de gestión | Documentos acumulados sin una actualización única de estado | Registrar cierre local con reserva, seguimiento independiente y MB-02 «por revisar», sin afirmar cierre histórico íntegro |
| D03 | Git HEAD igual; E02 y E16 | Recuperación y redacción consumieron la continuidad del desarrollo; no hay incremento nuevo de producto acreditado | Alta | Criterio de cierre histórico convertido en dependencia global | Mantener evidencias congeladas, seguir solo solicitudes y ejecutar MB-04/02/03/05/06 |
| D04 | E16: ajuste Airflow en H1 vs tabla H1 MB-07–11 y H2 MB-12–16 | Se puede anunciar un primer pipeline profesional sin orquestación | Alta | Ajuste escrito sin aplicar al hito | H1 debe incluir MB-12 ejecutado; CLI aislada es demo previa, no aceptación profesional |
| D05 | E11, E10, E14 | 25 cuentas ya conservadas no llegan al producto; se aplaza valor financiero disponible | Alta | Consolidado/carga/API diseñados solo para cifras básicas | Priorizar MB-07–10 sobre nuevos discoveries y años completos |
| D06 | E13: `marcar_no_reportado`, líneas 147–148 | Utilidad cero con ventas se marca faltante sin condicionar edición; afecta denominadores, promedios y ratios | Alta | Heurística generalizada desde un caso de fuente | Contrato por medida/edición; preservar crudo, cero observado y ausencia; fixture de cero legítimo |
| D07 | E05, E13; `ranking.py:207` toma el directorio más reciente | Identidad/territorio/CIIU de cohorte y RUC actualizado pueden interpretarse como históricos; sesgo de supervivencia/tamaño | Alta metodológica | Snapshot 2025 usado para identidad sin observaciones por edición | Separar cohorte fija, observación anual y población; no inventar SCD2 ni afirmar cambios históricos no observados |
| D08 | E18, E19, E20 | RUC por dígitos concatenados, exclusión permanente de capturas y «completo» de tres campos impiden perfil fiable y actualizable | Alta | Heurística y estado por empresa en vez de recurso/campo | MB-21–24; negativos de identidad, TTL/reintentos y evidencia por campo antes de campaña |
| D09 | E04: ADR006 asigna a A respuestas sobre misión/historia; nueva visión exige atributos estructurados en B | Responsabilidad y contrato compartidos ambiguos; riesgo de duplicar extracción | Media-alta | Evolución de visión no formalizada en ADR aceptado | ADR009: B almacena atributos verificables y documentos; A consume, sin modificar RAG en esta revisión |
| D10 | E04 ADR008 AWS/150 USD; E03/E16 hosting EPN y SeaweedFS candidatos | Destino, capacidad y límites económicos aún no conciliados; no prueba incompatibilidad del diseño híbrido | Media-alta | Nuevas propuestas sin reemplazo explícito de decisión previa | Resolver contrato S3 y destino en MB-02/05; mantener local reproducible; coste/infra final se valida antes de desplegar |
| D11 | E14, E06 | OpenAPI compartido ausente aunque FastAPI sí genera esquema; procedencia CSV puede desincronizarse de datos | Alta para integración | Contrato-first pendiente y fuente fuera del release | Exportar/revisar contrato real /v1 y versionar procedencia con publicación |
| D12 | E15, E03 | CKAN es obligatorio en visión pero solo diseño; README sigue evaluando alternativas | Media-alta | Decisión suspendida y ausencia de PoC | MB-13 en paralelo tras base mínima; no retirar CKAN por complejidad, no duplicar hechos en DataStore |
| D13 | E08, E09; pruebas nuevas | CI solo cubre rutas ETL; API no entra con cambios exclusivos. BD actual no comprobada; secretos locales y tags mutables no son configuración productiva | Alta antes de producción | Base de desarrollo aún usada como referencia de entrega | CI API/contrato, roles probados, secretos por entorno, digests y restore por servicio |
| D14 | E16: MB-45 depende de cuatro familias; MB-47/48/49 esperan CKAN | Comparaciones, observabilidad, backups y seguridad quedan postergados innecesariamente | Alta de secuencia | Dependencias de cierre completo tratadas como requisitos para comenzar | Entregar por producto y servicio; controles desde primera migración/conector |
| D15 | E16: 50 historias de 390–608 h; mezcla versiones propuestas con operativas | Sobreingeniería si se instala toda la pila antes del primer resultado; estimaciones no basadas aún en velocidad demostrada | Media | Plan exhaustivo convertido en checklist de infraestructura | Preservar herramientas pero introducirlas por caso verificable; reestimar tras dos incrementos y no prometer fecha |
| D16 | E16 §13.1; no objetivos formales transcritos | No puede afirmarse cumplimiento académico solo con una demo técnica | Media | Falta mapa contra documento de titulación aprobado | Confirmar objetivos formales y asociar evidencia de cada incremento; no retrasa H01 |

No se detectó una sustitución implementada de CKAN por desarrollo propio ni eliminación de herramientas. El riesgo es que sigan indefinidamente en el plan. Tampoco se demuestra una regresión de producto desde el commit inicial: H01 y demás defectos revisados son deuda existente que no se corrigió. El riesgo de regresión futura se controla con contratos y pruebas de integración, no con más redacción.

### Herramientas: conservar con responsabilidad y prueba de salida

| Herramientas seleccionadas | Estado comprobado en producto | Incorporación justificada y prueba |
| --- | --- | --- |
| Python 3.12, uv | Proyectos y locks existentes | Conservar entornos por responsabilidad; instalación reproducible con lock |
| PostgreSQL, Alembic | Modelo/migraciones/carga existentes; disponibilidad actual no comprobada | Migración aditiva, permisos y rollback/restore aislado |
| Parquet | Silver/Gold actuales | Conservar tipos y hashes; no convertirlo en BD transaccional |
| Pandera | Backend pandas actual | Validación Polars probada antes de reemplazar pandas; no migración total de golpe |
| HTTPX | Dependencia dev API; no conector oficial ETL propio demostrado | Streaming y caché/condicional para fuente simple; hash y reintento probados |
| Scrapy | No integrado; actualmente Scrapling | Sustitución gradual justificada por cola/reintento/robots; equivalencia de políticas probada |
| dlt | No integrado | Caso acotado metadata paginada ARCOTEL/CKAN si acceso oficial se verifica; estado landing, dos páginas y reejecución sin duplicados. No forzarlo a todo ZIP |
| Polars | No integrado en normalización productiva | MB-07 en cuentas SCVS con equivalencia contra datos actuales y Pandera |
| dbt Core | No proyecto ni build acreditado | MB-08: modelos financieros SQL y tests; propietario único de analytics |
| Apache Airflow | No DAG ni scheduler acreditado | MB-12 dentro de H1, runtime propio; tareas invocan lógica reusable y pasan IDs, no DataFrames por XCom |
| S3 compatible | Diseño, sin PUT/GET de producto acreditado | MB-05: proveedor local elegido explícitamente, hash/persistencia/permisos; contrato portable |
| FastAPI | Dos rutas, esquema autogenerado y tests simulados | Conservar y extender; contrato compartido y smoke real de lecturas |
| Pytest, Ruff | Pruebas y lint actuales pasan | Añadir regresiones de negocio y límites entre sistemas; no tests que solo copien implementación |
| Docker, GitHub Actions | Compose y workflow ETL | Añadir servicios cuando el incremento los necesita; CI API/contrato y migraciones |
| Prometheus, Grafana OSS | No instrumentación/configuración acreditada | Métricas de ejecución/frescura sin cardinalidad por empresa; fallo inducido y alerta visible |
| CKAN + Solr/Redis + extensiones | Propuesto, sin entorno funcional acreditado | PoC MB-13: persistencia, búsqueda, Action API y DCAT; publicación de enlaces a exports, sin otra BD de hechos |

Las versiones de §4 del plan son baseline histórico propuesto, no matriz de compatibilidad certificada. Esta auditoría no consulta nuevas releases ni recomienda sustituciones. Resolver locks/constraints/digests y compatibilidad de cada runtime corresponde a su incremento; no instalar Airflow, CKAN y dbt en el entorno ETL existente como una única bolsa de dependencias.

## 6. Dependencias reales y camino crítico corregido

Se mantienen los 50 IDs. Los siguientes son ajustes al orden de ejecución propuestos por esta auditoría, no tickets creados ni cambio aplicado al plan original.

1. **Primer vertical profesional:** MB-02/03/04 → MB-05 → MB-06 → MB-07 → MB-08 → MB-09 → MB-10/11, **con MB-12 ejecutado antes de aceptar H1**. MB-04 corrige H01 desde el inicio. El entorno/DAG pueden prepararse tras MB-05/06; la dependencia de MB-12 sobre MB-09 es necesaria para su demostración completa, no para comenzar a trabajar. Prueba final: archivo SCVS preservado → Bronze hash → Silver tipado → dbt → release → API → vista/descarga, ejecutado por Airflow, con repetición idempotente y fallo que conserva versión previa.
2. **Finanzas enriquecidas:** usar primero 2025 (cuentas ya existentes), conciliar las 14.029 de cohorte y tratar las filas externas sin incorporarlas. Resolver H04 antes de ratios; H05 antes de atribuciones históricas. MB-18 comprueba un año adicional y MB-19 hace backfill gradual, sin esperar toda la historia para publicar 2025.
3. **CKAN:** MB-02/05 → MB-13; MB-03 → MB-14; MB-09/14 → MB-15 → MB-16. PoC independiente de que todas las fuentes estén integradas. No es condición de la demo financiera H1, pero sí de declarar la plataforma híbrida completa. Una falla CKAN deja outbox pendiente sin corromper release y debe ser visible; no ocultar sincronización incompleta.
4. **Profiles:** MB-02/06 → MB-21/22 → MB-23/24 → MB-25/26 → MB-27 → MB-28/29. El perfil sigue obligatorio. Muestra de 50 dentro del piloto, luego contabilizar las 500 con completitud por campo. MB-31 proyecta expansión a 14.029 con tiempos medidos y revisión; la recolección fuera de 500 sigue restringida por AGENTS. IA MB-30 opcional no bloquea extracción tradicional ni atributos oficiales.
5. **Fuentes:** contratos/calidad/clasificación y framework de release habilitan REEM, ENESEM y BCE como siguientes familias de valor; SRI/SERCOP/ARCOTEL/SEPS por prioridad. Cada fuente exige un primer indicador publicado y reconciliado, no solo Bronze descargado. Separar universos y metodología; REEM 2025 con ventas nulas no se publica como cero, ENESEM requiere diseño/ponderación y no vincular ID anónimo por homonimia a RUC.
6. **Plataforma desplegable:** permisos, secretos, SSRF y backup acompañan cada incremento. MB-47 mide primer DAG/API sin esperar MB-15; MB-48 puede restaurar PG/objetos antes de CKAN; MB-49 consolida controles ya aplicados. MB-45 se acepta por familia de indicadores y MB-46 entrega panel financiero antes del dashboard multifuente completo. Producción requiere decisión de hosting, TLS, pruebas de recuperación y revisión compartida donde proceda.

**Avanzan independientemente:** H01/fixtures/CI; revisión ADR/contratos; diseño de CIIU; validación del entorno local; fixtures de identidad corporativa sin scraping; recuperación de acceso a BD de solo lectura. Tras base mínima, PoC CKAN, perfiles y preparación de fuentes pueden alternarse por capacidad de un solo desarrollador; no se presupone ejecución simultánea de varios equipos.

**Bloqueos reales:** aprobación de acuerdos compartidos para modificar su contrato; BD accesible para validar migraciones/integración; licencias para republicar recursos concretos; acceso a fuente para su conector; capacidad/credenciales/hosting para despliegue. No se requieren todas estas condiciones para corregir H01.

**Solicitudes Bancos/SERCOP:** bloquean certificar dos bytes históricos y sus resultados exactos, no SCVS, Airflow, dbt, CKAN ni Company Profiles. La captura HTML de Bancos tampoco equivale al acceso a balances modernos de MB-42. Para SERCOP, una edición conservada diferente puede integrarse como edición distinta con su propio hash; no sustituye la evidencia de la edición ausente. El usuario informó que completó el formulario Bancos: es una declaración del usuario, sin número de trámite ni respuesta verificados en esta auditoría. Chat SERCOP sin asesor confirmado requiere retomar contacto; no se da por atendido.

## 7. Próximas cinco historias, en orden de ejecución

Se recomiendan cinco historias existentes, con alcance mínimo y aceptación exigible. No constituyen autorización de cambios en esta fase de auditoría.

| Orden / historia | Alcance inmediato | Dependencias | Criterios de aceptación | Resultado demostrable |
| --- | --- | --- | --- | --- |
| 1. **MB-04 — Calidad temprana y H01** | Gate común antes de cargar/publicar, fixtures financieros pequeños, CI ETL/API y contrato | Línea base local MB-01; sin dependencias externas | Falla → salida no cero y cero llamadas al cargador; excepción → no carga; éxito → una carga; fixtures offline; API/ETL/Ruff pasan y CI cubre cambios de API | Reproducción del fallo actual deja de llamar a load; PR y checks revisables |
| 2. **MB-02 — Acuerdo arquitectónico mínimo** | Reconciliar ADR006/008/009, actualizar estados y colocar Airflow en H1; propiedad de esquemas y contrato S3; CKAN obligatorio | MB-01 local, revisiones compartidas aplicables | Decisión aceptada o reservas explícitas por tema; ninguna reserva de hosting paraliza desarrollo local; /v1 y frontera A/B claros | Una decisión vigente coherente y backlog ejecutable; no se pretende infraestructura instalada |
| 3. **MB-03 — Contrato fuente/edición y CIIU mínimo** | SCVS 2025, unidad monetaria, cuentas, cohorte, hashes, licencia y estados nulo/cero; reglas cinco categorías | MB-01; decisiones mínimas MB-02 cuando afectan propiedad | Fixture válido y rechazado con motivos; cero legítimo preservado; J582 incluido, J no equiparado a TEC; excepciones CIIU no resueltas marcadas; permiso de redistribución explícito | Contrato versionado utilizable por MB-06/07, sin volver a investigar todas las fuentes |
| 4. **MB-05 — Entorno mínimo comprobado** | Diagnosticar acceso PG sin recrear volumen; PG/API/objetos, secretos por entorno y versiones fijadas | MB-02; fixtures/CI de MB-04 reutilizables | Conexión y lectura real, permisos; objetos PUT/GET/hash y persistencia tras reinicio controlado; seed separado; sin modificar datos existentes sin migración autorizada | Evidencia de entorno funcional para el vertical, sin CKAN obligatorio aún |
| 5. **MB-06 — Control y trazabilidad** | Migraciones aditivas fuentes/recursos/ejecuciones/calidad; ownership Alembic vs dbt; rol lectura y aceptación de watermark | MB-03 y MB-05 | Upgrade en BD aislada, restricciones y roles probados; recurso liga a edición/hash; ejecución rechazada no adelanta watermark; reejecución no duplica | Una ejecución y recurso reales trazados; base lista para publicar cuentas |

A continuación ejecutar **MB-07/08/09/10/11 + MB-12** como un único objetivo de producto con entregas pequeñas. Las primeras cinco preparan ese objetivo; no se presentan como un pipeline profesional ya terminado. H01 no debe esperar al despliegue de toda la arquitectura. H04 se resuelve al tipar/normalizar MB-07, H05 al ampliar observaciones MB-06/18 y H15 al definir indicadores: no trasladar conclusiones causales de empleo al nuevo producto.

## 8. Cierre y condiciones para recuperar el rumbo

La dirección funcional se conserva: cinco categorías, cohorte existente, CKAN híbrido, Company Profiles obligatorios, Airflow/dbt y fuentes ecuatorianas. La desviación comprobada es que la conservación documental ha sustituido temporalmente a la entrega de capacidades, mientras persisten defectos críticos y contradicciones de secuencia.

El progreso siguiente debe demostrarse con ejecuciones y resultados: **primero gate corregido, luego cuentas SCVS 2025 publicadas mediante Airflow/dbt con release y procedencia; después CKAN y perfiles verificables en incrementos independientes**. No hace falta otra investigación general ni esperar respuestas externas para empezar. Ninguna de estas recomendaciones modifica por sí sola código, datos, ADR aceptados o tickets.
