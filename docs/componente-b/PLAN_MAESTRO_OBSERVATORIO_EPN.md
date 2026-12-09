# Plan maestro del Observatorio EPN — Componente B

**Estado de cierre: 8 de diciembre de 2026.** Este documento registra el modelo y el estado operativo comunicados por el responsable del entorno. Los detalles de evidencia privada se mantienen fuera de Git.

## Alcance y límites

Componente B mantiene ingesta y transformación Python, Parquet, PostgreSQL, dbt, API y Airflow. Componente A conserva `rag/` y `widget/`; los contratos compartidos y ADR no se cambian sin revisión conjunta. Las fuentes previstas son ecuatorianas (SCVS, INEC y BCE). Esta rama no contiene los datasets de B ni productos procesados; los fixtures pequeños y archivos de A se conservan fuera del alcance de esta intervención.

Python es autoridad para homologación, conciliación e indicadores financieros; PostgreSQL conserva resultados; dbt proyecta; FastAPI sirve; Airflow orquesta. El estado final local confirmado es una base `observatorio_local`, `public` con 30 tablas B y `airflow` con 60 tablas internas, usuario local `postgres`, un Compose raíz, un proyecto dbt y un workspace uv raíz para ETL/API/dbt.

## Cierre operativo confirmado

Según los resultados proporcionados por el responsable de la ejecución manual:

- Alembic `0027_airflow_layout` está en `head`.
- Las 90 tablas se distribuyen en `public=30` y `airflow=60`; Airflow conserva 18 secuencias, 152 índices, 148 restricciones y 260 triggers.
- dbt terminó `gold_dbt_build_passed`: 21 modelos, 3 pruebas; invocation `b49204ed-6f34-49f1-967b-03234a3b3662`.
- FastAPI 1.6.0 pasó `gold_postgres_http_smoke_passed`: 19 datasets, 14.080 empresas, precisión Decimal y linaje verificados; consulta anónima privada respondió 401.
- Conexiones síncrona y asíncrona de Airflow fueron verificadas. El DAG `observatorio_gold_consumption`, run `consumo_gold_20261208T192614Z`, y su tarea `verify` terminaron en `success`.
- Gold permanece en 113 artefactos y 30.144.987 filas lógicas. La verificación posterior `consolidated_model_verified` confirmó el contrato de ranking, los 51 fixtures archivados, 12 filas Serving preservadas en evidencia y ningún fixture archivado anunciado para activación o descarga.
- Tres DAGs anteriores permanecen pausados como metadata histórica. No se encontraron archivos ejecutables correspondientes ni runs asociados en la revisión acotada; su metadata se conserva.

En esta candidata se reportaron `uv lock --check`, Ruff/formato de B y Compose config aprobados; pytest terminó con 510 aprobadas y 22 omitidas (opt-in de DB/runtime), más una advertencia deprecada Starlette/httpx. El workflow de GitHub no se ha ejecutado en esta rama. Tampoco se acreditó una instalación integral vacía ni carga concurrente sostenida.

La migración `etl/migrations/sql/0016_local_gold.sql` coincide byte por byte con la copia de la revisión aplicada (`fix-implementacion-airflow`): SHA-256 `ea00398aa91680042b3dd25e4553e9789c02498b75c057deb60cbcbf0fbdba0c`. Se preservan sus 338 líneas con espacios finales porque es SQL ya aplicado; no normalizarla. `git diff --cached --check` se valida excluyendo únicamente ese archivo. PostgreSQL registra la revisión Alembic, no el hash del archivo SQL, por lo que la igualdad se acredita por la procedencia/versionado del artefacto y no por un checksum almacenado en la base.

## Instalación y provisión de datos

Requisitos: Python 3.12, uv y Docker Compose. Desde la raíz:

```sh
cp .env.example .env
# Ajusta ETL_DATOS_DIR a una carpeta local autorizada; por defecto .local/datos.
uv sync --locked --all-packages --group analytics
uv run --no-sync etl --help
uv run --no-sync pytest
```

No se descargan ni regeneran datos al instalar. Solicita los originales a los custodios autorizados y dispónlos fuera de Git con esta estructura según los procesos que se operarán:

```text
ETL_DATOS_DIR/
├── crudo/       # fuentes originales y MANIFEST.csv
├── universo/2025/universo_2025.csv
├── plata/       # solo si existe producto validado que deba consumirse
└── oro/         # solo si existe producto validado que deba consumirse
```

El proceso de selección requiere la cohorte `universo/2025/universo_2025.csv`; la API usa `crudo/MANIFEST.csv`. Compose monta `ETL_DATOS_DIR` como `/app/etl/datos`. No incluyas `.env`, datos fuente, Plata, Gold, salidas de prueba ni evidencia privada en Git. La autorización/licencia de redistribución de las fuentes debe verificarse con sus custodios; no se deduce de que una URL sea pública.

A conserva su código sin cambios. Sus dos archivos requeridos son `universo/2025/piloto_500.csv` (fallback del cliente de B consumido por RAG) y `crudo/2025/bi_ciiu.csv` (configuración RAG y `rag/tests/test_pipeline.py`). En una instalación nueva, el custodio autorizado debe entregar copias fuera de Git bajo `.local/datos/`; desde la raíz, exportar `RAG_FUENTE_EMPRESAS=.local/datos/universo/2025/piloto_500.csv` y `RAG_CATALOGO_CIIU=.local/datos/crudo/2025/bi_ciiu.csv`. La prueba A usa una ruta fija que no respeta esa variable: sin modificar A, su responsable debe crear, solo localmente, `mkdir -p etl/datos/crudo/2025` y `ln -s ../../../../.local/datos/crudo/2025/bi_ciiu.csv etl/datos/crudo/2025/bi_ciiu.csv` (si no existe). B debe coordinar con A el custodio, permiso de uso y canal de entrega; A debe confirmar la vigencia de la prueba y decidir si la adapta bajo su propio control. No se ha verificado una licencia de redistribución, así que esos archivos no se publican en Git.

Compose no carga seeds ni ejecuta migraciones como efecto implícito del arranque. La instalación nueva completa aún requiere una validación separada antes de declararse reproducible; la base existente no debe recrearse para esa prueba.

## Estado de las 50 historias

La tabla resume el estado B al cierre. “Pendiente” significa que no hay evidencia suficiente para afirmar cierre funcional. No modifica Linear.

| ID | Estado real / evidencia | Próximo criterio y dependencia vigente |
|---|---|---|
| MB-01 | Inventario: cierre local histórico con reserva | Conservar 310/312 exactos y dos ediciones distintas; solicitudes externas independientes |
| MB-02 | Arquitectura: entrega documental histórica | Este plan actualiza B local; revisión compartida antes de tocar ADR/contratos |
| MB-03 | Contratos: código y fixtures presentes | Completar ámbitos/unidades históricos; fuente/edición y licencias antes de publicar |
| MB-04 | 518 pass/17 skip en pruebas aisladas; despliegue manual 0022–0027 y verificaciones finales registrados en §22 | CI remoto y omisiones documentadas siguen pendientes; no se cuentan skips como éxitos |
| MB-05 | Compose/env/volumen único; public30/airflow60; reinicio controlado completado según cierre §22 | Prueba de instalación vacía integral pendiente; no recrear la base existente |
| MB-06 | Alembic 0027 head; 90 tablas, identidad estable y retiros aprobados ejecutados | Revisiones futuras/compatibilidad contractual A de cifras_anuales siguen sujeta a acuerdo; persistencia conservada |
| MB-07 | Plata financiera completa ejecutada y auditada | Conservar alertas y cuentas; parser futuro de empleo corregido sin regeneración |
| MB-08 | dbt build real: 21 modelos/3 pruebas aprobados; invocation `b49204ed-6f34-49f1-967b-03234a3b3662` (§22) | Próximos cambios analíticos requieren nuevas pruebas; sin reconstruir Gold |
| MB-09 | authored-fixtures-v1 aplicada: 51 archivados/315 distribuciones; 12 filas Serving preservadas en evidencia; cero activables/descargables | Retención histórica de metadata según política; publicaciones reales mantienen integridad física |
| MB-10 | FastAPI1.6 desplegada; smoke Gold HTTP:19 datasets/14.080 empresas, Decimal/linaje y anonimato401 (§22) | Pruebas de carga concurrente sostenida siguen pendientes |
| MB-11 | Frontend financiero: diferido | Depende de API/Gold disponibles; portal contiene documentación, no producto validado |
| MB-12 | 0027 aplicada; Airflow60 tablas/18 secuencias/152 índices/148 restricciones/260 triggers; sync/async verificados; DAG Gold `consumo_gold_20261208T192614Z` success y `verify` success | Los tres DAGs pausados son metadata histórica sin archivos ejecutables ni runs; se conservó la metadata |
| MB-13 | CKAN: pendiente de integración comprobada | Compatibilidad y servicio solo después de datos/publicación autorizados |
| MB-14 | Metadata/licencias CKAN: diseño pendiente | Depende de contratos, licencias y 13; poblaciones/unidades por distribución |
| MB-15 | Outbox de releases existe; sincronización CKAN no acreditada | Depende de 09/14; no confundir evento SQL con publicación CKAN completa |
| MB-16 | Integración visual CKAN: diferida | Depende de catálogo/API; no bloquea Gold |
| MB-17 | Directorio permanente consume identidad Gold activa en public; catálogo completo A–U incorporado | Tecnología sigue J61/J62/J63/J582; agregado J es Información y comunicación; temporalidad conservada |
| MB-18 | Almacenamiento duplicado retirado por bloques aprobados; fórmulas Python canónicas y Gold conservados; no se regeneró Plata | Defecto histórico de empleo en Plata requiere reparación en trabajo futuro con datos/versionado autorizados |
| MB-19 | Identidad estable, contrato ranking conservado; `cifras_anuales` física preservada por compatibilidad A | Retiro futuro únicamente tras revisión contractual compartida |
| MB-20 | Gold intacto:113 artefactos/30.144.987 filas lógicas y14.080 empresas; consolidated_model_verified tras cutover | No hay cargas pendientes; perfiles/CKAN/frontend y concurrencia quedan fuera de este cierre |
| MB-21 | Perfil legacy existe; nuevo modelo/evidencia temporal pendiente | Después de identidad/modelo; cobertura objetivo toda la cohorte, sin scraping ahora |
| MB-22 | Identidad web/dominios: código legacy, debilidades documentadas | Fixtures de falsos positivos, RUC/contexto y TTL antes de nuevas capturas |
| MB-23 | Recolector legacy/reintentos presentes | Unificar política, límites y recuperación por recurso antes de campaña autorizada |
| MB-24 | Extracción de texto/JSON-LD legacy presente | Listas/@graph, procedencia y fechas; no declarar calidad corporativa completa |
| MB-25 | PDF/activos: capacidad legacy parcial | MIME, límites y derechos; nuevos logos/documentos requieren fase de enriquecimiento |
| MB-26 | Evaluación de dominios pendiente | Muestra explícita por categoría como evaluación; no restringe recuperación financiera |
| MB-27 | Campos institucionales completos no acreditados | Misión/visión/historia solo con evidencia; depende de 21/24/25/26 |
| MB-28 | Campaña de perfiles nueva no ejecutada | Lotes/revisión y completitud por campo; depende de 23/27 y aprobación de scraping |
| MB-29 | Backend de perfiles legacy parcial | Adaptación al modelo temporal y permisos tras 10/21/27; sin nueva API ahora |
| MB-30 | IA de extracción: evaluación opcional pendiente | No dependencia de Gold ni requisito obligatorio; aprobar solo si mejora corpus verificable |
| MB-31 | Expansión de perfiles: pendiente | Objetivo 14.080; medir lotes y límites después de 28/29; no tratar 500 como límite de datos |
| MB-32 | REEM Plata/contratos y tests presentes | Conservar drift y duplicado previo; validar definiciones/población antes de agregado nacional |
| MB-33 | REEM estadístico Gold ejecutado, validado y persistido; vista Gold presente | Exponer producto independiente con definiciones/unidades; no enlazar IDs anonimizados SCVS |
| MB-34 | Establecimientos 2025 y tabulados preservados | Validar grano, cobertura y cambios DPA; extensión 2006–2011 separada |
| MB-35 | ENESEM: investigación histórica, sin pipeline actual acreditado | Discovery/contrato y diseño muestral antes de integrar; no bloquea SCVS |
| MB-36 | Estimación ENESEM pendiente | Depende de 35, ponderadores y reproducción de tabla oficial; población separada |
| MB-37 | SRI: pendiente de pipeline vigente verificado | Contrato/esquemas y agregados; fuente opcional no bloquea Gold actual |
| MB-38 | PIB nominal BCE Gold ejecutado/validado/persistido y vista presente | Otras series/puentes/deflactor pendientes; mantener nominal |
| MB-39 | SERCOP: integración histórica por edición pendiente | RUC y grano contrato/proveedor; acceso/fuentes comprobables antes de sumar montos |
| MB-40 | ARCOTEL: discovery/conector pendiente | Verificar recurso/periodicidad/actividad; dlt no es requisito del pipeline local |
| MB-41 | SEPS: integración y catálogo pendiente | Régimen/cuentas/periodos propios; no homologar por código con SCVS |
| MB-42 | Acceso SB: solicitud externa histórica | Revisar respuesta cuando exista; no bloquea otras fuentes ni esta aprobación |
| MB-43 | SB: integración condicionada a acceso/contratos | Depende de 42; incorporar solo periodos realmente obtenidos |
| MB-44 | SENAE/SENADI/ACTI: discovery pendiente | Go/no-go por identificadores, licencia, grano y valor; sin ampliar alcance por defecto |
| MB-45 | Consumo privado de 19 productos y directorio público con membresía Gold, mismo contrato | Finanzas públicas Gold/multifuente requieren revisión contractual/licencias; sin cruce REEM–SCVS |
| MB-46 | Dashboard: pendiente y diferido | Después de 45 y superficies de catálogo/perfiles; no bloquea datos |
| MB-47 | 16 consultas/8 lectores por proyección y análisis ASGI: p95 33,55/95,58/105,56 ms (§21) | Medición local acotada; no acredita despliegue 1.6, carga sostenida ni un SLO productivo |
| MB-48 | Un único primitive streaming de respaldo/restauración; pruebas con fixtures | No se crearon backups reales ni se declara recuperación total de producción validada |
| MB-49 | Roles B NOLOGIN; sesiones B postgres; 39 propietarios/ACL de vistas y permisos físicos conservados | Excepción académica local; rol_asistente/credencial intactos; autenticación conservada |
| MB-50 | Transferencia y evaluación académica: pendientes | Protocolo, evidencia incremental y límites; requiere datos/servicios realmente validados |

## Pendientes y criterios de cierre

- **Instalación limpia:** comprobar una instalación vacía en entorno desechable, sin tocar `observatorio_local`, y verificar migraciones, esquema Airflow, API, dbt y DAG.
- **Concurrencia:** medir carga sostenida con consultas representativas y publicar latencias/errores reproducibles.
- **Datos:** confirmar licencias y canal de provisión con custodios; mantener datos fuera del repositorio.
- **Componente A:** coordinar entrega externa de sus dos archivos de runtime/prueba. No editar `rag/`, `widget/` ni `contracts/` unilateralmente.
- **Historias diferidas:** Company Profiles, CKAN, frontend/dashboard y fuentes adicionales requieren alcance, permisos y criterios propios.
- **Publicación GitHub:** utilizar la rama limpia basada en `origin/main`; no incorporar los commits exclusivos con blobs de datos. Esta preparación no hace commit ni push y no reescribe historia remota.

La limpieza propuesta elimina `etl/datos/` del árbol futuro del Componente B y configura ETL/API mediante `ETL_DATOS_DIR`. `origin/main` ya contiene una fuente SCVS rastreada; esta rama no reescribe el historial común, por lo que esa versión seguirá accesible en commits anteriores incluso después de integrar la eliminación del árbol. Cualquier saneamiento histórico requeriría coordinación y autorización aparte.
