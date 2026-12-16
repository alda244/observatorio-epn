"""Replace only two proven derived tables; explicit manual approval required.

0020 prepares parallel views. This revision is never applied automatically by
the application or Compose. Every gate and DDL operation shares one transaction.
"""

from alembic import context, op
from sqlalchemy import text

revision = "0021_gold_storage"
down_revision = "0020_gold_projections"
branch_labels = None
depends_on = None

RELATIONS = (
    ("gold_cobertura_empresa_anio", "gold_coverage_projection"),
    ("gold_panel_comun_observado", "gold_common_panel_projection"),
)


def upgrade():
    if context.is_offline_mode():
        raise RuntimeError("0021 requires online transactional equivalence gates")
    c = op.get_bind()
    if c.scalar(text("SELECT current_database()")) != "observatorio_local":
        raise ValueError("Expected observatorio_local")
    if c.scalar(text("SELECT current_user")) != "postgres":
        raise ValueError("Expected the approved local postgres connection")
    c.execute(text("SET LOCAL lock_timeout='3s'"))
    c.execute(text("SET LOCAL statement_timeout='20s'"))
    # Stop new releases while ordinal mappings and artifact references are checked.
    c.execute(
        text("""LOCK TABLE public.gold_release,public.gold_artifact,
        public.gold_empresa,public.gold_empresa_anio IN SHARE MODE""")
    )
    populated = c.scalar(text("SELECT EXISTS(SELECT 1 FROM public.gold_release)"))
    approved = context.get_x_argument(as_dictionary=True).get("approve_gold_retirement") == "true"
    if populated and not approved:
        raise ValueError("Manual approval required: -x approve_gold_retirement=true")
    c.execute(text("SET LOCAL search_path=pg_catalog"))
    catalog = c.scalar(text("SELECT to_regclass('public.v_gold_dataset')"))
    if catalog:
        definition = c.scalar(text("SELECT pg_get_viewdef('public.v_gold_dataset'::regclass,true)"))
        if "pg_index" in definition:
            raise ValueError("Build the logical-key dbt catalog before retiring physical tables")
    # Unsupported rule versions may not silently produce an empty projection.
    if c.scalar(
        text("""SELECT EXISTS(SELECT 1 FROM public.gold_release
        WHERE rule_version <> 'master-v3-approved/local-gold-v1')""")
    ):
        raise ValueError("Unsupported coverage period; prepare a new storage contract")
    for original, projection in RELATIONS:
        signatures = []
        for relation in (original, projection):
            signatures.append(
                list(
                    c.execute(
                        text("""SELECT attname,atttypid,atttypmod
                FROM pg_attribute WHERE attrelid=to_regclass(:name)
                AND attnum>0 AND NOT attisdropped ORDER BY attnum"""),
                        {"name": "public." + relation},
                    )
                )
            )
        if not signatures[0] or signatures[0] != signatures[1]:
            raise ValueError("Projection column/type order differs: " + original)
        if c.scalar(
            text(f"""SELECT EXISTS(
            (SELECT * FROM public.{original} EXCEPT ALL SELECT * FROM public.{projection})
            UNION ALL
            (SELECT * FROM public.{projection} EXCEPT ALL SELECT * FROM public.{original}))""")
        ):
            raise ValueError("Projection values or row locators differ: " + original)
        # Replace only the known lossless dbt wrapper, preserving its OID/ACL.
        wrapper = "v_" + original
        if c.scalar(text("SELECT to_regclass(:name)"), {"name": "public." + wrapper}):
            definition = c.scalar(
                text("SELECT pg_get_viewdef(to_regclass(:name),true)"),
                {"name": "public." + wrapper},
            )
            source = "public." + original
            if source not in definition:
                raise ValueError("Unexpected dbt wrapper dependency: " + wrapper)
            c.execute(
                text(
                    f"CREATE OR REPLACE VIEW public.{wrapper} AS "
                    + definition.replace(source, "public." + projection)
                )
            )
        # Any unreviewed dependency aborts the whole transaction. Never CASCADE.
        c.execute(text(f"DROP TABLE public.{original} RESTRICT"))
        c.execute(text(f"ALTER VIEW public.{projection} RENAME TO {original}"))


def downgrade():
    raise RuntimeError("Table rematerialization requires a separately reviewed recovery procedure")
