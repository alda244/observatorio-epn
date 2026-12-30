"""Retire SQL copies; archive proven fixtures and preserve real publication integrity."""

import re
from pathlib import Path

from alembic import context, op
from sqlalchemy import text

from etl.bd.model_transition_v1 import PUBLICATION, drop_tables, retirement_gate
from etl.bd.publication_archive_v1 import archive_fixtures, hide_archived
from etl.bd.publication_files_v1 import verify_publication_files
from etl.storage import LocalStore

revision = "0024_publication_cutover"
down_revision = "0023_publication_prepare"
branch_labels = None
depends_on = None


def upgrade():
    if context.is_offline_mode():
        raise RuntimeError("Online evidence and file verification required")
    c = op.get_bind()
    args = context.get_x_argument(as_dictionary=True)
    evidence = retirement_gate(c, PUBLICATION, args)
    c.execute(text("LOCK TABLE public.publication_release IN ACCESS EXCLUSIVE MODE"))
    c.execute(
        text("""LOCK TABLE public.publication_event,public.publication_distribution,
        public.control_resource IN SHARE MODE""")
    )
    # Active pointers must agree exactly with their event-derived replacements.
    if c.scalar(
        text("""SELECT EXISTS(
      (SELECT * FROM public.publication_active EXCEPT ALL
       SELECT * FROM public.publication_active_projection WHERE product_id<>'gold.local')
      UNION ALL
      (SELECT * FROM public.publication_active_projection WHERE product_id<>'gold.local'
       EXCEPT ALL SELECT * FROM public.publication_active))""")
    ):
        raise ValueError("Legacy active pointers do not match events")
    c.execute(text("SET LOCAL search_path=pg_catalog"))
    archived = archive_fixtures(c, evidence, args)
    # Only approved historical fixtures may lack files. Any real publication
    # still requires actual hashes, sizes and complete SQL/Parquet equivalence.
    store = (
        LocalStore(Path(args["storage_root"]), create=False) if args.get("storage_root") else None
    )
    verify_publication_files(c, store, archived_release_ids=archived)
    hide_archived(c)
    # Reorient known wrappers while preserving ownership/ACL and external shape.
    wrappers = ("v_gold_release", "serving_v_public_active", "serving_v_private_active")
    for wrapper in wrappers:
        if c.scalar(text("SELECT to_regclass(:name)"), {"name": "public." + wrapper}):
            sql = c.scalar(
                text("SELECT pg_get_viewdef(to_regclass(:name),true)"),
                {"name": "public." + wrapper},
            )
            sql = re.sub(
                r"(\bFROM\s+)public\.publication_gold_activation\b",
                r"\1public.publication_gold_activation_projection AS publication_gold_activation",
                sql,
            )
            sql = re.sub(
                r"\bpublic\.publication_active\b", "public.publication_active_projection", sql
            )
            c.execute(text(f"CREATE OR REPLACE VIEW public.{wrapper} AS " + sql))
    for channel in ("public", "private"):
        c.execute(
            text(
                f"DROP FUNCTION IF EXISTS public.serving_page_{channel}"
                "(uuid,bigint,integer,text,boolean) RESTRICT"
            )
        )
        c.execute(text(f"DROP VIEW public.serving_v_{channel}_records RESTRICT"))
    drop_tables(c, PUBLICATION)
    c.execute(text("ALTER VIEW public.publication_active_projection RENAME TO publication_active"))
    c.execute(
        text(
            "ALTER VIEW public.publication_gold_activation_projection "
            "RENAME TO publication_gold_activation"
        )
    )
    c.execute(text("DROP FUNCTION IF EXISTS public.publication_guard_active() RESTRICT"))


def downgrade():
    raise RuntimeError("Archived legacy data requires reviewed forward recovery")
