# Infraestructura del Componente B

El único stack local se define en [`../docker-compose.yml`](../docker-compose.yml).
Incluye PostgreSQL, API, Airflow y un servicio ETL bajo el perfil explícito
`operations`. Su arranque no crea seeds ni aplica migraciones.

PostgreSQL mantiene una sola base `observatorio_local`: las tablas de B están en
`public` y las tablas internas de Airflow en `airflow`. Las conexiones locales
de B usan `postgres`; esta configuración se limita al entorno académico local.
No hay una base `airflow_metadata` separada.

`postgres/init/` contiene inicialización para una instalación vacía;
`airflow/` contiene DAGs y constraints fijados; `scripts/` contiene preparación
del entorno local. `.env` y `.local/` son privados e ignorados por Git.

No declares reproducible una instalación vacía hasta comprobar la secuencia
completa de inicialización, migraciones, API, dbt y Airflow en un entorno
desechable. No uses esa validación contra una base con datos existentes.
