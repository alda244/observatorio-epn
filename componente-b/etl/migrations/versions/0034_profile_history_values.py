"""Persist corporate history and values with extraction provenance."""

from alembic import op

revision = "0034_profile_history_values"
down_revision = "0033_profile_contacts"
branch_labels = depends_on = None


def upgrade():
    op.execute("""
        SET LOCAL lock_timeout = '5s';
        ALTER TABLE public.perfil_empresa
          ADD COLUMN historia TEXT,
          ADD COLUMN historia_fuente TEXT,
          ADD COLUMN valores TEXT,
          ADD COLUMN valores_fuente TEXT;
    """)


def downgrade():
    raise RuntimeError("La reversión descartaría evidencia de historia y valores corporativos")
