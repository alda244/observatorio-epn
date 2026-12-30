"""Verify legacy publication files and SQL payloads before serving retirement."""

from decimal import Decimal
from io import BytesIO

import pyarrow.parquet as pq
from sqlalchemy import text

from etl.publicacion.build import read_checked


def exact(value):
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, float):
        raise ValueError("Legacy distribution contains inexact financial float")
    if isinstance(value, dict):
        return {k: exact(v) for k, v in value.items()}
    if isinstance(value, list):
        return [exact(v) for v in value]
    return value


def verify_publication_files(c, store, *, archived_release_ids=()):
    arguments = {"archived": list(archived_release_ids)}
    objects = (
        c.execute(
            text("""SELECT DISTINCT r.id,r.area,r.object_key AS key,r.bytes AS size,r.sha256
        FROM public.publication_distribution d
        JOIN public.control_resource r ON r.id=d.resource_id
        WHERE NOT (d.release_id=ANY(CAST(:archived AS uuid[])))"""),
            arguments,
        )
        .mappings()
        .all()
    )
    if objects and store is None:
        raise ValueError("Real publications require verified physical storage_root")
    for obj in objects:
        read_checked(store, {k: obj[k] for k in ("area", "key", "size", "sha256")})
    checked = 0
    indexes = c.execute(
        text("""SELECT i.*,r.period,o.area,o.object_key AS key,o.bytes AS size,o.sha256
        FROM public.serving_release_index i JOIN public.publication_release r ON r.id=i.release_id
        LEFT JOIN public.publication_distribution d ON d.release_id=r.id
            AND d.format='parquet' AND d.audience='private'
        LEFT JOIN public.control_resource o ON o.id=d.resource_id
        WHERE NOT (i.release_id=ANY(CAST(:archived AS uuid[]))) ORDER BY i.release_id"""),
        arguments,
    ).mappings()
    for index in indexes:
        if store is None or index["sha256"] is None:
            raise ValueError("Real serving index requires an available private Parquet")
        table = pq.read_table(
            BytesIO(read_checked(store, {k: index[k] for k in ("area", "key", "size", "sha256")}))
        )
        expected = [
            dict(r)
            for r in c.execute(
                text("""SELECT entity_id,fiscal_year,category,in_pilot,payload
            FROM public.serving_record WHERE release_id=:id ORDER BY entity_id,fiscal_year"""),
                {"id": index["release_id"]},
            ).mappings()
        ]
        actual = []
        for raw in table.to_pylist():
            row = exact(raw)
            actual.append(
                dict(
                    entity_id=row["expediente"] if index["kind"] == "scvs_financial" else row["id"],
                    fiscal_year=row.get("anio", int(index["period"])),
                    category=row.get("grupo"),
                    in_pilot=row.get("en_piloto"),
                    payload=row,
                )
            )
        if (
            len(actual) != index["record_count"]
            or sorted(actual, key=lambda r: (r["entity_id"], r["fiscal_year"])) != expected
        ):
            raise ValueError(
                "Parquet differs from persisted serving records: " + str(index["release_id"])
            )
        checked += 1
    return {
        "objects_verified": len(objects),
        "indexes_verified": checked,
        "sql_records_equivalent": True if checked else None,
    }
