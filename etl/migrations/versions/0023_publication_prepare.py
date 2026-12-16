"""Consolidate immutable publication metadata and import Gold activation history."""

from importlib.resources import files
from uuid import NAMESPACE_URL, uuid5

from alembic import context, op
from sqlalchemy import text

revision = "0023_publication_prepare"
down_revision = "0022_retire_unused_storage"
branch_labels = None
depends_on = None


def upgrade():
    if context.is_offline_mode():
        raise RuntimeError("Publication preparation requires transactional checks")
    c = op.get_bind()
    c.execute(text("SET LOCAL lock_timeout='3s'"))
    c.execute(text("SET LOCAL timezone='UTC'"))
    c.execute(text("LOCK TABLE public.publication_release IN ACCESS EXCLUSIVE MODE"))
    columns = c.scalars(
        text("""SELECT attname FROM pg_attribute
        WHERE attrelid='public.publication_release'::regclass AND attnum>0
        AND NOT attisdropped ORDER BY attnum""")
    ).all()
    original = sorted(
        c.scalars(text("SELECT row_to_json(t)::text FROM public.publication_release t"))
    )
    trigger = c.scalar(
        text("""SELECT pg_get_triggerdef(oid) FROM pg_trigger
        WHERE tgrelid='public.publication_release'::regclass AND tgname='immutable'
        AND tgenabled='O'""")
    )
    if not trigger:
        raise ValueError("Expected immutable release trigger")
    c.execute(
        text("""ALTER TABLE public.publication_release
        ADD COLUMN product_definition jsonb,
        ADD COLUMN build_seal jsonb,
        ADD COLUMN input_contracts jsonb NOT NULL DEFAULT '[]',
        ADD COLUMN legacy_index jsonb,
        ADD COLUMN gold_release_key bigint REFERENCES public.gold_release(release_key),
        ADD CONSTRAINT publication_gold_scope
        UNIQUE(product_id,period,population,gold_release_key)""")
    )
    # Exclusive lock + unchanged original-row gate; the immutable guard is restored
    # before commit. No original value is updated and no other guard is touched.
    c.execute(text("DROP TRIGGER immutable ON public.publication_release"))
    c.execute(
        text("""UPDATE public.publication_release r SET
        product_definition=(SELECT definition FROM public.publication_product p
            WHERE p.id=r.product_id),
        build_seal=(SELECT to_jsonb(b) FROM public.publication_build b WHERE b.id=r.build_id),
        input_contracts=coalesce((SELECT jsonb_agg(to_jsonb(i) ORDER BY slot)
            FROM public.publication_release_input i WHERE i.release_id=r.id),'[]'),
        legacy_index=(SELECT to_jsonb(i) FROM public.serving_release_index i
            WHERE i.release_id=r.id)""")
    )
    c.execute(text(trigger))
    after = sorted(
        c.scalars(
            text(
                "SELECT row_to_json(t)::text FROM (SELECT "
                + ",".join(columns)
                + " FROM public.publication_release) t"
            )
        )
    )
    if after != original:
        raise ValueError("Original publication rows changed")
    c.execute(
        text("ALTER TABLE public.publication_release ALTER COLUMN product_definition SET NOT NULL")
    )
    constraints = c.scalars(
        text("""SELECT conname FROM pg_constraint
        WHERE conrelid='public.publication_release'::regclass AND contype='f'
        AND confrelid IN ('public.publication_product'::regclass,
                          'public.publication_build'::regclass)""")
    ).all()
    for name in constraints:
        c.execute(text('ALTER TABLE public.publication_release DROP CONSTRAINT "' + name + '"'))
    c.execute(text("ALTER TABLE public.publication_release ALTER COLUMN build_id DROP NOT NULL"))
    c.execute(
        text("""ALTER TABLE public.publication_release ADD CONSTRAINT publication_metadata_kind
        CHECK (jsonb_typeof(product_definition)='object'
           AND jsonb_typeof(input_contracts)='array'
           AND ((gold_release_key IS NOT NULL AND product_definition->>'kind'='gold'
                AND build_id IS NULL)
           OR (gold_release_key IS NULL AND build_seal IS NOT NULL
               AND product_definition->>'kind' IN ('synthetic','scvs_financial'))) IS TRUE)""")
    )
    gold = c.execute(
        text(
            "SELECT release_key,release_id FROM public.gold_release "
            "WHERE integration_state='validated' ORDER BY release_key"
        )
    ).all()
    mapping = {}
    for key, fingerprint in gold:
        identity = str(uuid5(NAMESPACE_URL, "observatorio-gold:" + fingerprint))
        mapping[fingerprint] = identity
        c.execute(
            text("""INSERT INTO public.publication_release
            (id,product_id,period,population,identity_sha256,manifest,product_definition,gold_release_key)
            VALUES(:id,'gold.local','historico','cohorte',:hash,
              jsonb_build_object('fingerprint',CAST(:hash AS text),
                  'quality_approved',true,'publication_eligible',false),
              '{"kind":"gold"}',:key)"""),
            dict(id=identity, hash=fingerprint, key=key),
        )
    previous = {}
    for row in c.execute(
        text("SELECT * FROM public.publication_gold_activation ORDER BY channel,generation")
    ).mappings():
        identifier = mapping[row["release_id"]]
        c.execute(
            text("""INSERT INTO public.publication_event(product_id,period,population,channel,
            generation,action,previous_id,release_id,actor,reason,payload,created_at)
            VALUES('gold.local','historico','cohorte',:channel,:generation,'promote',:previous,
            :id,:actor,:reason,
            jsonb_build_object('fingerprint',CAST(:fingerprint AS text)),:created)"""),
            dict(
                channel=row["channel"],
                generation=row["generation"],
                previous=previous.get(row["channel"]),
                id=identifier,
                actor=row["actor"],
                reason=row["reason"],
                fingerprint=row["release_id"],
                created=row["created_at"],
            ),
        )
        previous[row["channel"]] = identifier
    c.execute(text(files("etl.contracts").joinpath("definitions/publication_v2.sql").read_text()))
    c.execute(
        text("""CREATE VIEW public.v_empresa_referencia AS SELECT * FROM public.v_empresa;
        GRANT SELECT ON public.v_empresa_referencia TO rol_api,rol_serving_private,rol_dbt;
        GRANT SELECT ON public.publication_active_projection,
                        public.publication_gold_activation_projection
        TO rol_datos,rol_release,rol_dbt,rol_serving_private""")
    )


def downgrade():
    raise RuntimeError("Consolidated evidence requires a reviewed forward recovery")
