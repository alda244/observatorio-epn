"""Retire eleven duplicate control/Silver relations after consumer migration."""

from alembic import context, op
from sqlalchemy import text

from etl.bd.model_transition_v1 import CONTROL, drop_tables, retirement_gate

revision = "0025_retire_control_storage"
down_revision = "0024_publication_cutover"
branch_labels = None
depends_on = None


def upgrade():
    if context.is_offline_mode():
        raise RuntimeError("Online evidence gates required")
    c = op.get_bind()
    retirement_gate(c, CONTROL, context.get_x_argument(as_dictionary=True))
    drop_tables(c, CONTROL)
    for name in (
        "control_audit_watermark",
        "control_guard_watermark",
        "control_guard_execution",
        "control_guard_result",
    ):
        c.execute(text(f"DROP FUNCTION IF EXISTS public.{name}() RESTRICT"))
    # control_immutable_row remains: publication/resources still use its guard.


def downgrade():
    raise RuntimeError("Archived control evidence requires reviewed forward recovery")
