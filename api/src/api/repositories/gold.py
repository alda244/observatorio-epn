"""Read-only Gold consumption; transformations belong to Python ETL.

Always pin an explicitly approved release. SQL views project stored Gold values;
neither the API nor dbt recalculates financial indicators.
"""

import re

from sqlalchemy import text


def company_indicators(connection, fingerprint: str, expediente: int, anio: int):
    if not re.fullmatch(r"[0-9a-f]{64}", fingerprint):
        raise ValueError("A complete Gold fingerprint is required")
    if expediente <= 0 or anio <= 0:
        raise ValueError("Invalid company or fiscal year")
    return list(
        connection.execute(
            text("""
        SELECT release_id, expediente, anio, indicator, formula_version, unit,
               value, value_exact, status, reason, operand_ids, artifact_path, artifact_row
        FROM public.v_gold_indicador
        WHERE release_id=:release AND expediente=:company AND anio=:year
        ORDER BY indicator
    """),
            {"release": fingerprint, "company": expediente, "year": anio},
        ).mappings()
    )


def resolve_release(connection, fingerprint=None):
    predicate = "release_id=:id" if fingerprint else "active"
    rows = (
        connection.execute(
            text("SELECT * FROM public.v_gold_release WHERE " + predicate),
            {"id": fingerprint},
        )
        .mappings()
        .all()
    )
    if len(rows) != 1:
        from api.releases.security import ReleaseError

        raise ReleaseError(404 if fingerprint else 503, "Release Gold no disponible o ambiguo")
    return dict(rows[0])


def datasets(connection, fingerprint):
    return list(
        connection.execute(
            text(
                "SELECT dataset,rows,key_columns,release_key FROM public.v_gold_dataset "
                "WHERE release_id=:id ORDER BY dataset"
            ),
            {"id": fingerprint},
        ).mappings()
    )


def cohort_analysis(connection, release_key, *, anio, concept, scope, unit, panel):
    """Read Python-produced aggregates; never sum or recalculate financial values."""
    return list(
        connection.execute(
            text("""SELECT * FROM public.v_gold_agregado_cohorte
            WHERE release_key=:key AND anio=:year AND concept=:concept
              AND scope=:scope AND unit=:unit AND panel=:panel
            ORDER BY categoria_referencia"""),
            dict(key=release_key, year=anio, concept=concept, scope=scope, unit=unit, panel=panel),
        ).mappings()
    )


def dataset_page(connection, fingerprint, dataset, limit, cursor=None):
    import json

    from api.releases.security import ReleaseError, decode_cursor, encode_cursor

    catalog = {r["dataset"]: r for r in datasets(connection, fingerprint)}
    if dataset not in catalog:
        raise ReleaseError(404, "Dataset Gold no disponible")
    keys = catalog[dataset]["key_columns"]
    identifiers = [dataset, *keys]
    if not keys or any(not re.fullmatch(r"[a-z][a-z0-9_]*", name) for name in identifiers):
        raise ReleaseError(503, "Claves Gold no configuradas")
    scope = {"dataset": dataset, "release": fingerprint, "limit": limit}
    bindings = {"release": fingerprint, "key": catalog[dataset]["release_key"], "limit": limit + 1}
    predicate = ""
    if cursor:
        decoded = decode_cursor(cursor)
        try:
            values = json.loads(decoded["after"])
        except (ValueError, TypeError, KeyError):
            raise ReleaseError(400, "Cursor Gold inválido") from None
        if (
            decoded.get("scope") != scope
            or not isinstance(values, list)
            or len(values) != len(keys)
        ):
            raise ReleaseError(400, "Cursor no corresponde al dataset/release")
        if any(not isinstance(v, (int, str)) or isinstance(v, bool) for v in values):
            raise ReleaseError(400, "Claves de cursor inválidas")
        bindings.update({f"key{i}": v for i, v in enumerate(values)})
        predicate = (
            " AND ("
            + ",".join(keys)
            + ") > ("
            + ",".join(f":key{i}" for i in range(len(keys)))
            + ")"
        )
    query = text(
        "SELECT * FROM public.v_gold_"
        + dataset
        + " WHERE release_id=:release AND release_key=:key"
        + predicate
        + " ORDER BY "
        + ",".join(keys)
        + " LIMIT :limit"
    )
    rows = list(connection.execute(query, bindings).mappings())
    more = len(rows) > limit
    rows = rows[:limit]
    next_cursor = (
        encode_cursor({"scope": scope, "after": json.dumps([rows[-1][key] for key in keys])})
        if more
        else None
    )
    return {
        "fingerprint": fingerprint,
        "dataset": dataset,
        "total": catalog[dataset]["rows"],
        "limit": limit,
        "next_cursor": next_cursor,
        "datos": rows,
    }
