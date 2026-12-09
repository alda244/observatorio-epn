# MB-12 — Orquestación local e integración financiera

**Estado al cierre 08-12-2026 — §22:** `0027_airflow_layout` aplicada; 60 tablas/18 secuencias/152 índices/148 restricciones/260 triggers. Conexiones síncrona y asíncrona verificadas. El run `consumo_gold_20261208T192614Z` y tarea `verify` finalizaron success. Tres DAGs anteriores continúan pausados como metadata: una versión y un `dag_code` cada uno, sin filas de `dag_run`; no se modificó su metadata. [Estado central](../../PLAN_MAESTRO_OBSERVATORIO_EPN.md).

> Continuidad 07-12-2026: 60 tablas/18 secuencias transferidas exactamente; DAG real success dos veces, incluida repetición tras reinicio. Estado vigente en [§20 del plan maestro](../../PLAN_MAESTRO_OBSERVATORIO_EPN.md). El resto conserva la entrega histórica.

**Estado: implementada y comprobada localmente, 1 de diciembre de 2026.** No supone plataforma terminada ni cobertura financiera detallada 2012–2026. La historia termina aquí: no se inició MB-11 ni el backfill masivo de MB-17–20.

## Actualización — orquestación integral de 7 DAGs (§23, 8 de diciembre de 2026)

- **Implementado y ejecutado:** Airflow usa la misma base PostgreSQL y el esquema `airflow`, con `search_path` específico; se verificaron conexiones síncrona y asíncrona.
- **Validado:** 60 tablas internas, 18 secuencias, 152 índices, 148 restricciones y 260 triggers. El DAG `observatorio_gold_consumption`, su run `consumo_gold_20261208T192614Z` y la tarea `verify` finalizaron en `success`.
- **Revisión acotada:** tres DAGs anteriores (incluido `observatorio_enterprise`, documentado más abajo) permanecen pausados como metadata; no tienen archivos ejecutables ni runs asociados. Se mantuvo su historial.
- **Implementado en la rama candidata:** `observatorio_scvs_silver`, `observatorio_inec_context`, `observatorio_bce_context`, `observatorio_cohort_recovery`, `observatorio_gold_materialization`, `observatorio_gold_deployment`; se conserva `observatorio_gold_consumption`. Cada tarea invoca el CLI existente; las corridas de cohorte/Gold dependen de corridas previas exitosas verificadas en metadata Airflow. Las tareas sensibles requieren aprobación explícita. La cohorte usa directorios por corrida, sin reemplazar la cohorte canónica. Airflow comparte el montaje externo definido por `ETL_DATOS_DIR`.
- **Implementado en CI, pendiente de ejecutar remotamente:** `infra/airflow/verify_dags.py` comprueba importación, inventario, dependencia/gates, pools y que todos los DAGs nuevos sigan manuales. El job aprovisiona pools en el PostgreSQL efímero.
- **Probado localmente:** compilación de módulos Python, verificación de `docker compose config` con secretos descartables de interpolación y diff whitespace.
- **No ejecutado:** ningún DAG nuevo, ETL, dbt, carga ni activación como parte de esta refactorización. No se procesaron los datos ni se modificó `observatorio_local`.
- **Pendiente:** CI remota posterior al cambio; importación real de DagBag se efectúa dentro de CI Airflow, pero no puede ejecutarse en este entorno porque el socket Docker está denegado. Operación histórica con insumos requiere coordinación y aprobación humana. Fuentes adicionales, adquisición automática, Company Profiles completo y CKAN siguen sin implementación y no tienen DAGs ficticios.

No se borró metadata ni se dispararon DAGs al preparar la rama.

## Historia previa — `observatorio_enterprise` (DAG legado, pausado)

## Resultado comprobado

Airflow ejecutó el DAG `observatorio_enterprise` sobre el SCVS 2025 existente, sin descargarlo de nuevo: **Bronze → Polars/Pandera → Silver → staging PostgreSQL → dbt Gold → quality gate → release → índice SQL → promoción privada → FastAPI HTTP**. Las nueve etapas terminaron correctamente. Dos reejecuciones, incluida una después de reiniciar Airflow, reutilizaron los checkpoints y el mismo release.

- Bronze: 256.301.139 bytes, SHA256 `e41c6fe3fd12449ae3bba0395f5396b241562ef59b0323e58460564731bf4ac5`.
- Silver: 154.904 filas aceptadas, cero rechazadas en este recurso real; cohorte 14.029 y piloto 500. SHA256 `e9a1711e7ed1a8dee13df61f7c95baad06a09b1d9d2a86b8b398813912bf9ea4`; recurso `4a2eed93-5c9e-4168-bd43-e6edae5a7fe4`.
- El Silver coincide exactamente con el recurso ya almacenado. Staging comprobó integridad y reutilizó sus 154.904 filas, preservando la ejecución de origen MB-07 y registrando por separado la nueva ejecución Polars. No se reescribió su identidad histórica.
- dbt: **seis modelos exitosos y trece pruebas aprobadas**. Build/invocación `68534744-ba76-4a4b-9b09-c884ba2276db`.
- Release privado: `8f70f389-5e80-5ba5-91a3-fbc5c635cb38`, índice 14.029 filas, 25 cuentas Decimal y cuatro indicadores. FastAPI devolvió HTTP 200 y concilió release/conteos.
- Promoción privada mediante generación 4 y contrato MB-09. **Cero punteros públicos SCVS**. No se alteró `publication_eligible=false` ni se desactivó la autorización de publicación.

## Arquitectura y versiones

Airflow **3.4.0**, Python 3.12, provider standard **1.21.0**, psycopg2-binary **2.9.13** y asyncpg **0.32.0**. Base oficial fijada por digest en Dockerfile; constraints Python 3.12 conservados en el repositorio. La imagen local ejecutada quedó fijada como `sha256:db6068458f36bd2030659bb27940423516bd4900dedb9d0f2aa31cda35c5b201` en la configuración privada. ETL y dbt mantienen entornos independientes creados mediante sus respectivos locks; no se reutiliza un venv del host dentro de Docker. El provider Amazon no está instalado.

Compose crea una base de metadata Airflow independiente con volumen persistente, un runtime `standalone` con LocalExecutor y una API de verificación. LocalExecutor, un DAG activo y un pool de una ranura limitan concurrencia del pipeline financiero. El runtime invoca el paquete ETL; XCom transporta únicamente job, etapa y reutilización, sin DataFrames ni secretos. La lógica de negocio permanece reutilizable fuera de Airflow.

LocalStore y `.local/mb12/state` son persistentes fuera de `/tmp`. Código montado en lectura, secretos locales ignorados con permisos restrictivos, sin socket Docker, capacidades eliminadas y `no-new-privileges`. UI Airflow en `127.0.0.1:59012`; credenciales privadas en `.local/mb12/web-passwords.json`, no incluidas en evidencias. API de verificación accesible solo en la red Docker. Google Drive continúa exclusivamente como respaldo; no se realizó una nueva transferencia ni se instaló almacenamiento S3.

```mermaid
flowchart LR
  B[Bronze LocalStore hash] --> S[Polars + Pandera Silver Parquet]
  S --> P[PostgreSQL staging]
  P --> D[dbt Gold]
  D --> Q[Gate y sello de build]
  Q --> R[Release inmutable privado]
  R --> I[Índice SQL]
  I --> A[Puntero privado CAS]
  A --> F[Verificación FastAPI]
  C[control: job / checkpoint / attempt] -. trazabilidad .-> S
  C -. trazabilidad .-> R
```

## Implementación y responsabilidades

- `orchestration/Dockerfile`, constraints, `dags/enterprise_pipeline.py` y specs: runtime fijado, DAG parametrizado por fuente/edición/ejercicio y registro explícito de disponibilidad.
- `infra/compose/mb12.yml`, `prepare_mb12.py`: metadata aislada, configuración privada y servicios locales; `verify_mb12.py` recopila evidencia sin escribir sobre la base original.
- `etl/src/etl/orchestration/`: planificación de backfill, fingerprint del código/contratos/locks/cohorte, dependencia de etapas, ledger y checkpoints. Recursos y releases reutilizan MB-03–10.
- Migración Alembic `0009_pipeline_jobs` y SQL asociado: `control.pipeline_job`, `pipeline_checkpoint`, `pipeline_attempt` y `pipeline_observation`. Jobs/checkpoints/observaciones son inmutables; intentos conservan estado y motivo. Se aplicó únicamente en bases aisladas.
- Procesamiento financiero: ejercicio derivado del contrato, validación anual parametrizada y claves LocalStore por fuente/año. No se inventaron layouts históricos ni se sustituyó el ETL legado.
- Release: período del contrato, población/snapshot explícitos y comprobación de conteos configurada. Definiciones antiguas de producto se preservan; el período pertenece al release/puntero, permitiendo futuros ejercicios del mismo producto sin mutar registros históricos.
- dbt: pruebas de cobertura derivadas de los inputs aceptados por snapshot; año contrastado con período del contrato. La cohorte y piloto 2025 permanecen fijos y se validan en el caso real.
- API: filtro propio admite 2012–2026; OpenAPI candidato `api/contracts/openapi-mb12-v1.2.0.json`. Se preserva la versión anterior y no se modifica `contracts/` compartido ni acuerdos A/B. Consultar 2026 sin release produce 404, sin sustituirlo por 2025.

## Reintentos, backfill, recuperación e idempotencia

| Ejecución Airflow | Resultado real | Qué demuestra |
|---|---|---|
| `mb12-real-2025-01` | success, nueve etapas | Pipeline completo privado sobre datos existentes |
| `mb12-real-2025-replay` | success | Mismo job/release y checkpoints, sin nueva carga ni mezcla de snapshots |
| `mb12-real-after-restart` | success | Metadata y checkpoints persistentes después de reiniciar solo Airflow |
| `mb12-probe-2012-retry` | success; staging falla en intento 1 y pasa en intento 2 | Retry real del scheduler y recuperación desde etapas anteriores |
| `mb12-probe-2026` | success | Aislamiento de claves/observaciones respecto a 2012 |
| `mb12-unavailable-2026` | failed esperado | Primera etapa rechaza edición inexistente; downstream no procesa datos |

Las probes 2012/2026 usan **fixtures sintéticos de dos entidades** y registran 18 observaciones por ejercicio (dos por cada una de nueve etapas). Comprueban el plano de control y persistencia, **no ejecutan dbt financiero ni publican finanzas históricas reales**. Los tests parametrizados validan normalización para 2012, 2016, 2025 y 2026 con fixtures; no certifican taxonomías reales de esos años.

El plan de backfill enumera 2012–2026 y habilita únicamente la edición SCVS 2025 verificada. Los demás ejercicios quedan bloqueados por disponibilidad/taxonomía MB-17–20. La arquitectura no impone 2025 como único año; el registro de contratos sí restringe las ediciones efectivamente conocidas. No se inició backfill masivo.

Fallo permanente de contrato/calidad no se reintenta; fallo transitorio admite dos reintentos con espera exponencial. Los checkpoints se escriben después de completar la etapa; los servicios internos mantienen sus propias reglas de idempotencia. Una repetición no retrocede automáticamente un puntero que otra ejecución haya cambiado. No se atribuye atomicidad distribuida a LocalStore/PostgreSQL: permanece el mecanismo MB-09 de recuperación de objetos y operaciones incompletas. El reinicio probado ocurrió entre ejecuciones completadas; no se simula como una caída durante escritura real. Los fallos inducidos de MB-09 y los fixtures/regresiones conservan esa cobertura específica.

## Pruebas y evidencias

- **330 pruebas ETL aprobadas**, incluyendo integración PostgreSQL; sin omisiones en esa ejecución.
- **26 pruebas API aprobadas**, incluyendo acceso real a los releases aislados, compatibilidad y período 2026 sin release.
- **6 modelos dbt + 13 pruebas** aprobados por la ejecución real del DAG.
- Ruff check y format: aprobados; 129 archivos comprobados por format.
- Upgrade/downgrade comprobados en la base de ensayo de migraciones; base original sin esquemas nuevos.
- Base original consultada con `default_transaction_read_only=on`: 14.029 empresas y 118.803 registros. Sin migraciones ni cargas sobre ella.

Evidencias sanitizadas en `evidencias/`: AIRFLOW_EJECUCIONES.json, PIPELINE_REAL.json, DBT_BUILD.json, BACKFILL_RECUPERACION.json, BACKFILL_PLAN.json, RUNTIME_AIRFLOW.json, REGRESION.json y ENTREGA_INTEGRIDAD.json. La prueba negativa aparece como `failed` por diseño; no es un pipeline real incompleto. Logs extensos y secretos permanecen privados en `.local/mb12/`.

Reproducción local: `PYTHONPATH=etl/src etl/.venv/bin/python infra/scripts/prepare_mb12.py`; construir la imagen con el contexto de caché indicado por Dockerfile y fijar su digest local; `docker compose --env-file .local/mb12/.env -f infra/compose/mb12.yml up -d`. Crear pool `mb12_financial` de una ranura, despausar `observatorio_enterprise` y disparar un run manual con spec registrada. No ejecutar la preparación para sobrescribir un entorno sin revisar su configuración privada. `infra/scripts/verify_mb12.py` actualiza evidencia; no modifica originales. Los recursos SCVS no se distribuyen con el runtime.

## Reorientación histórica y pendientes

La matriz individual y el informe de cobertura documentan 77.603 espacios sin observación original, 219 observaciones adicionales en archivos y 77.384 ausencias todavía sin explicación verificable. Ninguna primera observación se usó como constitución. Los perfiles actuales capturados en 2026 no se inventaron como historia anual.

El plan maestro conserva las 50 historias y actualiza sus criterios/dependencias: historia 2012–2025 obligatoria, 2026 condicionado, identidad central, Silver/Gold estructurado en PostgreSQL y expansión progresiva de perfiles a 14.029 tras piloto. Frontend MB-11/16/46 diferido; CKAN híbrido y multifuente siguen obligatorios. Los informes y pruebas anteriores se preservan, sin declarar implementadas esas capacidades por cambiar el plan.

**Pendiente:** validar recursos y homologaciones históricas MB-17–20; integrar los 219 casos cuando proceda; completar Company Profiles y CKAN en sus historias; observabilidad Prometheus/Grafana y hardening institucional posteriores. `standalone` es despliegue local de desarrollo, no arquitectura de alta disponibilidad. Advertencia existente de Starlette sobre TestClient/HTTPX no causó fallos. S3, AWS y frontend no instalados/implementados. Las solicitudes a Bancos y SERCOP no bloquean el siguiente trabajo independiente.

**Próximo trabajo recomendado:** MB-17 y después MB-18 para habilitar el primer año histórico adicional. No se ejecutaron dentro de MB-12. No hubo commits, pushes ni despliegues externos; los servicios locales y sus volúmenes permanecen disponibles.
