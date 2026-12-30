"""Historial de watermarks y endurecimiento de cuarentena, sin borrar registros."""

from pathlib import Path

from alembic import op

revision = "0004_control_history"
down_revision = "0003_control"
branch_labels = None
depends_on = None


def upgrade():
    path = Path(__file__).resolve().parents[1] / "sql/0004_control_history.sql"
    op.execute(path.read_text())


def downgrade():
    op.execute("""DROP TRIGGER watermark_audit ON control.watermark;
        DROP FUNCTION control.audit_watermark();
        DROP TABLE control.watermark_history;""")
    # Recuperar las dos funciones de la revisión anterior, que permanece congelada.
    previous = Path(__file__).resolve().parents[1] / "sql/0003_control.sql"
    sql = previous.read_text()
    for name in ("guard_result", "guard_watermark"):
        start = sql.index(f"CREATE FUNCTION control.{name}()")
        end = sql.index("END $$;", start) + len("END $$;")
        op.execute(sql[start:end].replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1))
