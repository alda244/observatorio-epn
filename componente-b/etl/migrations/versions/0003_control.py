"""Control privado y trazabilidad aditiva; sin cambios al serving existente."""

from pathlib import Path

from alembic import op

revision = "0003_control"
down_revision = "0002_public_schema"
branch_labels = None
depends_on = None


def upgrade():
    sql = Path(__file__).resolve().parents[1] / "sql/0003_control.sql"
    op.execute(sql.read_text())


def downgrade():
    # Solo en ensayo aislado: elimina exclusivamente el esquema añadido por esta revisión.
    op.execute("DROP SCHEMA control CASCADE")
