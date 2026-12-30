"""Persist public corporate contact fields with extraction provenance."""

from alembic import op

revision = "0033_profile_contacts"
down_revision = "0032_company_directory"
branch_labels = depends_on = None


def upgrade():
    op.execute("""
        SET LOCAL lock_timeout = '5s';
        ALTER TABLE public.perfil_empresa
          ADD COLUMN correo_corporativo TEXT,
          ADD COLUMN correo_corporativo_fuente TEXT,
          ADD COLUMN telefono TEXT,
          ADD COLUMN telefono_fuente TEXT;
    """)


def downgrade():
    raise RuntimeError("La reversión descartaría evidencia de contacto corporativo")
