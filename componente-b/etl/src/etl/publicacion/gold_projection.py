"""Versioned storage projections and read-only equivalence gates.

The sealed content contract is independent of whether a relation is a table or
a view. No financial calculation, migration or dataset write occurs here.
"""

import re
from importlib.resources import files

from sqlalchemy import text

from etl.publicacion.gold_schema import STORAGE_CONTRACT as STORAGE
from etl.publicacion.gold_schema import tables


def projection_query(dataset):
    if dataset not in STORAGE["derived_relations"]:
        raise ValueError("Dataset is not a derived Gold relation")
    sql = files("etl.contracts").joinpath("definitions/gold_projections_v3.sql").read_text()
    sections = dict(re.findall(r"-- projection: (\w+)\n(.*?)(?=-- projection:|\Z)", sql, re.S))
    return sections[dataset].split(" AS\n", 1)[1].strip().removesuffix(";")


def _query_signature(connection, query):
    result = connection.execute(text(f"SELECT * FROM ({query}) signature LIMIT 0"))
    try:
        native = result.cursor.pgresult
        return [
            (native.fname(i).decode(), native.ftype(i), native.fmod(i))
            for i in range(native.nfields)
        ]
    finally:
        result.close()


def validate_projection_types(connection, dataset):
    projected = projection_query(dataset)
    expected = _query_signature(connection, f"SELECT * FROM public.gold_{dataset}")
    actual = _query_signature(connection, projected)
    if actual != expected:
        raise ValueError("Gold projection type/column order differs: " + dataset)


def validate_projections(connection, release_key):
    """Compare both directions, including duplicate rows, native types and nulls.

    Inline CTEs permit review before migration 0020. References remain untouched.
    The caller owns a read-only repeatable-read transaction and its timeout.
    """
    rule = connection.scalar(
        text("SELECT rule_version FROM public.gold_release WHERE release_key=:key"),
        {"key": release_key},
    )
    if rule not in STORAGE["periods_by_rule"]:
        raise ValueError("No versioned coverage period for release rule")
    reports = {}
    for name in STORAGE["derived_relations"]:
        validate_projection_types(connection, name)
        columns = ",".join(tables[name].c.keys())
        sql = f"""WITH projected AS ({projection_query(name)}),
        expected AS (SELECT {columns} FROM public.gold_{name} WHERE release_key=:key),
        actual AS (SELECT {columns} FROM projected WHERE release_key=:key),
        missing AS (SELECT * FROM expected EXCEPT ALL SELECT * FROM actual),
        extra AS (SELECT * FROM actual EXCEPT ALL SELECT * FROM expected)
        SELECT (SELECT count(*) FROM expected) AS expected,
               (SELECT count(*) FROM actual) AS actual,
               (SELECT count(*) FROM missing) AS missing,
               (SELECT count(*) FROM extra) AS extra"""
        report = dict(connection.execute(text(sql), {"key": release_key}).mappings().one())
        if report["missing"] or report["extra"]:
            raise ValueError(f"Gold projection differs: {name}: {report}")
        reports[name] = report
    return reports
