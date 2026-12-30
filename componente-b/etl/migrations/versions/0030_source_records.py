"""Additive table for official SRI and SERCOP company source records."""

from pathlib import Path

from alembic import op

revision = "0030_source_records"
down_revision = "0029_bce_pib"
branch_labels = None
depends_on = None


def upgrade():
    op.execute((Path(__file__).resolve().parents[1] / "sql/0030_source_records.sql").read_text())


def downgrade():
    op.execute("DROP TABLE public.registro_empresa_fuente")
