"""Physical relational projection of Gold; never calculates financial values.

Alembic owns DDL. This metadata is for queries/inserts and offline DDL tests;
do not call create_all or autogenerate against the legacy database.
"""

import hashlib
import json
from importlib.resources import files

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Double,
    ForeignKeyConstraint,
    Identity,
    MetaData,
    Numeric,
    SmallInteger,
    Table,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB

CONTENT_CONTRACT = json.loads(
    files("etl.contracts").joinpath("definitions/gold_relational_v1.json").read_text()
)
CONTRACT = CONTENT_CONTRACT
STORAGE_CONTRACT = json.loads(
    files("etl.contracts").joinpath("definitions/gold_storage_v3.json").read_text()
)


def layout_signature():
    from sqlalchemy.dialects import postgresql
    from sqlalchemy.schema import CreateTable

    return hashlib.sha256(
        "\n".join(
            str(CreateTable(table).compile(dialect=postgresql.dialect()))
            for table in metadata.sorted_tables
        ).encode()
    ).hexdigest()


def storage_signature():
    """Target signature, distinct from historical 21-table capacity measurements."""
    from sqlalchemy.dialects import postgresql
    from sqlalchemy.schema import CreateTable

    ddl = "\n".join(
        str(CreateTable(table).compile(dialect=postgresql.dialect()))
        for table in metadata.sorted_tables
        if table.name.removeprefix("gold_") not in STORAGE_CONTRACT["derived_relations"]
    )
    sql = files("etl.contracts").joinpath("definitions/gold_projections_v3.sql").read_text()
    return hashlib.sha256(
        (ddl + sql + json.dumps(STORAGE_CONTRACT, sort_keys=True)).encode()
    ).hexdigest()


metadata = MetaData(schema="public")
release = Table(
    "gold_release",
    metadata,
    Column("release_key", BigInteger, Identity(), primary_key=True),
    Column("release_id", Text, nullable=False, unique=True),
    Column("manifest_sha256", Text, nullable=False),
    Column("rule_version", Text, nullable=False),
    Column("manifest", JSONB, nullable=False),
    Column("integration_state", Text, nullable=False),
    CheckConstraint("integration_state IN ('loading','validated')", name="release_state"),
)
artifact = Table(
    "gold_artifact",
    metadata,
    Column("artifact_id", BigInteger, Identity(), primary_key=True),
    Column("release_key", BigInteger, nullable=False),
    Column("artifact_path", Text, nullable=False),
    Column("sha256", Text, nullable=False),
    Column("row_count", BigInteger, nullable=False),
    Column("dataset", Text, nullable=False),
    ForeignKeyConstraint(["release_key"], ["public.gold_release.release_key"]),
    UniqueConstraint("release_key", "artifact_path"),
    UniqueConstraint("release_key", "artifact_id"),
    CheckConstraint("row_count >= 0", name="artifact_rows"),
)


def column_type(field):
    kind = field["type"]
    if kind == "decimal":
        return Numeric(field["precision"], field["scale"], asdecimal=True)
    if kind == "integer" and field["name"] == "anio":
        return SmallInteger()
    return {
        "integer": BigInteger(),
        "text": Text(),
        "null": Text(),
        "text_array": ARRAY(Text()),
        "boolean": Boolean(),
        "float": Double(),
    }[kind]


tables = {}
for name, definition in CONTRACT["tables"].items():
    keys = {"release_key", *definition["key"]}
    table = Table(
        "gold_" + name,
        metadata,
        Column("release_key", BigInteger, primary_key=True),
        Column("artifact_id", BigInteger, primary_key="artifact_path" in keys, nullable=False),
        Column("artifact_row", BigInteger, primary_key="artifact_row" in keys, nullable=False),
        *[
            Column(f["name"], column_type(f), primary_key=f["name"] in keys)
            for f in definition["fields"]
        ],
        ForeignKeyConstraint(
            ["release_key", "artifact_id"],
            ["public.gold_artifact.release_key", "public.gold_artifact.artifact_id"],
        ),
        CheckConstraint("artifact_row >= 0", name=name + "_row"),
    )
    if name != "empresa" and "expediente" in table.c:
        table.append_constraint(
            ForeignKeyConstraint(
                ["release_key", "expediente"],
                ["public.gold_empresa.release_key", "public.gold_empresa.expediente"],
            )
        )
    if "anio" in table.c:
        table.append_constraint(CheckConstraint("anio BETWEEN 2012 AND 2025", name=name + "_year"))
    if any(f["type"] == "null" for f in definition["fields"]):
        for field in definition["fields"]:
            if field["type"] == "null":
                table.append_constraint(CheckConstraint('"' + field["name"] + '" IS NULL'))
    tables[name] = table

for name in (
    "observacion_fuente",
    "medida_observada",
    "medida_conciliada",
    "ratio_oficial",
    "indicador",
):
    tables[name].append_constraint(
        ForeignKeyConstraint(
            ["release_key", "expediente", "anio"],
            [
                "public.gold_empresa_anio.release_key",
                "public.gold_empresa_anio.expediente",
                "public.gold_empresa_anio.anio",
            ],
        )
    )

for name in ("medida_observada", "ratio_oficial"):
    tables[name].append_constraint(
        ForeignKeyConstraint(
            ["release_key", "observation_id"],
            [
                "public.gold_observacion_fuente.release_key",
                "public.gold_observacion_fuente.observation_id",
            ],
        )
    )
tables["medida_conciliada"].append_constraint(
    ForeignKeyConstraint(
        ["release_key", "selected_measure_id"],
        ["public.gold_medida_observada.release_key", "public.gold_medida_observada.measure_id"],
    )
)
tables["medida_conciliada"].append_constraint(
    CheckConstraint(
        "NOT ratio_eligible OR (value_exact IS NOT NULL AND selected_measure_id IS NOT NULL "
        "AND cardinality(quality_flags)=0 AND status IN ('reported','derived'))",
        name="reconciled_eligibility",
    )
)
tables["indicador"].append_constraint(
    CheckConstraint(
        "(status='calculated' AND value IS NOT NULL AND reason IS NULL "
        "AND cardinality(operand_ids)>0) OR "
        "(status='unavailable' AND value IS NULL AND reason IS NOT NULL)",
        name="indicator_state",
    )
)
