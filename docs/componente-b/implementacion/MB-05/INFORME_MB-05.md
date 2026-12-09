# MB-05 — Infraestructura local y almacenamiento persistente

**Estado al cierre 08-12-2026 — §22:** una instancia/base/volumen/Compose/.env; public30 y airflow60. Despliegue y reinicio controlado completados según reporte operativo confirmado. La instalación vacía integral sigue sin comprobar. [Estado central](../../PLAN_MAESTRO_OBSERVATORIO_EPN.md).

> Continuidad 07-12-2026: Stack reconstruido y operativo; una única base del proyecto observatorio_local, incluidas tablas Airflow en public. Estado vigente en [§20 del plan maestro](../../PLAN_MAESTRO_OBSERVATORIO_EPN.md). El resto conserva la entrega histórica.

Estado: **implementada y comprobada para el alcance local autorizado**. Pruebas S3 diferidas, no aprobadas. No se contrataron/configuraron servicios AWS ni se instaló SeaweedFS, Airflow, dbt o CKAN. No se inició MB-06.

## Ajuste de alcance autorizado

El usuario decidió usar Docker, PostgreSQL y disco persistente local, con Google Drive como respaldo. Se conserva compatibilidad futura S3 mediante interfaz de objetos, sin atribuir equivalencia a un servicio S3 instalado. El plan maestro registra el ajuste en §4.4 y en el criterio MB-05; no se alteraron los ADR compartidos de producción. El destino de producción del ADR008 no se reemplaza por esta implementación local.

El criterio anterior PUT/GET S3 se sustituye, en esta etapa, por escritura/lectura/hash local, persistencia tras reinicio y restauración desde Drive. Multipart, firma S3, políticas de bucket, versionado remoto, range y compatibilidad del adaptador S3 permanecen diferidos.

## Cambios y archivos

| Archivo | Resultado implementado |
| --- | --- |
| `infra/compose/mb05.yml` | Proyecto Docker aislado `observatorio-mb05`: PG16, API y herramienta de storage; volumen nuevo propio, puertos loopback, healthchecks y reinicio configurado. API read-only, sin capabilities ni almacenamiento privado montado |
| `infra/scripts/prepare_mb05.py` | Prepara secretos aleatorios en `.local/mb05/.env` (0600), UID/GID, imágenes fijadas y ruta persistente; conserva configuración existente |
| `infra/scripts/check_mb05_db.py` | Migra únicamente DBs MB-05 del puerto 55435; suite ETL usa `observatorio_mb05_tests`, separada de la base API `observatorio_mb05`; seed idempotente en esta última. No apunta al puerto/volumen original |
| `infra/scripts/check_mb05_api.py` | Smoke HTTP listado/detalle y SQL de solo lectura: coteja conteos y permisos; guarda resultado sin secretos |
| `infra/scripts/check_mb05_storage.py` | Ensayo repetible desde contenedor nuevo sobre bind persistente; hash, contenido y bloqueo de exportación pendiente |
| `etl/src/etl/storage/local.py` | `ObjectStore` Protocol, `ObjectInfo`, `LocalStore`; claves portables, streaming, temporal privado, SHA256, fsync y publicación atómica create-if-absent. Igual contenido es idempotente; diferente contenido no reemplaza el original |
| `etl/src/etl/storage/backup.py` | Respaldo ZIP con manifiesto de área/clave/tamaño/SHA256; revalida contenido durante copia; restauración por interfaz sin extraer rutas del ZIP, verificación de tamaño/hash y límite explícito de tamaño restaurado |
| `etl/src/etl/storage/__init__.py` | API pública independiente del proveedor |
| `etl/tests/test_storage.py` | Pruebas de persistencia/reapertura, escritura incompleta, hash, claves inseguras, enlaces, permisos, concurrencia igual/distinta, publicación y restauración autorizada |
| `.github/workflows/etl.yml` | Incluye cambios infra en disparadores y lint/formato de los cuatro scripts locales; conserva jobs de MB-04 |
| `.gitignore` | Excluye `.local/` y `artifacts/mb-05/`; secretos, objetos y respaldos fuera de Git |
| `docs/componente-b/PLAN_MAESTRO_OBSERVATORIO_EPN.md` | Únicamente ajuste local de almacenamiento y criterio MB-05 autorizado |

No se modificaron Docker Compose original, sus volúmenes ni el inicializador PostgreSQL compartido. Las migraciones ejecutadas son las existentes del proyecto, sobre las bases nuevas MB-05: no se crean esquemas/control de MB-06.

## Diagnóstico y PostgreSQL real

La base `observatorio-local-db-1` estaba detenida (`Exited 255`). Se arrancó el contenedor existente sin recrearlo ni cambiar su volumen `observatorio-local_datos_postgres`.

En una transacción `BEGIN READ ONLY` se comprobó PostgreSQL **16.16**, **14.029 empresas** y **118.803 cifras**. Tras las pruebas/reinicio del proyecto aislado se repitieron los conteos originales: sin cambios. No se hicieron cargas ni migraciones sobre la base original. Arrancar el servicio puede actualizar archivos internos de PostgreSQL; no se afirma identidad byte a byte del directorio de datos tras un arranque.

El entorno aislado usa el volumen nuevo `observatorio-mb05_pgdata`. Las cinco pruebas PostgreSQL antes omitidas pasaron primero por separado y después dentro de la suite completa. La base de tests conserva solo esquema y pruebas transaccionales con rollback; la base API conserva los seeds existentes (14.029 empresas, 118.803 cifras y 57 fichas), sin alterar la cohorte. Repetir el helper no duplica la carga seed.

### API y permisos

La API del contenedor aislado fue comprobada con HTTP real en `127.0.0.1:58015`:

- Listado: HTTP 200, total 14.029.
- Detalle de una empresa obtenida del listado: HTTP 200, 14 ejercicios y procedencia por año.
- Conteo HTTP coincide con SQL de `public.v_empresa`.
- Conexión `rol_api`: SELECT sobre vista permitido, INSERT sobre `public.empresa` no permitido.
- DB y API muestran healthcheck `healthy` después del reinicio controlado.

Esto es una comprobación contra PostgreSQL real, independiente de las pruebas API que simulan repositorios.

## Almacenamiento e integridad

Raíz efectiva en el host:

```text
/home/miguel/Documents/EPN/Tesis/observatorio-epn/.local/mb05/storage
```

Áreas: `bronze`, `silver`, `quarantine`, `exports`, `documents` y `artifacts`. `documents` admite documentos/logos mediante claves por producto/hash; no implica derechos de redistribución. Todas son privadas en disco: raíz 0700, archivos temporales/objetos 0600. Ninguna se sirve automáticamente por HTTP. `exports` es una categoría lógica de distribuciones autorizadas, no una carpeta pública abierta.

`LocalStore.put()` exige SHA256 esperado, escribe por streaming en temporal del mismo filesystem, verifica cuerpo, fsync y publica por hardlink sin reemplazo. Un destino existente con el mismo hash conserva el objeto y retorna su identidad; otro contenido produce error. Las claves no admiten rutas absolutas, traversal, componentes vacíos, backslash ni enlaces. La raíz debe estar bajo control del usuario del servicio; no se promete aislamiento contra un proceso malicioso con el mismo UID ni contra administrador/Docker daemon. No se considera un almacenamiento WORM legal.

`exports` requiere `Contract.require_publication()` de MB-03. El contrato real financiero sigue pendiente de reutilización: el ensayo confirmó rechazo de exportación y ausencia de publicación. Las restauraciones de exports también exigen un contrato autorizado aportado por el llamador; el manifiesto no concede permisos por sí solo. No se modificó el comportamiento de publicación de la API legada ni se expusieron balances detallados pendientes.

La interfaz contiene `put/open/stat` y metadata de objeto, sin rutas del proveedor. El módulo de respaldo consume `ObjectStore`, no `LocalStore.root`. Un adaptador S3 futuro deberá satisfacer streaming, integridad, create-if-absent e idempotencia; no podrá simular sobrescritura segura con un HEAD+PUT no atómico. No se escribió adaptador S3 ni se conectaron automáticamente todos los pipelines legacy al storage nuevo.

## Persistencia y reinicio

Se ejecutó la herramienta storage en dos contenedores nuevos antes/después de reiniciar exclusivamente DB y API de MB-05. La muestra conservó contenido, tamaño y SHA256, con una única clave:

```text
bronze/mb05/v1/sample.txt
36 bytes
ac24ba1680f0935fa799bbe51169098076757ad28b2258e9f2641da832cc678a
```

El volumen PostgreSQL conservó datos; el smoke HTTP/SQL posterior pasó. Se comprobó reinicio de servicios y recreación de la herramienta, no reinicio del host ni simulación de pérdida de disco.

## Respaldo Drive y restauración comprobada

Se utilizó la carpeta de recuperación MB-01, sin mover ni reemplazar archivos previos. Muestra nueva: objeto sintético Bronze y contrato serializado MB-03; no incluye contraseñas, URLs de descarga firmadas ni datos empresariales completos.

[MB05_muestra_persistencia_v1.zip en Drive](https://drive.google.com/file/d/16ery3PWwcKc4lhf9-kMRySZYMnEz5IUI/view?usp=drivesdk)

- Tamaño: **1.720 bytes**.
- SHA256: `033506dcb8ac0c280bc7f6b964356dad22a1f55f0a203ddaf25946565977f80b`.
- Se subió, volvió a descargar y verificó por SHA256.
- Dos objetos restaurados en `.local/mb05/restore-drive`; una restauración local anterior se repitió sin duplicar objetos.
- El backend verifica cada cuerpo contra el manifiesto; ZIP alterado y conflicto con originales se rechazan mediante pruebas.

El ZIP no se extrae al filesystem mediante nombres arbitrarios. La restauración es incremental, no una transacción distribuida: si falla un objeto posterior, los anteriores ya verificados permanecen y la operación puede repetirse. El presupuesto por defecto es 100 MiB y debe aumentarse explícitamente para respaldos grandes tras verificar espacio y manifiesto; no es un recorte de los datasets del observatorio.

### Estrategia operativa

1. Mantener objetos originales inmutables, contratos, hashes y metadata de captura en disco persistente; conservar respaldos MB-01 como evidencia histórica, sin presentar las dos revisiones distintas como originales.
2. Crear snapshots por lote/release de objetos mediante `backup`, con manifiesto y hash externo del ZIP. Para el volumen DB, planificar `pg_dump` consistente y respaldo de configuración no secreta; un ZIP de objetos no reemplaza el backup PostgreSQL.
3. Subir archivos con nombre nuevo a la carpeta privada de Drive y conservar ID, tamaño/hash y recibo; verificar una descarga. Nunca incluir `.env`, tokens o el directorio `.local` completo sin selección/revisión.
4. Restaurar muestras en una raíz/DB independiente, verificar hashes y documentar resultado antes de considerar confiable un respaldo. No borrar originales ni respaldos anteriores automáticamente.
5. Proponer snapshot tras cambios de datos y revisión periódica; no se programó una automatización ni se afirmó un RPO/RTO. Backup/restore completo de PostgreSQL, pérdida total y RPO/RTO siguen en MB-48.

## Reproducción y versiones

```sh
python3 infra/scripts/prepare_mb05.py
docker compose --env-file .local/mb05/.env -f infra/compose/mb05.yml up -d db
etl/.venv/bin/python infra/scripts/check_mb05_db.py
docker compose --env-file .local/mb05/.env -f infra/compose/mb05.yml up -d api
api/.venv/bin/python infra/scripts/check_mb05_api.py
docker compose --env-file .local/mb05/.env -f infra/compose/mb05.yml run --rm storage /app/check_mb05_storage.py
```

El helper DB apunta exclusivamente al puerto 55435 y nombres MB-05, no a la base original. Ejecutar esas órdenes requiere Docker y autorización de acceso al daemon. No ejecutar `down -v` ni recrear el volumen original.

Versiones observadas: PostgreSQL 16.16, Docker Compose v5.7.1. Se fijaron identificadores inmutables ya presentes localmente:

- PostgreSQL: `pgvector/pgvector@sha256:484e838076e04939d27d3e176e91c86eea96236126023be8d3059761122e579f`.
- API: `sha256:47a09518cd86ace0fe64b96ef50a0c80aceeec2b546ba8a75b4b7743d195e88a`.
- Herramienta ETL: `sha256:89ea667eb2fa54c8d4e46da39eeaec4d35f1e4359f4bc18ef8c40ea345f9698b`.

API/ETL son imágenes locales existentes, no referencias descargables de un registro público: otro equipo necesitará conservarlas mediante `docker save/load` o construir/fijar imágenes nuevas de manera controlada. No se afirma rebuild idéntico de Dockerfiles previos con bases flotantes. La herramienta monta el código ETL actual en solo lectura; reproducir una ejecución requiere conservar también código y locks. No se cambiaron dependencias ni se instalaron herramientas nuevas.

## Pruebas y aceptación

`infra/scripts/check_mb05_db.py` ejecuta la suite ETL completa con la conexión exclusiva de tests. Se ejecutaron también diez pruebas API, Ruff y formato ETL/API/scripts, validación YAML del Compose, configuración resuelta `docker compose ... config --quiet` y `git diff --check`.

| Criterio | Evidencia / estado |
| --- | --- |
| PostgreSQL y API reales | SQL original read-only, API HTTP/SQL aislada y healthchecks comprobados |
| Integración y regresiones | Suite ETL completa contra DB aislada; incluye las cinco pruebas antes omitidas; API pasa |
| Fuera de /tmp | Bind bajo `.local/mb05/storage`, volumen Docker nuevo y restauraciones persistentes |
| Escritura/lectura/SHA256 | Comprobadas en pruebas, en contenedores y en readback Drive |
| Reinicio | DB/API reiniciadas; contenido y consultas persisten; herramienta recreada |
| Idempotencia y originales | Clave repetida no duplica; conflicto no reemplaza; escritores concurrentes probados |
| Privados/autorizados | Raíz privada y sin mount API; gate de exports y restauración autorizado obligatorio |
| Muestra respaldada | ZIP Drive descargado y dos objetos restaurados con hash correcto |
| Interfaz S3 futura | Protocol reutilizable implementado; compatibilidad/pruebas S3 **diferidas** |

Resultados finales: **272 pruebas ETL exitosas, sin omisiones** (incluidas las cinco PostgreSQL y 16 nuevas de storage); **diez pruebas API exitosas**. Ruff y formato pasan sobre 70 archivos Python. Persiste una advertencia de deprecación anterior en API. No se atribuye ejecución remota de GitHub Actions. No se crearon migraciones nuevas ni esquemas MB-06.

[Evidencia sanitizada de infraestructura, persistencia y Drive](evidencias/VERIFICACION_LOCAL.json).

## Límites y preparación MB-06

El entorno queda local y sin TLS externo, sin backup automático, sin restauración completa de PostgreSQL y sin SLA/RPO/RTO medido. No está certificado para producción. Persiste la advertencia previa Starlette/TestClient-httpx. Las imágenes locales y permisos son un baseline de desarrollo, no un despliegue institucional aprobado.

MB-06 podrá persistir fuente/edición/recurso/ejecución usando los contratos MB-03 y referencias de objeto, con ownership Alembic y roles probados. No deberá duplicar cuentas ni convertir un cursor extraído en publicación aceptada. La base aislada de tests se mantiene separada de la base de demostración y del volumen original. Las solicitudes externas siguen independientes.

Sin commits, pushes, AWS, despliegue externo ni pérdida/eliminación de originales. La base original se dejó activa; el proyecto aislado DB/API permanece saludable y se puede detener sin borrar sus volúmenes. **Se detiene MB-05; no se inicia MB-06.**
