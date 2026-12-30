import time
from functools import lru_cache

from sqlalchemy import (
    bindparam,
    case,
    column,
    exists,
    false,
    func,
    literal,
    select,
    table,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB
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


WEB = table(
    "perfil_empresa",
    column("expediente"),
    column("estado_descubrimiento"),
    column("nivel_identidad"),
    column("atributos", JSONB),
    schema="public",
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
    if filters.city is not None:
        conditions.append(COMPANIES.c.ciudad == filters.city.upper())
    web = [WEB.c.expediente == COMPANIES.c.expediente, WEB.c.estado_descubrimiento == "verificado"]
    if filters.has_website is not None:
        verified = exists(select(literal(1)).select_from(WEB).where(*web))
        conditions.append(verified if filters.has_website else ~verified)
    if filters.technology is not None:
        conditions.append(
            exists(
                select(literal(1))
                .select_from(WEB)
                .where(
                    *web,
                    WEB.c.atributos["tecnologias"].contains([{"categoria": filters.technology}]),
                )
            )
        )
    if filters.identity_level is not None:
        conditions.append(exists(select(literal(1)).select_from(WEB).where(
            *web, WEB.c.nivel_identidad == filters.identity_level)))  # fmt: skip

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
    "nivel_identidad",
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


ELEMENTS_SQL = (
    "((p.descripcion IS NOT NULL)::int + (p.mision IS NOT NULL)::int"
    " + (p.vision IS NOT NULL)::int + (p.productos IS NOT NULL)::int"
    " + (p.servicios IS NOT NULL)::int + (p.logo IS NOT NULL)::int"
    " + (p.correo_corporativo IS NOT NULL OR p.telefono IS NOT NULL)::int)"
)
PROFILE_ELEMENTS = ("descripcion", "mision", "vision", "productos", "servicios", "logo")


def profile_elements(row) -> int:
    """Elementos publicados en el perfil: descripción, misión, visión, productos, servicios,
    logo y un medio de contacto (correo o teléfono)."""
    count = sum(1 for field in PROFILE_ELEMENTS if row.get(field))
    return count + bool(row.get("correo_corporativo") or row.get("telefono"))


def profile_level(row) -> str:
    """Completo: los seis campos obligatorios. Rico: tres o más elementos. Básico: uno o dos.
    Solo nombre: ningún elemento, pero el sitio publica el nombre comercial (u otro campo)."""
    if row.get("estado_verificacion") == "completo":
        return "completo"
    elements = profile_elements(row)
    if elements:
        return "rico" if elements >= 3 else "basico"
    return "solo_nombre" if row.get("estado_verificacion") == "parcial" else "sin_evidencia"


_SUMMARIES: dict[str, tuple[float, list]] = {}


def _for_a_minute(key: str, compute) -> list:
    """Agregados de la cohorte activa guardados 60 s: solo cambian con una carga o activación
    (diaria como mucho) y el portal los pide en cada visita (unos 120 ms por consulta)."""
    now = time.monotonic()
    cached = _SUMMARIES.get(key)
    if cached and now - cached[0] < 60:
        return cached[1]
    value = compute()
    _SUMMARIES[key] = (now, value)
    return value


def sector_summary() -> list[RowMapping]:
    return _for_a_minute("sectores", _read_sector_summary)


def web_coverage() -> list[RowMapping]:
    return _for_a_minute("cobertura_web", _read_web_coverage)


def _read_web_coverage() -> list[RowMapping]:
    """Cobertura del perfil web por sector: estado del descubrimiento, motivo agrupado de lo que
    falta y campos presentes entre los sitios verificados. Solo conteos."""
    with read_only_connection(timeout="20s") as connection:
        return list(
            connection.execute(
                text("""
            SELECT g.categoria_referencia AS sector, count(*) AS empresas,
              count(*) FILTER (WHERE p.estado_descubrimiento = 'verificado') AS verificadas,
              count(*) FILTER (WHERE p.estado_descubrimiento = 'ambiguo') AS ambiguas,
              count(*) FILTER (WHERE p.estado_descubrimiento = 'pendiente_revision')
                AS pendientes_revision,
              count(*) FILTER (WHERE p.estado_descubrimiento = 'restringido') AS restringidas,
              count(*) FILTER (WHERE coalesce(p.estado_descubrimiento, 'no_encontrado')
                               = 'no_encontrado') AS sin_dominio,
              count(*) FILTER (WHERE p.evidencia_descubrimiento LIKE 'robots_no_disponible%'
                               OR p.evidencia_descubrimiento LIKE 'error%') AS sitio_no_responde,
              count(*) FILTER (WHERE p.evidencia_descubrimiento LIKE 'candidato_por_nombre%')
                AS candidato_sin_identidad_fuerte,
              count(*) FILTER (WHERE p.estado_descubrimiento = 'verificado'
                               AND p.logo IS NOT NULL) AS con_logo,
              count(*) FILTER (WHERE p.estado_descubrimiento = 'verificado'
                               AND p.descripcion IS NOT NULL) AS con_descripcion,
              count(*) FILTER (WHERE p.estado_descubrimiento = 'verificado'
                               AND p.mision IS NOT NULL) AS con_mision,
              count(*) FILTER (WHERE p.estado_descubrimiento = 'verificado'
                               AND (p.productos IS NOT NULL OR p.servicios IS NOT NULL))
                AS con_productos_o_servicios,
              count(*) FILTER (WHERE p.estado_descubrimiento = 'verificado'
                               AND p.correo_corporativo IS NOT NULL) AS con_correo,
              count(*) FILTER (WHERE p.estado_descubrimiento = 'verificado'
                               AND p.atributos ? 'redes_sociales') AS con_redes,
              count(*) FILTER (WHERE p.estado_descubrimiento = 'verificado'
                               AND p.atributos ? 'certificaciones') AS con_certificaciones,
              count(*) FILTER (WHERE p.estado_descubrimiento = 'verificado'
                               AND p.atributos ? 'fundacion') AS con_fundacion,
              count(*) FILTER (WHERE p.estado_descubrimiento = 'verificado'
                               AND p.atributos ? 'tecnologias') AS con_evidencia_tecnologica,
              count(DISTINCT d.expediente) AS con_documentos
            FROM public.v_gold_empresa g
            LEFT JOIN public.perfil_empresa p USING (expediente)
            LEFT JOIN (SELECT DISTINCT expediente FROM public.registro_empresa_fuente
                       WHERE fuente = 'documento_web') d USING (expediente)
            WHERE g.release_key = (SELECT release_key FROM public.v_gold_release WHERE active)
            GROUP BY ROLLUP (g.categoria_referencia)
            ORDER BY g.categoria_referencia NULLS FIRST""")
            ).mappings()
        )


def _read_sector_summary() -> list[RowMapping]:
    """Agregados por sector y división CIIU de la cohorte activa y de su cobertura web.

    Solo cuenta empresas, suma ventas del ejercicio vigente y cuenta perfiles web verificados; no
    expone datos individuales. Ausencia de perfil no implica que la empresa no tenga sitio."""
    with read_only_connection(timeout="20s") as connection:
        return list(
            connection.execute(
                text(f"""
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
                               AND p.estado_verificacion <> 'completo'
                               AND {ELEMENTS_SQL} >= 3) AS perfiles_ricos,
                           count(*) FILTER (WHERE p.estado_descubrimiento = 'verificado'
                               AND p.estado_verificacion <> 'completo'
                               AND {ELEMENTS_SQL} BETWEEN 1 AND 2) AS perfiles_basicos,
                           count(*) FILTER (WHERE p.estado_descubrimiento = 'verificado'
                               AND p.estado_verificacion <> 'completo'
                               AND {ELEMENTS_SQL} = 0) AS perfiles_sin_elementos,
                           count(*) FILTER (WHERE p.nivel_identidad
                               = 'identidad_juridica_confirmada') AS identidad_confirmada,
                           count(*) FILTER (WHERE p.nivel_identidad = 'marca_comercial')
                               AS identidad_por_marca,
                           count(*) FILTER (WHERE p.nivel_identidad = 'evidencia_insuficiente')
                               AS identidad_no_confirmada,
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


PEER_INDICATORS = (
    "margen_neto",
    "roa_promedio",
    "roe_promedio",
    "liquidez_corriente",
    "endeudamiento_activos",
    "crecimiento_ventas",
    "autonomia_patrimonial",
    "ventas_por_empleado",
)
# Tamaño por ventas anuales (Reglamento al Código Orgánico de la Producción, art. 106; la misma
# regla usa `etl historico inteligencia-empresarial`).
SIZE_SQL = """CASE WHEN v.ventas IS NULL OR v.ventas <= 0 THEN NULL
                   WHEN v.ventas <= 100000 THEN 'micro' WHEN v.ventas <= 1000000 THEN 'pequena'
                   WHEN v.ventas <= 5000000 THEN 'mediana' ELSE 'grande' END"""


def size_band(sales) -> str | None:
    if sales is None or float(sales) <= 0:
        return None
    limits = ((1e5, "micro"), (1e6, "pequena"), (5e6, "mediana"))
    return next((name for limit, name in limits if float(sales) <= limit), "grande")


@lru_cache(maxsize=2)
def _net_income_zero_share(release) -> dict[int, float]:
    """Proporción de la cohorte con utilidad neta del resumen igual a 0, por ejercicio."""
    with read_only_connection(timeout="30s") as connection:
        return {
            year: float(share)
            for year, share in connection.execute(
                text("""SELECT anio, avg((value_exact::numeric = 0)::int)
                   FROM public.v_gold_medida_conciliada
                   WHERE release_key=:release AND concept='utilidad_neta'
                     AND scope='summary_net_result' AND status='reported'
                   GROUP BY anio"""),
                {"release": release},
            ).all()
        }


@lru_cache(maxsize=512)
def _peer_distribution(release, year, sector, division, band=None) -> tuple:
    """Cuartiles por sector, mediana por división y cuartiles de los pares (misma división y
    tamaño por ventas del mismo ejercicio) de una versión Gold.

    Es la misma para todas las empresas del grupo, así que se guarda en caché por versión:
    al activarse otra versión Gold cambia la clave y nunca se sirve un valor anterior."""
    with read_only_connection(timeout="30s") as connection:
        return tuple(
            connection.execute(
                text(f"""WITH v AS (
                   SELECT expediente, value_exact::numeric AS ventas
                   FROM public.v_gold_medida_conciliada
                   WHERE release_key=:release AND anio=:anio AND concept='ventas'
                     AND scope='sales_revenue' AND status='reported'),
                 s AS (
                   SELECT i.indicator, i.value_exact::numeric AS v, f.sector,
                          left(f.ciiu, 3) AS division, {SIZE_SQL} AS tamano
                   FROM public.v_gold_indicador i
                   JOIN public.v_ficha_empresa f USING (expediente)
                   LEFT JOIN v USING (expediente)
                   WHERE i.release_key=:release AND i.anio=:anio AND i.status='calculated'
                     AND i.indicator = ANY(:indicators)
                     AND (f.sector=:sector OR left(f.ciiu, 3)=:division))
               SELECT indicator,
                      count(*) FILTER (WHERE sector=:sector) AS empresas_sector,
                      percentile_cont(0.25) WITHIN GROUP (ORDER BY v)
                          FILTER (WHERE sector=:sector) AS p25_sector,
                      percentile_cont(0.5) WITHIN GROUP (ORDER BY v)
                          FILTER (WHERE sector=:sector) AS mediana_sector,
                      percentile_cont(0.75) WITHIN GROUP (ORDER BY v)
                          FILTER (WHERE sector=:sector) AS p75_sector,
                      count(*) FILTER (WHERE division=:division) AS empresas_division,
                      percentile_cont(0.5) WITHIN GROUP (ORDER BY v)
                          FILTER (WHERE division=:division) AS mediana_division,
                      count(*) FILTER (WHERE division=:division AND tamano=:band)
                          AS empresas_pares,
                      percentile_cont(0.25) WITHIN GROUP (ORDER BY v)
                          FILTER (WHERE division=:division AND tamano=:band) AS p25_pares,
                      percentile_cont(0.5) WITHIN GROUP (ORDER BY v)
                          FILTER (WHERE division=:division AND tamano=:band) AS mediana_pares,
                      percentile_cont(0.75) WITHIN GROUP (ORDER BY v)
                          FILTER (WHERE division=:division AND tamano=:band) AS p75_pares
               FROM s GROUP BY indicator ORDER BY indicator"""),
                {
                    "release": release,
                    "anio": year,
                    "indicators": list(PEER_INDICATORS),
                    "sector": sector,
                    "division": division,
                    "band": band,
                },
            )
            .mappings()
            .all()
        )


def extended_profile(company_id: int) -> dict | None:
    """Ficha ampliada de una empresa de la cohorte activa: actividad y sucursales del SRI,
    cifras e indicadores del Gold activo y contratación pública.

    No incluye el contacto registrado en la SCVS, cuya licencia de reutilización no está
    verificada. Ausencia de un dato no implica que valga cero."""
    with read_only_connection(timeout="30s") as connection:

        def rows(sql: str, **params) -> list[dict]:
            return [dict(r) for r in connection.execute(text(sql), params).mappings()]

        base = rows(
            """SELECT release_key, ruc, razon_social, sector, ciiu, anio, estado_societario,
                      provincia, canton, ciudad, tipo_compania, corte_directorio,
                      nombre_comercial, actividad_economica, estado_contribuyente,
                      establecimientos, ciiu_sri, estado_web, sitio_web
               FROM public.v_ficha_empresa WHERE expediente=:expediente""",
            expediente=company_id,
        )
        if not base:
            return None
        company = base[0]
        release, ruc = company.pop("release_key"), company["ruc"]
        offices = rows(
            """SELECT datos->>'provincia' AS provincia, datos->>'canton' AS canton,
                      count(*) AS total,
                      count(*) FILTER (WHERE datos->>'estado' = 'ABI') AS abiertos
               FROM public.registro_empresa_fuente
               WHERE expediente=:expediente AND ruc=:ruc AND fuente='sri'
               GROUP BY 1, 2 ORDER BY total DESC, provincia, canton""",
            expediente=company_id,
            ruc=ruc,
        )
        procurement = rows(
            """SELECT extract(year FROM nullif(datos->>'fecha_adjudicacion','')::date)::int AS anio,
                      count(*) AS adjudicaciones, count(datos->>'monto_usd') AS con_monto,
                      sum((datos->>'monto_usd')::numeric) AS monto_adjudicado_usd
               FROM public.registro_empresa_fuente
               WHERE expediente=:expediente AND ruc=:ruc AND fuente='sercop'
               GROUP BY 1 ORDER BY 1""",
            expediente=company_id,
            ruc=ruc,
        )
        figures = rows(
            """SELECT anio, concept, scope, unit, value_exact AS valor, status
               FROM public.v_gold_medida_conciliada
               WHERE release_key=:release AND expediente=:expediente
               ORDER BY anio, concept, scope, unit""",
            release=release,
            expediente=company_id,
        )
        indicators = rows(
            """SELECT anio, indicator, unit, value_exact AS valor, status, reason
               FROM public.v_gold_indicador
               WHERE release_key=:release AND expediente=:expediente
               ORDER BY anio, indicator""",
            release=release,
            expediente=company_id,
        )
        provenance = rows(
            """SELECT fuente, count(*) AS registros, min(periodo) AS periodo_desde,
                      max(periodo) AS periodo_hasta, min(licencia) AS licencia,
                      count(DISTINCT archivo_sha256) AS archivos,
                      min(archivo_origen) AS archivo_origen
               FROM public.registro_empresa_fuente
               WHERE expediente=:expediente AND ruc=:ruc AND fuente IN ('sri', 'sercop')
               GROUP BY fuente ORDER BY fuente""",
            expediente=company_id,
            ruc=ruc,
        )
        web = rows(
            """SELECT dominio, estado_descubrimiento, evidencia_descubrimiento,
                      estado_verificacion, capturado_en,
                      CASE WHEN estado_descubrimiento = 'verificado' THEN atributos
                           ELSE '{}'::jsonb END AS atributos
               FROM public.perfil_empresa WHERE expediente=:expediente AND ruc_referencia=:ruc""",
            expediente=company_id,
            ruc=ruc,
        )
        # Hechos extraídos de PDF públicos del sitio verificado; el documento no se almacena.
        documents = rows(
            """SELECT datos->>'tipo' AS tipo, datos->>'titulo' AS titulo, archivo_origen AS url,
                      archivo_sha256 AS sha256, (datos->>'paginas')::int AS paginas,
                      periodo AS anio_probable, (datos->>'requiere_ocr')::boolean AS requiere_ocr,
                      datos->>'identidad_en_documento' AS identidad_en_documento,
                      datos->'hechos' AS hechos, actualizado_en AS procesado_en
               FROM public.registro_empresa_fuente
               WHERE fuente='documento_web' AND expediente=:expediente AND ruc=:ruc
               ORDER BY periodo DESC NULLS LAST, datos->>'tipo'""",
            expediente=company_id,
            ruc=ruc,
        )
        division = (company.get("ciiu") or "")[:3]
        sales = next((f["valor"] for f in figures if f["anio"] == company.get("anio")
                      and f["concept"] == "ventas" and f["scope"] == "sales_revenue"
                      and f["status"] == "reported"), None)  # fmt: skip
        band = size_band(sales)
        peers = [
            dict(r)
            for r in _peer_distribution(
                release, company.get("anio"), company.get("sector"), division, band
            )
        ]
    own = {
        r["indicator"]: r["valor"]
        for r in indicators
        if r["anio"] == company.get("anio") and r.get("status") == "calculated"
    }
    for peer in peers:
        peer["valor_empresa"] = own.get(peer["indicator"])
        peer["division_ciiu"] = division
    meaning = {
        "sri": "fecha de inicio de actividades de los establecimientos",
        "sercop": "fecha de adjudicación",
    }
    for source in provenance:
        source["significado_del_periodo"] = meaning.get(source["fuente"])
    from api.repositories.financial_variants import analytic_indicators

    return {
        "empresa": company,
        "sucursales": offices,
        "contratacion_publica": procurement,
        "cifras": figures,
        "indicadores": indicators,
        "indicadores_analiticos": analytic_indicators(
            company_id, figures, indicators, _net_income_zero_share(release)
        ),
        "comparacion_sectorial": {
            "anio": company.get("anio"),
            "tamano_por_ventas": band,
            "indicadores": peers,
        },
        "atributos_web": (web[0]["atributos"] or {}) if web else {},
        "documentos_publicos": documents,
        "procedencia": {
            "gold": {"release_key": release, "fuente": "SCVS, estados financieros y ranking"},
            "directorio": {"corte": company.get("corte_directorio")},
            "registros": provenance,
            "sitio_web": {k: v for k, v in web[0].items() if k != "atributos"} if web else None,
        },
    }


def territorial_summary() -> list[RowMapping]:
    return _for_a_minute("territorio", _read_territorial_summary)


def _read_territorial_summary() -> list[RowMapping]:
    """Agregados por provincia de la cohorte activa: empresas, ventas y cobertura web.

    Solo conteos y sumas; no expone datos individuales."""
    with read_only_connection(timeout="20s") as connection:
        return list(
            connection.execute(
                text("""
                    SELECT coalesce(nullif(f.provincia, ''), 'SIN PROVINCIA') AS provincia,
                           count(*) AS empresas, count(f.ventas) AS con_ventas,
                           sum(f.ventas) AS ventas_totales,
                           count(*) FILTER (WHERE p.estado_descubrimiento = 'verificado')
                               AS con_web_verificada,
                           count(*) FILTER (WHERE p.nivel_identidad
                               = 'identidad_juridica_confirmada') AS identidad_confirmada
                    FROM public.v_ficha_empresa f
                    LEFT JOIN public.perfil_empresa p USING (expediente)
                    GROUP BY 1 ORDER BY empresas DESC
                """)
            )
            .mappings()
            .all()
        )


_FRESHNESS: dict = {}


def data_freshness() -> dict:
    """Cortes y fechas de los datos que sirve la API, para vigilar su frescura.

    Se guarda 60 s: las cargas son diarias como mucho y el pie del portal la pide en cada visita."""
    now = time.monotonic()
    if _FRESHNESS and now - _FRESHNESS["at"] < 60:
        return _FRESHNESS["value"]
    value = _read_freshness()
    _FRESHNESS.update(at=now, value=value)
    return value


def _read_freshness() -> dict:
    with read_only_connection(timeout="10s") as connection:
        row = (
            connection.execute(
                text("""
                    SELECT (SELECT max(periodo) FROM public.registro_empresa_fuente
                            WHERE fuente = 'scvs') AS corte_directorio,
                           (SELECT max(anio) FROM public.v_ficha_empresa) AS ultimo_ejercicio,
                           (SELECT max(capturado_en) FROM public.perfil_empresa
                            WHERE estado_descubrimiento = 'verificado')
                               AS ultima_carga_perfiles_web,
                           (SELECT max(actualizado_en) FROM public.perfil_empresa)
                               AS ultima_actualizacion_perfiles,
                           (SELECT max(actualizado_en) FROM public.registro_empresa_fuente)
                               AS ultima_actualizacion_registros
                """)
            )
            .mappings()
            .one()
        )
        release = resolve_release(connection)
    return dict(row) | {"version_gold": release["release_id"]}
