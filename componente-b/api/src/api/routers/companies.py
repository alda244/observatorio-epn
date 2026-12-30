from typing import Annotated, Literal

from fastapi import APIRouter, Path, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy.engine import RowMapping

from api.errors import problem
from api.repositories import companies
from api.repositories.provenance import ranking_sources
from api.schemas.companies import (
    AnnualFigures,
    CompanyDetail,
    CompanyFilters,
    CompanyPage,
    CompanyProfile,
    CompanyProfilePilot,
    CompanySummary,
    ExtendedProfile,
    SectorSummary,
)

router = APIRouter(prefix="/v1", tags=["datos-abiertos"])


@router.get(
    "/empresas",
    operation_id="listarEmpresas",
    responses={
        400: {"content": {"application/problem+json": {}}, "description": "Parámetro inválido"}
    },
)
def list_companies(filters: Annotated[CompanyFilters, Query()]) -> CompanyPage:
    total, rows = companies.list_companies(filters)
    return CompanyPage(
        total=total,
        limit=filters.limit,
        offset=filters.offset,
        items=[CompanySummary.model_validate(row) for row in rows],
    )


@router.get(
    "/empresas/resumen-sectorial",
    response_model=list[SectorSummary],
    operation_id="resumenSectorial",
)
def sector_summary() -> list[SectorSummary]:
    """Cobertura web y ventas del ejercicio vigente por sector y división CIIU."""
    sectors: dict[str, dict] = {}
    for row in companies.sector_summary():
        entry = sectors.setdefault(
            row["sector"],
            {
                "sector": row["sector"],
                "empresas": 0,
                "ventas_totales": 0.0,
                "con_web_verificada": 0,
                "perfiles_completos": 0,
                "perfiles_parciales": 0,
                "perfiles_ricos": 0,
                "perfiles_basicos": 0,
                "perfiles_sin_elementos": 0,
                "identidad_confirmada": 0,
                "identidad_por_marca": 0,
                "identidad_no_confirmada": 0,
                "divisiones": [],
                "nota": (
                    "Perfiles web verificados por contenido; la ausencia de perfil no implica "
                    "que la empresa no tenga sitio."
                ),
            },
        )
        entry["empresas"] += row["empresas"]
        entry["ventas_totales"] += float(row["ventas_totales"] or 0)
        for key in (
            "con_web_verificada",
            "perfiles_completos",
            "perfiles_parciales",
            "perfiles_ricos",
            "perfiles_basicos",
            "perfiles_sin_elementos",
            "identidad_confirmada",
            "identidad_por_marca",
            "identidad_no_confirmada",
        ):
            entry[key] += row[key]
        entry["divisiones"].append(dict(row))
    return [SectorSummary.model_validate(entry) for entry in sectors.values()]


@router.get("/empresas/cobertura-web", operation_id="coberturaWeb")
def web_coverage() -> list[dict]:
    """Cobertura del perfil web por sector (fila sin sector = total): estado del descubrimiento,
    motivos de lo que falta y campos presentes entre los sitios verificados. Solo conteos."""
    return [{**r, "sector": r["sector"] or "TOTAL"} for r in companies.web_coverage()]


@router.get("/empresas/resumen-territorial", operation_id="resumenTerritorial")
def territorial_summary() -> list[dict]:
    """Empresas, ventas y cobertura web por provincia; solo agregados."""
    return [
        {**row, "ventas_totales": float(row["ventas_totales"] or 0)}
        for row in companies.territorial_summary()
    ]


@router.get(
    "/contexto/tic",
    operation_id="contextoTic",
    response_model=None,
    responses={503: {"content": {"application/problem+json": {}}, "description": "Sin datos TIC"}},
)
def tic_context(
    request: Request,
    table: Annotated[str | None, Query(alias="cuadro", pattern=r"^\d{1,2}[AB]$")] = None,
    dimension: Annotated[str | None, Query(pattern=r"^(sector|tamano)$")] = None,
) -> dict | JSONResponse:
    """Adopción y uso de TIC en empresas por sector o tamaño (ENESEM, INEC; CC BY 4.0)."""
    from api.repositories.tic import tic_context as read_tic

    data = read_tic(table, dimension)
    if data is None:
        return problem(
            503, "No disponible", "Las estadísticas TIC no están procesadas", request.url.path
        )
    return data


@router.get("/empresas/ranking-publico", operation_id="rankingPublico")
def public_ranking(
    indicator: Annotated[
        Literal[
            "ventas",
            "activo",
            "pasivo",
            "patrimonio",
            "utilidad_neta",
            "empleados",
            "margen_neto",
            "roa_promedio",
            "roe_promedio",
            "liquidez_corriente",
            "endeudamiento_activos",
            "autonomia_patrimonial",
            "rotacion_activos_promedio",
        ],
        Query(alias="indicador"),
    ] = "ventas",
    year: Annotated[int, Query(alias="anio", ge=2012, le=2026)] = 2025,
    sector: Annotated[str | None, Query(pattern=r"^(TEC|G|C|M|K)$")] = None,
    province: Annotated[str | None, Query(alias="provincia", max_length=40)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0, le=20000)] = 0,
) -> dict:
    """Empresas de la cohorte ordenadas por una medida o un indicador oficial en un año."""
    from api.repositories.analytics import ranking

    return ranking(indicator, year, sector, province, limit, offset)


@router.get("/empresas/sectores/{sector}/evolucion", operation_id="evolucionSectorial")
def sector_evolution(sector: Annotated[str, Path(pattern=r"^(TEC|G|C|M|K)$")]) -> dict:
    """Evolución 2012–2025 de una categoría: ventas, cobertura, HHI, CR4 y contratación."""
    from api.repositories.analytics import sector_evolution as read

    return read(sector)


@router.get(
    "/empresas/{expediente}/evolucion",
    operation_id="evolucionEmpresa",
    response_model=None,
)
def company_evolution(
    request: Request, company_id: Annotated[int, Path(alias="expediente", ge=1)]
) -> dict | JSONResponse:
    """Serie financiera con variación interanual, CAGR y percentil de ventas en su categoría."""
    from api.repositories.analytics import company_evolution as read

    data = read(company_id)
    if data is None:
        return problem(
            404,
            "No encontrado",
            f"No existe una empresa con el expediente {company_id}",
            request.url.path,
        )
    return data


@router.get("/contexto/tic/serie", operation_id="serieTic", response_model=None)
def tic_series(
    request: Request,
    concept: Annotated[str | None, Query(alias="concepto", pattern=r"^[a-z_]{3,40}$")] = None,
    dimension: Annotated[str | None, Query(pattern=r"^(total|sector|tamano)$")] = None,
) -> dict | JSONResponse:
    """Evolución 2016–2024 de indicadores TIC armonizados (ENESEM, INEC; CC BY 4.0)."""
    from api.repositories.tic import tic_series as read_series

    data = read_series(concept, dimension)
    if data is None:
        return problem(503, "No disponible", "La serie TIC no está procesada", request.url.path)
    return data


@router.get(
    "/contexto/tic/proyeccion", operation_id="proyeccionTic", response_model=None, deprecated=True
)
def tic_projection(
    request: Request,
    concept: Annotated[str | None, Query(alias="concepto", pattern=r"^[a-z_]{3,40}$")] = None,
) -> dict | JSONResponse:
    """Obsoleta desde la API 1.37: usar `/v1/contexto/proyecciones` (series `enesem_tic.*`), que
    evalúa más modelos (ingenuo, deriva, lineal) con MASE y diagnóstico de residuos. Se conserva
    sin cambios hasta una versión mayor: proyección 2025–2026 (ingenuo frente a lineal)."""
    from api.repositories.tic import tic_projection as read_projection

    data = read_projection(concept)
    if data is None:
        return problem(
            503, "No disponible", "La proyección TIC no está procesada", request.url.path
        )
    return data


@router.get("/datos-abiertos", operation_id="catalogoDatosAbiertos", response_model=None)
def open_data_catalog(request: Request) -> dict | JSONResponse:
    """Conjuntos con licencia abierta preparados en local: elegibles, preparados y publicados.

    «Publicado» exige una URL externa verificada; hoy ninguno lo está. Las descargas locales
    solo incluyen recursos con licencia comprobada (por ejemplo, el SRI excluye 2021)."""
    from api.repositories.open_data import catalog

    data = catalog()
    if data is None:
        return problem(503, "No disponible", "El catálogo no está preparado", request.url.path)
    return data


@router.get("/datos-abiertos/{conjunto}/{archivo}", operation_id="descargaDatoAbierto",
            response_model=None)  # fmt: skip
def open_data_file(
    request: Request,
    conjunto: Annotated[str, Path(pattern=r"^[a-z0-9-]{3,60}$")],
    archivo: Annotated[str, Path(pattern=r"^[a-z0-9_.-]{3,80}$")],
):
    """Descarga local de un recurso autorizado del catálogo (CSV, Parquet, JSON, diccionario o
    metadatos)."""
    from fastapi.responses import FileResponse

    from api.repositories.open_data import resource

    path = resource(conjunto, archivo)
    if path is None:
        return problem(
            404, "No encontrado", "Recurso no autorizado o inexistente", request.url.path
        )
    media = {".json": "application/json", ".parquet": "application/vnd.apache.parquet"}.get(
        path.suffix, "text/csv; charset=utf-8"
    )
    return FileResponse(path, media_type=media, filename=path.name)


@router.get("/datos-abiertos/{conjunto}/{archivo}/vista", operation_id="vistaDatoAbierto",
            response_model=None)  # fmt: skip
def open_data_preview(
    request: Request,
    conjunto: Annotated[str, Path(pattern=r"^[a-z0-9-]{3,60}$")],
    archivo: Annotated[str, Path(pattern=r"^[a-z0-9_.-]{3,80}\.csv$")],
    filas: Annotated[int, Query(ge=1, le=100)] = 20,
) -> dict | JSONResponse:
    """Vista previa de las primeras filas de un CSV autorizado del catálogo."""
    from api.repositories.open_data import preview

    data = preview(conjunto, archivo, filas)
    if data is None:
        return problem(404, "No encontrado", "Recurso no autorizado o inexistente",
                       request.url.path)  # fmt: skip
    return data


@router.get("/contexto/tic/hogares-personas", operation_id="ticHogaresPersonas",
            response_model=None)  # fmt: skip
def household_tic(
    request: Request,
    indicator: Annotated[str | None, Query(alias="indicador", pattern=r"^[a-z_]{3,40}$")] = None,
    year: Annotated[int | None, Query(alias="anio", ge=2014, le=2100)] = None,
) -> dict | JSONResponse:
    """Acceso y uso de TIC en hogares y personas (ENEMDU, INEC; CC BY 4.0), 2022–2025.

    Estimaciones reproducidas desde microdatos con la sintaxis oficial, por nacional, área,
    sexo y provincia, con error estándar, CV e intervalo; serie publicada 2014–2020. No
    describen empresas."""
    from api.repositories.tic import household_tic as read_household

    data = read_household(indicator, year)
    if data is None:
        return problem(503, "No disponible", "ENEMDU TIC no está procesada", request.url.path)
    return data


@router.get("/contexto/tic/habilidades-digitales", operation_id="habilidadesDigitales",
            response_model=None)  # fmt: skip
def digital_skills(request: Request) -> dict | JSONResponse:
    """Registro Nacional de Habilidades Digitales (MINTEL, ago–oct 2021; CC BY 4.0).

    Proporciones de respuestas «sí» por tipo de encuestado en un registro voluntario sin
    ponderadores (n = 1.291): no representa a empresas ni hogares del país."""
    from api.repositories.tic import digital_skills as read_skills

    data = read_skills()
    if data is None:
        return problem(
            503, "No disponible", "El registro MINTEL no está procesado", request.url.path
        )
    return data


@router.get("/contexto/tic/ciudades-inteligentes", operation_id="ciudadesInteligentes",
            response_model=None)  # fmt: skip
def smart_cities(
    request: Request,
    year: Annotated[int | None, Query(alias="anio", ge=2020, le=2100)] = None,
) -> dict | JSONResponse:
    """Madurez de ciudades inteligentes y sostenibles (MINTEL, UIT-T Y.4904; CC BY 4.0).

    Respuestas declaradas por los 221 GAD municipales: proporción de «sí» por pregunta, nivel,
    dimensión y provincia, con las faltantes aparte, y porcentaje cantonal de hogares con
    internet (2022–2025). Describe gobiernos locales, no empresas ni hogares."""
    from api.repositories.tic import smart_cities as read_smart_cities

    data = read_smart_cities(year)
    if data is None:
        return problem(
            503, "No disponible", "La medición MINTEL no está procesada", request.url.path
        )
    if year is not None and not data["ediciones"]:
        return problem(404, "Sin edición", f"No hay medición para {year}", request.url.path)
    return data


@router.get("/contexto/economia-digital", operation_id="economiaDigital", response_model=None)
def digital_registries(request: Request) -> dict | JSONResponse:
    """Catastros del SRI: prestadores de servicios digitales del exterior, mercados en línea y
    agregadores de pago (CC BY 4.0). Son registros de retención del IVA: no miden ventas."""
    from api.repositories.tic import digital_registries as read_registries

    data = read_registries()
    if data is None:
        return problem(503, "No disponible", "Los catastros no están procesados", request.url.path)
    return data


@router.get("/contexto/innovacion/patentes", operation_id="solicitudesPropiedadIndustrial",
            response_model=None)  # fmt: skip
def industrial_property(request: Request) -> dict | JSONResponse:
    """Solicitudes de propiedad industrial presentadas al SENADI, 2011–2021 (CC BY 4.0), por
    año, residencia del titular, modalidad y sector. Cuenta solicitudes, no concesiones."""
    from api.repositories.tic import industrial_property as read_property

    data = read_property()
    if data is None:
        return problem(
            503, "No disponible", "Las solicitudes no están procesadas", request.url.path
        )
    return data


@router.get("/contexto/talento/oferta-academica", operation_id="ofertaAcademicaTic",
            response_model=None)  # fmt: skip
def academic_offer(request: Request) -> dict | JSONResponse:
    """Carreras del campo TIC vigentes en las IES (SENESCYT, CC BY-NC: uso no comercial con
    atribución, fuera del catálogo abierto) por nivel, modalidad, provincia y subárea."""
    from api.repositories.tic import academic_offer as read_offer

    data = read_offer()
    if data is None:
        return problem(503, "No disponible", "La oferta académica no está procesada",
                       request.url.path)  # fmt: skip
    return data


@router.get("/contexto/comercio-exterior", operation_id="comercioExterior", response_model=None)
def foreign_trade(request: Request) -> dict | JSONResponse:
    """Importaciones del régimen general (SENAE, CC BY) procesadas en flujo desde los CSV
    semestrales: totales anuales, bienes TIC por categoría, mes y país de origen, capítulos y el
    recibo (URL, bytes, SHA-256, filas) de cada archivo. No identifica importadores."""
    from api.repositories.tic import foreign_trade as read_trade

    data = read_trade()
    if data is None:
        return problem(503, "No disponible", "Las importaciones no están procesadas",
                       request.url.path)  # fmt: skip
    return data


@router.get("/empresas/presencia-tecnologica", operation_id="presenciaTecnologica",
            response_model=None)  # fmt: skip
def technology_presence(request: Request) -> dict | JSONResponse:
    """Presencia tecnológica declarada en sitios y PDF de las empresas con sitio verificado, por
    categoría (IA, datos, nube, ciberseguridad, comercio electrónico, automatización, software,
    transformación digital), nivel (ofrece, declara usar, menciona) y sector. Experimental: no es
    adopción comprobada ni representa a todas las empresas."""
    from api.repositories.tic import technology_presence as read_presence

    data = read_presence()
    if data is None:
        return problem(503, "No disponible", "La presencia tecnológica no está calculada",
                       request.url.path)  # fmt: skip
    return data


@router.get("/hallazgos", operation_id="hallazgosVerificados", response_model=None)
def key_findings(request: Request) -> dict | JSONResponse:
    """Hallazgos verificados para comunicar: cada cifra se calcula del artefacto que la produce
    (`etl historico hallazgos`) y llega con su advertencia, su fuente y la vista del portal."""
    from api.repositories.tic import key_findings as read_findings

    data = read_findings()
    if data is None:
        return problem(503, "No disponible", "Los hallazgos no están calculados",
                       request.url.path)  # fmt: skip
    return data


@router.get("/contexto/innovacion/actividades", operation_id="actividadesInnovacion",
            response_model=None)  # fmt: skip
def innovation_survey(request: Request) -> dict | JSONResponse:
    """Encuesta ACTI 2012–2014 (INEC–SENESCYT): gasto nacional en ciencia, tecnología e
    innovación, gasto empresarial en I+D, actividades y tipos de innovación de las empresas
    con 10 o más personas ocupadas y apoyo público, tal como los tabulados oficiales."""
    from api.repositories.tic import innovation_survey as read_survey

    data = read_survey()
    if data is None:
        return problem(503, "No disponible", "La encuesta ACTI no está procesada",
                       request.url.path)  # fmt: skip
    return data


@router.get("/contexto/contratacion-tecnologica", operation_id="contratacionTecnologica",
            response_model=None)  # fmt: skip
def technology_procurement(request: Request) -> dict | JSONResponse:
    """Contratación pública tecnológica (SERCOP, OCDS con CPC por ítem; CC BY 3.0 Ecuador).

    Procesos con mayoría de ítems tecnológicos por año, grupo y categoría; subcategorías
    indicativas; montos adjudicados y contratados sin atípicos; evidencia y muestra para
    validación humana (sin etiquetar). No hay gasto ejecutado publicado."""
    from api.repositories.tic import technology_procurement as read_procurement

    data = read_procurement()
    if data is None:
        return problem(
            503, "No disponible", "La contratación tecnológica no está procesada", request.url.path
        )
    return data


@router.get("/empresas/ecosistema-tecnologico", operation_id="ecosistemaTecnologico",
            response_model=None)  # fmt: skip
def technology_ecosystem(request: Request) -> dict | JSONResponse:
    """Empresas tecnológicas de la cohorte (CIIU J61, J62, J63, J582): serie 2012–2025 de
    empresas, ventas, empleo depurado, concentración y medianas; subsectores, provincias,
    ranking, comparación con las demás categorías, denominadores REEM y participación en la
    contratación pública tecnológica. Cohorte del Observatorio, no el sector nacional."""
    from api.repositories.tic import technology_ecosystem as read_ecosystem

    data = read_ecosystem()
    if data is None:
        return problem(503, "No disponible", "El ecosistema no está procesado", request.url.path)
    return data


@router.get("/empresas/inteligencia-empresarial", operation_id="inteligenciaEmpresarial",
            response_model=None)  # fmt: skip
def business_intelligence(request: Request) -> dict | JSONResponse:
    """Inteligencia empresarial descriptiva con control de sesgos: permanencia en los rankings
    SCVS completos, brecha entre la cohorte y la población de cada año, crecimiento en panel
    balanceado y no balanceado, alto crecimiento (Eurostat–OCDE), distribuciones de
    rentabilidad, apalancamiento y productividad, y exposición a la contratación pública."""
    from api.repositories.tic import business_intelligence as read_business

    data = read_business()
    if data is None:
        return problem(503, "No disponible", "La inteligencia empresarial no está procesada",
                       request.url.path)  # fmt: skip
    return data


@router.get("/contexto/inteligencia-artificial", operation_id="observatorioIa",
            response_model=None)  # fmt: skip
def ai_observatory(request: Request) -> dict | JSONResponse:
    """Observatorio de IA por dimensión, sin combinarlas: conocimiento declarado (MINTEL 2021),
    investigación (OpenAlex, CC0), inversión pública (SERCOP, tipos por regla sobre el objeto) y
    adopción (sin medición oficial)."""
    from api.repositories.tic import ai_observatory as read_ai

    data = read_ai()
    if data is None:
        return problem(503, "No disponible", "El observatorio de IA no está procesado",
                       request.url.path)  # fmt: skip
    return data


@router.get("/contexto/indices-digitales", operation_id="indicesDigitales", response_model=None)
def digital_indices(request: Request) -> dict | JSONResponse:
    """Índices compuestos exploratorios (manual OCDE/JRC): empresas por sector (ENESEM TIC) y
    hogares y personas por provincia (ENEMDU TIC), con tres esquemas de ponderación y banda de
    rango por sensibilidad. No hay índice nacional: no se combinan poblaciones distintas."""
    from api.repositories.tic import digital_indices as read_indices

    data = read_indices()
    if data is None:
        return problem(503, "No disponible", "Los índices no están calculados", request.url.path)
    return data


@router.get("/contexto/proyecciones", operation_id="modelosPredictivos", response_model=None)
def forecasting(request: Request) -> dict | JSONResponse:
    """Modelos de pronóstico por serie: validación de origen móvil, MAE, RMSE, MASE (y MAPE en
    mensuales), modelo recomendado frente al modelo base, pronóstico e intervalos empíricos solo
    cuando son defendibles; series no proyectadas con su motivo. Exploratorio, no oficial."""
    from api.repositories.tic import forecasting as read_forecasting

    data = read_forecasting()
    if data is None:
        return problem(503, "No disponible", "Los modelos no están evaluados", request.url.path)
    return data


@router.get("/contexto/gobierno-digital", operation_id="gobiernoDigital", response_model=None)
def digital_government(request: Request) -> dict | JSONResponse:
    """Trámites registrados en gob.ec (MINTEL, CC BY): por tipo de institución, enlace en
    línea, trámite completo en línea, costo, requisitos y última modificación; GAD municipales
    asociados a su cantón. Mide lo registrado en gob.ec, no todos los trámites del Estado."""
    from api.repositories.tic import digital_government as read_government

    data = read_government()
    if data is None:
        return problem(
            503, "No disponible", "Los trámites de gob.ec no están procesados", request.url.path
        )
    return data


@router.get("/contexto/ventas-sri", operation_id="ventasSri", response_model=None)
def sri_sales(
    request: Request,
    year: Annotated[int | None, Query(alias="anio", ge=2000, le=2100)] = None,
    province: Annotated[str | None, Query(alias="provincia", max_length=40)] = None,
    canton: Annotated[str | None, Query(max_length=40)] = None,
    sector: Annotated[str | None, Query(pattern=r"^([A-Z0-9]{1,2}|SIN_SECTOR)$")] = None,
    breakdown: Annotated[
        str | None, Query(alias="desglose", pattern=r"^(provincia|canton|sector)$")
    ] = None,
) -> dict | JSONResponse:
    """Ventas y compras declaradas en el formulario 104 del SRI por mes y territorio.

    Agregados por provincia, cantón y sector CIIU nivel 1 (no describen empresas). Incluye la
    serie mensual del filtro, el acumulado del año frente a los mismos meses del año anterior y,
    opcionalmente, un desglose. Importes en USD corrientes como texto decimal exacto."""
    from api.repositories.sri_sales import FilterError
    from api.repositories.sri_sales import sales as read_sales

    try:
        data = read_sales(year, province, canton, sector, breakdown)
    except FilterError as error:
        return problem(400, "Parámetro inválido", str(error), request.url.path)
    if data is None:
        return problem(
            503, "No disponible", "La serie de ventas no está procesada", request.url.path
        )
    return data


@router.get("/calidad", operation_id="calidadDatos", response_model=None)
def data_quality(request: Request) -> dict | JSONResponse:
    """Cobertura, faltantes, duplicados, rechazos, alertas financieras, perfiles y frescura."""
    from api.repositories.quality import quality_dashboard

    data = quality_dashboard()
    if data is None:
        return problem(
            503, "No disponible", "El tablero de calidad no está generado", request.url.path
        )
    return data


@router.get("/estado-datos", operation_id="estadoDatos")
def data_freshness() -> dict:
    """Cortes y fechas de actualización de los datos servidos, para vigilar su frescura."""
    import json

    from api.config import source_watch_report
    from api.repositories.financial_variants import variants

    freshness = companies.data_freshness()
    freshness["version_variantes_analiticas"] = variants()["version"]
    report = source_watch_report()
    if report.is_file():
        watch = json.loads(report.read_text(encoding="utf-8"))
        freshness["vigilancia"] = {
            "fecha": watch.get("fecha"),
            "criticas": watch.get("criticas", 0),
            "avisos": len(watch.get("alertas", [])) - watch.get("criticas", 0),
            "fuentes_desactualizadas": sorted(
                s
                for s, v in watch.get("frescura", {}).items()
                if v.get("estado") == "desactualizada"
            ),
            "cambios_pendientes": watch.get("accion_sugerida", []),
        }
    return freshness


@router.get(
    "/empresas/{expediente}/ficha-ampliada",
    response_model=ExtendedProfile,
    operation_id="obtenerFichaAmpliada",
    responses={
        404: {"content": {"application/problem+json": {}}, "description": "Empresa no encontrada"}
    },
)
def get_extended_profile(
    request: Request,
    company_id: Annotated[int, Path(alias="expediente", ge=1)],
) -> ExtendedProfile | JSONResponse:
    """Actividad y sucursales del SRI, cifras e indicadores del Gold y contratación pública."""
    record = companies.extended_profile(company_id)
    if record is None:
        return problem(
            404,
            "No encontrado",
            f"No existe una empresa con el expediente {company_id}",
            request.url.path,
        )
    return ExtendedProfile.model_validate(record)


@router.get(
    "/empresas/{expediente}",
    response_model=CompanyDetail,
    operation_id="obtenerEmpresa",
    responses={
        404: {"content": {"application/problem+json": {}}, "description": "Empresa no encontrada"},
        503: {
            "content": {"application/problem+json": {}},
            "description": "Procedencia no disponible",
        },
    },
)
def get_company(
    request: Request,
    company_id: Annotated[int, Path(alias="expediente", ge=1)],
) -> CompanyDetail | JSONResponse:
    record = companies.get_company(company_id)
    if record is None:
        return problem(
            404,
            "No encontrado",
            f"No existe una empresa con el expediente {company_id}",
            request.url.path,
        )
    company, figures, profile = record
    try:
        sources = ranking_sources() if figures else {}
        year_sources = [sources[row["anio"]] for row in figures]
    except (OSError, KeyError, ValueError):
        return problem(
            503,
            "Procedencia no disponible",
            "No se pudo obtener la fuente de uno de los ejercicios fiscales.",
            request.url.path,
        )
    series = [
        AnnualFigures.model_validate({**row, "provenance": source})
        for row, source in zip(figures, year_sources, strict=True)
    ]
    return CompanyDetail.model_validate(
        {**company, "annual_figures": series, "profile": current_profile(profile)}
    )


@router.get(
    "/empresas/{expediente}/perfil-corporativo",
    response_model=CompanyProfilePilot,
    operation_id="obtenerPerfilCorporativoPiloto",
    responses={
        404: {
            "content": {"application/problem+json": {}},
            "description": "Sin perfil corporativo verificado",
        },
    },
)
def get_company_profile_pilot(
    request: Request,
    company_id: Annotated[int, Path(alias="expediente", ge=1)],
) -> CompanyProfilePilot | JSONResponse:
    row = companies.get_company_profile_pilot(company_id)
    if row is None:
        return problem(
            404,
            "No encontrado",
            f"La empresa {company_id} no tiene enriquecimiento corporativo verificado.",
            request.url.path,
        )
    sources = {
        field: row[f"{field}_fuente"]
        for field in (
            "correo_corporativo",
            "telefono",
            "nombre_comercial",
            "logo",
            "descripcion",
            "mision",
            "vision",
            "historia",
            "valores",
            "productos",
            "servicios",
            "ubicacion",
        )
        if row.get(f"{field}_fuente")
    }
    return CompanyProfilePilot.model_validate(
        {
            **row,
            "fuentes": sources,
            "nivel_perfil": companies.profile_level(row),
            "elementos_publicados": companies.profile_elements(row),
        }
    )


def current_profile(row: RowMapping | None) -> CompanyProfile | None:
    if row is None:
        return None
    sources = {
        field: row[column]
        for field, column in (
            ("tagline", "tagline_fuente"),
            ("descripcion", "descripcion_fuente"),
            ("productos_servicios", "productos_fuente"),
        )
        if row[column]
    }
    social_links = row["redes"].split("; ") if row["redes"] else []
    return CompanyProfile.model_validate({**row, "redes": social_links, "sources": sources})
