"""Persist the identity evidence level of each verified company website."""

from alembic import op

revision = "0035_profile_identity_level"
down_revision = "0034_profile_history_values"
branch_labels = depends_on = None


def upgrade():
    op.execute("""
        SET LOCAL lock_timeout = '5s';
        ALTER TABLE public.perfil_empresa
          ADD COLUMN nivel_identidad TEXT,
          ADD CONSTRAINT perfil_empresa_nivel_identidad_check CHECK (
            nivel_identidad IS NULL OR nivel_identidad IN (
              'identidad_juridica_confirmada', 'marca_comercial', 'dominio_compartido',
              'identidad_contradictoria', 'evidencia_insuficiente'
            )
          );
    """)


def downgrade():
    op.execute("""
        ALTER TABLE public.perfil_empresa
          DROP CONSTRAINT perfil_empresa_nivel_identidad_check,
          DROP COLUMN nivel_identidad;
    """)
