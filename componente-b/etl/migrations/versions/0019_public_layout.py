"""Move Component B relations in place to public; keep ETL/Airflow versions distinct.

No heap rewrite, COPY, recalculation, row deletion or trigger bypass. PostgreSQL
retains relation/FK/trigger OIDs during SET SCHEMA. Services must be stopped.
"""

import hashlib
import re

from alembic import op
from sqlalchemy import text

revision = "0019_public_layout"
down_revision = "0018_local_connection"
branch_labels = None
depends_on = None

SCHEMAS = ("control", "core", "staging", "publication", "serving", "gold", "analytics")
SECTIONS = (
    ("A", "Agricultura, ganadería, silvicultura y pesca"),
    ("B", "Explotación de minas y canteras"),
    ("C", "Industrias manufactureras"),
    ("D", "Suministro de electricidad, gas, vapor y aire acondicionado"),
    ("E", "Distribución de agua; alcantarillado, gestión de desechos y saneamiento"),
    ("F", "Construcción"),
    ("G", "Comercio al por mayor y al por menor; reparación de vehículos y motocicletas"),
    ("H", "Transporte y almacenamiento"),
    ("I", "Actividades de alojamiento y de servicio de comidas"),
    ("J", "Información y comunicación"),
    ("K", "Actividades financieras y de seguros"),
    ("L", "Actividades inmobiliarias"),
    ("M", "Actividades profesionales, científicas y técnicas"),
    ("N", "Actividades de servicios administrativos y de apoyo"),
    ("O", "Administración pública y defensa; seguridad social de afiliación obligatoria"),
    ("P", "Enseñanza"),
    ("Q", "Actividades de atención de la salud humana y de asistencia social"),
    ("R", "Artes, entretenimiento y recreación"),
    ("S", "Otras actividades de servicios"),
    ("T", "Actividades de los hogares como empleadores y productores para uso propio"),
    ("U", "Actividades de organizaciones y órganos extraterritoriales"),
)


def target_name(schema, name, kind):
    value = "v_" + name if schema == "analytics" and kind == "v" else schema + "_" + name
    if len(value.encode()) > 63:
        value = value[:45] + "_" + hashlib.sha256(value.encode()).hexdigest()[:12]
    return value


def upgrade():
    c = op.get_bind()
    c.execute(text("SET LOCAL lock_timeout='5s'"))
    c.execute(text("SELECT pg_advisory_xact_lock(hashtextextended('public-layout',0))"))
    if c.scalar(text("SELECT current_database()")) != "observatorio_local":
        raise ValueError("Requires observatorio_local")
    if c.scalar(text("SELECT current_user")) != "postgres":
        raise ValueError("Requires postgres")
    if c.scalar(
        text("""SELECT count(*) FROM pg_stat_activity
        WHERE pid<>pg_backend_pid() AND datname IN ('observatorio_local','airflow_metadata')
        AND backend_type='client backend'
        AND NOT (application_name LIKE 'DBeaver%' AND state='idle')""")
    ):
        raise ValueError("Stop API/Airflow and migrate old clients before public layout")
    objects = [
        dict(r)
        for r in c.execute(
            text("""SELECT n.nspname AS schema,c.relname AS name,
        c.relkind AS kind,c.oid,c.relfilenode,c.relowner,c.relacl::text AS acl
        FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname=ANY(:schemas) ORDER BY c.oid"""),
            {"schemas": list(SCHEMAS)},
        ).mappings()
    ]
    functions = [
        dict(r)
        for r in c.execute(
            text("""SELECT p.oid,n.nspname AS schema,
        p.proname AS name,pg_get_function_identity_arguments(p.oid) AS args,
        pg_get_functiondef(p.oid) AS definition
        FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
        WHERE n.nspname=ANY(:schemas) ORDER BY p.oid"""),
            {"schemas": list(SCHEMAS)},
        ).mappings()
    ]
    mapping = {
        (r["schema"], r["name"]): target_name(r["schema"], r["name"], r["kind"]) for r in objects
    }
    mapping.update(
        {(f["schema"], f["name"]): target_name(f["schema"], f["name"], "f") for f in functions}
    )
    public_names = set(
        c.scalars(text("SELECT relname FROM pg_class WHERE relnamespace='public'::regnamespace"))
    )
    targets = list(
        mapping[key] for key in mapping if key in {(r["schema"], r["name"]) for r in objects}
    )
    if len(set(targets)) != len(targets) or public_names.intersection(targets):
        raise ValueError("Public layout has name collisions; inventory before migrating")
    invalid = c.scalars(
        text(
            "SELECT DISTINCT seccion_ciiu FROM public.indicador_sector "
            "WHERE seccion_ciiu NOT BETWEEN 'A' AND 'U' OR length(seccion_ciiu)<>1"
        )
    ).all()
    if invalid:
        raise ValueError("Unknown CIIU sections; do not discard historical rows")
    quote = c.dialect.identifier_preparer.quote

    def qualified(schema, name):
        return quote(schema) + "." + quote(name)

    def rewrite(sql):
        for (schema, name), new in sorted(mapping.items(), key=lambda x: -len(x[0][1])):
            sql = re.sub(
                r"\b" + re.escape(schema) + r'\."?' + re.escape(name) + r'"?\b',
                "public." + new,
                sql,
            )
        return sql

    # Rename attached indexes/sequences first so SET SCHEMA cannot collide with public PKs.
    for r in objects:
        if r["kind"] in ("i", "I", "S"):
            kind = "SEQUENCE" if r["kind"] == "S" else "INDEX"
            c.exec_driver_sql(
                f"ALTER {kind} {qualified(r['schema'], r['name'])} RENAME TO "
                + quote(mapping[r["schema"], r["name"]])
            )
    for r in objects:
        if r["kind"] in ("r", "p", "v", "m"):
            kind = {"v": "VIEW", "m": "MATERIALIZED VIEW"}.get(r["kind"], "TABLE")
            old, new = qualified(r["schema"], r["name"]), mapping[r["schema"], r["name"]]
            c.exec_driver_sql(f"ALTER {kind} {old} RENAME TO {quote(new)}")
            c.exec_driver_sql(f"ALTER {kind} {qualified(r['schema'], new)} SET SCHEMA public")
    for r in objects:
        if r["kind"] == "S":
            new = mapping[r["schema"], r["name"]]
            if (
                c.scalar(
                    text("SELECT relnamespace::regnamespace::text FROM pg_class WHERE oid=:id"),
                    {"id": r["oid"]},
                )
                != "public"
            ):
                c.exec_driver_sql(f"ALTER SEQUENCE {qualified(r['schema'], new)} SET SCHEMA public")
    for f in functions:
        old = qualified(f["schema"], f["name"])
        new = mapping[f["schema"], f["name"]]
        c.exec_driver_sql(f"ALTER FUNCTION {old}({f['args']}) RENAME TO {quote(new)}")
        c.exec_driver_sql(
            f"ALTER FUNCTION {qualified(f['schema'], new)}({f['args']}) SET SCHEMA public"
        )
    for f in functions:
        definition = rewrite(f["definition"])
        if f["schema"] == "control" and f["name"] == "guard_result":
            definition = definition.replace(
                "TG_TABLE_NAME='quarantine'", "TG_TABLE_NAME='control_quarantine'"
            )
        c.exec_driver_sql(definition)
    # Object ACLs travel with OIDs. Preserve future grants in public as well.
    defaults = (
        c.execute(
            text("""SELECT pg_get_userbyid(d.defaclrole) AS owner,
        d.defaclobjtype AS kind,n.nspname AS schema,
        CASE WHEN a.grantee=0 THEN 'PUBLIC' ELSE pg_get_userbyid(a.grantee) END AS grantee,
        a.privilege_type,a.is_grantable
        FROM pg_default_acl d JOIN pg_namespace n ON n.oid=d.defaclnamespace
        CROSS JOIN LATERAL aclexplode(d.defaclacl) a WHERE n.nspname=ANY(:schemas)"""),
            {"schemas": list(SCHEMAS)},
        )
        .mappings()
        .all()
    )
    kinds = {"r": "TABLES", "S": "SEQUENCES", "f": "FUNCTIONS", "T": "TYPES"}
    for d in defaults:
        kind = kinds[d["kind"]]
        grantee = "PUBLIC" if d["grantee"] == "PUBLIC" else quote(d["grantee"])
        grant = " WITH GRANT OPTION" if d["is_grantable"] else ""
        c.exec_driver_sql(
            f"ALTER DEFAULT PRIVILEGES FOR ROLE {quote(d['owner'])} IN SCHEMA public "
            f"GRANT {d['privilege_type']} ON {kind} TO {grantee}{grant}"
        )
        c.exec_driver_sql(
            f"ALTER DEFAULT PRIVILEGES FOR ROLE {quote(d['owner'])} "
            f"IN SCHEMA {quote(d['schema'])} REVOKE ALL ON {kind} FROM {grantee}"
        )
    for schema in (*SCHEMAS, "oro"):
        if c.scalar(
            text("SELECT EXISTS(SELECT 1 FROM pg_namespace WHERE nspname=:n)"), {"n": schema}
        ):
            c.exec_driver_sql(f"DROP SCHEMA {quote(schema)} RESTRICT")
    # SET SCHEMA must preserve the physical storage, ownership and ACL of every relation.
    for r in objects:
        observed = (
            c.execute(
                text(
                    "SELECT relfilenode,relowner,relacl::text AS acl, "
                    "relnamespace::regnamespace::text AS schema FROM pg_class WHERE oid=:id"
                ),
                {"id": r["oid"]},
            )
            .mappings()
            .one()
        )
        if observed["schema"] != "public" or any(
            observed[k] != r[k] for k in ("relfilenode", "relowner", "acl")
        ):
            raise ValueError("Move changed physical storage, ownership or ACL")
    c.exec_driver_sql(
        "CREATE TABLE public.seccion_ciiu (codigo varchar(1) PRIMARY KEY, "
        "nombre text NOT NULL, CHECK (codigo BETWEEN 'A' AND 'U'))"
    )
    c.execute(
        text("INSERT INTO public.seccion_ciiu(codigo,nombre) VALUES(:c,:n)"),
        [{"c": code, "n": name} for code, name in SECTIONS],
    )
    c.exec_driver_sql(
        "ALTER TABLE public.indicador_sector ADD CONSTRAINT indicador_sector_seccion_fk "
        "FOREIGN KEY(seccion_ciiu) REFERENCES public.seccion_ciiu(codigo) "
        "ON DELETE RESTRICT NOT VALID"
    )
    c.exec_driver_sql(
        "ALTER TABLE public.indicador_sector VALIDATE CONSTRAINT indicador_sector_seccion_fk"
    )
    # A temporary updatable view lets Alembic finish updating its old version name.
    # Subsequent ETL runs choose etl_alembic_version. Airflow transfer removes only this view.
    if c.scalar(text("SELECT to_regclass('public.etl_alembic_version') IS NULL")):
        c.exec_driver_sql(
            "ALTER TABLE public.alembic_version RENAME CONSTRAINT "
            "alembic_version_pkc TO etl_alembic_version_pkc"
        )
        c.exec_driver_sql("ALTER TABLE public.alembic_version RENAME TO etl_alembic_version")
        c.exec_driver_sql(
            "CREATE VIEW public.alembic_version AS "
            "SELECT version_num FROM public.etl_alembic_version"
        )


def downgrade():
    raise RuntimeError(
        "Public layout and Airflow coexistence require an explicit forward migration"
    )
