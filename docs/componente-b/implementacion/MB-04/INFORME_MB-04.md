# MB-04 — Gate de calidad, regresiones y CI

**Estado al cierre 08-12-2026 — §22:** migraciones 0022–0027, dbt, API1.6, Airflow y DAG Gold ejecutados y validados según el reporte operativo confirmado. La suite previa de implementación fue 518 pass/17 skip; skips y CI remoto no se cuentan como éxitos. [Estado central](../../PLAN_MAESTRO_OBSERVATORIO_EPN.md).

**Continuación 08-12-2026 — consolidación 0022–0026.** Archivo selectivo probado: 509 pass/17 skip; SQL temporal sin mock de archivos, catálogo mixto protegido; lint/formato B aprobados.
Detalle, comandos y evidencia: [plan maestro §21](../../PLAN_MAESTRO_OBSERVATORIO_EPN.md#21-modelo-de-90-tablas-aprobado--implementación-incremental-08-12-2026).
El cuerpo anterior conserva su fecha y alcance histórico.

> Continuidad 07-12-2026: 458 pruebas ETL/55 omisiones, 42 API y tres pruebas public aprobadas; probe ETL pg_temp de 12 controles con rollback. Estado vigente en [§20 del plan maestro](../../PLAN_MAESTRO_OBSERVATORIO_EPN.md). El resto conserva la entrega histórica.

Estado: **implementada y verificada localmente**. Ejecución remota de GitHub Actions e integración PostgreSQL pendientes de comprobación; no se declaran ejecutadas. No se inició otra historia.

## Cambios

- `etl/src/etl/cli.py`: `todo` reutiliza `verificar`, que termina con código 1 si el informe tiene fallas. `bd` también verifica antes de cargar datos productivos. Las excepciones se propagan y no llegan al cargador. Si faltan balances, `todo --con-bd` falla; sin carga conserva la omisión opcional anterior. Los avisos solos no bloquean.
- `bd --seed` conserva el arranque de desarrollo sin exigir capas productivas. No equivale a una publicación productiva verificada. Se preservan opciones, año, URL y límite; no se cambia el cargador ni sus transacciones.
- `etl/tests/test_cli_gate.py`: 30 casos nuevos de CLI, sin red ni BD: fallo, éxito, orden verificación/carga, excepciones de ocho etapas, informe ausente, sin `--con-bd`, avisos, argumentos, seed y cuentas sintéticas validadas por Pandera real.
- `etl/tests/fixtures/balances_gate.csv`: siete balances sintéticos: válido, cero observado, patrimonio negativo, tolerancia USD 1, descuadre, activo negativo y activo ausente. Ningún registro proviene de empresas reales.
- `api/tests/test_contract.py`: dos pruebas OpenAPI del contrato implementado: rutas, operaciones, respuestas, categorías, paginación, nombres públicos y procedencia. No crea ni aprueba el contrato compartido pendiente de ADR0003.
- `.github/workflows/etl.yml`: disparadores ETL/API/contracts, nuevo job API con lock, lint, formato, pruebas y artefacto OpenAPI. Se conserva el job existente de integración PostgreSQL aislado de CI.
- Plan maestro: únicamente estado vigente de MB-01/MB-04 y Airflow obligatorio en H1; sin renumerar historias ni implementar MB-02.

## Evidencia de aceptación

Antes de corregir, la primera ejecución de 18 regresiones dio **5 fallidas y 13 exitosas**: los casos de fallas llamaban al cargador o devolvían éxito; `bd` omitía el verificador. Después de la corrección y los casos límite adicionales, las 30 regresiones pasan dentro de la suite completa.

| Criterio | Resultado |
| --- | --- |
| Verificación fallida | `todo --con-bd` y `bd` salen con código 1, cero llamadas al cargador |
| Excepción | Excepciones de etapas y verificador, balance inválido e informe ausente terminan sin cargar |
| Éxito | Verificación seguida de exactamente una carga cuando corresponde; sin `--con-bd`, cero cargas |
| Balance ausente | Con carga solicitada se propaga FileNotFoundError; sin carga se conserva la omisión opcional y se verifica |
| Fixtures offline | Pandera acepta casos contablemente válidos y rechaza descuadre/negativo/ausente; CLI bloquea antes de cargar |
| Compatibilidad | Año, URL, límite y seed cubiertos; `python -m etl --help` funciona |

Comandos ejecutados desde la raíz, con `PYTHONDONTWRITEBYTECODE=1`:

```sh
ETL_BASE_DE_DATOS= PYTHONPATH=etl/src etl/.venv/bin/python -m pytest etl/tests -p no:cacheprovider --basetemp=/tmp/mb04-etl-final -q
PYTHONPATH=api/src timeout 35s api/.venv/bin/python -m pytest api/tests -p no:cacheprovider -q
etl/.venv/bin/ruff check etl api --no-cache
etl/.venv/bin/ruff format --check etl api --no-cache
git diff --check
```

Resultados: **182 pruebas ETL exitosas, cinco omitidas; diez pruebas API exitosas**. Ruff y formato pasan (56 archivos Python). Se validaron parseo YAML, disparadores, tres jobs y sintaxis bash de sus comandos. Se reprodujo exportación JSON de OpenAPI (dos rutas) sin BD. No se ejecutó el workflow remoto ni `uv sync` en este cambio.

Las cinco pruebas ETL omitidas requieren PostgreSQL; no se arrancó una base ni se ejecutaron migraciones/cargas para esta historia. Las pruebas API requieren ejecución fuera del sandbox por el bloqueo ASGI observado previamente; pasaron con autorización. Persiste una advertencia anterior de deprecación de Starlette/TestClient-httpx, sin cambio de dependencias en esta historia.

## Límites y revisión final

El gate protege los comandos CLI; no es un bloqueo dentro de `load.ejecutar` para futuros consumidores programáticos. El DAG futuro deberá conservar este contrato y sus pruebas, como exige MB-12. No se afirma publicación atómica, prevención de cambios concurrentes entre validación/carga, validación de todos los futuros productos ni corrección de H04/H05/H15.

Se revisaron diff, archivos nuevos, lint, formato y tests. No se modificaron datos existentes, selección de empresas, API de producto, dependencias o contratos compartidos. Los cambios previos del usuario en `.gitignore`, ADR/documentación y otras evidencias se conservan. Sin commits, pushes, despliegues ni migraciones.

Próxima historia recomendada: **MB-02**, revisar y acordar el ADR híbrido y responsabilidades; las solicitudes históricas de MB-01 siguen independientes. No se ejecuta automáticamente.


### Continuidad 08-12-2026 — modelo consolidado aprobado

Suite conjunta ETL/API desde el entorno raíz: 500 aprobadas y 49 omitidas; fixture pg_temp del corte incluido. Las omisiones conservan sus reservas y no acreditan SQL legacy. Ruff y formato aprobados; advertencia de deprecación Starlette/httpx conservada.

Estado central y evidencia reproducible: §21 del plan maestro y clave
`storage_refactor_20261208` en la evidencia MB-20 existente.
