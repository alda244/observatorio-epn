"""Serie de contexto independiente de las versiones Gold."""

from alembic import op

revision = "0029_bce_pib"
down_revision = "0028_company_profiles"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE public.bce_pib_nominal (
            anio smallint PRIMARY KEY CHECK (anio BETWEEN 2012 AND 2025),
            millones_usd numeric(20,9) NOT NULL CHECK (millones_usd > 0),
            metodo text NOT NULL,
            fuentes jsonb NOT NULL
        )
    """)
    op.execute("GRANT SELECT ON public.bce_pib_nominal TO rol_dbt")


def downgrade():
    op.execute("DROP TABLE public.bce_pib_nominal")
