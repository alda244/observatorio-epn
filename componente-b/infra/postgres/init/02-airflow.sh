#!/bin/bash
# Airflow usa el esquema airflow en observatorio_local. Nunca crear otra base.
set -euo pipefail
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
CREATE ROLE rol_airflow NOLOGIN;
CREATE SCHEMA airflow AUTHORIZATION postgres;
REVOKE ALL ON SCHEMA airflow FROM PUBLIC;
GRANT USAGE,CREATE ON SCHEMA airflow TO rol_airflow;
SQL
