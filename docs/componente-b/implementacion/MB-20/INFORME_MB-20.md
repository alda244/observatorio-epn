# MB-20 — Gold validado e integración incremental

> **Estado vigente 08-12-2026:** cierre operativo, dbt, FastAPI1.6 y DAG Gold registrados en §22. Evidencia consolidada: [CIERRE_MODELO_CONSOLIDADO_20261208.json](evidencias/CIERRE_MODELO_CONSOLIDADO_20261208.json). El cuerpo cronológico conserva resultados de cortes pasados.

**Cortes previos a la ejecución administrativa — 08-12-2026.** Los párrafos
cronológicos que siguen describen implementación/pruebas y reservas antes de que
el usuario ejecutara 0022–0027; ya no son instrucciones operativas. El estado
cerrado y sus evidencias están en [§22](../../PLAN_MAESTRO_OBSERVATORIO_EPN.md)
y en el JSON enlazado arriba.

Corte 07-12-2026. Un único informe de la historia; la evidencia acumulada está en
[evidencias/VALIDACION_PLATA_SELECCION_20261205.json](evidencias/VALIDACION_PLATA_SELECCION_20261205.json).
El [plan maestro](../../PLAN_MAESTRO_OBSERVATORIO_EPN.md), §17, contiene la secuencia
operativa vigente. No se declara cerrada toda la historia ni toda la refactorización.

## Bloque Gold privado y resolución del release

Implementado y ejecutado: migración **aditiva 0017_gold_activation**, historial
inmutable de activaciones privadas, generación CAS y selección explícita. La
activación inicial apunta al Gold existente, generación 1. Las migraciones
0001–0016 permanecen intactas. No se elige por timestamp, orden de hash ni entre
los 51 UUID sintéticos. `activar-gold` exige actor, motivo y generación esperada;
repetir la misma activación es idempotente.

`local_fingerprint()` lee el puntero atómico existente para CLI; verificar SQL y
construir vistas ya no requieren escribir el SHA. API resuelve la activación SQL
una vez por petición; los cursores fijan release y claves. Las rutas fijadas
siguen disponibles para reproducción. Solo hay un release Gold real, por lo que
no se afirma un ensayo de conmutación entre dos releases financieros completos.

El único proyecto dbt contiene **19 vistas de datos y dos de metadata** para todos
los datasets cargados. Son proyecciones: ninguna nueva fórmula financiera SQL.
Los permisos privados los gestiona el post-hook dbt, eliminando el comando y
helper redundantes `habilitar-lectura-gold`/`grant_private_reader`.

FastAPI **1.5.0** añade catálogo, release activo y páginas privadas de los 19
productos. Paginación por PK física, cursores firmados y releases fijados; ningún
COUNT masivo ni conversión de dinero a float por petición. Se conservan todas las
columnas, tokens, candidatas, alertas, ediciones, cuentas y procedencia de esas
proyecciones; REEM/BCE permanecen productos separados. NaN estadístico se
serializa como texto `NaN`, distinto de null. Los 20 indicadores por empresa-año
no incluyen el HHI por categoría, disponible en su propio dataset.

Autenticación constante reutilizada, lectura REPEATABLE READ/READ ONLY, timeout
SQL de cinco segundos, no-store privado y errores documentados. No se concedió
USAGE ni lectura/escritura del esquema Gold crudo al rol API privado. Los
endpoints/schemas públicos anteriores pasan comparación con snapshot previo;
se retira el límite arbitrario de 25 cuentas del serializador antiguo sin alterar
su forma contractual.

**Ejecutado/validado:** servidor temporal del código fuente 1.5 + PostgreSQL real,
primeras y segundas páginas de los 19 datasets, muestras exactas SQL/HTTP,
Decimal, procedencia, autenticación y errores. No es una lectura HTTP exhaustiva
de 30 millones de filas. Se conservan 113 referencias/hash y 30.144.987 filas
registradas; el cotejo exhaustivo previo sigue siendo la evidencia exacta, no se
repite. EXPLAIN final: indicadores 0,478 ms; página de candidatas 0,078 ms, caché
caliente y una muestra, sin afirmación de p95/concurrencia. El filtro explícito
release_key corrige un timeout observado durante el ensayo de paginación.

**Pendiente:** imagen/contenedor permanente API aún 1.3.0; su reconstrucción es
manual. Las 21 vistas se ejecutaron y los dos tests se compilaron; dbt build con
sus consultas grandes queda para ejecución manual. No trasladar el aprobado
histórico de ocho vistas/dos tests a este nuevo grafo sin esa ejecución.

## Bloque de arranque, módulos y limpieza

- Compose principal: API depende de db; ETL es operación explícita bajo profile
  `operations`, sin migración ni seed en el arranque. `compose config` valida db,
  api y airflow como servicios normales. No se reinició infraestructura.
- Doce comandos Gold se trasladan a `etl/commands/gold.py`, registrados en el
  mismo grupo Typer `historico`; no se crea otra CLI/pipeline. Prueba de los
  entrypoints existentes aprobada.
- Identidad/conciliación legacy escriben reportes funcionales en `.local`, o en
  `--directorio-informe`, sin rutas MB-NN en código operativo. No se reejecutaron
  sus cargas ni se movieron evidencias históricas.
- Se eliminan expectativas literales 14.029/500 del test dbt de identidad, que
  ahora concilia con su fuente legacy; no se cambia silenciosamente
  la cohorte de ese producto. API Gold toma identidad/totales del release.
- Dependencias de notebooks separadas del grupo dev predeterminado; lock
  regenerado offline con 131 paquetes y las mismas versiones. Los notebooks y
  sus dependencias se conservan como opción `uv sync --group notebooks`.
- Un solo primitive de respaldo/restauración en storage: streaming, límite de
  tamaño, validación ZIP y SHA externo opcional. El consumidor de releases fue
  migrado. Solo se ensayaron ZIP de fixtures temporales; no se crearon respaldos
  de datos reales.

Archivos retirados, con consumidores migrados:

| Archivo | Justificación y sustitución |
|---|---|
| `infra/compose/mb05.yml` | Configuración aislada sustituida por Compose raíz; sin contenedores consumidores, referenciaba helper inexistente |
| `infra/compose/mb12.yml` | Segundo stack/BD metadata/red por historia sustituido por raíz; sin contenedores consumidores |
| `infra/scripts/prepare_mb10.py` | Preparación de dos BD antiguas; sustituida por fixtures SQL con rollback en observatorio_local |
| `infra/scripts/promote_mb10_fixture.py` | El consumidor subprocess de API fue migrado a pruebas de cursor; promociones/rollback SQL se verifican en suite de releases aislada |
| `infra/scripts/verify_mb10.py` | Verificación acoplada a contexto antiguo; reemplazada por api.gold_smoke, pruebas HTTP locales y suite SQL transaccional |
| `infra/scripts/enrich_mb18_evidence.py` | Ensamblador puntual de evidencia ya conservada; sin función recurrente. Se retira su consumidor lint de CI |
| `infra/scripts/trigger_historical_backfill.py` | Campaña de backfill histórica ya realizada; no pertenece al consumo de Gold actual. Se retira lint; DAG/lógica histórica conservados, no ejecutados |
| `etl/src/etl/releases/backup.py` | Motor ZIP duplicado; consumidor migrado a storage.backup, manteniendo SHA externo y restauración idempotente |

Las búsquedas de consumidores operativos de estos ocho archivos quedan vacías.
Los informes históricos mantienen los nombres anteriores como evidencia, no como
instrucciones vigentes. No se eliminaron imágenes, volúmenes, datos ni originales.

## Bloque de aislamiento de pruebas y retiro pendiente

`tests/database_fixture.py` usa una conexión real, transacción exterior protegida
contra commit, savepoints y rollback. También restaura roles locales al cerrar
ámbitos de lectura y comprueba los IDs/punteros persistentes antes y después.
La suite SQL de releases ya no añade registros duraderos. El test CAS bajo la
fixture serializa el acceso a la conexión: acredita rechazo de generación
obsoleta, no concurrencia de sesiones independientes.

Las ocho integraciones API antiguas dependientes de contexto externo se migran:
contratos/descargas/corrupción/autenticación/cursor se prueban siempre con
fixtures HTTP locales; permisos, promoción, rollback e integridad en SQL real
con rollback; el consumo Gold por HTTP/SQL usa el comando reutilizable. No se
presentan mocks como sustituto de una reproducción SQL/HTTP del producto legacy
real completo de 14.029 empresas. Se conserva ese contrato y su smoke público
HTTP 200, sin reactivar las bases antiguas.

`plan-retiro-sinteticos` es exclusivamente de lectura. Resultado revisado:
**51 releases, 33 punteros activos, 315 distribuciones, 51 inputs, 45 referencias
de evento al release y 12 al anterior, seis índices serving y 12 registros
serving**. Hay **318 recursos relacionados**, preservados por defecto, y builds
identificados. Referencias de evento pueden contar la misma fila dos veces por
FK distintas. Retirar físicamente requiere resolver inmutabilidad, punteros y
retención con aprobación específica. **Se eliminaron cero registros**.

## Pruebas y límites

- ETL completo sin habilitar conexiones globales: **454 pass, 60 skip**. Omisiones:
  integraciones SQL no aisladas de otros módulos, dos opt-in y tres rutas legacy
  ausentes. No se fabrican datasets para aprobarlas.
- Ejecución separada con PostgreSQL habilitado: **24 pass** en releases y
  resolución/activación, rollback y registros persistentes intactos. Incluye
  pruebas unitarias del puntero, no 24 ensayos de concurrencia real.
- API: **42 pass**, sin skips; advertencia existente Starlette/httpx.
- Ruff y formato aprobados; `git diff --check` limpio; 0016 sin modificaciones.
- Dos tests dbt compilados, no ejecutados nuevamente; 21 vistas ejecutadas.
- Pruebas reales HTTP/SQL de muestras de 19 datasets; API permanente por desplegar.

## Trabajo restante autorizado

Migrar consumidores públicos y de identidad legacy sin falsificar procedencia
BI como ranking ni perder precisión en DTO float; cualquier ruptura compartida
requiere revisión de A según AGENTS. Consolidar los workers/modelos SQL legacy
antes de retirar sus fórmulas, y dividir las funciones históricas grandes después
de fijar fixtures representativas. Se mantienen esas dependencias reales; no se
retiran modelos porque sus tests no se ejecuten en modo Gold. La integración
privada implementada no equivale a esa migración pública ni al cierre de las 50
historias. Despliegue y build completo tienen comandos en §17 del plan maestro.


## Continuidad de configuración local — 07-12-2026

Las salidas manuales ya existentes acreditan dbt completo (21 modelos/dos tests)
y smoke Gold de 19 datasets. HTTP actual anuncia 1.5.0; SQL permanece en 0017.
El anterior pendiente de despliegue de este informe queda sustituido por
[§18 del plan maestro](../../PLAN_MAESTRO_OBSERVATORIO_EPN.md).

Se continuaron cambios sin confirmar de conexiones postgres compartidas, sin
revertirlos: preparador de `.env`/runtime, autenticación efectiva de Airflow,
secretos mínimos y documentación. Cuatro regresiones nuevas verifican migración
idempotente, conservación de A, fallo sin escritura por secreto inválido/symlink
y escape de contraseña DSN. ETL 458 pass/60 skip; API 42 pass; lint/formato/Compose
aprobados. Sin nueva carga, comparación masiva, backup ni limpieza de datos.

La contraseña objetivo postgres ya autentica por TCP. Persisten conexiones
legacy API/Airflow; reconstrucción manual y 0018 NOLOGIN pendientes. Propietarios
y ACL históricos se conservan; `rol_asistente` intacto. No se cierra MB-20 ni se
atribuye la migración pública, concurrencia o Airflow Gold a este bloque.


## Refactorización integral — código validado, despliegue final pendiente

La matriz central y las 60 omisiones revisadas están en
[§19 del plan maestro](../../PLAN_MAESTRO_OBSERVATORIO_EPN.md).
Evidencia acumulada: clave `integral_refactor_20261207` del JSON existente.

El directorio parte del Gold activo y conserva las cifras anteriores con su
procedencia; SQL/HTTP temporal acreditan 14.080, 63 altas/12 bajas y detalle nuevo
sin cifras fabricadas. Se retiraron 85 archivos después de migrar consumidores:
DAGs/workers/specs, bootstrap/ensayo, grafo dbt alternativo, locks redundantes y
pruebas obsoletas. Se eliminaron constructores sin consumidores y cálculos
financieros duplicados de releases. El worker y DAG actuales solo verifican
consumo; no transforman/cargan/promueven Gold. Entorno raíz único y autenticación
se conservan; se retiró la configuración generada con credenciales duplicadas.

457 pruebas ETL aprobadas y 53 omitidas; 42 API; selección SQL segura de 32
aprobadas. De las 60 omisiones originales, siete eran obsoletas y 21 pasaron por
separado; 32 conservan requisitos de aislamiento/opt-in. No se atribuye a estos
números concurrencia real entre sesiones, ejecución del DAG ni despliegue final.
Parse dbt: 21 modelos y dos tests, sin build repetido; lint/formato/Compose/lock
aprobados. Listado exacto de archivos retirados y límites en la evidencia.

SQL sigue en 0017 y hay sesiones de clientes antiguos: reconstrucción/reinicio y
0018 son manuales. Propietarios/ACL y rol_asistente intactos. El retiro de los 51
sintéticos continúa sin aprobación: plan con FKs/triggers/huella, cero borrados.
Los triggers inmutables de eventos/distribuciones/inputs/releases impiden ofrecer
un DELETE operativo sin aprobar primero retención y resolución de punteros.

Importación real posterior en el Airflow existente: únicamente
`observatorio_gold_consumption`, cero errores (DagBag de Airflow 3.4). No se
activaron tareas. Credencial postgres aceptada por TCP y contraseña incorrecta
rechazada; directorio permanente todavía 14.029 antes del reinicio manual.


## Base única y public — aplicado y validado

El estado vigente y los 50 criterios están en
[§20 del plan maestro](../../PLAN_MAESTRO_OBSERVATORIO_EPN.md).
Evidencia: `public_schema_transition_20261207` del JSON único de esta historia.

0018 se aplicó después de verificar clientes postgres y ausencia de sesiones de
roles antiguos. 0019 se ensayó con rollback y se aplicó con API/Airflow detenidos:
DDL in situ, prefijos para resolver colisiones y DROP SCHEMA RESTRICT. Se mantienen
199 objetos físicos previos, sus OIDs/archivos/propietarios/ACL y 393 restricciones.
El catálogo seccion_ciiu A–U y la FK conservan las 4.662 filas sectoriales exactas.
J es Información y comunicación; la selección tecnológica sigue sus cuatro prefijos.

La transferencia directa de 60 tablas y 18 secuencias Airflow pasó hashes de todas
sus filas, estado de secuencias y permisos. No generó dump/backup; la base técnica
se retiró después del cotejo. Public contiene 130 tablas, 39 vistas, 25 secuencias
y 276 índices. ETL y Airflow usan tablas de versión distintas. Los 51 sintéticos,
el rol de A y el manifiesto sellado no cambiaron. Gold conserva sus 30.144.987 filas
registradas y 113 artefactos, sin recarga ni nueva comparación masiva.

API permanente: smoke 19 datasets, directorio 14.080, Decimal/linaje y 401 aprobado.
Se corrigió el catálogo de claves que retenía un filtro del esquema anterior;
se añadió un test de claves. dbt construyó 21 vistas y aprobó tres tests. Se
restauró SELECT de rol_release omitido por dbt y se mantuvo en su post-hook; las
39 ACL/propietarios de vistas coinciden con el inventario. El catálogo se reejecuta
como control ligero de ese post-hook, sin repetir escaneos financieros.

DAG permanente: public-layout-validation y public-layout-validation-repeat,
ambos success, el segundo tras reinicio con la imagen final. Alembic head y
transferencia idempotente no recrean namespaces anteriores. Solo public como
esquema de aplicación y sesiones B postgres. ETL 458 pass/55 skip; API 42 pass;
public tres tests aprobados; probe ETL pg_temp 12 controles y rollback. Los dos
skips nuevos se ejecutaron por separado; las reservas de los 53 anteriores siguen.

No queda bloqueo para esta intervención. Futuras ediciones, concurrencia,
finanzas públicas Gold, Company Profiles y CKAN conservan sus criterios propios.
No se cierra toda la historia ni se alteran datos/contratos del Componente A.


### Continuidad 08-12-2026 — modelo consolidado aprobado

Cobertura: 197.120 filas; panel común: 5.090; EXCEPT ALL en ambos sentidos sin diferencias y tipos/typmod idénticos, incluidos localizadores. Firmas de contenido y almacenamiento separadas. Permanecen 113 artefactos/30.144.987 filas lógicas registradas y 51 sintéticos; no hubo carga ni retiro.

Estado central y evidencia reproducible: §21 del plan maestro y clave
`storage_refactor_20261208` en la evidencia MB-20 existente.


## Cierre real del modelo consolidado — 08-12-2026

El reporte operativo confirmado registra Alembic `0027_airflow_layout` como head; 30 tablas B en `public`, 60 tablas Airflow en `airflow` (90 total), 18 secuencias,152 índices,148 restricciones y260 triggers. dbt terminó `gold_dbt_build_passed` con21 modelos/3 pruebas e invocation `b49204ed-6f34-49f1-967b-03234a3b3662`. FastAPI1.6 pasó `gold_postgres_http_smoke_passed`:19 datasets,14.080 empresas, Decimal/linaje y anonimato401.

Airflow sync/async quedó verificado. El DAG `observatorio_gold_consumption`, run `consumo_gold_20261208T192614Z`, y su tarea `verify` terminaron success. `consolidated_model_verified` confirma Gold intacto (113 artefactos/30.144.987 filas lógicas), contrato ranking,51 fixtures archivados,315 distribuciones y12 filas Serving preservadas en evidencia, sin activar ni anunciar fixtures archivados.

La inspección SQL read-only encontró tres DAGs previos pausados (`observatorio_enterprise`, `observatorio_historical`, `observatorio_identity_verify`) y sus filas de `dag_code`; sus archivos no existen en el directorio DAG del contenedor inspeccionado. Se conservan todas las filas e historial. El DAG vigente en el filesystem es `gold_consumption.py`.

Esta evidencia de cierre se consolida en [CIERRE_MODELO_CONSOLIDADO_20261208.json](evidencias/CIERRE_MODELO_CONSOLIDADO_20261208.json). La instalación vacía integral, concurrencia sostenida y publicación GitHub segura siguen pendientes.
