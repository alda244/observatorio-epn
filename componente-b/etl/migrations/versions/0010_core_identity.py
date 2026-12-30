"""Identidad central y observaciones documentadas; no cambia las tablas legacy."""

from pathlib import Path

from alembic import op

revision = "0010_core_identity"
down_revision = "0009_pipeline_jobs"
branch_labels = None
depends_on = None


def upgrade():
    op.execute((Path(__file__).resolve().parents[1] / "sql/0010_core_identity.sql").read_text())


def downgrade():
    op.execute("DROP SCHEMA core CASCADE")
