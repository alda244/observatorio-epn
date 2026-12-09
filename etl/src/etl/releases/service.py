"""Frozen publication reads and event-only promotion; no alternate ETL pipeline."""

import json
from io import BytesIO

from sqlalchemy import text

from etl.bd.connection import require_local_postgres
from etl.contracts import Contract
from etl.releases.build import (
    canonical,
    object_dict,
    read_checked,
    register_object,
    validate_artifacts,
)

FORMATS = {"csv", "parquet", "dictionary", "methodology", "manifest"}


class ConcurrentPromotion(ValueError):
    """El puntero cambió desde la lectura del operador: volver a consultar."""


def _row(c, statement, **params):
    return c.execute(text(statement), params).mappings().one()


def _verify_frozen(c, store, release_id):
    r = _row(c, "SELECT * FROM public.publication_release WHERE id=:id", id=release_id)
    if r.get("archive_record") is not None:
        raise ValueError("Archived fixture is historical evidence, not an operational publication")
    manifest = r["manifest"]
    if not manifest["quality_approved"]:
        raise ValueError("Release sin calidad")
    if r["gold_release_key"] is not None:
        raise ValueError("Use Gold activation for a Gold reference")
    build = r["build_seal"]
    if build["kind"] == "dbt":
        artifacts = build["seal"]["artifacts"]
        _, invocation = validate_artifacts(
            read_checked(store, artifacts["manifest.json"]),
            read_checked(store, artifacts["run_results.json"]),
        )
        if invocation != str(r["build_id"]):
            raise ValueError("Build del release inconsistente")
    records = (
        c.execute(
            text("""
SELECT d.format,d.audience,r.area,r.object_key AS key,r.bytes AS size,r.sha256 FROM
public.publication_distribution d JOIN public.control_resource r ON r.id=d.resource_id WHERE
release_id=:id
"""),
            {"id": release_id},
        )
        .mappings()
        .all()
    )
    private = {
        d["format"]: {k: d[k] for k in ("area", "key", "size", "sha256")}
        for d in records
        if d["audience"] == "private"
    }
    if set(private) != FORMATS:
        raise ValueError("Distribuciones incompletas")
    for obj in private.values():
        read_checked(store, obj)
    if json.loads(read_checked(store, private["manifest"])) != manifest or manifest[
        "distributions"
    ] != {k: v for k, v in private.items() if k != "manifest"}:
        raise ValueError("Manifiesto de release inconsistente")
    inp = manifest["input"]
    read_checked(store, {k: inp[k] for k in ("area", "key", "size", "sha256")})
    return r, private


def promote(
    engine, store, release_id, *, channel, expected_generation, actor, reason, rollback=False
):
    """CAS + evento outbox en una transacción SQL. Objetos previos pueden quedar huérfanos."""
    if channel not in {"private", "public"} or not actor.strip() or not reason.strip():
        raise ValueError("Canal/actor/motivo requeridos")
    with engine.begin() as c:
        require_local_postgres(c)
        r, objects = _verify_frozen(c, store, release_id)
        contracts = [Contract.from_dict(x["contract"]) for x in r["input_contracts"]]
        if channel == "public":
            if not contracts:
                raise ValueError("Sin autorización de inputs")
            for contract in contracts:
                contract.require_publication()
        scope = {
            "p": r["product_id"],
            "period": r["period"],
            "pop": r["population"],
            "channel": channel,
        }
        c.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:scope,0))"),
            {"scope": canonical(scope)},
        )
        current = (
            c.execute(
                text("""
SELECT * FROM public.publication_active WHERE product_id=:p AND period=:period
          AND population=:pop AND channel=:channel"""),
                scope,
            )
            .mappings()
            .first()
        )
        generation = current["generation"] if current else 0
        if generation != expected_generation:
            raise ConcurrentPromotion("Puntero activo cambió")
        if rollback and not c.scalar(
            text(
                """
SELECT EXISTS(SELECT 1 FROM public.publication_event WHERE release_id=:id AND product_id=:p
AND period=:period AND population=:pop AND channel=:channel)"""
            ),
            {"id": release_id, **scope},
        ):
            raise ValueError("Rollback requiere versión previamente activa en ese canal")
        if current and str(current["release_id"]) == str(release_id):
            return {"release_id": str(release_id), "generation": generation, "changed": False}
        if channel == "public":
            for fmt, obj in objects.items():
                body = read_checked(store, obj)
                info = store.put(
                    "exports",
                    f"releases/{release_id}/{fmt}",
                    BytesIO(body),
                    sha256=obj["sha256"],
                    contract=contracts[0],
                )
                resource = register_object(c, info)
                c.execute(
                    text(
                        """
INSERT INTO public.publication_distribution(release_id,format,audience,resource_id)
VALUES(:id,:f,'public',:r) ON CONFLICT DO NOTHING"""
                    ),
                    {"id": release_id, "f": fmt, "r": resource},
                )
        payload = {
            "schema_version": "1.0.0",
            "product_id": r["product_id"],
            "release_id": str(release_id),
            "period": r["period"],
            "population": r["population"],
            "channel": channel,
            "generation": generation + 1,
        }
        c.execute(
            text("""
INSERT INTO
public.publication_event(product_id,period,population,channel,generation,action,previous_id,release_id,actor,reason,payload)
VALUES(:p,:period,:pop,:channel,:gen,:action,:previous,:id,:actor,:reason,CAST(:payload
AS jsonb))
"""),
            {
                **scope,
                "gen": generation + 1,
                "action": "rollback" if rollback else "promote",
                "previous": current["release_id"] if current else None,
                "id": release_id,
                "actor": actor,
                "reason": reason,
                "payload": canonical(payload),
            },
        )
        return {
            **payload,
            "changed": True,
            "previous_id": str(current["release_id"]) if current else None,
        }


def consume_active(engine, store, product, period, population, *, channel):
    """Contrato interno para futuros adaptadores. No expone enlaces HTTP ni consumidores."""
    with engine.begin() as c:
        require_local_postgres(c)
        active = _row(
            c,
            """
SELECT * FROM public.publication_active WHERE product_id=:p AND period=:period AND
population=:pop AND channel=:channel""",
            p=product,
            period=period,
            pop=population,
            channel=channel,
        )
        release, private = _verify_frozen(c, store, active["release_id"])
        if channel == "public":
            if not release["input_contracts"]:
                raise ValueError("No publication authorization")
            for item in release["input_contracts"]:
                Contract.from_dict(item["contract"]).require_publication()
            objects = {}
            for r in c.execute(
                text(
                    """
SELECT d.format,r.area,r.object_key AS key,r.bytes AS size,r.sha256 FROM
public.publication_distribution d JOIN public.control_resource r ON r.id=d.resource_id WHERE
release_id=:id AND audience='public'"""
                ),
                {"id": active["release_id"]},
            ).mappings():
                objects[r["format"]] = {k: r[k] for k in ("area", "key", "size", "sha256")}
            for obj in objects.values():
                read_checked(store, obj)
        elif channel == "private":
            objects = private
        else:
            raise ValueError("Canal inválido")
        return {
            "schema_version": "1.0.0",
            "release_id": str(active["release_id"]),
            "generation": active["generation"],
            "rows": release["manifest"]["rows"],
            "channel": channel,
            "distributions": objects,
        }


def reconcile_orphans(engine, store):
    """Inventario solo lectura: reporta huérfanos y temporales, nunca elimina."""
    with engine.connect() as c:
        require_local_postgres(c)
        referenced = {
            (r[0], r[1])
            for r in c.execute(text("SELECT area,object_key FROM public.control_resource"))
        }
    return [
        {**object_dict(info), "state": "orphan_requires_review"}
        for info in store.iter_objects("releases/")
        if (info.area, info.key) not in referenced
    ]
