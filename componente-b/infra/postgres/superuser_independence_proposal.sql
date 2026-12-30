-- Propuesta para operar ETL, vistas SQL, Airflow y el API sin el superusuario postgres. NO se ejecuta
-- en la inicialización: se valida con
--   SUPERUSER_PROBE=1 uv run --no-sync pytest etl/tests/test_superuser_independence.py
-- dentro de una transacción revertida, y se aplica solo con autorización, en una ventana sin
-- tráfico (ALTER ... OWNER toma bloqueos ACCESS EXCLUSIVE breves).
-- El código de B no usa funciones reservadas al superusuario (pg_terminate_backend, ALTER SYSTEM,
-- COPY FROM PROGRAM, CREATE EXTENSION); lo único que lo exige hoy es la propiedad de objetos.
SET LOCAL lock_timeout = '5s';

-- 1. Objetos de B que aún pertenecen a postgres pasan al rol dueño sin login que ya posee el
--    resto (rol_datos es dueño de 80 relaciones de public; rol_vistas, de las vistas Gold).
ALTER TABLE public.bce_pib_nominal OWNER TO rol_datos;
ALTER TABLE public.perfil_empresa OWNER TO rol_datos;
ALTER TABLE public.registro_empresa_fuente OWNER TO rol_datos;
ALTER TABLE public.seccion_ciiu OWNER TO rol_datos;
ALTER VIEW public.empresa OWNER TO rol_datos;
ALTER VIEW public.publication_active OWNER TO rol_datos;
ALTER VIEW public.publication_gold_activation OWNER TO rol_datos;
ALTER VIEW public.v_empresa_referencia OWNER TO rol_datos;
ALTER VIEW public.v_ficha_empresa OWNER TO rol_datos;

-- 2. Las migraciones (Alembic) y vistas SQL crean objetos en public.
GRANT CREATE ON SCHEMA public TO rol_datos, rol_vistas;

-- 3. Airflow: su esquema pasa al rol que ya es dueño de sus tablas.
ALTER SCHEMA airflow OWNER TO rol_airflow;

-- 4. Usuarios con login, con credenciales nuevas en .env que crea el responsable (no aquí):
--      CREATE ROLE etl_app LOGIN PASSWORD '<nueva>' IN ROLE rol_datos, rol_vistas, rol_control,
--          rol_staging, rol_release;
--      CREATE ROLE airflow_app LOGIN PASSWORD '<nueva>' IN ROLE rol_airflow;
--      El API usa un usuario miembro de rol_api (least_privilege_proposal.sql).
-- 5. Las extensiones existentes (plpgsql, vector) se conservan; crear otra exige un
--    administrador una sola vez.
