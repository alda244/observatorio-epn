"""Verify preserved historical publication evidence without generating releases."""

import json
from collections import Counter
from pathlib import Path

from sqlalchemy import text

from etl.bd.airflow_layout_v1 import LAYOUT, assert_reviewed, inventory
from etl.bd.model_transition_v1 import PRESERVED, digest
from etl.bd.publication_archive_v1 import authored_fixture, serving_evidence


def verify_model(engine, evidence, expected_digest):
    archive = json.loads(Path(evidence).read_text())
    actual_digest = archive.pop("sha256")
    if actual_digest != expected_digest or digest(archive) != actual_digest:
        raise ValueError("Evidence integrity mismatch")
    with engine.connect().execution_options(isolation_level="REPEATABLE READ") as c:
        c.execute(text("SET TRANSACTION READ ONLY"))
        c.execute(text("SET LOCAL timezone='UTC'"))
        for name in PRESERVED:
            before = archive["tables"][name]
            columns = ",".join('"' + col[0] + '"' for col in before["columns"])
            current = list(
                c.scalars(
                    text(
                        f"SELECT row_to_json(t)::text FROM (SELECT {columns} FROM public.{name}) t"
                    )
                )
            )
            if Counter(before["rows"]) - Counter(current):
                raise ValueError("Original publication evidence changed: " + name)
        for name, before in archive["gold_metadata"].items():
            current = sorted(c.scalars(text(f"SELECT row_to_json(t)::text FROM public.{name} t")))
            if current != before:
                raise ValueError("Gold metadata changed: " + name)
        airflow = [
            list(r)
            for r in c.execute(
                text("""SELECT relname,oid,relowner,relacl::text
            FROM pg_class WHERE relnamespace=to_regnamespace('airflow') AND relkind='r'
            AND relname=ANY(:names) ORDER BY relname"""),
                {"names": LAYOUT["tables"]},
            )
        ]
        if archive["airflow_relations"] and airflow != archive["airflow_relations"]:
            raise ValueError("Airflow table identity/ownership/ACL changed")
        assert_reviewed(c, inventory(c, "airflow"))
        count = c.scalar(
            text(
                "SELECT count(*) FROM pg_class "
                "WHERE relnamespace IN ('public'::regnamespace,'airflow'::regnamespace) "
                "AND relkind='r'"
            )
        )
        figures = c.scalar(
            text("SELECT relkind FROM pg_class WHERE oid='public.cifras_anuales'::regclass")
        )
        target = 90
        if figures != "r":
            raise ValueError("The approved ranking contract must remain a physical table")
        if count != target:
            raise ValueError(f"Model still has {count} physical tables; expected {target}")
        if (
            c.scalar(
                text("""SELECT count(*) FROM pg_class
            WHERE relnamespace='public'::regnamespace AND relkind='r'""")
            )
            != 30
        ):
            raise ValueError("Expected exactly 30 Component B tables in public")
        original_ids = {
            json.loads(raw)["id"] for raw in archive["tables"]["publication_release"]["rows"]
        }
        expected_archived = {
            str(row["id"])
            for row in c.execute(text("SELECT * FROM public.publication_release")).mappings()
            if str(row["id"]) in original_ids and authored_fixture(row)
        }
        archived = (
            c.execute(
                text("""SELECT * FROM public.publication_release
            WHERE archive_record IS NOT NULL""")
            )
            .mappings()
            .all()
        )
        if {str(row["id"]) for row in archived} != expected_archived:
            raise ValueError("Historical fixture archival scope differs from the snapshot")
        for row in archived:
            record = row["archive_record"]
            if (
                not authored_fixture(row)
                or record["evidence_sha256"] != expected_digest
                or record["serving_evidence"] != serving_evidence(archive, row["id"])
            ):
                raise ValueError("Historical fixture archival evidence differs")
        for view in (
            "publication_active",
            "serving_v_public_versions",
            "serving_v_private_versions",
            "serving_v_public_distributions",
            "serving_v_private_distributions",
        ):
            if c.scalar(
                text(f"""SELECT EXISTS(SELECT 1 FROM public.{view} v
                JOIN public.publication_release r ON r.id=v.release_id
                WHERE r.archive_record IS NOT NULL)""")
            ):
                raise ValueError("Archived fixture is still advertised: " + view)
        return {
            "status": "consolidated_model_verified",
            "physical_tables": count,
            "airflow_tables": len(airflow),
            "business_tables": count - len(airflow),
            "airflow_schema": "airflow",
            "ranking_contract_retained": figures == "r",
            "original_publications_preserved": True,
            "gold_metadata_unchanged": True,
            "archived_fixture_releases": len(archived),
            "archived_serving_evidence_rows": sum(
                r["archive_record"]["serving_evidence"]["rows"] for r in archived
            ),
            "archived_fixtures_not_advertised": True,
        }
