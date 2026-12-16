"""Retain historical owners/ACLs but retire B login roles after clients migrate."""

from alembic import op

revision = "0018_local_connection"
down_revision = "0017_gold_activation"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""DO $$
    DECLARE name text;
    BEGIN
      IF current_database()<>'observatorio_local' OR session_user<>'postgres' THEN
        RAISE EXCEPTION 'Local connection migration requires postgres in observatorio_local';
      END IF;
      IF EXISTS (SELECT 1 FROM pg_stat_activity WHERE pid<>pg_backend_pid()
          AND usename IN ('rol_datos','rol_api','rol_api_privado','rol_dbt','rol_airflow')) THEN
        RAISE EXCEPTION 'Migrate/restart legacy clients before disabling login roles';
      END IF;
      FOREACH name IN ARRAY ARRAY[
          'rol_datos','rol_api','rol_api_privado','rol_dbt','rol_airflow'] LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname=name) THEN
          EXECUTE format('ALTER ROLE %I NOLOGIN',name);
        END IF;
      END LOOP;
    END $$""")


def downgrade():
    raise RuntimeError("Reenabling historical logins requires explicit administrative review")
