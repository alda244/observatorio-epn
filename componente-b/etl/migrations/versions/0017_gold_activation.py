"""Explicit, auditable Gold activation; no financial data writes."""

from pathlib import Path

from alembic import op

revision = "0017_gold_activation"
down_revision = "0016_local_gold"
branch_labels = None
depends_on = None


def upgrade():
    op.execute((Path(__file__).resolve().parents[1] / "sql/0017_gold_activation.sql").read_text())


def downgrade():
    op.execute("""DO $$ BEGIN
      IF EXISTS (SELECT 1 FROM publication.gold_activation) THEN
        RAISE EXCEPTION 'Activation history exists; retention review required';
      END IF;
    END $$""")
    op.execute("DROP TABLE publication.gold_activation")
