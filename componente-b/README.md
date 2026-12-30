# Observatorio EPN · Componente B

El ETL en Python prepara las fuentes y calcula los indicadores. PostgreSQL organiza los resultados en vistas SQL. FastAPI sirve el directorio, el portal y los datos para el catálogo CKAN. Airflow programa las tareas.

Esta carpeta se puede copiar sola. Contiene un único `docker-compose.yml` con PostgreSQL, API y Airflow. El cuarto servicio permite ejecutar el ETL con el perfil `operations`. La API permite integrar otro cliente sin compartir código ni credenciales.

## Arranque local

Abre la terminal en `componente-b/`. Usa Python 3.12, uv y Docker con Compose. Ejecuta `uv sync --locked --all-packages` y elige **una** opción.

- **Instalación nueva**. Ejecuta `uv run python infra/scripts/prepare_environment.py`. Se crean `.env` y `.local/airflow/` en esta carpeta. Los datos se esperan en `.local/datos/`. Las migraciones crean el esquema vacío. Los archivos de trabajo se obtienen por separado.
- **Instalación anterior**. Antes de generar secretos, respalda la base, los volúmenes y la configuración. Ejecuta una sola vez `uv run python infra/scripts/prepare_environment.py --importar-env ../.env`. El importador copia solo las claves de B, conserva la clave Fernet y resuelve las rutas antiguas de datos. El archivo original queda intacto y después ya no se lee. Si usabas rutas externas, revisa `ETL_DATOS_DIR` y `ETL_ALMACENAMIENTO` antes de mover la carpeta. Para llevar también los archivos a B, copia y verifica los datos primero y actualiza esas rutas.

En instalaciones existentes identifica el proyecto y sus volúmenes antes de iniciar servicios. El nombre predeterminado sigue siendo `observatorio`. Si tenías otro, conserva ese nombre. Detén los procesos que escriben en la base. No inicies dos copias contra los mismos volúmenes.

```bash
docker compose --profile operations config --quiet
docker compose up -d --wait db
uv run alembic -c etl/alembic.ini current
```

En una base nueva o una copia respaldada de `0038_documents_profile_attrs` continúa con los siguientes comandos. Para otras revisiones consulta primero la [guía operativa](GUIA_OPERATIVA_B.md). La revisión `0039_vistas_sql` renombra el rol propietario y actualiza las vistas en la instancia dedicada de B.

```bash
uv run alembic -c etl/alembic.ini upgrade head
docker compose up -d --build api airflow
docker compose ps
```

Abre el [portal](http://127.0.0.1:8001/portal), la [API](http://127.0.0.1:8001/docs) o [Airflow](http://127.0.0.1:8080). Para detener el entorno usa `docker compose stop`. Evita borrar los volúmenes. Los valores de desarrollo son para uso local. Si vienes de la versión anterior, revisa la rotación de credenciales en la sección 14 de la guía antes de compartir el entorno.

## CKAN

Con datos publicados en la API, ejecuta en orden `uv run etl historico preparar-ckan`, `uv run etl historico validar-catalogo` y `uv run etl historico publicar-catalogo`. El último comando simula los cambios. Si tienes varios catálogos, añade `--huella HASH` a la validación y a la publicación con el identificador de la versión elegida. La sincronización real requiere una instancia CKAN externa, `CKAN_API_URL` y `CKAN_API_KEY` en el archivo local de B y la opción `--aplicar`. Revisa los permisos y las licencias antes de publicar.

## Documentación de la tesis

- [Manual del portal](docs/MANUAL_USUARIO.md) y [diccionario de datos](docs/DICCIONARIO_DATOS.md).
- [Validación, metodología y evidencias históricas](docs/VALIDACION.md).
- [Prueba de usabilidad](docs/EVALUACION_USABILIDAD.md) y [plantilla de resultados](docs/RESULTADOS_USABILIDAD_PLANTILLA.csv).
