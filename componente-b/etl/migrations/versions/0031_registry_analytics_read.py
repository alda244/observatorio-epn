"""Allow dbt-owned analytical views to read official company source records."""

from alembic import op

revision = "0031_registry_analytics_read"
down_revision = "0030_source_records"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("GRANT SELECT ON public.registro_empresa_fuente TO rol_dbt")


def downgrade():
    op.execute("REVOKE SELECT ON public.registro_empresa_fuente FROM rol_dbt")
