"""Tipo de producto histórico para el serving privado existente."""

from alembic import op

revision = "0015_history_serving_kind"
down_revision = "0014_history_backfill"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE serving.release_index DROP CONSTRAINT release_index_kind_check")
    op.execute(
        "ALTER TABLE serving.release_index ADD CONSTRAINT release_index_kind_check "
        "CHECK(kind IN ('scvs_financial','synthetic','historical_summary'))"
    )


def downgrade():
    # Rechaza el downgrade si hay índices históricos; no elimina datos para forzarlo.
    op.execute("ALTER TABLE serving.release_index DROP CONSTRAINT release_index_kind_check")
    op.execute(
        "ALTER TABLE serving.release_index ADD CONSTRAINT release_index_kind_check "
        "CHECK(kind IN ('scvs_financial','synthetic'))"
    )
