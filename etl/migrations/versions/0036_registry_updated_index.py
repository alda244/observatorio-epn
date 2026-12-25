"""Index the last-update timestamp of source registries for freshness checks."""

from alembic import op

revision = "0036_registry_updated_index"
down_revision = "0035_profile_identity_level"
branch_labels = depends_on = None


def upgrade():
    op.execute("""
        SET LOCAL lock_timeout = '30s';
        CREATE INDEX IF NOT EXISTS registro_empresa_fuente_actualizado_idx
          ON public.registro_empresa_fuente (actualizado_en);
    """)


def downgrade():
    op.execute("DROP INDEX IF EXISTS public.registro_empresa_fuente_actualizado_idx")
