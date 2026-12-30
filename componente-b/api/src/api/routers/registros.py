"""Muestras oficiales filtradas a sociedades de la cohorte."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy import create_engine, text

from api.config import database_url
from api.db import read_only_connection
from api.releases.security import ReleaseError, private_access
from api.routers.gold import prevent_caching

router = APIRouter(
    prefix="/v1/privado/empresas",
    dependencies=[Depends(private_access), Depends(prevent_caching)],
)


@router.get("/{expediente}/registros/{fuente}")
def company_records(
    expediente: Annotated[int, Path(ge=1)],
    fuente: Literal["sri", "sercop"],
    limite: Annotated[int, Query(ge=1, le=1000)] = 1000,
    desplazamiento: Annotated[int, Query(ge=0)] = 0,
):
    """Consulta registros persistidos en PostgreSQL; ausencia no implica inactividad."""
    engine = create_engine(database_url(), connect_args={"connect_timeout": 3})
    try:
        with engine.connect() as connection:
            rows = (
                connection.execute(
                    text("""SELECT datos, cobertura,
                (SELECT min(periodo) FROM public.registro_empresa_fuente WHERE fuente=:fuente)
                    AS cobertura_desde,
                (SELECT max(periodo) FROM public.registro_empresa_fuente WHERE fuente=:fuente)
                    AS cobertura_hasta,
                (SELECT count(*) FROM public.registro_empresa_fuente WHERE fuente=:fuente)
                    AS registros_cohorte,
                count(*) OVER() AS registros_empresa
                FROM public.registro_empresa_fuente
                WHERE expediente=:expediente AND fuente=:fuente
                ORDER BY periodo NULLS LAST, clave LIMIT :limite OFFSET :desplazamiento"""),
                    {
                        "expediente": expediente,
                        "fuente": fuente,
                        "limite": limite,
                        "desplazamiento": desplazamiento,
                    },
                )
                .mappings()
                .all()
            )
    finally:
        engine.dispose()
    coverage = rows[0]["cobertura"] if rows else "sin_registros_vinculados"
    return {
        "fuente": fuente,
        "cobertura": coverage,
        "atribucion": "Servicio de Rentas Internas" if fuente == "sri" else "SERCOP Ecuador",
        "origen": "https://www.sri.gob.ec/datasets"
        if fuente == "sri"
        else "https://datosabiertos.compraspublicas.gob.ec/PLATAFORMA/datos-abiertos/api",
        "datos": [row["datos"] for row in rows],
        "truncado": desplazamiento + len(rows) < (rows[0]["registros_empresa"] if rows else 0),
        "paginacion": {
            "limite": limite,
            "desplazamiento": desplazamiento,
            "total": rows[0]["registros_empresa"] if rows else 0,
            "siguiente_desplazamiento": (
                desplazamiento + len(rows)
                if desplazamiento + len(rows) < rows[0]["registros_empresa"]
                else None
            ),
        },
        "registros_cohorte": rows[0]["registros_cohorte"] if rows else 0,
        "cobertura_temporal": {
            "desde": rows[0]["cobertura_desde"],
            "hasta": rows[0]["cobertura_hasta"],
            "base": (
                "fecha_inicio_actividades"
                if fuente == "sri"
                else (
                    "fecha_adjudicacion; si falta, fecha_version de release "
                    "para conservar trazabilidad"
                )
            ),
        }
        if rows
        else None,
    }


@router.get("/{expediente}/resumen-fuentes")
def company_source_summary(
    expediente: Annotated[int, Path(ge=1)],
    limite_entidades: Annotated[int, Query(ge=1, le=500)] = 100,
    desplazamiento_entidades: Annotated[int, Query(ge=0)] = 0,
):
    """Indicadores empresariales con unidades y bases temporales explícitas."""
    engine = create_engine(database_url(), connect_args={"connect_timeout": 3})
    try:
        with engine.connect() as connection:
            sri = (
                connection.execute(
                    text("""SELECT count(*) AS establecimientos,
                    count(DISTINCT datos->>'provincia') FILTER
                        (WHERE datos->>'provincia' <> 'ELECTRONICO') AS provincias,
                    count(*) FILTER (WHERE datos->>'estado' IS NOT NULL) AS con_estado,
                    count(DISTINCT datos->>'estado') AS estados_publicados
                    FROM public.registro_empresa_fuente
                    WHERE fuente='sri' AND expediente=:expediente"""),
                    {"expediente": expediente},
                )
                .mappings()
                .one()
            )
            sri_provincias = (
                connection.execute(
                    text("""SELECT datos->>'provincia' AS provincia, count(*) AS establecimientos
                    FROM public.registro_empresa_fuente
                    WHERE fuente='sri' AND expediente=:expediente
                      AND datos->>'provincia' IS NOT NULL
                      AND datos->>'provincia' <> 'ELECTRONICO'
                    GROUP BY datos->>'provincia' ORDER BY establecimientos DESC, provincia"""),
                    {"expediente": expediente},
                )
                .mappings()
                .all()
            )
            sri_states = (
                connection.execute(
                    text("""SELECT datos->>'estado' AS estado, count(*) AS establecimientos
                    FROM public.registro_empresa_fuente
                    WHERE fuente='sri' AND expediente=:expediente
                      AND datos->>'estado' IS NOT NULL
                    GROUP BY datos->>'estado' ORDER BY establecimientos DESC, estado"""),
                    {"expediente": expediente},
                )
                .mappings()
                .all()
            )
            sri_tax_states = (
                connection.execute(
                    text("""SELECT datos->>'estado_contribuyente' AS estado_contribuyente,
                    count(*) AS establecimientos
                    FROM public.registro_empresa_fuente
                    WHERE fuente='sri' AND expediente=:expediente
                      AND datos->>'estado_contribuyente' IS NOT NULL
                    GROUP BY datos->>'estado_contribuyente'
                    ORDER BY establecimientos DESC, estado_contribuyente"""),
                    {"expediente": expediente},
                )
                .mappings()
                .all()
            )
            sercop = (
                connection.execute(
                    text("""SELECT count(DISTINCT datos->>'ocid') AS procesos,
                    count(DISTINCT (datos->>'ocid', datos->>'adjudicacion')) AS adjudicaciones,
                    sum(coalesce(nullif(datos->>'versiones_ocds', '')::int, 1))
                        AS versiones_historicas_consolidadas,
                    count(*) FILTER (WHERE datos->>'fecha_adjudicacion' IS NULL)
                        AS adjudicaciones_sin_fecha,
                    count(*) FILTER (WHERE datos->>'monto_usd' IS NOT NULL)
                        AS adjudicaciones_con_monto,
                    sum((datos->>'monto_usd')::numeric) FILTER
                        (WHERE datos->>'monto_usd' IS NOT NULL) AS monto_adjudicado_usd,
                    count(*) FILTER (WHERE datos->>'fecha_firma_contrato' IS NOT NULL)
                        AS adjudicaciones_con_fecha_firma
                    FROM public.registro_empresa_fuente
                    WHERE fuente='sercop' AND expediente=:expediente"""),
                    {"expediente": expediente},
                )
                .mappings()
                .one()
            )
            contracts = (
                connection.execute(
                    text("""WITH contract_versions AS (
                        SELECT DISTINCT ON (
                            records.datos->>'ocid', contract_record->>'id'
                        )
                            records.datos->>'ocid' AS ocid,
                            contract_record->>'id' AS contract_id,
                            nullif(contract_record->>'monto_usd', '')::numeric AS amount_usd
                        FROM public.registro_empresa_fuente AS records
                        CROSS JOIN LATERAL jsonb_array_elements(
                            coalesce(records.datos->'contratos', '[]'::jsonb)
                        ) AS contracts(contract_record)
                        WHERE records.fuente='sercop' AND records.expediente=:expediente
                          AND nullif(contract_record->>'id', '') IS NOT NULL
                        ORDER BY records.datos->>'ocid', contract_record->>'id',
                            records.datos->>'fecha_version' DESC
                    )
                    SELECT count(*) AS contratos_unicos,
                        count(*) FILTER (WHERE amount_usd IS NOT NULL)
                            AS contratos_con_monto_usd,
                        sum(amount_usd) FILTER (WHERE amount_usd IS NOT NULL)
                            AS monto_contrato_usd
                    FROM contract_versions"""),
                    {"expediente": expediente},
                )
                .mappings()
                .one()
            )
            sercop_years = (
                connection.execute(
                    text("""SELECT extract(year FROM (datos->>'fecha_adjudicacion')::date)::int
                        AS anio,
                    count(DISTINCT (datos->>'ocid', datos->>'adjudicacion')) AS adjudicaciones,
                    count(*) FILTER (WHERE datos->>'monto_usd' IS NOT NULL)
                        AS adjudicaciones_con_monto,
                    sum((datos->>'monto_usd')::numeric) FILTER
                        (WHERE datos->>'monto_usd' IS NOT NULL) AS monto_adjudicado_usd
                    FROM public.registro_empresa_fuente
                    WHERE fuente='sercop' AND expediente=:expediente
                      AND nullif(datos->>'fecha_adjudicacion','') IS NOT NULL
                    GROUP BY 1 ORDER BY 1"""),
                    {"expediente": expediente},
                )
                .mappings()
                .all()
            )
            entities = (
                connection.execute(
                    text("""SELECT coalesce(
                        nullif(datos->>'comprador_ruc',''),
                        'nombre:' || lower(trim(datos->>'entidad_contratante'))
                    ) AS identificador,
                    mode() within group (order by nullif(datos->>'entidad_contratante',''))
                        FILTER (WHERE nullif(datos->>'entidad_contratante','') IS NOT NULL)
                        AS entidad,
                    count(DISTINCT (datos->>'ocid', datos->>'adjudicacion')) AS adjudicaciones,
                    sum((datos->>'monto_usd')::numeric) FILTER
                        (WHERE datos->>'monto_usd' IS NOT NULL) AS monto_adjudicado_usd
                    FROM public.registro_empresa_fuente
                    WHERE fuente='sercop' AND expediente=:expediente
                      AND nullif(datos->>'entidad_contratante','') IS NOT NULL
                    GROUP BY coalesce(
                        nullif(datos->>'comprador_ruc',''),
                        'nombre:' || lower(trim(datos->>'entidad_contratante'))
                    )
                    ORDER BY adjudicaciones DESC, entidad
                    LIMIT :limite OFFSET :desplazamiento"""),
                    {
                        "expediente": expediente,
                        "limite": limite_entidades,
                        "desplazamiento": desplazamiento_entidades,
                    },
                )
                .mappings()
                .all()
            )
            entity_total = connection.execute(
                text("""SELECT count(*) FROM (
                    SELECT coalesce(
                        nullif(datos->>'comprador_ruc',''),
                        'nombre:' || lower(trim(datos->>'entidad_contratante'))
                    )
                    FROM public.registro_empresa_fuente
                    WHERE fuente='sercop' AND expediente=:expediente
                      AND nullif(datos->>'entidad_contratante','') IS NOT NULL
                    GROUP BY coalesce(
                        nullif(datos->>'comprador_ruc',''),
                        'nombre:' || lower(trim(datos->>'entidad_contratante'))
                    )
                ) AS entities"""),
                {"expediente": expediente},
            ).scalar_one()
    finally:
        engine.dispose()
    return {
        "expediente": expediente,
        "sri": {
            **dict(sri),
            "por_provincia": [dict(row) for row in sri_provincias],
            "por_estado_establecimiento": [dict(row) for row in sri_states],
            "por_estado_contribuyente": [dict(row) for row in sri_tax_states],
        },
        "sercop": {
            **dict(sercop),
            "interpretacion": {
                "base_monto": (
                    "suma de montos USD por adjudicación OCDS única con monto publicado"
                ),
                "base_anual": (
                    "fecha_adjudicacion; adjudicaciones sin fecha quedan fuera del desglose anual"
                ),
                "procesos": "OCID únicos; cada OCID puede tener varias adjudicaciones",
                "adjudicaciones": ("pares OCID + award.id únicos; última versión OCDS disponible"),
                "contratos": "pares OCID + contract.id únicos publicados por SERCOP",
            },
            "por_anio": [dict(row) for row in sercop_years],
            **dict(contracts),
            "entidades_contratantes": {
                "total": entity_total,
                "limite": limite_entidades,
                "desplazamiento": desplazamiento_entidades,
                "siguiente_desplazamiento": (
                    desplazamiento_entidades + len(entities)
                    if desplazamiento_entidades + len(entities) < entity_total
                    else None
                ),
                "datos": [dict(row) for row in entities],
            },
        },
    }


@router.get("/contexto-regulatorio/{fuente}")
def regulatory_context(fuente: Literal["arcotel", "seps", "bancos"]):
    """Estadísticas del regulador, independientes de la población de la cohorte."""
    import json

    from api.config import ranking_manifest

    path = ranking_manifest().parents[1] / "plata/historico/reguladores/contexto.json"
    return json.loads(path.read_text())[fuente]


@router.get("/ranking")
def company_ranking(
    sector: Annotated[str | None, Query(max_length=10)] = None,
    provincia: Annotated[str | None, Query(max_length=80)] = None,
    ciiu: Annotated[str | None, Query(pattern=r"^[a-zA-Z0-9.]{1,12}$")] = None,
    q: Annotated[str | None, Query(min_length=2, max_length=100)] = None,
    limite: Annotated[int, Query(ge=1, le=100)] = 25,
    desplazamiento: Annotated[int, Query(ge=0)] = 0,
):
    """Posición por ventas de referencia entre las empresas filtradas."""
    with read_only_connection(timeout="15s") as connection:
        rows = (
            connection.execute(
                text("""
        WITH fichas AS MATERIALIZED (SELECT expediente,ruc,razon_social,nombre_comercial,
                sector,ciiu,provincia,ventas,anio,estado_web FROM public.v_ficha_empresa)
        SELECT expediente,ruc,razon_social,nombre_comercial,sector,ciiu,provincia,
               ventas,anio,estado_web,count(*) OVER () AS total,
               row_number() OVER (ORDER BY ventas DESC NULLS LAST,expediente) AS posicion
        FROM fichas
        WHERE (cast(:sector as text) IS NULL OR sector=upper(:sector))
          AND (cast(:provincia as text) IS NULL OR provincia=upper(:provincia))
          AND (cast(:ciiu as text) IS NULL OR starts_with(ciiu,upper(:ciiu)))
          AND (cast(:q as text) IS NULL OR strpos(upper(razon_social),upper(:q))>0
                OR strpos(upper(nombre_comercial),upper(:q))>0 OR starts_with(ruc,:q))
        ORDER BY posicion LIMIT :limite OFFSET :desplazamiento
        """),
                dict(
                    sector=sector,
                    provincia=provincia,
                    ciiu=ciiu,
                    q=q,
                    limite=limite,
                    desplazamiento=desplazamiento,
                ),
            )
            .mappings()
            .all()
        )
    return [dict(r) for r in rows]


@router.get("/sectores")
def sector_statistics():
    """Compara ventas de referencia, cobertura SRI y presencia digital por sector."""
    with read_only_connection(timeout="15s") as connection:
        return [
            dict(row)
            for row in connection.execute(
                text("""
            SELECT sector,anio,count(*) AS empresas,count(ventas) AS con_ventas,
                sum(ventas) AS ventas_totales,avg(ventas) AS ventas_promedio,
                count(establecimientos) AS empresas_sri,count(sitio_web) AS sitios_verificados
            FROM public.v_ficha_empresa GROUP BY sector,anio ORDER BY sector
        """)
            ).mappings()
        ]


@router.get("/{expediente}/ficha")
def consolidated_profile(expediente: Annotated[int, Path(ge=1)]):
    """Identidad vigente, registros y series de la versión activa. Ausencia no implica cero."""
    with read_only_connection(timeout="30s") as connection:
        params = {"expediente": expediente}

        def records(sql):
            return [dict(r) for r in connection.execute(text(sql), params).mappings()]

        base = records("SELECT * FROM public.v_ficha_empresa WHERE expediente=:expediente")
        if not base:
            raise ReleaseError(404, "Expediente fuera de la cohorte activa")
        company = base[0]
        params.update(
            sector=company["sector"], release=company.pop("release_key"), ruc=company["ruc"]
        )
        directory = records("""
            SELECT datos->>'telefono' AS telefono, datos->'direccion' AS direccion,
                   datos->>'origen' AS origen, periodo AS corte,
                   archivo_sha256 AS sha256, licencia
            FROM public.registro_empresa_fuente WHERE expediente=:expediente
                AND ruc=:ruc AND fuente='scvs' AND clave=CAST(:expediente AS text)
        """)
        company["contacto_registrado_scvs"] = directory[0] if directory else None
        company["establecimientos_sri"] = records("""
            SELECT datos->>'establecimiento' AS numero,datos->>'estado' AS estado,
                   datos->>'provincia' AS provincia,datos->>'canton' AS canton,
                   datos->>'parroquia' AS parroquia,datos->>'ciiu' AS ciiu
            FROM public.registro_empresa_fuente WHERE expediente=:expediente
                AND ruc=:ruc AND fuente='sri' ORDER BY clave""")
        company["contratacion_publica"] = records("""
            SELECT extract(year FROM nullif(datos->>'fecha_adjudicacion','')::date)::int AS anio,
                   count(*) AS adjudicaciones,count(datos->>'monto_usd') AS con_monto,
                   sum((datos->>'monto_usd')::numeric) AS monto_adjudicado_usd
            FROM public.registro_empresa_fuente WHERE expediente=:expediente AND ruc=:ruc
                AND fuente='sercop' GROUP BY 1 ORDER BY 1""")
        company["cifras"] = records("""
            SELECT anio,concept,scope,unit,value_exact,status
            FROM public.v_gold_medida_conciliada WHERE release_key=:release
                AND expediente=:expediente ORDER BY anio,concept,scope,unit""")
        company["indicadores"] = records("""
            SELECT anio,indicator,unit,value_exact,status,reason,formula_version
            FROM public.v_gold_indicador WHERE release_key=:release
                AND expediente=:expediente ORDER BY anio,indicator""")
        company["comparacion_sectorial"] = records("""
            SELECT anio,indicator,panel,population,value,companies,status
            FROM public.v_gold_indicador_categoria WHERE release_key=:release
                AND categoria_referencia=:sector ORDER BY anio,indicator,panel
        """)
        profiles = records("""
            SELECT nombre_comercial,logo,descripcion,mision,vision,productos,servicios,
                   correo_corporativo,correo_corporativo_fuente,telefono,telefono_fuente,
                   ubicacion,logo_fuente,descripcion_fuente,mision_fuente,vision_fuente,
                   productos_fuente,servicios_fuente,nombre_comercial_fuente,ubicacion_fuente
            FROM public.perfil_empresa WHERE expediente=:expediente AND ruc_referencia=:ruc
                AND estado_descubrimiento='verificado'""")
        company["corporativo"] = profiles[0] if profiles else None
        return company
