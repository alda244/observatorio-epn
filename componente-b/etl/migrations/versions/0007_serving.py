"""Índice inmutable de releases para lectura API, con vistas por canal."""

from pathlib import Path

from alembic import op

revision = "0007_serving"
down_revision = "0006_releases"
branch_labels = None
depends_on = None


def upgrade():
    op.execute((Path(__file__).resolve().parents[1] / "sql/0007_serving.sql").read_text())


def downgrade():
    op.execute("DROP SCHEMA serving CASCADE")
