# MB-09 — Releases, versionado y publicación controlada

**Estado al cierre 08-12-2026 — §22:** `authored-fixtures-v1` aplicada a51 releases/315 distribuciones; 12 filas Serving conservadas en evidencia, cero archivados activos o anunciados. Gold y contratos permanecen conservados. [Estado central](../../PLAN_MAESTRO_OBSERVATORIO_EPN.md).

**Corte previo a la ejecución manual — 08-12-2026.** El texto cronológico
anterior registra pruebas y aprobación pendiente en ese momento; queda superado
por el cierre operativo de §22. No reconstruir ni activar fixtures archivados.

> Continuidad 07-12-2026: 51 sintéticos preservados con mismo hash y FK, sin retiro; sus tablas se trasladaron sin DML a public. Estado vigente en [§20 del plan maestro](../../PLAN_MAESTRO_OBSERVATORIO_EPN.md). El resto conserva la entrega histórica.

**Estado: implementado y comprobado localmente.** Ejecución del 30-11-2026, zona America/Guayaquil; algunos artefactos tienen fecha UTC 01-12. Se conservó el trabajo MB-01–MB-08 y no se inició MB-10.

Se construyeron releases financieros privados e inmutables desde un snapshot explícito, con distribuciones CSV/Parquet, procedencia, calidad, promoción transaccional, eventos outbox y rollback. **SCVS continúa sin autorización pública:** cero punteros públicos y cero distribuciones públicas en la base del producto. Las promociones públicas comprobadas contienen exclusivamente fixtures propios en la base de pruebas.

## Estado inicial comprobado

SQL y LocalStore confirmaron dos snapshots aceptados de **154.904 filas cada uno**, con 14.029 empresas de cohorte, piloto de 500, 25 cuentas y cuatro indicadores. El snapshot seleccionado fue:

```text
resource_id: 4a2eed93-5c9e-4168-bd43-e6edae5a7fe4
SHA256: e9a1711e7ed1a8dee13df61f7c95baad06a09b1d9d2a86b8b398813912bf9ea4
```

La otra versión `94d14ac8-6bab-49de-9093-178eff575a45`, SHA256 `3034adfe3f37940d41a63d7fe64ac42b6c60d9bf3caa26f740ed2e659022b52f`, permanece conservada. No se sumaron sus filas a las del snapshot seleccionado. Los resultados previos eran 305 pruebas ETL y diez API; MB-09 amplió ETL a 320.

## Archivos y responsabilidades

| Archivo/directorio | Cambio implementado |
|---|---|
| `etl/migrations/versions/0006_releases.py`, `etl/migrations/sql/0006_releases.sql` | Esquema publication y siete tablas; restricciones, índices, triggers y permisos |
| `etl/src/etl/releases/build.py` | Comprobación directa de artefactos, completitud, código, marcas de invocación, hashes de relaciones e inputs; atestación inmutable |
| `etl/src/etl/releases/service.py` | Release privado, selección de snapshot, conciliación, distribuciones, promoción CAS, rollback, contrato de lectura y recuperación por inventario |
| `etl/src/etl/releases/backup.py` | Bundle privado con manifiesto, hash externo y restauración verificada en LocalStore |
| `etl/src/etl/storage/local.py` | Inventario por prefijo, sin seguir enlaces ni eliminar objetos; interfaz preparada para otros backends |
| `analytics/dbt_project.yml` | Post-hook que marca cada relación con su `invocation_id` |
| `etl/tests/test_releases.py` | Quince casos nuevos, incluidos parametrizados, con fixtures propios y PostgreSQL real aislado |
| `infra/scripts/run_mb09.py`, `infra/scripts/verify_mb09.py` | Builds reales, sellado, releases, promociones, rollback y evidencias reproducibles |
| `infra/scripts/check_mb05_db.py`, `infra/postgres/init/01-esquemas.sh` | Grupo técnico NOLOGIN `rol_release`, preparado en el cluster aislado y en inicializaciones futuras |
| `.github/workflows/etl.yml` | Incorporación de tests releases al job PostgreSQL y lint de scripts MB-09 |

No se añadieron dependencias. Se conservaron Python 3.12, dbt Core 1.12.7/dbt-postgres 1.11.0 y sus locks. Alembic administra publication; dbt sigue siendo propietario de sus modelos. No se modificaron contratos compartidos ni ADR. El diff contra Git HEAD incluye avances anteriores sin commit y no debe atribuirse entero a MB-09.

## Modelo de datos real

```mermaid
erDiagram
    product ||--o{ release : versiona
    build ||--o{ release : sustenta
    release ||--|{ release_input : selecciona
    release ||--|{ distribution : congela
    release ||--o{ active : activa
    release ||--o{ event : notifica
    resource ||--o{ distribution : conserva
    resource ||--o{ release_input : origen
    edition ||--o{ release_input : identifica
    execution ||--o{ release_input : acepta
```

| Tabla `publication.*` | Identidad y comportamiento |
|---|---|
| `product` | ID estable y definición inmutable: tipo, periodo y población |
| `build` | UUID de invocación dbt; tipo dbt/synthetic y sello JSON inmutable |
| `release` | UUID determinista e identidad SHA256 única; producto/periodo/población/build/manifiesto |
| `release_input` | Release/slot; FK a recurso, edición, ejecución y manifiesto de control; contrato conservado |
| `distribution` | Release/formato/audiencia; FK a recurso de control con hash y ubicación lógica |
| `active` | PK producto/periodo/población/canal; FK al release de ese mismo ámbito y generación creciente |
| `event` | Evento append-only con versión anterior/nueva, generación, acción, actor, motivo y payload de consumo |

Triggers bloquean UPDATE/DELETE en producto, build, release, inputs, distribuciones y eventos. Únicamente el puntero activo es mutable mediante el servicio. El trigger de `active` exige calidad aprobada; para el canal público comprueba además autorización de inputs y las cinco distribuciones en exports. Las restricciones SQL complementan la comprobación ejecutable `Contract.require_publication()`, que no fue desactivada.

El servicio técnico es un límite de confianza: `rol_release` puede registrar versiones y actualizar punteros, pero no actualizar releases congelados. API y dbt no reciben esos permisos. Un administrador PostgreSQL o el propietario del filesystem puede eludir controles de aplicación; no se afirma protección criptográfica frente a un administrador malicioso.

## Ciclo de vida y gate de calidad

1. El runner adquiere el lock de build, calcula la versión de código y ejecuta un **build dbt nuevo**. Verifica que el código no cambió durante la ejecución.
2. Se leen directamente `manifest.json` y `run_results.json`. Se exige misma invocación, ausencia de IDs duplicados y resultados de **todos** los modelos/tests habilitados; los tests deben estar `pass` y los modelos `success`.
3. El SQL normalizado del manifest se contrasta con el proyecto. Cada relación materializada debe tener la marca de la misma invocación, pertenecer a la base/esquema esperados y presentar el hash de contenido sellado. Se preservan artefactos con SHA256 dentro de LocalStore y se registra el sello SQL inmutable.
4. Antes de congelar se repite la comprobación de código, artefactos, resultados materializados e integridad de inputs. Un booleano histórico `quality_eligible=true` no sustituye estas comprobaciones.
5. Se selecciona **un solo `resource_id`** y se concilian claves, categorías, piloto, cuentas/estados y cuatro indicadores contra su Silver aceptado. Se generan objetos privados antes de registrar release y distribuciones en una transacción SQL.
6. La promoción verifica los objetos congelados y sus manifiestos. Para promoción pública verifica primero los contratos de todos los inputs. Solo después puede escribir exports y actualizar puntero/evento.

El sello registra SHA256 del código relevante, incluidos cambios sin commit, configuración/lock dbt, versiones de contratos, inputs, ejecuciones y hashes de relaciones y artefactos. Un Git HEAD aislado no identificaría este workspace sin commits.

Los hashes de tablas se calculan sobre filas JSON de PostgreSQL ordenadas por clave; NUMERIC no pasa por float. La congelación financiera ocurre en una transacción REPEATABLE READ. Se usan locks SQL de lectura para impedir reemplazos DDL durante la comprobación y un advisory lock cooperativo para serializar builds y congelaciones. No se adjudica al build dbt atomicidad conjunta de todos sus modelos: esa coherencia se verifica antes del release.

La semántica de “desactualizado” es deliberada: un build cuyas relaciones ya pertenecen a otra invocación no puede generar ahora otro release. Un **release previamente congelado y válido sí puede seguir activo o recibir rollback**, aunque las tablas dbt hayan cambiado. Se verifican sus propios objetos y evidencias inmutables.

Referencias técnicas: [artefactos e invocación dbt](https://docs.getdbt.com/reference/artifacts/dbt-artifacts) y [run_results](https://docs.getdbt.com/reference/artifacts/run-results-json). Las pruebas locales de esta entrega sustentan el comportamiento implementado.

## Releases reales y distribuciones

La demostración final produjo:

- Release A: `209cd002-718a-5ab8-b7aa-beeaf49d87a3`, build `6321fe93-40c4-438a-a58e-f69a8f292e5d`.
- Release B: `245c010e-f2f8-524c-8d26-16ae74690415`, build `4d739530-6b45-456c-9d1a-279d2c141d69`.
- Promoción privada A → B → **rollback a A**, con generaciones transaccionales verificadas.

También se conservó el release privado válido `889ba76c-e4f1-51a2-b89d-2571173660a8`, generado durante una ejecución anterior antes de que una verificación posterior detectara un cambio de código. No se activó ni se eliminó. SQL cuenta **tres releases privados conservados**; se comprobaron hashes y manifiestos de todos ellos. La prueba consecutiva final utiliza A y B.

Cada release contiene **14.029 empresas, 25 cuentas NUMERIC(38,6) y cuatro indicadores**, a partir de un archivo fuente de 154.904 filas. Conserva claves, estados de medida, moneda, ejecución, edición y hash Silver. El piloto sigue siendo 500 y las categorías TEC/G/C/M/K se conciliaron con el Silver; no se clasificó toda J como TEC.

Distribuciones por release: `csv`, `parquet`, `dictionary`, `methodology`, `manifest`. CSV usa UTF-8, decimal punto y `\N` para nulos. El diccionario declara tipos y representación física; la metodología especifica población, fórmulas, unidades, motivos de nulo y redondeo. Se comprobó el roundtrip **CSV ↔ Parquet de las 14.029 filas**, los 25 Decimal(38,6) y la presencia de los cuatro indicadores, sin conversiones a float.

El manifiesto incluye hashes y tamaños de los cuatro objetos de contenido. El hash del propio manifiesto se conserva fuera de él en `control.resource`/`publication.distribution`, evitando una autorreferencia imposible. Las rutas SCVS están únicamente bajo `artifacts/mb09/`, con los permisos privados de LocalStore, no en exports.

Fórmulas conservadas: liquidez = activo corriente/pasivo corriente; capital de trabajo = activo corriente − pasivo corriente; endeudamiento = pasivo/activo; margen neto = utilidad neta/ingresos ordinarios. Denominadores cero/ausentes producen nulo y motivo; no hay imputación de ceros ni historia financiera inventada.

## Promoción, concurrencia, outbox y recuperación

`promote()` recibe obligatoriamente canal, generación esperada, actor y motivo. Un advisory lock por ámbito y lectura `FOR UPDATE` implementan compare-and-swap: dos promociones con la misma generación no ganan ambas. Repetir la misma promoción con la generación vigente es un no-op. Rollback exige que el destino ya haya sido activo en ese mismo canal/ámbito y siga siendo íntegro y autorizado cuando corresponda.

**Puntero y evento se confirman en una sola transacción PostgreSQL.** `event.payload` versión 1.0.0 incluye producto, release, periodo, población, canal y generación; no incluye credenciales ni URLs firmadas. `consume_active()` devuelve una versión explícita y descriptores de distribuciones verificadas. Estos son contratos internos para futuros adaptadores FastAPI/CKAN; no se implementaron endpoints ni consumidores.

No hay transacción distribuida entre LocalStore, PostgreSQL o Drive. Una interrupción tras escribir archivos y antes del commit SQL puede dejar objetos sin referencia. Se comprobó:

- Corte SQL antes del commit: puntero anterior conservado; **cinco objetos exports sintéticos huérfanos** detectados; reintento reutilizó los mismos bytes y completó las referencias, quedando cero de esos huérfanos.
- Corte de escritura: puntero anterior conservado; reintento completó una versión válida. **Tres objetos privados de la operación fallida permanecen inventariados para revisión**, sin eliminación automática.
- Validación de objetos alterados: promoción rechazada y versión activa anterior conservada.

`reconcile_orphans()` es un inventario de solo lectura por prefijo; no publica, adopta arbitrariamente ni borra. La recuperación autorizada es reejecutar la operación con inputs/build válidos y revisar los objetos residuales. Un proceso terminado abruptamente también puede dejar temporales `.incoming-*`: el inventario no los elimina. No se declara garbage collection automático.

El outbox conserva eventos para entrega posterior. Las confirmaciones remotas, reintentos HTTP, claims, receipts por consumidor y reconciliación CKAN pertenecen a las integraciones posteriores. Un consumidor no debe usar un ID global máximo como garantía de orden de commits entre productos; necesitará confirmación por evento e idempotencia `(consumer,event_id)`.

## Respaldo y restauración comprobados

Se respaldó el Parquet real de A como muestra de un formato completo del release, con manifiesto de objetos y hash externo del ZIP. Se restauró primero en un LocalStore separado y se repitió la restauración de forma idempotente en pruebas.

Con la habilidad Google Drive se subió otra copia de esa muestra a la carpeta privada de respaldos ya existente, se verificó `shared=false`, se descargó y se restauró en un tercer LocalStore. **2.193.412 bytes y SHA256 `6eaf7346704f733674a74e31a032b0c5c76bb40626080153cfe1b14f1cf91b52` coincidentes.** El Parquet restaurado tiene SHA256 `1797fc1e82684be21a94313cf632be4c600525aa7d51a83cc277499e0e006de0`.

No se cambiaron permisos de Drive ni se crearon enlaces públicos. Los IDs sanitizados están en las evidencias; las URLs temporales de transporte no se incluyen en ellas. Esto prueba recuperación de una muestra, no un backup completo/PITR de PostgreSQL ni restauración de toda la plataforma.

## Criterios y resultados reales

| Comprobación | Resultado |
|---|---|
| Release privado y procedencia completa | Cumplido; A/B y versión previa conservados, inputs y artefactos enlazados |
| Snapshot único / cohorte / cuentas / indicadores | 14.029 / 25 / 4 por release; no mezcla de las dos versiones fuente |
| Reejecución | Mismo ID, sin duplicación de releases/distribuciones |
| Nuevo build | A permanece intacto después de construir B |
| Gate negativo/incompleto/inconsistente | Rechazados; también se rechazaron los artefactos del build negativo real MB-08 |
| Build desactualizado / resultados alterados | Rechazados; la alteración SQL de prueba se revirtió por completo |
| Concurrencia | Un ganador y un conflicto de generación en promociones sintéticas simultáneas |
| Fallos y rollback | Punteros preservados; rollback privado real y público sintético comprobados |
| Autorización SCVS | Promoción pública bloqueada; cero punteros/distribuciones públicos reales |
| Permisos | API sin USAGE/SELECT en publication; dbt sin INSERT; rol_release sin UPDATE de releases congelados |
| Recuperación y restauración | Huérfanos detectados, reintentos comprobados y muestra recuperada desde Drive con hash |
| ETL/PostgreSQL | **320 pruebas aprobadas, cero omitidas** |
| API/contrato | **10 aprobadas**, un aviso de deprecación Starlette/httpx preexistente |
| dbt | Dos builds finales sucesivos: **seis modelos y trece tests aprobados** por build |
| Ruff / formato | Correctos; **100 archivos** con formato válido |
| Migraciones | Upgrade/downgrade/upgrade en base exclusiva de ensayo; datos públicos de ensayo preservados |
| API real y base original | Listado/detalle HTTP 200; 14.029 empresas y 14 ejercicios; original conserva 118.803 cifras y no tiene control/staging/publication |

CI quedó actualizado, pero **GitHub Actions remoto no se ejecutó**: no hubo push. Los logs persistentes están en `.local/mb09/checks/`; los targets dbt privados aparecen en RELEASE_REAL.json.

## Evidencias y reproducción

- [RELEASE_REAL.json](evidencias/RELEASE_REAL.json): versiones, inputs, hashes, cuentas, distribuciones y conciliación CSV/Parquet.
- [PROMOCION_ROLLBACK.json](evidencias/PROMOCION_ROLLBACK.json): generaciones, concurrencia, fallos, recuperación y respaldo.
- [QUALITY_GATE.json](evidencias/QUALITY_GATE.json): positivos y rechazos observados.
- [REGRESION.json](evidencias/REGRESION.json): pruebas, permisos, conteos y protección de la original.
- [DRIVE_RESTAURACION.json](evidencias/DRIVE_RESTAURACION.json): transferencia privada y restauración por hash.

Desde la raíz, con MB-05/07/08 y sus credenciales/objetos locales presentes:

```bash
PYTHONDONTWRITEBYTECODE=1 etl/.venv/bin/python infra/scripts/check_mb05_db.py
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=etl/src etl/.venv/bin/python infra/scripts/run_mb09.py
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=etl/src etl/.venv/bin/python infra/scripts/verify_mb09.py
```

El primer helper prepara y migra exclusivamente bases aisladas; el segundo construye/sella/congela; el tercero ejecuta otro build y las pruebas reales/sintéticas. El transporte de Drive se realizó mediante el conector autenticado, sin incorporar credenciales ni URLs temporales a código o evidencias versionables. Las evidencias no contienen filas empresariales.

## Límites y preparación para MB-10

**Implementado y comprobado:** releases privados congelados, distribución tipada, gate de artefactos y datos, autorización separada, punteros/eventos transaccionales, concurrencia, rollback, recuperación y respaldo de muestra.

**Preparado:** estructura genérica producto/release/inputs/distribuciones y contratos internos de consumo/outbox para otros productos. El constructor financiero actual está especializado en SCVS 2025; un nuevo tipo de producto deberá aportar su selección, conciliación y política de calidad. No se implementaron conectores adicionales ni una publicación genérica sin validadores.

**Pendiente por alcance posterior:** consumidores FastAPI/CKAN, confirmaciones remotas del outbox, políticas operativas de retención, respaldo completo de la base, automatización y orquestación. La autorización de distribución SCVS sigue pendiente y no bloquea el uso privado ni las historias independientes. LocalStore ofrece creación sin sobrescritura y comprobación de integridad; no se anuncia como almacenamiento WORM/Object Lock.

La optimización Polars de MB-07 sigue como deuda técnica; no se repitieron benchmarks ni se amplió el alcance hacia otras fuentes o Company Profiles. No se instalaron AWS, S3, SeaweedFS, Airflow ni CKAN. No hubo cambios en la base original, cohorte, piloto, acuerdos compartidos, commits, pushes o despliegues.

**MB-09 completada dentro del alcance autorizado. Ejecución detenida antes de MB-10.**
