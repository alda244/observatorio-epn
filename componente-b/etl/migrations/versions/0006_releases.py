"""Productos y releases inmutables; punteros/eventos transaccionales MB-09."""

from pathlib import Path

from alembic import op

revision = "0006_releases"
down_revision = "0005_staging"
branch_labels = None
depends_on = None


def upgrade():
    op.execute((Path(__file__).resolve().parents[1] / "sql/0006_releases.sql").read_text())


def downgrade():
    op.execute("DROP SCHEMA publication CASCADE")
