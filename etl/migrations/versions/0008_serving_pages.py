"""Páginas indexadas dentro de la frontera de autorización SQL."""

from pathlib import Path

from alembic import op

revision = "0008_serving_pages"
down_revision = "0007_serving"
branch_labels = None
depends_on = None


def upgrade():
    op.execute((Path(__file__).resolve().parents[1] / "sql/0008_serving_pages.sql").read_text())


def downgrade():
    op.execute(
        "DROP FUNCTION serving.page_public(uuid,bigint,integer,text,boolean); "
        "DROP FUNCTION serving.page_private(uuid,bigint,integer,text,boolean)"
    )
