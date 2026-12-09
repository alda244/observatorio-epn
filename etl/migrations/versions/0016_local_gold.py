"""Lossless relational projection of validated local Gold; no data loading."""

from pathlib import Path

from alembic import op

revision = "0016_local_gold"
down_revision = "0015_history_serving_kind"
branch_labels = None
depends_on = None


def upgrade():
    op.execute((Path(__file__).resolve().parents[1] / "sql/0016_local_gold.sql").read_text())


def downgrade():
    # Never discard imported releases to force a downgrade.
    op.execute("""DO $$ BEGIN
      IF EXISTS (SELECT 1 FROM gold.release) THEN
        RAISE EXCEPTION 'Gold releases exist; downgrade requires explicit retention review';
      END IF;
    END $$""")
    op.execute('DROP TABLE gold."medida_conciliada"')
    op.execute('DROP TABLE gold."ratio_oficial"')
    op.execute('DROP TABLE gold."medida_observada"')
    op.execute('DROP TABLE gold."observacion_fuente"')
    op.execute('DROP TABLE gold."indicador"')
    op.execute('DROP TABLE gold."panel_comun_variables"')
    op.execute('DROP TABLE gold."panel_comun_observado"')
    op.execute('DROP TABLE gold."empresa_anio"')
    op.execute('DROP TABLE gold."cobertura_empresa_anio"')
    op.execute('DROP TABLE gold."referencias_fuentes"')
    op.execute('DROP TABLE gold."reem_tabulados_oficiales"')
    op.execute('DROP TABLE gold."reem_estadistica"')
    op.execute('DROP TABLE gold."indicador_categoria"')
    op.execute('DROP TABLE gold."empresa"')
    op.execute('DROP TABLE gold."catalogo_homologacion"')
    op.execute('DROP TABLE gold."catalogo_diccionario"')
    op.execute('DROP TABLE gold."catalogo_cuentas"')
    op.execute('DROP TABLE gold."bce_serie"')
    op.execute('DROP TABLE gold."agregado_cohorte"')
    op.execute('DROP TABLE gold."artifact"')
    op.execute('DROP TABLE gold."release"')
    op.execute("DROP FUNCTION gold.guard_dataset(); DROP FUNCTION gold.guard_release()")
    op.execute("DROP SCHEMA gold RESTRICT")
