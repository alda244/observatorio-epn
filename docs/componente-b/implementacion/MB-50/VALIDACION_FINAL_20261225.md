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
