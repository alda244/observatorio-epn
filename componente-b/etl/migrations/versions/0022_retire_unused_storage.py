"""Retire 20 unused trial/core/pipeline tables after exact evidence approval."""

from alembic import context, op
from sqlalchemy import text

from etl.bd.model_transition_v1 import UNUSED, drop_tables, retirement_gate

revision = "0022_retire_unused_storage"
down_revision = "0021_gold_storage"
branch_labels = None
depends_on = None


def upgrade():
    if context.is_offline_mode():
        raise RuntimeError("Retirement requires online evidence gates")
    c = op.get_bind()
    retirement_gate(c, UNUSED, context.get_x_argument(as_dictionary=True))
    for name in (
        "core_attribute_conflict",
        "core_attribute_difference",
        "core_attribute_claim",
        "core_identifier_conflict",
        "core_company_history",
    ):
        c.execute(text(f"DROP VIEW IF EXISTS public.{name} RESTRICT"))
    drop_tables(c, UNUSED)


def downgrade():
    raise RuntimeError("Historical reconstruction needs a separately reviewed procedure")
