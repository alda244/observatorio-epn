"""Company Profiles directory table; additive, independent of Gold releases."""

from pathlib import Path

from alembic import op

revision = "0028_company_profiles"
down_revision = "0027_airflow_layout"
branch_labels = None
depends_on = None


def upgrade():
    op.execute((Path(__file__).resolve().parents[1] / "sql/0028_company_profiles.sql").read_text())


def downgrade():
    op.execute("DROP TABLE public.perfil_empresa")
