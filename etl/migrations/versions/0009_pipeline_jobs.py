"""Ledger de orquestación por fuente/edición/ejercicio; no administra metadata Airflow."""

from pathlib import Path

from alembic import op

revision = "0009_pipeline_jobs"
down_revision = "0008_serving_pages"
branch_labels = None
depends_on = None


def upgrade():
    op.execute((Path(__file__).resolve().parents[1] / "sql/0009_pipeline_jobs.sql").read_text())


def downgrade():
    op.execute(
        "DROP TABLE control.pipeline_observation; DROP TABLE control.pipeline_attempt; "
        "DROP TABLE control.pipeline_checkpoint; DROP TABLE control.pipeline_job"
    )
