"""Resolve sealed local releases and explicitly activate validated SQL releases."""

import json
import re
from pathlib import Path

from sqlalchemy import text

from etl.bd.connection import require_local_postgres


def local_fingerprint(destination: Path, fingerprint: str | None = None) -> str:
    """Read the atomic pointer; exhaustive verification remains a separate gate."""
    value = fingerprint or json.loads((destination / "current.json").read_text())["fingerprint"]
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise ValueError("Invalid sealed Gold fingerprint")
    return value


def activate(engine, fingerprint: str, expected_generation: int, actor: str, reason: str):
    fingerprint = local_fingerprint(Path("."), fingerprint)
    if expected_generation < 0 or not actor.strip() or not reason.strip():
        raise ValueError("Expected generation, actor and reason are required")
    with engine.begin() as c:
        require_local_postgres(c)
        c.execute(text("SELECT pg_advisory_xact_lock(hashtextextended('gold:private:active',0))"))
        current = (
            c.execute(
                text("""SELECT g.release_id,e.generation
                FROM public.publication_event e
                JOIN public.publication_release r ON r.id=e.release_id
                JOIN public.gold_release g ON g.release_key=r.gold_release_key
                WHERE e.channel='private' AND r.product_id='gold.local'
                  AND r.period='historico' AND r.population='cohorte'
                ORDER BY e.generation DESC LIMIT 1""")
            )
            .mappings()
            .one_or_none()
        )
        generation = current["generation"] if current else 0
        if current and current["release_id"] == fingerprint:
            return {"fingerprint": fingerprint, "generation": generation, "reused": True}
        if generation != expected_generation:
            raise ValueError("Active generation changed; review before retrying")
        state = c.scalar(
            text("SELECT integration_state FROM public.gold_release WHERE release_id=:id"),
            {"id": fingerprint},
        )
        if state != "validated":
            raise ValueError("Only a committed validated Gold release can be activated")
        # Membership belongs to Gold; this registry supplies stable FK targets for
        # profiles and documents without overwriting historical reference attributes.
        if c.scalar(text("SELECT to_regclass('public.empresa_referencia')")):
            if c.scalar(
                text("""SELECT EXISTS(SELECT 1 FROM public.gold_empresa e
                JOIN public.gold_release g USING(release_key)
                WHERE g.release_id=:id AND NOT EXISTS(
                    SELECT 1 FROM public.empresa_referencia x WHERE x.expediente=e.expediente)
                AND (e.nombre IS NULL OR e.ciiu IS NULL OR e.categoria_referencia IS NULL))"""),
                {"id": fingerprint},
            ):
                raise ValueError("Missing Gold identity: no fabricated attribute allowed")
            c.execute(
                text("""INSERT INTO public.empresa_referencia
                (expediente,ruc,nombre,ciiu,grupo,legacy_member,identity_release_key)
                SELECT e.expediente,e.ruc_referencia,e.nombre,e.ciiu,
                       e.categoria_referencia,false,e.release_key
                FROM public.gold_empresa e JOIN public.gold_release g USING(release_key)
                WHERE g.release_id=:id ON CONFLICT(expediente) DO NOTHING"""),
                {"id": fingerprint},
            )
        from uuid import NAMESPACE_URL, uuid5

        key = c.scalar(
            text("SELECT release_key FROM public.gold_release WHERE release_id=:id"),
            {"id": fingerprint},
        )
        identifier = str(uuid5(NAMESPACE_URL, "observatorio-gold:" + fingerprint))
        c.execute(
            text("""INSERT INTO public.publication_release
            (id,product_id,period,population,identity_sha256,manifest,product_definition,gold_release_key)
            VALUES(:id,'gold.local','historico','cohorte',:hash,
              jsonb_build_object('fingerprint',CAST(:hash AS text),
                  'quality_approved',true,'publication_eligible',false),
              '{"kind":"gold"}',:key) ON CONFLICT DO NOTHING"""),
            dict(id=identifier, hash=fingerprint, key=key),
        )
        previous = None
        if current:
            previous = c.scalar(
                text(
                    "SELECT id FROM public.publication_release WHERE product_id='gold.local' "
                    "AND period='historico' AND population='cohorte' AND gold_release_key="
                    "(SELECT release_key FROM public.gold_release WHERE release_id=:id)"
                ),
                {"id": current["release_id"]},
            )
        c.execute(
            text("""INSERT INTO public.publication_event
            (product_id,period,population,channel,generation,action,previous_id,release_id,actor,reason,payload)
            VALUES('gold.local','historico','cohorte','private',:g,'promote',:previous,:id,:a,:r,
              jsonb_build_object('fingerprint',CAST(:hash AS text)))"""),
            dict(
                g=generation + 1,
                previous=previous,
                id=identifier,
                a=actor,
                r=reason,
                hash=fingerprint,
            ),
        )

    return {"fingerprint": fingerprint, "generation": generation + 1, "reused": False}
