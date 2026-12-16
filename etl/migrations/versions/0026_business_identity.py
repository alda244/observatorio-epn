"""Stable enterprise reference, compatible API and preserved ranking contract."""

from alembic import context, op
from sqlalchemy import text

revision = "0026_business_identity"
down_revision = "0025_retire_control_storage"
branch_labels = None
depends_on = None


def upgrade():
    if context.is_offline_mode():
        raise RuntimeError("Online identity checks required")
    c = op.get_bind()
    c.execute(text("SET LOCAL lock_timeout='3s'"))
    c.execute(text("ALTER TABLE public.empresa RENAME TO empresa_referencia"))
    c.execute(
        text("""ALTER TABLE public.empresa_referencia
        ADD COLUMN legacy_member boolean NOT NULL DEFAULT true,
        ADD COLUMN identity_release_key bigint REFERENCES public.gold_release(release_key)""")
    )
    if c.scalar(
        text("""SELECT EXISTS(SELECT 1 FROM public.gold_empresa e
        WHERE e.release_key=(SELECT p.gold_release_key FROM public.publication_active a
            JOIN public.publication_release p ON p.id=a.release_id
            WHERE a.product_id='gold.local' AND a.period='historico'
              AND a.population='cohorte' AND a.channel='private')
        AND NOT EXISTS(SELECT 1 FROM public.empresa_referencia x
            WHERE x.expediente=e.expediente)
        AND (e.nombre IS NULL OR e.ciiu IS NULL OR e.categoria_referencia IS NULL))""")
    ):
        raise ValueError("Missing Gold identity: no fabricated attribute allowed")
    c.execute(
        text("""INSERT INTO public.empresa_referencia
        (expediente,ruc,nombre,ciiu,grupo,legacy_member,identity_release_key)
        SELECT e.expediente,e.ruc_referencia,e.nombre,e.ciiu,
               e.categoria_referencia,false,e.release_key
        FROM public.gold_empresa e
        WHERE e.release_key=(SELECT p.gold_release_key FROM public.publication_active a
            JOIN public.publication_release p ON p.id=a.release_id
            WHERE a.product_id='gold.local' AND a.period='historico'
              AND a.population='cohorte' AND a.channel='private')
        ON CONFLICT(expediente) DO NOTHING""")
    )
    columns = c.scalars(
        text("""SELECT attname FROM pg_attribute
        WHERE attrelid='public.empresa_referencia'::regclass AND attnum>0
        AND NOT attisdropped AND attname NOT IN ('legacy_member','identity_release_key')
            ORDER BY attnum""")
    ).all()
    c.execute(
        text(
            "CREATE VIEW public.empresa AS SELECT "
            + ",".join(columns)
            + " FROM public.empresa_referencia WHERE legacy_member"
        )
    )
    c.execute(
        text("GRANT SELECT ON public.empresa TO rol_api,rol_dbt,rol_release,rol_serving_private")
    )
    # v_empresa's parsed dependency follows the renamed table, including new
    # registered identities. Membership continues to come exclusively from Gold.
    c.execute(
        text("CREATE OR REPLACE VIEW public.v_empresa_referencia AS SELECT * FROM public.v_empresa")
    )

    preserve_ranking_contract(c)


def preserve_ranking_contract(c):
    """Keep the shared ranking contract physical and immutable, including fresh installs."""
    c.execute(
        text("""CREATE FUNCTION public.guard_legacy_figures() RETURNS trigger
        LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION
        'Frozen ranking contract: financial writes belong to Gold'; END $$;
        CREATE TRIGGER frozen_ranking BEFORE INSERT OR UPDATE OR DELETE
        ON public.cifras_anuales FOR EACH ROW EXECUTE FUNCTION public.guard_legacy_figures()""")
    )


def downgrade():
    raise RuntimeError("Stable identity consolidation requires reviewed forward recovery")
