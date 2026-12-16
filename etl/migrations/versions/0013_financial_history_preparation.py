"""Catálogo histórico y ensayo tipado, independientes de Silver/Gold productivo."""

from pathlib import Path

from alembic import op

revision = "0013_financial_history"
down_revision = "0012_core_comparable_claims"
branch_labels = None
depends_on = None


def upgrade():
    op.execute((Path(__file__).resolve().parents[1] / "sql/0013_financial_history.sql").read_text())


def downgrade():
    op.execute(
        "DROP TABLE staging.history_trial_measure; DROP TABLE staging.history_trial_observation; "
        "DROP TABLE staging.history_trial_batch; DROP TABLE control.financial_preparation; "
        "DROP TABLE control.financial_variable; DROP TABLE control.financial_contract"
    )
