"""Isolate existing Airflow metadata in the same database without copying data."""

import json
import logging

from alembic import context, op

from etl.bd.airflow_layout_v1 import move_airflow

revision = "0027_airflow_layout"
down_revision = "0026_business_identity"
branch_labels = None
depends_on = None


def upgrade():
    if context.is_offline_mode():
        raise RuntimeError("0027 requires online object/data equivalence and session checks")
    result = move_airflow(
        op.get_bind(),
        approved=(
            context.get_x_argument(as_dictionary=True).get("approve_airflow_schema_move") == "true"
        ),
    )
    logging.getLogger("alembic.runtime.migration").info("Airflow layout: %s", json.dumps(result))


def downgrade():
    raise RuntimeError("Airflow schema rollback requires a reviewed forward migration")
