#!/bin/bash
# Crea la extensión, los esquemas y los roles de la base del Observatorio.
# Corre una sola vez, cuando se crea el volumen de PostgreSQL.
# Decisión: docs/adr/0002-postgresql-esquemas-roles.md
set -euo pipefail

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -v base_datos="$POSTGRES_DB" <<'SQL'
CREATE EXTENSION IF NOT EXISTS vector;

-- Roles históricos de propiedad/permisos NOLOGIN; B conecta como postgres local.
CREATE ROLE rol_control NOLOGIN;
CREATE ROLE rol_staging NOLOGIN;
CREATE ROLE rol_analytics NOLOGIN;
CREATE ROLE rol_release NOLOGIN;
CREATE ROLE rol_serving_private NOLOGIN;
CREATE ROLE rol_datos NOLOGIN;

-- La primera revisión usa oro. La segunda mueve los objetos a public.
GRANT rol_control,rol_staging,rol_analytics,rol_release TO rol_datos;
GRANT CREATE ON DATABASE :"base_datos" TO rol_datos;
CREATE SCHEMA oro   AUTHORIZATION rol_datos;

GRANT USAGE, CREATE ON SCHEMA public TO rol_datos;
ALTER ROLE rol_datos SET search_path = public;

-- Un rol de solo lectura para la API pública de B, que nunca escribe.
CREATE ROLE rol_api NOLOGIN;
GRANT USAGE ON SCHEMA oro TO rol_api;
GRANT USAGE ON SCHEMA public TO rol_api;
ALTER ROLE rol_api SET search_path = public;

-- Lector privado y de solo lectura de la API para datasets autenticados.
CREATE ROLE rol_api_privado NOLOGIN;
GRANT rol_serving_private TO rol_api_privado;
ALTER ROLE rol_api_privado SET default_transaction_read_only = on;
GRANT CONNECT ON DATABASE :"base_datos" TO rol_api_privado;
SQL

echo "Roles de PostgreSQL inicializados."
