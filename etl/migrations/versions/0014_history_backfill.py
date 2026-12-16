"""Silver financiero histórico inmutable; Gold es responsabilidad de dbt."""

from pathlib import Path

from alembic import op

revision = "0014_history_backfill"
down_revision = "0013_financial_history"
branch_labels = None
depends_on = None


def upgrade():
    op.execute((Path(__file__).resolve().parents[1] / "sql/0014_history_backfill.sql").read_text())


def downgrade():
    op.execute(
        "ALTER DEFAULT PRIVILEGES FOR ROLE rol_dbt IN SCHEMA analytics "
        "REVOKE SELECT ON TABLES FROM rol_release; "
        "REVOKE USAGE,CREATE ON SCHEMA analytics FROM rol_dbt; DROP TABLE "
        "staging.history_silver; DROP TABLE staging.history_load"
    )
    # analytics es propiedad dbt: no eliminar sus tablas ni su esquema.
