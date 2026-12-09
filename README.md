# Observatorio EPN

Directorio empresarial ecuatoriano, plataforma de datos abiertos y asistente conversacional. El monorepo separa los componentes A y B y conserva una frontera de integración mediante contratos compartidos.

| Componente | Responsabilidad | Directorios |
| --- | --- | --- |
| A · Asistente | Recuperación conversacional y widget | `rag/`, `widget/` |
| B · Datos | Ingesta, ELT, analítica, API y portal de datos | `etl/`, `analytics/`, `infra/airflow/`, `api/`, `portal-datos/` |
| Compartido | Contratos consumidos por A y B | `contracts/`, `docs/adr/` |

## Estructura

| Carpeta | Contenido |
| --- | --- |
| `docs/componente-b/` | Plan maestro y estado del Componente B |
| `docs/` | Documentación general del proyecto y decisiones de arquitectura |
| `etl/` | Código ETL, migraciones y pruebas; los datos se suministran localmente |
| `analytics/` | Proyecto dbt único y proyecciones analíticas |
| `infra/airflow/` | DAGs, especificaciones y restricciones del runtime de Airflow |
| `infra/scripts/` | Herramientas operativas vigentes (preparación de entorno) |
| `infra/postgres/` | Inicialización de PostgreSQL |
| `docker-compose.yml` | Stack único: `db`, `etl`, `api`, `airflow` |
| `api/`, `portal-datos/` | API y portal de datos del Componente B |
| `contracts/` | Contratos compartidos con el Componente A |
| `rag/`, `widget/` | Código del Componente A; no es propietario de B |

## Documentación

- [Guía de estructura y responsabilidades](docs/README.md)
- [Plan maestro del Componente B](docs/componente-b/PLAN_MAESTRO_OBSERVATORIO_EPN.md)
- Informes con evidencia privada permanecen fuera de Git.
- [Arquitectura](docs/arquitectura.md)
- [Decisiones (ADR)](docs/adr/README.md)

## Desarrollo

Las instrucciones de trabajo están en [AGENTS.md](AGENTS.md) y [etl/AGENTS.md](etl/AGENTS.md). Los secretos locales se mantienen en `.env`/`.local/` y no se agregan al repositorio.

El servicio API depende directamente de PostgreSQL. El contenedor ETL es una
operación explícita (`profile: operations`); el arranque del stack no ejecuta
seeds ni migraciones. Los comandos autorizados y las comprobaciones reales se
consolidan en el plan maestro del Componente B.

### Entorno local

`uv run python infra/scripts/prepare_environment.py` genera el único `.env` del
repositorio (raíz, a partir de `.env.example`) y la configuración local de
ejecución, sin pedir valores manuales, sin imprimir secretos y sin sobrescribir
un `.env` existente. No hay `.env` por carpeta: `etl/` deriva su cadena de
conexión del mismo `.env` raíz (`etl/src/etl/config.py::database_url`).

El entorno académico local conecta ETL, API, Alembic, dbt y Airflow como
`postgres`. `.env.example` contiene los valores locales y secretos de aplicación
con la longitud mínima requerida. El preparador conserva secretos válidos y
sincroniza la contraseña `admin` de Airflow desde `AIRFLOW_WEB_PASSWORD`.
No cambia la contraseña del servidor ni ejecuta migraciones.

Los roles históricos se conservan como propietarios y para compatibilidad de
migraciones. Su desactivación de login es una operación administrativa explícita,
posterior a migrar los clientes. `rol_asistente` permanece intacto. La API mantiene
Bearer, cursores firmados y conexiones configuradas como lectura; usar `postgres`
elimina el aislamiento SQL entre servicios. Esta excepción es exclusivamente local.
La transición está aplicada y validada: una única base `observatorio_local`,
30 tablas de B en `public` y 60 tablas de Airflow en `airflow`. ETL conserva su
historial Alembic independiente; Airflow mantiene su versión en su esquema.

El entorno host de B usa un workspace, `uv.lock` y `.venv` raíz:

```bash
uv sync --locked --all-packages --group analytics
uv run --no-sync etl --help
uv run --no-sync pytest
```

Este flujo instala ETL, API y dbt del Componente B. `rag/` conserva su
`pyproject.toml` independiente bajo responsabilidad de A; el workspace raíz no
instala sus dependencias ni ejecuta `rag/tests/`. La preparación de ese runtime
corresponde a su integrante y requiere los dos archivos externos descritos abajo.

`analytics/` conserva el proyecto y profile dbt en `public`; ya no tiene una
resolución Python independiente. Los comandos Gold suministran a dbt el contrato
de contenido y la conexión del `.env` raíz. Las imágenes seleccionan dependencias
por paquete; el runtime Airflow no se ha modificado.

El cierre confirmado incluye las migraciones 0022–0027, dbt (21 modelos y 3
pruebas), FastAPI 1.6.0 y el DAG de consumo Gold exitoso. La instalación vacía
integral y la carga concurrente sostenida aún no se han acreditado.

### Datos locales (fuera de Git)

Los datos fuente y productos Bronze/Plata/Gold no se distribuyen en este
repositorio. Para una instalación local, obtén los archivos autorizados desde
sus custodios y colócalos bajo `ETL_DATOS_DIR` (por defecto `.local/datos`, que
está ignorado por Git). La estructura esperada conserva `crudo/`,
`universo/2025/`, `plata/` y `oro/`; no ejecutes descargas ni regeneraciones como
parte de la instalación. Configura `ETL_DATOS_DIR` en el `.env` raíz y prepara
los datos por un canal autorizado antes de operar ETL.

El ETL requiere, según el comando, las fuentes indicadas por sus manifiestos y
la cohorte `universo/2025/universo_2025.csv`. La API usa
`crudo/MANIFEST.csv` para procedencia. Para el Componente A siguen vigentes dos
archivos locales: `universo/2025/piloto_500.csv` (fallback del cliente de B
usado por RAG) y `crudo/2025/bi_ciiu.csv` (catálogo CIIU leído por la
configuración RAG y por `rag/tests/test_pipeline.py`). En una instalación nueva,
solicita copias autorizadas al custodio acordado y colócalas bajo
`.local/datos/`; desde la raíz del repositorio exporta:

```bash
export RAG_FUENTE_EMPRESAS=.local/datos/universo/2025/piloto_500.csv
export RAG_CATALOGO_CIIU=.local/datos/crudo/2025/bi_ciiu.csv
```

La prueba de A fija la ruta `etl/datos/crudo/2025/bi_ciiu.csv` y no consume la
variable de entorno. Para ejecutarla sin cambiar A, provisiona allí una liga
simbólica local e ignorada al archivo externo:

```bash
mkdir -p etl/datos/crudo/2025
test -e etl/datos/crudo/2025/bi_ciiu.csv || \
  ln -s ../../../../.local/datos/crudo/2025/bi_ciiu.csv etl/datos/crudo/2025/bi_ciiu.csv
```

El primer archivo es consumido por el fallback RAG; el catálogo lo consume la
configuración y prueba indicadas. A debe coordinar con B el custodio, permisos
de uso y el canal para entregar copias; su responsable debe confirmar si desea
mantener esta prueba con la ruta histórica o adaptarla en su propio alcance.
No hay evidencia de una licencia que permita redistribuir esos datos en Git.
No se modificaron archivos ni contratos de A.
