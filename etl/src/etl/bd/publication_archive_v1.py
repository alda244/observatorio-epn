"""Reviewed historical fixture archival; never exempts a real publication.

Migration support for 0024: freeze once that revision is applied.
Original values remain immutable; only the new archive_record column is populated.
Serving payloads stay in the digest-verified pre-retirement evidence, not a SQL copy.
"""

import json
from collections import Counter

from sqlalchemy import text

from etl.bd.model_transition_v1 import digest


def authored_fixture(release):
    """Require independent, closed fixture markers; a product name alone is insufficient."""
    manifest = release.get("manifest") or {}
    build = release.get("build_seal") or {}
    source = manifest.get("input") or {}
    contract = source.get("contract") or {}
    return (
        release.get("gold_release_key") is None
        and str(release.get("product_id", "")).startswith("synthetic.")
        and release.get("population") == "synthetic"
        and (release.get("product_definition") or {}).get("kind") == "synthetic"
        and build.get("kind") == "synthetic"
        and (build.get("seal") or {}).get("authored_fixture") is True
        and (build.get("seal") or {}).get("input_sha256") == source.get("sha256")
        and contract.get("sha256") == source.get("sha256")
        and contract.get("institution") == "Observatorio EPN - fixtures sinteticos propios"
        and contract.get("resource_url") == "https://example.invalid/releases-fixtures"
        and contract.get("fields") == {"id": "integer", "value": "integer"}
        and contract.get("primary_key") == ["id"]
        and contract.get("nullable_fields") == []
        and contract.get("unit") == "synthetic integer"
        and contract.get("publication_restrictions") == ["synthetic_only"]
        and manifest.get("accounts") == 0
        and manifest.get("indicators") == 0
        and source.get("sha256") is not None
        and (
            release.get("legacy_index") is None
            or release["legacy_index"].get("kind") == "synthetic"
        )
    )


def serving_evidence(evidence, release_id):
    rows = sorted(
        raw
        for raw in evidence["tables"]["serving_record"]["rows"]
        if json.loads(raw)["release_id"] == str(release_id)
    )
    return {"rows": len(rows), "sha256": digest(rows)}


def archive_fixtures(c, evidence, arguments):
    releases = c.execute(text("SELECT * FROM public.publication_release")).mappings().all()
    fixtures = [r for r in releases if authored_fixture(r)]
    if fixtures and arguments.get("archive_historical_fixtures") != "true":
        raise ValueError("Specific archival approval required: archive_historical_fixtures=true")
    if fixtures and evidence is None:
        raise ValueError("Historical fixture archival requires preservation evidence")
    approved = set()
    if fixtures:
        original = evidence["tables"]["publication_release"]
        columns = ",".join('"' + col[0] + '"' for col in original["columns"])
        current = c.scalars(
            text(
                f"SELECT row_to_json(t)::text FROM (SELECT {columns} "
                "FROM public.publication_release) t"
            )
        ).all()
        if Counter(original["rows"]) - Counter(current):
            raise ValueError("Original publication evidence changed before archival")
        approved = {json.loads(raw)["id"] for raw in original["rows"]}
        if any(str(r["id"]) not in approved for r in fixtures):
            raise ValueError("Fixture was not included in the approved historical snapshot")
        for r in fixtures:
            records = [
                json.loads(raw)
                for raw in evidence["tables"]["serving_record"]["rows"]
                if json.loads(raw)["release_id"] == str(r["id"])
            ]
            index = r["legacy_index"]
            if index is not None and len(records) != index["record_count"]:
                raise ValueError("Fixture serving count differs from the archived index")
            for record in records:
                payload = record["payload"]
                if (
                    set(payload) != {"id", "value"}
                    or any(type(v) is not int for v in payload.values())
                    or payload["id"] != record["entity_id"]
                    or record["fiscal_year"] != int(r["period"])
                    or record["category"] is not None
                    or record["in_pilot"] is not None
                ):
                    raise ValueError("Serving contains data outside the closed fixture schema")
        # Distribution rows are preserved, including unavailable objects and their original hashes.
        ids = [str(r["id"]) for r in fixtures]
        before = sorted(
            raw
            for raw in evidence["tables"]["publication_distribution"]["rows"]
            if json.loads(raw)["release_id"] in ids
        )
        after = sorted(
            c.scalars(
                text("""SELECT row_to_json(t)::text
            FROM public.publication_distribution t
            WHERE release_id=ANY(CAST(:ids AS uuid[]))"""),
                {"ids": ids},
            )
        )
        if before != after:
            raise ValueError("Fixture distributions changed after preservation evidence")
    c.execute(
        text("""ALTER TABLE public.publication_release ADD COLUMN archive_record jsonb
        CHECK (archive_record IS NULL OR (
            archive_record->>'status'='archived_fixture'
            AND archive_record->>'availability'='not_served'
            AND archive_record->>'policy'='authored-fixtures-v1'
            AND archive_record->>'evidence_sha256' ~ '^[0-9a-f]{64}$') IS TRUE)""")
    )
    if fixtures:
        columns = c.scalars(
            text("""SELECT attname FROM pg_attribute
            WHERE attrelid='public.publication_release'::regclass AND attnum>0
            AND NOT attisdropped AND attname<>'archive_record' ORDER BY attnum""")
        ).all()
        projection = ",".join('"' + name + '"' for name in columns)
        query = text(
            f"SELECT row_to_json(t)::text FROM (SELECT {projection} "
            "FROM public.publication_release) t"
        )
        before = sorted(c.scalars(query))
        trigger = c.scalar(
            text("""SELECT pg_get_triggerdef(oid) FROM pg_trigger
            WHERE tgrelid='public.publication_release'::regclass AND tgname='immutable'
            AND tgenabled='O'""")
        )
        if not trigger:
            raise ValueError("Expected immutable release trigger")
        c.execute(text("DROP TRIGGER immutable ON public.publication_release"))
        for r in fixtures:
            record = dict(
                status="archived_fixture",
                availability="not_served",
                policy="authored-fixtures-v1",
                evidence_sha256=arguments["retirement_digest"],
                serving_evidence=serving_evidence(evidence, r["id"]),
            )
            c.execute(
                text("""UPDATE public.publication_release
                SET archive_record=CAST(:record AS jsonb) WHERE id=:id"""),
                {"id": r["id"], "record": json.dumps(record)},
            )
        c.execute(text(trigger))
        if before != sorted(c.scalars(query)):
            raise ValueError("Archival changed original publication values")
    return [str(r["id"]) for r in fixtures]


def hide_archived(c):
    # Filter AFTER choosing each scope's latest event: never fall back to an older release.
    c.execute(
        text("""CREATE OR REPLACE VIEW public.publication_active_projection AS
        WITH latest AS (
            SELECT DISTINCT ON (product_id,period,population,channel)
                   product_id,period,population,channel,release_id,generation
            FROM public.publication_event
            ORDER BY product_id,period,population,channel,generation DESC
        ) SELECT a.* FROM latest a JOIN public.publication_release r ON r.id=a.release_id
        WHERE r.archive_record IS NULL""")
    )
    for name in ("serving_v_private_versions", "serving_v_public_versions"):
        definition = c.scalar(
            text("SELECT pg_get_viewdef(to_regclass(:name),true)"), {"name": "public." + name}
        )
        definition = definition.rstrip().removesuffix(";")
        c.execute(
            text(
                f"CREATE OR REPLACE VIEW public.{name} WITH(security_barrier=true) AS "
                f"SELECT v.* FROM ({definition}) v JOIN public.publication_release r "
                "ON r.id=v.release_id WHERE r.archive_record IS NULL"
            )
        )
    c.execute(
        text("""CREATE FUNCTION public.publication_guard_archived_v1()
        RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
        IF TG_TABLE_NAME='publication_release' THEN
            IF NEW.archive_record IS NOT NULL THEN
                RAISE EXCEPTION 'Archive status requires a reviewed migration';
            END IF;
        ELSE
            IF EXISTS(SELECT 1 FROM public.publication_release r
                      WHERE r.id=NEW.release_id AND r.archive_record IS NOT NULL) THEN
                RAISE EXCEPTION 'Archived fixture cannot be activated';
            END IF;
        END IF;
        RETURN NEW; END $$;
        CREATE TRIGGER archive_metadata_guard BEFORE INSERT ON public.publication_release
        FOR EACH ROW EXECUTE FUNCTION public.publication_guard_archived_v1();
        CREATE TRIGGER archived_release_guard BEFORE INSERT ON public.publication_event
        FOR EACH ROW EXECUTE FUNCTION public.publication_guard_archived_v1()""")
    )
