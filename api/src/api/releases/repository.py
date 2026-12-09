"""Solo vistas de consumo, versión fijada y consultas indexables."""

import os
from uuid import UUID

from sqlalchemy import text

from api.db import engine
from api.releases.security import ReleaseError, decode_cursor, encode_cursor, restrict_dataset


def connection(access):
    if access not in {"public", "private"}:
        raise ValueError("Canal inválido")
    return engine().connect().execution_options(isolation_level="REPEATABLE READ")


def view(access, name):
    if access not in {"public", "private"} or name not in {
        "active",
        "versions",
        "records",
        "distributions",
    }:
        raise ValueError("Vista inválida")
    return f"public.serving_v_{access}_{name}"


def resolve(c, access, dataset, filters):
    restrict_dataset(access, dataset)
    bindings = {"p": dataset, "period": filters.periodo, "pop": filters.poblacion}
    route = {
        "dataset": dataset,
        "period": filters.periodo,
        "population": filters.poblacion,
        "group": filters.grupo,
        "pilot": filters.en_piloto,
        "limit": filters.limit,
        "channel": access,
    }
    after = 0
    release_id = filters.release_id
    cursor = decode_cursor(filters.cursor) if filters.cursor else None
    if cursor:
        if cursor.get("scope") != route or (
            release_id and str(release_id) != cursor.get("release")
        ):
            raise ReleaseError(400, "Cursor no corresponde a estos filtros")
        try:
            release_id = UUID(cursor["release"])
        except (KeyError, ValueError):
            raise ReleaseError(400, "Cursor inválido") from None
        after = cursor["after"]
        if not isinstance(after, int) or after < 0:
            raise ReleaseError(400, "Cursor inválido")
    selected = "versions" if release_id else "active"
    predicate = " AND release_id=:r" if release_id else ""
    if release_id:
        bindings["r"] = release_id
    row = (
        c.execute(
            text(
                f"SELECT * FROM {view(access, selected)} "
                "WHERE product_id=:p AND period=:period AND population=:pop" + predicate
            ),
            bindings,
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise ReleaseError(404, "Dataset o versión no disponible en este canal")
    generation = cursor["generation"] if cursor else row.get("active_generation", row["generation"])
    return row, after, route, generation


def page(access, dataset, filters, entity=None):
    with connection(access) as c:
        c.execute(text("SET TRANSACTION READ ONLY"))
        release, after, scope, generation = resolve(c, access, dataset, filters)
        from api.releases.storage import parquet_page

        obj = (
            c.execute(
                text(
                    f"SELECT * FROM {view(access, 'distributions')} "
                    "WHERE release_id=:id AND format='parquet'"
                ),
                {"id": release["release_id"]},
            )
            .mappings()
            .one_or_none()
        )
        if obj is None:
            raise ReleaseError(503, "Distribución Parquet no disponible")
        rows, total = parquet_page(
            obj,
            release,
            after=after,
            limit=filters.limit,
            category=filters.grupo,
            pilot=filters.en_piloto,
            entity=entity,
        )
        more = len(rows) > filters.limit
        rows = rows[: filters.limit]
        cursor = (
            encode_cursor(
                {
                    "scope": scope,
                    "release": str(release["release_id"]),
                    "after": rows[-1]["entity_id"],
                    "generation": generation,
                }
            )
            if more
            else None
        )
        return {
            "release_id": release["release_id"],
            "generation": generation,
            "dataset_id": dataset,
            "periodo": filters.periodo,
            "poblacion": filters.poblacion,
            "total": total,
            "limit": filters.limit,
            "next_cursor": cursor,
            "datos": [r["payload"] for r in rows],
        }, release


def metadata(access, dataset, filters):
    with connection(access) as c:
        c.execute(text("SET TRANSACTION READ ONLY"))
        r, _, _, generation = resolve(c, access, dataset, filters)
        objects = (
            c.execute(
                text(
                    f"SELECT format,bytes,sha256 FROM {view(access, 'distributions')} "
                    "WHERE release_id=:id"
                ),
                {"id": r["release_id"]},
            )
            .mappings()
            .all()
        )
        return r, generation, objects


def distribution(access, dataset, filters, fmt):
    with connection(access) as c:
        c.execute(text("SET TRANSACTION READ ONLY"))
        r, _, _, _ = resolve(c, access, dataset, filters)
        obj = (
            c.execute(
                text(
                    f"SELECT * FROM {view(access, 'distributions')} "
                    "WHERE release_id=:id AND format=:format"
                ),
                {"id": r["release_id"], "format": fmt},
            )
            .mappings()
            .one_or_none()
        )
        if not obj:
            raise ReleaseError(404, "Distribución no disponible")
        return r, obj


def catalog(access):
    with connection(access) as c:
        c.execute(text("SET TRANSACTION READ ONLY"))
        rows = (
            c.execute(
                text(
                    "SELECT product_id,period,population,release_id,record_count "
                    f"FROM {view(access, 'active')} ORDER BY product_id,period,population"
                )
            )
            .mappings()
            .all()
        )
        if access == "private":
            allowed = os.getenv("API_PRIVATE_DATASETS", "scvs.financial.cohort").split(",")
            rows = [r for r in rows if r["product_id"] in allowed]
        return [dict(r) for r in rows]


def versions(access, dataset, filters):
    restrict_dataset(access, dataset)
    scope = {
        "type": "versions",
        "channel": access,
        "dataset": dataset,
        "period": filters.periodo,
        "population": filters.poblacion,
        "limit": filters.limit,
    }
    after = UUID(int=0)
    if filters.cursor:
        cursor = decode_cursor(filters.cursor)
        if cursor.get("scope") != scope:
            raise ReleaseError(400, "Cursor no corresponde a estas versiones")
        try:
            after = UUID(cursor["after"])
        except (ValueError, TypeError, KeyError):
            raise ReleaseError(400, "Cursor inválido") from None
    with connection(access) as c:
        c.execute(text("SET TRANSACTION READ ONLY"))
        params = {
            "p": dataset,
            "period": filters.periodo,
            "pop": filters.poblacion,
            "after": after,
            "n": filters.limit + 1,
        }
        where = "product_id=:p AND period=:period AND population=:pop"
        total = c.scalar(
            text(f"SELECT count(*) FROM {view(access, 'versions')} WHERE {where}"), params
        )
        if not total:
            raise ReleaseError(404, "Dataset no encontrado")
        rows = (
            c.execute(
                text(
                    "SELECT release_id,generation,record_count "
                    f"FROM {view(access, 'versions')} WHERE {where} AND release_id>:after "
                    "ORDER BY release_id LIMIT :n"
                ),
                params,
            )
            .mappings()
            .all()
        )
        more = len(rows) > filters.limit
        rows = rows[: filters.limit]
        cursor = (
            encode_cursor({"scope": scope, "after": str(rows[-1]["release_id"])}) if more else None
        )
        return {
            "total": total,
            "limit": filters.limit,
            "next_cursor": cursor,
            "datos": [dict(row) for row in rows],
        }
