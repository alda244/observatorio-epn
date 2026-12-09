"""Prepare parallel Gold views; no table retirement or activation changes."""

from importlib.resources import files

from alembic import op

revision = "0020_gold_projections"
down_revision = "0019_public_layout"
branch_labels = None
depends_on = None


def upgrade():
    sql = files("etl.contracts").joinpath("definitions/gold_projections_v3.sql").read_text()
    op.execute(sql)
    op.execute("""GRANT SELECT ON public.gold_coverage_projection,
        public.gold_common_panel_projection TO rol_datos,rol_dbt,rol_release,rol_serving_private""")
    op.execute("ALTER VIEW public.gold_coverage_projection OWNER TO rol_datos")
    op.execute("ALTER VIEW public.gold_common_panel_projection OWNER TO rol_datos")


def downgrade():
    # RESTRICT is intentional: consumers must be migrated before reverting.
    op.execute("DROP VIEW public.gold_common_panel_projection RESTRICT")
    op.execute("DROP VIEW public.gold_coverage_projection RESTRICT")
