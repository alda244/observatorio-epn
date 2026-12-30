"""Partial covering index of key Gold measures by concept and year for analytic reads.

Only adds an index: Gold rows, formulas and releases are unchanged."""

from alembic import op

revision = "0037_gold_measure_concept_index"
down_revision = "0036_registry_updated_index"
branch_labels = depends_on = None


def upgrade():
    op.execute("""
        SET LOCAL lock_timeout = '30s';
        CREATE INDEX IF NOT EXISTS gold_medida_conciliada_concepto_idx
          ON public.gold_medida_conciliada (release_key, concept, scope, anio)
          INCLUDE (expediente, status, value_exact)
          WHERE concept IN ('ventas', 'activo', 'pasivo', 'patrimonio', 'utilidad_neta',
                            'empleados');
    """)


def downgrade():
    op.execute("DROP INDEX IF EXISTS public.gold_medida_conciliada_concepto_idx")
