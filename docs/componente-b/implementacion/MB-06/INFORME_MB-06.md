# MB-06 — Control, persistencia y trazabilidad de datos

**Estado al cierre 08-12-2026 — §22:** Alembic `0027_airflow_layout` es head; PostgreSQL tiene public30/airflow60. Conteos e integridad posteriores fueron confirmados en el cierre. La instalación vacía integral sigue pendiente. [Estado central](../../PLAN_MAESTRO_OBSERVATORIO_EPN.md).

**Continuación 08-12-2026 — consolidación 0022–0026.** Objetivo90 aprobado. 0024 archiva solo fixtures acreditados con bandera específica; 0026 conserva cifras_anuales física también en instalación vacía. Pendiente ejecución manual.
Detalle, comandos y evidencia: [plan maestro §21](../../PLAN_MAESTRO_OBSERVATORIO_EPN.md#21-modelo-de-90-tablas-aprobado--implementación-incremental-08-12-2026).
El cuerpo anterior conserva su fecha y alcance histórico.

> Continuidad 07-12-2026: 0018 y 0019 aplicadas; public unificado, catálogo/FK CIIU e inventario de conservación acreditados. Estado vigente en [§20 del plan maestro](../../PLAN_MAESTRO_OBSERVATORIO_EPN.md). El resto conserva la entrega histórica.

Estado: **implementada y verificada localmente con PostgreSQL real**, exclusivamente en el cluster aislado MB-05. No se migró la base original. No se inició MB-07 ni se instalaron Airflow, dbt, Polars, CKAN, AWS o S3.

## Cambios y alcance

| Archivo | Implementación |
| --- | --- |
| `etl/migrations/versions/0003_control.py` y `etl/migrations/sql/0003_control.sql` | Migración aditiva: esquema control, nueve tablas iniciales, restricciones, índices, triggers y permisos |
| `etl/migrations/versions/0004_control_history.py` y `etl/migrations/sql/0004_control_history.sql` | Décima tabla de historial append-only de watermarks, snapshot del estado actual al actualizar desde 0003, auditoría automática y endurecimiento de cuarentena |
| `etl/src/etl/control/service.py`, `__init__.py` | Registro verificable de fuente/dataset/edición/recurso/manifiesto, intentos idempotentes, calidad, cuarentena, finalización y avance de watermarks |
| `etl/tests/test_control.py` | 16 casos PostgreSQL de registro/historial, integridad física, ediciones distintas, fallo/rechazo, éxito, gate SQL, FK/hash, rollback, concurrencia, permisos, atomicidad de aceptación, cuarentena e historial |
| `infra/postgres/init/01-esquemas.sh` | Provisiona grupo técnico NOLOGIN `rol_control` y capacidad CREATE de esquema para el propietario de migraciones en bases nuevas; no se ejecutó en la original |
| `infra/scripts/check_mb05_db.py` | Prepara ese grupo en el cluster aislado ya existente, concede CREATE de esquema al migrador en ambas DBs aisladas y mantiene pruebas/seed separados |
| `infra/scripts/check_mb06.py` | Ensayo de upgrade/downgrade de las dos revisiones en DB exclusiva `observatorio_mb06_migration_test` del mismo cluster aislado; verifica conservación de fila sintética en public |
| `infra/scripts/trace_mb06_scvs.py` | Caso real privado y repetible: verifica manifiesto/hash, almacena Bronze inmutable y registra validación/extracción/aceptación sin publicación |
| `.github/workflows/etl.yml` | Añade tests control al job PostgreSQL e incluye scripts nuevos en lint/formato; sin atribuir ejecución remota de CI |

El DDL está congelado en revisiones Alembic, separado de los modelos analíticos futuros. No se duplicaron CUENTAS, catálogos CIIU ni contratos: se consumen MB-03 y el lector financiero existente. El esquema `public` de producto conserva tablas/vistas y datos; dbt no administra control.

## Esquema real y relaciones

```mermaid
erDiagram
    source ||--o{ dataset : contiene
    dataset ||--o{ edition : versiona
    edition ||--o{ manifest : registra
    resource ||--o{ manifest : referencia
    manifest ||--o{ execution : entrada
    dataset ||--o{ execution : pertenece
    execution ||--o{ quality_result : evalua
    execution ||--o{ quarantine : rechaza
    resource ||--o{ quarantine : conserva
    dataset ||--o{ watermark : progreso_actual
    execution ||--o{ watermark : justifica
    dataset ||--o{ watermark_history : historial
    execution ||--o{ watermark_history : evidencia
```

| Tabla | Clave e identidad | Metadata y restricciones principales |
| --- | --- | --- |
| `source` | PK textual de fuente | Institución, país EC, fecha; inmutable |
| `dataset` | PK textual, FK source | Granularidad y población; identidad inmutable |
| `edition` | UUID, UNIQUE(dataset,edition_key) | Contrato completo JSONB/versionado, periodo, fecha; publicación fijada a `not_published`; contrato de edición inmutable |
| `resource` | UUID, UNIQUE(area,object_key) | Ubicación lógica, SHA256 y bytes; clave portable, hash hexadecimal, bytes no negativos e identidad inmutable |
| `manifest` | PK compuesta edition/resource | Vincula edición con objeto, referencia/URL/fechas de procedencia JSONB; evita duplicar el objeto por edición |
| `execution` | UUID, UNIQUE(dataset,external_key) | FK compuesta a manifest y edition/dataset, estado, inicio/fin, conteos y motivo; mismo intento recupera ID, retry nuevo conserva historial |
| `quality_result` | Identity bigint, UNIQUE(execution,rule) | pass/warn/fail, detalles y fecha; append-only y solo inserción mientras execution está running |
| `quarantine` | UUID, UNIQUE(execution,resource,reason) | Objeto en área quarantine, motivo, conteo positivo; evidencia agregada por objeto/motivo, sin copiar datos empresariales a control |
| `watermark` | PK(dataset,stage) | Extracción/aceptación independientes, posición técnica bigint monotónica, cursor JSON, ejecución y fecha |
| `watermark_history` | Identity bigint, UNIQUE(dataset,stage,position) | Historial automático append-only; el rol técnico no puede insertarlo manualmente |

Los índices explícitos cubren ejecución por edición/estado e inicio, búsqueda inversa de recurso en manifiestos y cuarentena por ejecución. PK, UNIQUE y FK complementan el modelo. No se implementa un catálogo contable nuevo ni se afirma homologación estadística por registrar una fuente.

## Estados, calidad e idempotencia

- `running` es el único estado inicial. `succeeded`, `failed` y `rejected` son terminales; fin obligatorio, sin cambio de identidad ni modificación ordinaria posterior.
- Éxito requiere al menos un resultado de calidad y ningún `fail`; los avisos no bloquean, conforme al criterio de MB-04. Exige `extracted_count = accepted_count + quarantined_count`.
- Fallo/rechazo exige motivo no vacío y accepted_count cero. Los conteos son bigint no negativos; aceptación/cuarentena no superan extracción. La cuarentena terminal concilia su conteo con los objetos registrados.
- Las restricciones/triggers impiden éxito inválido incluso por SQL directo. No se modificó el gate CLI MB-04 ni se ejecutó una carga de producto: se aplicó la misma política de bloqueo a la aceptación de control usando validadores existentes.
- Calidad/cuarentena bloquean la fila de ejecución al insertar para impedir carreras con la finalización. Una vez terminal no se agregan resultados tardíos.
- Registrar el mismo contrato/objeto recupera IDs. Un contrato diferente bajo la misma clave de edición es conflicto: una edición nueva conserva otra identidad. Recursos se deduplican por ubicación; la misma ubicación no puede cambiar de hash/bytes.
- `start` recupera la ejecución de una misma external_key y verifica su entrada; otra clave representa otro intento. `finish` repetido con el mismo resultado es idempotente; un resultado distinto para ejecución terminal se rechaza. Un retry fallido no sobrescribe el anterior.
- El llamador controla commit/rollback; no hay commits ocultos. `finish` usa savepoint para que estado final y avance de aceptación sean atómicos. Si falla el watermark, vuelve al estado previo y el llamador puede reintentar.

### Extracción, aceptación y publicación

Extracción registra progreso técnico, incluso si después falla la calidad. Aceptación solo puede avanzar con una ejecución exitosa. Un watermark no retrocede; cambiar cursor/ejecución de una posición ya consolidada se rechaza por SQL. El servicio conserva la posición máxima ante avances fuera de orden concurrentes y guarda historial de los avances efectivos.

La posición es un ordinal técnico definido por el pipeline, no se interpreta automáticamente como año económico, fecha ni orden lexicográfico de una edición. El cursor JSON conserva el significado específico de cada fuente. MB-07/12 deberán definir esa progresión por dataset.

**Aceptación privada no equivale a publicación.** `edition.publication_state` solo permite `not_published`. El servicio rechaza stage publication y no tiene mecanismo de promoción pública, releases, outbox ni incremento de watermark publicado. Habilitar publicación efectiva requerirá una migración y las verificaciones de las historias posteriores. El contrato financiero continúa con reutilización pendiente.

El historial automático de watermarks comienza en 0004; al actualizar desde 0003 conserva el estado actual como punto inicial, sin inventar posiciones anteriores que aquella revisión no almacenó. El caso real final se registró después de aplicar ambas revisiones.

## Roles y permisos

- `rol_datos` sigue siendo el propietario/migrador. Requiere CREATE en la base para crear el esquema. Es un rol privilegiado de administración, no una garantía de aislamiento frente al propietario.
- `rol_control` es un grupo NOLOGIN para ejecución de servicios: USAGE del esquema; SELECT/INSERT de metadata/evidencias; UPDATE limitado a columnas de finalización y watermarks. No puede crear tablas, borrar recursos, actualizar su identidad ni insertar historial directamente. Las pruebas y el caso real usan `SET LOCAL ROLE rol_control`, sin nuevas contraseñas.
- La auditoría automática de watermark usa una función SECURITY DEFINER pequeña, de propietario controlado, con search_path fijado a pg_catalog y referencias calificadas; el cliente no escribe libremente el historial.
- `rol_api` y PUBLIC no reciben acceso al esquema control. FastAPI sigue leyendo las vistas public, sin exponer rutas privadas, contratos internos o permisos de escritura.
- No se cambian permisos de `asistente` ni se implementa trabajo de A.

El grupo se crea por el administrador en el bootstrap/ensayo aislado, no mediante una migración que requiera CREATEROLE. Para otro entorno, el DBA deberá provisionar el grupo y los permisos del migrador antes de Alembic. Un login de worker dedicado con membresía mínima es una decisión operativa posterior; no se expuso credencial nueva.

## Migraciones y pruebas reales

Se utilizó únicamente el cluster Docker aislado del puerto 55435:

| Base | Uso |
| --- | --- |
| `observatorio_mb05_tests` | Suite con fixtures y transacciones; registros sintéticos de concurrencia/recuperación son privados e identificables como scvs.test.* |
| `observatorio_mb05` | API de demostración existente y caso real de control privado |
| `observatorio_mb06_migration_test` | Ensayo dedicado de downgrade/upgrade; no contiene datos de la cohorte original |

El ensayo ejecutó upgrade head, downgrade 0003, upgrade head, downgrade 0002 y upgrade head. Se comprobó desaparición del esquema control al bajar a 0002, conservación del conteo public con una fila sintética y reconstrucción correcta al subir. Los downgrades eliminan exclusivamente objetos introducidos por estas revisiones y se ensayaron solo en la DB de prueba; **no son operaciones autorizadas sobre datos reales**. Las revisiones no eliminan ni recrean volúmenes.

Durante las pruebas se detectaron siete fallas por acceso a NEW.resource_id en el trigger compartido de calidad/cuarentena. Se corrigió mediante ramas separadas antes de consultar el campo. La revisión de historial se volvió a ensayar en la DB de fixtures, preservando registros base de control/public; no se ocultó el fallo ni se aplicó a la original.

Comandos principales:

```sh
etl/.venv/bin/python infra/scripts/check_mb05_db.py
etl/.venv/bin/python infra/scripts/check_mb06.py
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=etl/src etl/.venv/bin/python infra/scripts/trace_mb06_scvs.py
api/.venv/bin/python infra/scripts/check_mb05_api.py
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=api/src timeout 35s api/.venv/bin/python -m pytest api/tests -p no:cacheprovider -q
etl/.venv/bin/ruff check etl api infra/scripts/prepare_mb05.py infra/scripts/check_mb05_db.py infra/scripts/check_mb05_api.py infra/scripts/check_mb05_storage.py infra/scripts/check_mb06.py infra/scripts/trace_mb06_scvs.py --no-cache
```

Resultados: **288 pruebas ETL exitosas, sin omisiones**: incluye las cinco PostgreSQL previas y 16 pruebas nuevas de control. **Diez pruebas API exitosas**. Ruff y formato aprobaron 77 archivos Python; bash -n del inicializador y git diff --check pasaron. Hay una advertencia Starlette/TestClient-httpx preexistente. El workflow PostgreSQL ahora incluye control; no se declara ejecución remota de Actions.

Las pruebas verificaron por SQL real permisos/FK/hash/terminalidad, rechazo de área incorrecta de cuarentena, ausencia de calidad o fail bloqueando éxito, fallo/rechazo sin aceptación, avance de extracción independiente, rollback con recuperación, edición nueva, recurso inmutable, dos escritores concurrentes y aceptación monotónica, historial y savepoint ante fallo de finalización. No dependen de fuentes externas.

## Caso SCVS real privado

El objeto original de MB-03 se copió por streaming a LocalStore en Bronze privado; se cotejaron manifiesto, contrato y SHA256 antes de registrar. Objeto de **256.301.139 bytes**, hash:

```text
e41c6fe3fd12449ae3bba0395f5396b241562ef59b0323e58460564731bf4ac5
```

Se conservaron dos intentos privados sobre la misma edición/recurso: el primero contrastó el Silver existente; el segundo (`mb06-scvs-2025-private-v2`) leyó directamente el original con el lector financiero existente y validó mediante MB-03/Pandera. No se ejecutó la etapa financiera que escribe Silver ni se implementó Polars.

El segundo intento aceptó **154.904 filas**, cero cuarentena; cubre las **14.029 empresas de la cohorte** y preserva piloto **500**. Es la aceptación del archivo amplio SCVS, no incorporación de todas sus empresas a la cohorte. La repetición recuperó exactamente los mismos IDs, sin duplicar objeto, manifiesto o ejecución terminal.

Snapshot SQL de la DB de demostración:

| Objeto | Filas |
| --- | --- |
| source / dataset / edition / resource / manifest | Una por cada tabla |
| execution / quality_result | Dos por cada tabla |
| watermark | Dos: extracción y aceptación, posición 2 |
| watermark_history | Cuatro avances efectivos, conservando posición 1 y 2 de ambas etapas |
| quarantine | Cero en el caso real; rama rechazada probada con fixtures |

[Evidencia del caso privado](evidencias/SCVS_PRIVADO.json) y [snapshot SQL](evidencias/SQL_REAL.json). Contienen IDs, conteos, hash y permisos, no contraseñas ni contenido empresarial completo.

API real posterior: listado HTTP 200 con 14.029 empresas; detalle HTTP 200 con 14 ejercicios y procedencia; rol API puede leer vista y no insertar empresa. La base original del puerto 5432 se consultó exclusivamente READ ONLY al final: **14.029 empresas, 118.803 cifras y ausencia de esquema control**. No se migró ni cargó esa base.

## Criterios de aceptación y límites

| Criterio | Resultado |
| --- | --- |
| Upgrade/downgrade aislado | Comprobado para ambas revisiones; public conservado en DB de ensayo |
| Relaciones/restricciones/permisos SQL | Comprobados con roles y errores esperados |
| Fuente/edición/recurso/ejecución reproducibles | Caso real registrado y repetido; mismos IDs |
| Integridad física | Contrato/manifiesto/hash de objeto real cotejados; conflicto de hash rechazado en tests |
| Idempotencia/historial | Claves únicas, evidencia inmutable, intentos diferenciados y watermark_history |
| Edición nueva independiente | Fixture con contenido/hash diferente preserva ambas identidades |
| Fallo/rechazo sin aceptación | Servicio y trigger SQL lo impiden; extracción independiente |
| Calidad/cuarentena | Resultado y motivo persistidos; counts y área verificados |
| Concurrencia/rollback/recuperación | Pruebas reales con conexiones y threads; savepoint de finalización |
| API/cohorte compatibles | HTTP/SQL real, pruebas API, cohorte intacta; original sin control |

No existe atomicidad distribuida entre filesystem y PostgreSQL: si falla una transacción después de escribir Bronze, el objeto inmutable puede quedar sin referencia y se recupera registrándolo de nuevo por su hash; no se elimina automáticamente. El llamador debe propagar errores y hacer rollback de su transacción. No hay GC de objetos, programación de ejecuciones ni recuperación automática de un worker muerto; estos pueden reanudar la misma clave o abrir un intento nuevo según política futura.

La calidad registrada es evidencia aportada por un validador: no prueba por sí sola autenticidad jurídica, corrección estadística ni permiso de reutilización. No se miden RPO/RTO ni se añade backup completo de PostgreSQL en esta historia. Los respaldos siguen la estrategia MB-05; el nuevo registro privado no se anunció como respaldado remotamente.

## Preparación MB-07

MB-07 dispone de contratos, ObjectStore, registro de recursos/ediciones, ejecuciones, resultados y gate SQL. Podrá normalizar mediante Polars/Pandera y registrar derivados con contratos propios, reconciliando filas aceptadas/cuarentena; debe definir posiciones/cursor y conservar separación entre población del archivo y cohorte.

Alembic mantiene control; dbt administrará después analytics. No crear una tabla analítica dentro de control ni reutilizar un watermark de extracción para afirmar publicación. H04 histórico y homologación completa siguen con sus límites MB-03. Sin commits, pushes, servicios nuevos ni despliegue externo. **MB-06 termina aquí; MB-07 no iniciada.**


### Continuidad 08-12-2026 — modelo consolidado aprobado

0020 crea proyecciones paralelas; 0021 exige aprobación manual, tipos y equivalencia dentro de una transacción antes de dos DROP RESTRICT. No aplicadas: PostgreSQL sigue en 0019. Fixture Gold en pg_temp pasó de 21 tablas a 19 y dos vistas con rollback; no acredita todavía una instalación completa de 29 tablas.

Estado central y evidencia reproducible: §21 del plan maestro y clave
`storage_refactor_20261208` en la evidencia MB-20 existente.
