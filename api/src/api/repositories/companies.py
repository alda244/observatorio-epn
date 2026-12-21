from sqlalchemy import bindparam, case, column, false, func, literal, select, table, text, true
from sqlalchemy.engine import RowMapping

from api.db import read_only_connection
from api.repositories.gold import resolve_release
from api.schemas.companies import CompanyFilters

LEGACY_COMPANIES = table(
    "v_empresa_referencia",
    *(
        column(name)
        for name in (
            "expediente",
            "ruc",
            "nombre",
            "ciiu",
            "ciiu_descripcion",
            "seccion_ciiu",
            "grupo",
            "provincia",
            "ciudad",
            "en_piloto",
            "estado_ficha",
            "division_ciiu",
            "tipo_compania",
            "region",
            "es_holding",
        )
    ),
    schema="public",
)
# Gold is authoritative for cohort membership and reference identity. Legacy
# attributes/figures retain their original provenance; new members have nulls.
GOLD_COMPANIES = table(
    "v_gold_empresa",
    *(
        column(name)
        for name in (
            "release_key",
            "expediente",
            "ruc_referencia",
            "nombre",
            "ciiu",
            "categoria_referencia",
        )
    ),
    schema="public",
)
COMPANIES = (
    select(
        GOLD_COMPANIES.c.expediente,
        GOLD_COMPANIES.c.ruc_referencia.label("ruc"),
        GOLD_COMPANIES.c.nombre,
        GOLD_COMPANIES.c.ciiu,
        GOLD_COMPANIES.c.categoria_referencia.label("grupo"),
        func.substr(GOLD_COMPANIES.c.ciiu, 1, 1).label("seccion_ciiu"),
        func.substr(GOLD_COMPANIES.c.ciiu, 1, 3).label("division_ciiu"),
        func.coalesce(LEGACY_COMPANIES.c.en_piloto, false()).label("en_piloto"),
        func.coalesce(LEGACY_COMPANIES.c.estado_ficha, literal("sin_ficha")).label("estado_ficha"),
        case(
            (GOLD_COMPANIES.c.ciiu == LEGACY_COMPANIES.c.ciiu, LEGACY_COMPANIES.c.ciiu_descripcion),
            else_=None,
        ).label("ciiu_descripcion"),
        LEGACY_COMPANIES.c.provincia,
        LEGACY_COMPANIES.c.ciudad,
        LEGACY_COMPANIES.c.tipo_compania,
        LEGACY_COMPANIES.c.region,
        LEGACY_COMPANIES.c.es_holding,
    )
    .select_from(
        GOLD_COMPANIES.outerjoin(
            LEGACY_COMPANIES,
            GOLD_COMPANIES.c.expediente == LEGACY_COMPANIES.c.expediente,
        )
    )
    .where(GOLD_COMPANIES.c.release_key == bindparam("directory_release_key"))
    .subquery("directory")
)
FIGURES = table(
    "v_cifras_anuales",
    *(
        column(name)
        for name in (
            "expediente",
            "anio",
            "ventas",
            "empleados",
            "tamano_derivado",
            "tiene_alerta",
            "motivo_alerta",
            "activo",
            "patrimonio",
            "utilidad_neta",
            "ingreso_total",
            "ingreso_total_no_reportado",
            "utilidad_no_reportada",
            "rank_grupo",
            "en_universo_ese_anio",
        )
    ),
    schema="public",
)

PROFILES = table(
    "ficha_vigente",
    *(
        column(name)
        for name in (
            "expediente",
            "url_oficial",
            "tagline",
            "tagline_fuente",
            "descripcion",
            "descripcion_fuente",
            "productos_servicios",
            "productos_fuente",
            "correo_corporativo",
            "telefono",
            "redes",
            "logo_url",
            "direccion",
            "fuente_tipo",
            "fecha_captura",
            "estado",
        )
    ),
    schema="public",
)

LATEST = (
    select(
        FIGURES.c.ventas,
        FIGURES.c.empleados,
        FIGURES.c.tamano_derivado.label("tamano"),
        FIGURES.c.tiene_alerta,
        FIGURES.c.motivo_alerta,
    )
    .where(FIGURES.c.expediente == COMPANIES.c.expediente)
    .order_by(FIGURES.c.anio.desc())
    .limit(1)
    .lateral("latest")
)
ALERT = func.coalesce(LATEST.c.tiene_alerta, false())
SORTS = {
    "ventas": LATEST.c.ventas.desc().nulls_last(),
    "nombre": COMPANIES.c.nombre.asc(),
    "empleados": LATEST.c.empleados.desc().nulls_last(),
}


def company_summary():
    return select(
        *COMPANIES.c,
        LATEST.c.ventas,
        LATEST.c.empleados,
        LATEST.c.tamano,
        ALERT.label("tiene_alerta"),
        LATEST.c.motivo_alerta,
    )


def list_companies(filters: CompanyFilters) -> tuple[int, list[RowMapping]]:
    source = COMPANIES.outerjoin(LATEST, true())
    exact_filters = {
        COMPANIES.c.grupo: filters.group,
        COMPANIES.c.seccion_ciiu: filters.industry_section,
        COMPANIES.c.provincia: filters.province,
        COMPANIES.c.en_piloto: filters.in_pilot,
        COMPANIES.c.estado_ficha: filters.profile_status,
        LATEST.c.tamano: filters.size,
        ALERT: filters.has_alert,
    }
    conditions = [field == value for field, value in exact_filters.items() if value is not None]
    if filters.name is not None:
        conditions.append(COMPANIES.c.nombre.icontains(filters.name, autoescape=True))

    count = select(func.count()).select_from(source).where(*conditions)
    page = (
        company_summary()
        .select_from(source)
        .where(*conditions)
        .order_by(SORTS[filters.sort], COMPANIES.c.expediente)
        .limit(filters.limit)
        .offset(filters.offset)
    )
    with read_only_connection() as connection:
        bindings = {"directory_release_key": resolve_release(connection)["release_key"]}
        total = connection.execute(count, bindings).scalar_one()
        if filters.offset >= total:
            return total, []
        return total, list(connection.execute(page, bindings).mappings())


def get_company(company_id: int) -> tuple[RowMapping, list[RowMapping], RowMapping | None] | None:
    company_query = (
        company_summary()
        .select_from(COMPANIES.outerjoin(LATEST, true()))
        .where(COMPANIES.c.expediente == company_id)
    )
    figures_query = (
        select(
            *(field for field in FIGURES.c if field is not FIGURES.c.tamano_derivado),
            FIGURES.c.tamano_derivado.label("tamano"),
        )
        .where(FIGURES.c.expediente == company_id)
        .order_by(FIGURES.c.anio.desc())
    )
    profile_query = select(PROFILES).where(PROFILES.c.expediente == company_id)
    with read_only_connection() as connection:
        bindings = {"directory_release_key": resolve_release(connection)["release_key"]}
        company = connection.execute(company_query, bindings).mappings().one_or_none()
        if company is None:
            return None
        figures = list(connection.execute(figures_query).mappings())
        profile = None
        if company["en_piloto"]:
            profile = connection.execute(profile_query).mappings().one_or_none()
        return company, figures, profile


_PROFILE_PILOT_COLUMNS = (
    "correo_corporativo",
    "correo_corporativo_fuente",
    "telefono",
    "telefono_fuente",
    "dominio",
    "estado_descubrimiento",
    "evidencia_descubrimiento",
    "nombre_comercial",
    "nombre_comercial_fuente",
    "logo",
    "logo_fuente",
    "descripcion",
    "descripcion_fuente",
    "mision",
    "mision_fuente",
    "vision",
    "vision_fuente",
    "historia",
    "historia_fuente",
    "valores",
    "valores_fuente",
    "productos",
    "productos_fuente",
    "servicios",
    "servicios_fuente",
    "ubicacion",
    "ubicacion_fuente",
    "sitio_web",
    "estado_verificacion",
    "capturado_en",
    "actualizado_en",
)


def get_company_profile_pilot(expediente: int) -> RowMapping | None:
    """Tabla propia `perfil_empresa` del piloto de perfiles corporativos; independiente de
    `ficha_vigente`."""
    with read_only_connection() as connection:
        return (
            connection.execute(
                text(
                    f"SELECT {','.join(_PROFILE_PILOT_COLUMNS)} "
                    "FROM public.perfil_empresa WHERE expediente=:expediente "
                    "AND estado_descubrimiento='verificado'"
                ),
                {"expediente": expediente},
            )
            .mappings()
            .one_or_none()
        )


def sector_summary() -> list[RowMapping]:
    """Agregados por sector y división CIIU de la cohorte activa y de su cobertura web.

    Solo cuenta empresas, suma ventas del ejercicio vigente y cuenta perfiles web verificados; no
    expone datos individuales. Ausencia de perfil no implica que la empresa no tenga sitio."""
    with read_only_connection(timeout="20s") as connection:
        return list(
            connection.execute(
                text("""
                    SELECT f.sector, left(f.ciiu, 3) AS division_ciiu, f.anio,
                           count(*) AS empresas,
                           count(f.ventas) AS con_ventas,
                           sum(f.ventas) AS ventas_totales,
                           count(*) FILTER (WHERE p.estado_descubrimiento = 'verificado')
                               AS con_web_verificada,
                           count(*) FILTER (WHERE p.estado_descubrimiento = 'verificado'
                               AND p.estado_verificacion = 'completo') AS perfiles_completos,
                           count(*) FILTER (WHERE p.estado_descubrimiento = 'verificado'
                               AND p.estado_verificacion = 'parcial') AS perfiles_parciales,
                           count(*) FILTER (WHERE p.estado_descubrimiento = 'verificado'
                               AND p.logo IS NOT NULL) AS con_logo,
                           count(*) FILTER (WHERE p.estado_descubrimiento = 'verificado'
                               AND p.mision IS NOT NULL) AS con_mision
                    FROM public.v_ficha_empresa f
                    LEFT JOIN public.perfil_empresa p USING (expediente)
                    GROUP BY f.sector, left(f.ciiu, 3), f.anio
                    ORDER BY f.sector, division_ciiu
                """)
            )
            .mappings()
            .all()
        )
