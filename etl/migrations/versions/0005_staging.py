"""Snapshot de staging MB-08; dbt posee modelos, Alembic solo contratos físicos."""

from pathlib import Path

from alembic import op

revision = "0005_staging"
down_revision = "0004_control_history"
branch_labels = None
depends_on = None


def upgrade():
    op.execute((Path(__file__).resolve().parents[1] / "sql/0005_staging.sql").read_text())


def downgrade():
    op.execute(
        "DROP TABLE staging.financial_silver; "
        "DROP TABLE staging.financial_load; DROP SCHEMA staging"
    )
    # analytics es propiedad dbt: no eliminar sus tablas ni su esquema.
