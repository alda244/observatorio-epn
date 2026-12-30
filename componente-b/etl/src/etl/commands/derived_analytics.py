"""Análisis derivados del Observatorio: ecosistema de empresas tecnológicas y evaluación de
modelos de pronóstico. Leen Gold (solo lectura) y artefactos de Plata; no publican nada."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Annotated

import typer

from etl import config
from etl.common import write_json_atomic


def technology_ecosystem() -> None:
    """Ecosistema de empresas tecnológicas de la cohorte (CIIU J61, J62, J63, J582), con
    denominadores REEM y participación en la contratación tecnológica. Solo lectura del Gold."""
    from sqlalchemy import create_engine, text

    from etl.procesamiento.technology_ecosystem import (
        SUBSECTORS,
        atypical_employment,
        procurement_share,
        yearly_series,
    )

    engine = create_engine(config.database_url(), connect_args={"connect_timeout": 5})
    active = "(SELECT release_key FROM public.v_gold_release WHERE active)"
    with engine.connect() as connection:
        connection.execute(text("SET TRANSACTION READ ONLY"))
        release = connection.execute(
            text("SELECT release_key, release_id FROM public.v_gold_release WHERE active")
        ).one()
        companies = (
            connection.execute(
                text(f"""
            SELECT expediente, ciiu, nombre, ruc_referencia, categoria_referencia
            FROM public.v_gold_empresa WHERE release_key = {active}""")
            )
            .mappings()
            .all()
        )
        measures = connection.execute(
            text(f"""
            SELECT m.expediente, m.anio, m.concept, m.value_exact::float AS valor
            FROM public.v_gold_medida_conciliada m
            JOIN public.v_gold_empresa g USING (release_key, expediente)
            WHERE m.release_key = {active} AND g.categoria_referencia = 'TEC'
              AND m.status = 'reported'
              AND ((m.concept = 'ventas' AND m.scope = 'sales_revenue')
                   OR m.concept = 'empleados')""")
        ).all()
        indicators = connection.execute(
            text(f"""
            SELECT i.anio, i.indicator, i.value_exact::float
            FROM public.v_gold_indicador i
            JOIN public.v_gold_empresa g USING (release_key, expediente)
            WHERE i.release_key = {active} AND g.categoria_referencia = 'TEC'
              AND i.status = 'calculated'
              AND i.indicator IN ('margen_neto', 'roa_promedio', 'crecimiento_ventas')""")
        ).all()
        comparison = connection.execute(
            text(f"""
            SELECT g.categoria_referencia, i.indicator,
                   percentile_cont(0.5) WITHIN GROUP (ORDER BY i.value_exact::numeric)::float
            FROM public.v_gold_indicador i
            JOIN public.v_gold_empresa g USING (release_key, expediente)
            WHERE i.release_key = {active} AND i.status = 'calculated' AND i.anio = 2024
              AND i.indicator IN ('margen_neto', 'roa_promedio', 'crecimiento_ventas')
            GROUP BY 1, 2""")
        ).all()
        provinces = connection.execute(
            text("""
            SELECT coalesce(nullif(provincia, ''), 'SIN PROVINCIA'), count(*),
                   sum(ventas)::float FROM public.v_ficha_empresa
            WHERE sector = 'TEC' GROUP BY 1 ORDER BY 2 DESC""")
        ).all()
        reem = connection.execute(
            text(f"""
            SELECT anio, variable, sum(value_repr::numeric)::float
            FROM public.v_gold_reem_estadistica
            WHERE release_key = {active} AND aggregation_level = 'section_province'
              AND actividad = 'J' AND population = 'national_enterprises'
            GROUP BY 1, 2""")
        ).all()
        hhi = dict(
            connection.execute(
                text(f"""
            SELECT anio, value::float FROM public.v_gold_indicador_categoria
            WHERE release_key = {active} AND categoria_referencia = 'TEC'
              AND indicator = 'concentracion_hhi_cohorte' AND panel = 'disponible'""")
            ).all()
        )
    tec = {c["expediente"]: c for c in companies if c["categoria_referencia"] == "TEC"}
    rows: dict = {}
    for company, year, concept, value in measures:
        rows.setdefault((company, year), {"expediente": company, "anio": year})[concept] = value
    rows_list = list(rows.values())
    flagged = atypical_employment(rows_list)
    values: dict = defaultdict(list)
    for year, indicator, value in indicators:
        values[(year, indicator)].append(value)
    series = yearly_series(rows_list, values, flagged)
    national = defaultdict(dict)
    for year, variable, value in reem:
        national[year][variable] = value
    for entry in series:
        j = national.get(entry["anio"], {})
        entry["hhi"] = hhi.get(entry["anio"])
        entry["reem_j_empresas"] = j.get("numero_unidades")
        entry["reem_j_ventas_usd"] = j.get("ventas_totales")
        entry["reem_j_empleo_equivalente"] = j.get("empleo_equiv")
        entry["cobertura_ventas_reem_j"] = (
            round(entry["ventas_totales_usd"] / j["ventas_totales"], 4)
            if j.get("ventas_totales")
            else None
        )
    last = max(e["anio"] for e in series)
    latest = [r for r in rows_list if r["anio"] == last and r.get("ventas")]
    subsectors: dict = defaultdict(lambda: [0, 0.0, 0.0])
    for row in latest:
        key = SUBSECTORS.get((tec[row["expediente"]]["ciiu"] or "")[:3], "Otro")
        subsectors[key][0] += 1
        subsectors[key][1] += row["ventas"]
        if (row["expediente"], last) not in flagged:
            subsectors[key][2] += row.get("empleados") or 0
    ranking = sorted(latest, key=lambda r: -r["ventas"])[:10]
    cohort_ruc = {c["ruc_referencia"]: c["categoria_referencia"] for c in companies
                  if c["ruc_referencia"]}  # fmt: skip
    processes_file = config.PLATA / "historico/sercop/tecnologia/proveedores_privado.json"
    processes = json.loads(processes_file.read_text()) if processes_file.is_file() else []
    document = {
        "fuente": "Gold activo del Observatorio (SCVS) en solo lectura; REEM del INEC; SERCOP",
        "release_gold": release[1],
        "poblacion": "Empresas del ranking SCVS 2025 con CIIU J61, J62, J63 o J582 "
        f"({len(tec)} empresas, todas las de la categoría, sin umbral de ventas)",
        "serie": series,
        "subsectores": {"anio": last, "filas": [
            {"subsector": k, "empresas": v[0], "ventas_usd": round(v[1], 2),
             "empleo_depurado": round(v[2])} for k, v in sorted(subsectors.items())]},
        "provincias": [{"provincia": p, "empresas": n, "ventas_usd": round(s or 0, 2)}
                       for p, n, s in provinces],
        "ranking_ventas": {"anio": last, "filas": [
            {"posicion": i + 1, "empresa": tec[r["expediente"]]["nombre"],
             "expediente": r["expediente"], "ventas_usd": round(r["ventas"], 2),
             "subsector": SUBSECTORS.get((tec[r["expediente"]]["ciiu"] or "")[:3], "Otro")}
            for i, r in enumerate(ranking)]},
        "comparacion_cohorte_2024": [
            {"categoria": c, "indicador": i, "mediana": round(v, 4) if v is not None else None}
            for c, i, v in sorted(comparison)],
        "contratacion_tecnologica": procurement_share(processes, cohort_ruc),
        "empleo_atipico": {
            "regla": "≥ 500 empleados y < 500 USD de ventas por empleado, o más de 10 veces la "
            "mediana de los demás años de la empresa",
            "empresa_anio_excluidos": len(flagged),
        },
        "limites": (
            "Cohorte de sociedades supervisadas que siguen activas en 2025: el crecimiento "
            "histórico del número de empresas y de las ventas está sobreestimado por "
            "supervivencia y no representa al sector. El REEM sección J incluye edición, cine y "
            "radiodifusión, por lo que la cobertura cohorte/REEM es una cota inferior. Desde "
            "2022 el REEM incorpora a las empresas del régimen RIMPE en su población objetivo "
            "(Evolución histórica del REEM, INEC): sus unidades suben 42 % ese año en todas las "
            "actividades. El INEC declara la serie comparable desde 2012, pero la variación del "
            "número de empresas entre 2021 y 2022 refleja sobre todo ese cambio de población; "
            "ventas y empleo son menos sensibles. Empleo: "
            "personas declaradas (no equivalentes a tiempo completo), distinto del empleo "
            "equivalente del REEM. La contratación atribuye el proceso entero si al menos un "
            "proveedor es de la cohorte."
        ),
    }  # fmt: skip
    target = config.PLATA / "historico/ecosistema/tecnologico.json"
    write_json_atomic(target, document, indent=1)
    print(json.dumps({"destino": str(target), "empresas": len(tec), "anios": len(series),
                      "empleo_atipico": len(flagged)}, ensure_ascii=False))  # fmt: skip


def forecasting_models() -> None:
    """Evalúa modelos de pronóstico por serie con validación temporal y publica solo los
    pronósticos defendibles (intervalos empíricos con suficientes errores de validación)."""
    import polars as pl

    from etl.fuentes.enemdu_tic import INDICATORS
    from etl.procesamiento.forecasting import evaluate_annual, evaluate_monthly
    from etl.procesamiento.tic_projection import eligibility

    plata = config.PLATA / "historico"
    series, excluded = {}, {}

    def load(relative):
        path = plata / relative
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None

    if enesem := load("inec/enesem_tic/serie.json"):
        for key, meta in enesem["conceptos"].items():
            rows = [r for r in enesem["registros"] if r["concepto"] == key
                    and r["dimension"] == "total"]  # fmt: skip
            values = {r["anio"]: r["valor"] for r in rows}
            ok, reason = eligibility(values, {r["anio"]: r["esquema"] for r in rows})
            name = f"enesem_tic.{key}"
            if not ok:
                excluded[name] = {"indicador": meta["indicador"], "motivo": reason}
                continue
            series[name] = {
                "indicador": meta["indicador"],
                "unidad": "proporción de empresas",
                "fuente": "INEC, ENESEM TIC",
                **evaluate_annual(values, True),
            }
    if enemdu := load("inec/enemdu_tic/serie.json"):
        for key, (label, unit) in INDICATORS.items():
            values = {h["anio"]: h["Total"] for h in enemdu["serie_historica_publicada"]
                      if h["indicador"] == key and "Total" in h}  # fmt: skip
            values |= {int(y): e["indicadores"][key]["nacional"]["Total"]["valor"]
                       for y, e in enemdu["ediciones"].items()}  # fmt: skip
            name = f"enemdu_tic.{key}"
            if key == "equipamiento_hogar":
                excluded[name] = {
                    "indicador": label,
                    "motivo": "Caída de 40,4 % a 33,1 % entre "
                    "2022 y 2023 sin explicación documentada: posible ruptura.",
                }
                continue
            series[name] = {
                "indicador": label,
                "unidad": f"proporción de {unit}",
                "fuente": "INEC, ENEMDU TIC (2014–2020 publicados; 2022–2025 "
                "reproducidos; sin 2021)",
                **evaluate_annual(values, True),
            }
    if patents := load("senadi/patentes/agregado.json"):
        full = {int(y): v for y, v in patents["anios"].items() if v["completo"]}
        for key, label in (("solicitudes", "Solicitudes de propiedad industrial"),
                           ("residentes", "Solicitudes de titulares de Ecuador")):  # fmt: skip
            series[f"senadi.{key}"] = {
                "indicador": label,
                "unidad": "solicitudes por año",
                "fuente": "SENADI",
                **evaluate_annual({y: v[key] for y, v in full.items()}, False),
            }
    if procurement := load("sercop/tecnologia/indicadores.json"):
        full = [y for y in procurement["anios"] if y["anio"] < 2026]
        series["sercop_tic.procesos"] = {
            "indicador": "Procesos de contratación tecnológica",
            "unidad": "procesos por año",
            "fuente": "SERCOP (CPC por ítem)",
            **evaluate_annual({y["anio"]: y["procesos_tecnologicos"] for y in full}, False),
        }
        excluded["sercop_tic.monto"] = {
            "indicador": "Monto adjudicado tecnológico",
            "motivo": "Dominado por pocos contratos (los 10 mayores suman 13 % a 41 % del año): "
            "un pronóstico del total no sería informativo.",
        }
    files = sorted((plata / "sri/ventas").glob("20*.parquet"))
    if files:
        frame = (pl.concat([pl.read_parquet(f, columns=["anio", "mes", "total_ventas"])
                            for f in files])
                 .group_by(["anio", "mes"]).agg(pl.col("total_ventas").sum())
                 .sort(["anio", "mes"]))  # fmt: skip
        periods = [f"{a}-{m:02d}" for a, m in zip(frame["anio"], frame["mes"], strict=True)]
        series["sri.total_ventas_mensual"] = {
            "indicador": "Ventas totales declaradas en el formulario 104 (nacional)",
            "unidad": "USD corrientes por mes",
            "fuente": "SRI, Ventas - Compras",
            **evaluate_monthly(periods, [float(v) for v in frame["total_ventas"]]),
        }
        purchases = (pl.concat([pl.read_parquet(f, columns=["anio", "mes", "total_compras"])
                                for f in files])
                     .group_by(["anio", "mes"]).agg(pl.col("total_compras").sum())
                     .sort(["anio", "mes"]))  # fmt: skip
        series["sri.total_compras_mensual"] = {
            "indicador": "Compras totales declaradas en el formulario 104 (nacional)",
            "unidad": "USD corrientes por mes",
            "fuente": "SRI, Ventas - Compras",
            **evaluate_monthly(periods, [float(v) for v in purchases["total_compras"]]),
        }
    try:
        from sqlalchemy import create_engine, text

        engine = create_engine(config.database_url(), connect_args={"connect_timeout": 3})
        with engine.connect() as connection:
            gdp = dict(connection.execute(text(
                "SELECT anio, millones_usd::float FROM public.v_bce_pib_anual "
                "WHERE millones_usd IS NOT NULL")).all())  # fmt: skip
        engine.dispose()
    except Exception:  # noqa: BLE001 (sin base, la serie se omite)
        gdp = {}
    if len(gdp) >= 8:
        series["bce.pib_nominal"] = {
            "indicador": "PIB nominal anual",
            "unidad": "millones de USD por año",
            "fuente": "BCE (derechos reservados; contexto, no redistribuible)",
            **evaluate_annual(gdp, False),
        }
    excluded |= {
        "mintel.conocimiento_ia": {"indicador": "Conocimiento declarado de IA (MINTEL 2021)",
                                   "motivo": "Una sola observación de un registro voluntario; "
                                   "mide conocimiento, no adopción empresarial."},
        "mintel.ciudades_inteligentes": {"indicador": "Madurez declarada de los GAD",
                                         "motivo": "Tasa de respuesta de 16 % a 33 % y cambio "
                                         "de cuestionario en 2023."},
        "ecosistema.ventas_tec": {"indicador": "Ventas de la cohorte tecnológica",
                                  "motivo": "Sesgo de supervivencia: la cohorte solo incluye "
                                  "empresas activas en 2025."},
    }  # fmt: skip
    document = {
        "metodo": "Validación de origen móvil sin fuga; MAE, RMSE, MASE y MAPE (mensual); "
        "modelo recomendado solo si mejora 5 % el MAE a un paso del modelo base; intervalos "
        "empíricos al 80 % solo con al menos 8 errores de validación.",
        "series": series,
        "no_proyectadas": excluded,
        "limites": "Pronósticos exploratorios; no son cifras oficiales. Las series anuales "
        "tienen entre 7 y 11 años: pocos cortes de validación y, en general, sin intervalos.",
    }
    target = plata / "proyecciones/modelos.json"
    write_json_atomic(target, document, indent=1)
    print(json.dumps({"destino": str(target), "series": {k: v["recomendado"] for k, v in
                      series.items()}, "no_proyectadas": list(excluded)},
                     ensure_ascii=False))  # fmt: skip


AI_TYPE_LABELS = {
    "solucion_ia": "Solución de IA como objeto del contrato",
    "infraestructura_para_ia": "Infraestructura para IA (GPU, servidores, equipos)",
    "base_cientifica_con_ia": "Base científica con funciones de IA",
    "paquete_con_ia": "IA dentro de un paquete de productividad o nube",
    "biometria_reconocimiento_facial": "Biometría o reconocimiento facial",
    "mencion_incidental": "Mención incidental",
}


def ai_observatory() -> None:
    """Observatorio de IA: separa conocimiento declarado, investigación, inversión pública y
    adopción, sin sumar dimensiones con unidades distintas."""
    plata = config.PLATA / "historico"

    def load(relative):
        path = plata / relative
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None

    skills = load("mintel/enhd/2021.json")
    research = load("investigacion/openalex_ia.json")
    procurement = load("sercop/tecnologia/indicadores.json")
    investment = []
    if procurement:
        for year in procurement["anios"]:
            for kind, values in year.get("ia_por_tipo", {}).items():
                investment.append(
                    {
                        "anio": year["anio"],
                        "tipo": kind,
                        "tipo_descripcion": AI_TYPE_LABELS.get(kind, kind),
                        **values,
                    }
                )
    document = {
        "dimensiones": {
            "conocimiento": {
                "unidad": "Respuestas voluntarias (MINTEL 2021)",
                "indicador": "Conoce las oportunidades de la IA",
                "valor": skills["total"]["conoce_ia"] if skills else None,
                "nota": "Una sola observación sin ponderadores; conocimiento declarado, no uso.",
            },
            "investigacion": {
                "unidad": "Trabajos científicos con autoría ecuatoriana (OpenAlex)",
                "serie": research["serie"] if research else [],
                "instituciones": research["instituciones_ecuatorianas"] if research else [],
                "temas": research["temas_principales"] if research else [],
                "acceso_abierto": research and research["acceso_abierto"],
                "colaboracion_internacional": research and research["colaboracion_internacional"],
                "nota": research["limites"] if research else None,
            },
            "inversion_publica": {
                "unidad": "Procesos de contratación pública con mención de IA (SERCOP)",
                "serie": investment,
                "nota": "Tipos por regla sobre el objeto del proceso, pendientes de revisión "
                "humana; «adjudicados» excluye procesos sin monto (desiertos o en curso). El monto "
                "de un paquete o una base científica no es gasto en IA.",
            },
            "adopcion": {
                "unidad": "Empresas y hogares",
                "disponible": False,
                "nota": "Ninguna edición de la ENESEM TIC (2016–2024) ni de la ENEMDU TIC "
                "(2022–2025) pregunta por uso de IA: no hay medición oficial de adopción. No se "
                "sustituye con conocimiento, investigación ni compras públicas.",
            },
        },
        "limites": "Las cuatro dimensiones miden cosas distintas y no se combinan en un índice.",
    }  # fmt: skip
    target = plata / "ia/observatorio.json"
    write_json_atomic(target, document, indent=1)
    print(json.dumps({"destino": str(target), "inversion_filas": len(investment)},
                     ensure_ascii=False))  # fmt: skip


def validation_tool() -> None:
    """Herramienta única de validación humana: muestra de identidad (150 empresas) y muestra
    de contratación tecnológica (358 procesos). No contiene veredictos: los registra el revisor."""
    import csv

    from etl.procesamiento.human_review import identity_lot, procurement_lot, review_tool_html

    identity_file = config.DATOS / "seleccion/perfiles_corporativos/muestra_identidad.csv"
    procurement_file = config.PLATA / "historico/sercop/tecnologia/muestra_validacion.csv"
    lots = []
    if identity_file.is_file():
        with identity_file.open(encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        lots.append(
            identity_lot(
                rows,
                seed=rows[0].get("semilla", ""),
                population=int(rows[0].get("poblacion_verificada") or 0),
            )
        )
    if procurement_file.is_file():
        with procurement_file.open(encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        population = json.loads((procurement_file.parent / "indicadores.json").read_text(
            encoding="utf-8"))["anios"]  # fmt: skip
        lots.append(procurement_lot(rows, seed="20261226", population=sum(
            y["procesos_tecnologicos"] for y in population)))  # fmt: skip
    target = config.DATOS / "ejecuciones/validacion/herramienta_validacion.html"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(review_tool_html(lots), encoding="utf-8")
    print(json.dumps({"destino": str(target), "lotes": {x["id"]: len(x["rows"]) for x in lots}},
                     ensure_ascii=False))  # fmt: skip


def score_procurement(
    anotaciones: Annotated[
        Path, typer.Option(exists=True, help="CSV exportado por la herramienta")
    ],
) -> None:
    """Puntúa la muestra de contratación anotada: precisión estratificada en los grupos,
    proporción de tecnológicos entre candidatos y acierto de categoría, con intervalos."""
    import csv

    from etl.procesamiento.human_review import stratified_precision, wilson

    with anotaciones.open(encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    verdict, decided = "es_tecnologico_humano", {"si", "no"}
    reviewed = [r for r in rows if r.get(verdict) in decided]
    by_stratum = {}
    for name in sorted({r["estrato"] for r in rows}):
        group = [r for r in reviewed if r["estrato"] == name]
        by_stratum[name] = {
            "revisados": len(group),
            "tamano": int(next(r["tamano_del_estrato"] for r in rows if r["estrato"] == name)),
            "proporcion_tecnologico": wilson(sum(r[verdict] == "si" for r in group), len(group)),
        }
    yes = [r for r in reviewed if r[verdict] == "si" and r.get("categoria_correcta_humana")]
    result = {
        "anotaciones": len(reviewed),
        "pendientes_o_no_determinables": len(rows) - len(reviewed),
        "precision_grupos": stratified_precision(rows, verdict, {"si"}, decided, "grupo:"),
        "tecnologicos_entre_candidatos": by_stratum.get("candidato_solo_texto"),
        "acierto_de_categoria": wilson(sum(r["categoria_correcta_humana"] == r[
            "categoria_asignada"] for r in yes), len(yes)),
        "por_estrato": by_stratum,
    }  # fmt: skip
    print(json.dumps(result, ensure_ascii=False, indent=1))


ENTERPRISE_INDICATORS = {
    "Empresas que disponían de acceso por Banda Ancha Fija (%)": "Conectividad",
    "Empresas que disponían de acceso a internet (%)": "Conectividad",
    "Utilizar servicios en la nube (%)": "Uso avanzado",
    "Interactuar con las entidades gubernamentales (%)": "Uso avanzado",
    "Efectuar transacciones bancarias (%)": "Uso avanzado",
    "Empresas con una red de área local (LAN) (%)": "Integración de procesos",
    "Gestión de cadena de suministro, logística, control de inventarios (%)":
        "Integración de procesos",
    "Gestión de relaciones con los clientes (%)": "Integración de procesos",
    "Empresas que vendieron bienes o servicios por internet (%)": "Comercio electrónico",
    "Empresas que compraron bienes o servicios por internet (%)": "Comercio electrónico",
}  # fmt: skip
HOUSEHOLD_INDICATORS = {
    "hogares_internet": "Acceso", "equipamiento_hogar": "Acceso",
    "personas_internet": "Uso", "telefono_inteligente": "Uso", "celular_activado": "Uso",
    "analfabetismo_digital": "Habilidades",
}  # fmt: skip


def digital_maturity_indices() -> None:
    """Índices compuestos exploratorios por población comparable: empresas por sector
    (ENESEM TIC 2024) y hogares y personas por provincia (ENEMDU TIC), con sensibilidad."""
    from etl.procesamiento.composite_index import build

    plata = config.PLATA / "historico/inec"
    result = {}
    enesem = json.loads((plata / "enesem_tic/2024.json").read_text(encoding="utf-8"))
    sectors: dict = defaultdict(dict)
    for r in enesem["registros"]:
        if r["dimension"] == "sector" and r["unidad"] == "proporcion" and r["indicador"] in (
            ENTERPRISE_INDICATORS) and r["categoria"] != "Total Nacional":  # fmt: skip
            sectors[r["categoria"]][r["indicador"]] = r["valor"]
    result["empresas_por_sector"] = {
        "fuente": "INEC, ENESEM 2024, módulo TIC (empresas medianas y grandes)",
        **build(sectors, ENTERPRISE_INDICATORS),
        "nota": "Cinco sectores: el índice ordena sectores, no empresas, y con tan pocas unidades "
        "la normalización mín–máx amplifica diferencias pequeñas.",
    }
    enemdu = json.loads((plata / "enemdu_tic/serie.json").read_text(encoding="utf-8"))
    year = max(enemdu["ediciones"])
    edition = enemdu["ediciones"][year]["indicadores"]
    provinces: dict = defaultdict(dict)
    low_precision: dict = defaultdict(list)
    for indicator in HOUSEHOLD_INDICATORS:
        for province, estimate in edition[indicator]["provincia"].items():
            if estimate and province != "Zona no delimitada":
                provinces[province][indicator] = estimate["valor"]
                if estimate["precision"] == "baja":
                    low_precision[province].append(indicator)
    result["hogares_personas_por_provincia"] = {
        "fuente": f"INEC, ENEMDU TIC {year} (hogares y personas)",
        **build(provinces, HOUSEHOLD_INDICATORS, frozenset({"analfabetismo_digital"})),
        "provincias_con_indicadores_de_precision_baja": dict(low_precision),
        "nota": "Estimaciones muestrales: una diferencia pequeña de puntaje entre provincias "
        "puede no ser significativa; la banda de rango refleja solo la ponderación, no el "
        "error muestral.",
    }
    document = {
        "metodo": "Manual OCDE/JRC de indicadores compuestos (2008): mín–máx, agregación "
        "aritmética, pesos iguales por indicador y por dimensión (estilo DESI) y primer "
        "componente principal; 1.000 ponderaciones aleatorias de dimensiones para la banda de "
        "rango (percentiles 5–95). Sin imputación.",
        "indices": result,
        "no_construido": "Un índice nacional único: combinaría empresas, hogares y municipios con "
        "poblaciones, unidades y años distintos; no hay un marco común que lo sustente.",
    }
    target = config.PLATA / "historico/indices/madurez_digital.json"
    write_json_atomic(target, document, indent=1)
    print(json.dumps({"destino": str(target), "indices": {k: len(v["unidades"])
                      for k, v in result.items()}}, ensure_ascii=False))  # fmt: skip


BUSINESS_INDICATORS = (
    "margen_neto",
    "roe_promedio",
    "endeudamiento_activos",
    "endeudamiento_patrimonio",
    "liquidez_corriente",
    "ventas_por_empleado",
)


def business_intelligence() -> None:
    """Inteligencia empresarial descriptiva de la cohorte con control de supervivencia y
    selección: permanencia en los rankings completos, brecha cohorte–población, panel
    balanceado, alto crecimiento, distribuciones y exposición a la contratación pública."""
    import pandas as pd
    from sqlalchemy import create_engine, text

    from etl.procesamiento import business_intelligence as bi

    engine = create_engine(config.database_url(), connect_args={"connect_timeout": 5})
    active = "(SELECT release_key FROM public.v_gold_release WHERE active)"
    with engine.connect() as connection:
        connection.execute(text("SET TRANSACTION READ ONLY"))
        release = connection.execute(
            text("SELECT release_id FROM public.v_gold_release WHERE active")
        ).scalar()
        categories = dict(connection.execute(text(
            f"SELECT expediente, categoria_referencia FROM public.v_gold_empresa "
            f"WHERE release_key = {active}")).all())  # fmt: skip
        measures = connection.execute(
            text(f"""
            SELECT expediente, anio, concept, value_exact::float
            FROM public.v_gold_medida_conciliada
            WHERE release_key = {active} AND status = 'reported'
              AND ((concept = 'ventas' AND scope = 'sales_revenue') OR concept = 'empleados'
                   OR (concept = 'patrimonio' AND scope = 'statement_total')
                   OR (concept = 'utilidad_neta' AND scope = 'summary_net_result'))""")
        ).all()
        indicators = connection.execute(
            text(f"""
            SELECT expediente, anio, indicator, value_exact::float FROM public.v_gold_indicador
            WHERE release_key = {active} AND status = 'calculated'
              AND indicator = ANY(:names)""").bindparams(names=list(BUSINESS_INDICATORS))
        ).all()
        awards = connection.execute(
            text("""
            SELECT expediente, coalesce(
                     extract(year FROM nullif(datos->>'fecha_adjudicacion', '')::date)::int,
                     (datos->>'anio_paquete')::int),
                   sum((datos->>'monto_usd')::numeric)::float
            FROM public.registro_empresa_fuente WHERE fuente = 'sercop' GROUP BY 1, 2""")
        ).all()
    atypical_file = config.PLATA / "variantes_financieras/empleo_atipico.csv"
    atypical = pd.read_csv(atypical_file, usecols=["expediente", "anio", "clase"])
    excluded = {(int(e), int(y)) for e, y, c in atypical.itertuples(index=False)
                if c == "salto_aislado"}  # fmt: skip
    values: dict = defaultdict(dict)
    for company, year, concept, value in measures:
        values[(company, year)][concept] = value
    sales = {k: v["ventas"] for k, v in values.items() if v.get("ventas") is not None}
    by_category: dict = defaultdict(lambda: defaultdict(dict))
    for (company, year), value in sales.items():
        by_category[categories[company]][company][year] = value
    series: dict = defaultdict(dict)
    for (company, year), v in values.items():
        series[company][year] = (v.get("empleados"), v.get("ventas"))
    grouped: dict = defaultdict(list)
    for company, year, indicator, value in indicators:
        unusable = (company, year) in excluded or not sales.get((company, year))
        if value is not None and not (indicator == "ventas_por_empleado" and unusable):
            grouped[(categories[company], indicator, year)].append(value)
    distributions: dict = defaultdict(lambda: defaultdict(list))
    for (cat, indicator, year), items in sorted(grouped.items()):
        if summary := bi.quartiles(items):
            distributions[cat][indicator].append({"anio": year, **summary})
    equity: dict = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    for (company, year), v in values.items():
        if v.get("patrimonio") is not None:
            equity[categories[company]][year][0] += 1
            equity[categories[company]][year][1] += v["patrimonio"] < 0
    net_income: dict = defaultdict(lambda: [0, 0, 0])
    for (_, year), v in values.items():
        if v.get("utilidad_neta") is not None:
            net_income[year][0] += 1
            net_income[year][1] += v["utilidad_neta"] == 0
            net_income[year][2] += v["utilidad_neta"] < 0
    last = max(year for _, year in sales)
    bands: dict = defaultdict(lambda: defaultdict(int))
    for (company, year), value in sales.items():
        if year == last and (band := bi.size_band(value)):
            bands[categories[company]][band] += 1
    rankings = {}
    for folder in sorted((config.PLATA / "historico/scvs/rankings").glob("20[0-9][0-9]")):
        columns = ["expediente", "ciiu", "ventas", "utilidad_ejercicio"]
        frame = pd.read_parquet(folder / "ranking.parquet", columns=columns)
        rankings[int(folder.name)] = {
            int(e): (bi.category(c), None if pd.isna(s) else float(s),
                     None if pd.isna(p) or p == 0 else float(p))
            for e, c, s, p in frame.itertuples(index=False)}  # fmt: skip
    award_map = {(e, y): v for e, y, v in awards if e in categories and y and v}
    document = {
        "fuente": "Gold activo del Observatorio (SCVS) en solo lectura; rankings SCVS completos "
        "de cada año (Plata); adjudicaciones SERCOP vinculadas por RUC",
        "release_gold": release,
        "metodo": bi.__doc__.strip(),
        "cohorte": dict(sorted(pd.Series(categories).value_counts().items())),
        "rankings_completos": {y: len(r) for y, r in rankings.items()},
        "permanencia": bi.permanence(rankings),
        "brecha_de_seleccion": bi.selection_gap(rankings, set(categories)),
        "crecimiento": bi.balanced_growth(by_category, ((2012, last), (2018, last))),
        "alto_crecimiento": {"definicion": bi.HIGH_GROWTH,
                             "series": bi.high_growth(series, categories, excluded)},
        "distribuciones": {c: dict(v) for c, v in distributions.items()},
        "calidad_utilidad_neta": {
            "nota": "Utilidad neta del resumen SCVS que usa el Gold para margen neto, ROA y ROE. "
            "Una proporción alta de ceros o casi ningún valor negativo indica que la fuente no "
            "publicó la utilidad (o publicó 0 en lugar de pérdidas): las medianas oficiales de "
            "esos años no describen la rentabilidad real.",
            "por_anio": [{"anio": y, "empresas": n, "proporcion_cero": round(z / n, 4),
                          "proporcion_negativa": round(neg / n, 4)}
                         for y, (n, z, neg) in sorted(net_income.items())],
        },
        "patrimonio_negativo": {c: [{"anio": y, "empresas": n, "proporcion": bi._share(k, n)}
                                    for y, (n, k) in sorted(v.items())]
                                for c, v in equity.items()},
        "tamano_por_ventas": {"anio": last, "umbrales_usd": dict(
            (name, limit) for limit, name in bi.SIZE_BANDS), "empresas": {
            c: dict(v) for c, v in sorted(bands.items())}},
        "exposicion_contratacion_publica": bi.procurement_dependence(award_map, sales,
                                                                     categories),
        "limites": [
            "La cohorte está condicionada a seguir activa en 2025 y a su tamaño: sus tasas de "
            "crecimiento, rentabilidad y alto crecimiento describen a sobrevivientes y no al "
            "sector; la brecha de selección muestra cuánto difiere de la población de cada año.",
            "Salir del ranking SCVS no equivale a cerrar la empresa. Los rankings 2012–2017 casi "
            "no registran salidas (menos del 0,25 % anual): la población de esos años ya incluye "
            "solo sociedades que siguieron existiendo, por lo que la brecha de selección de esos "
            "años es una cota inferior y la permanencia se mide desde 2018.",
            "Utilidad neta: en 2014 la fuente casi no la publica (96 % de ceros en la cohorte) y "
            "en 2015–2019 muchos ceros corresponden a sociedades con resultado del ejercicio "
            "negativo; las medianas de margen neto, ROA y ROE de esos años están sesgadas al alza "
            "o en cero. La brecha de selección usa el resultado del ejercicio por eso.",
            "Actividades financieras (K): muchas sociedades son tenedoras de acciones cuyos "
            "ingresos no son ventas; su margen neto sobre ventas no es comparable con los demás "
            "sectores.",
            "Dólares corrientes, sin deflactar.",
            "Empleo: personas declaradas, no equivalentes a tiempo completo; se excluyen los "
            f"saltos aislados de empleo ({len(excluded)} empresa-año) de la productividad y del "
            "alto crecimiento por empleo. La productividad solo usa empresa-año con ventas "
            "positivas.",
            "La exposición a la contratación pública divide el monto adjudicado (año de "
            "adjudicación o, si falta, año del paquete OCDS) entre las ventas del mismo año; un "
            "contrato puede ejecutarse en varios años y el monto puede no coincidir con el "
            "ingreso reconocido.",
            "Grupos con menos de 10 empresas no se publican.",
        ],
    }  # fmt: skip
    target = config.PLATA / "historico/empresas/inteligencia.json"
    write_json_atomic(target, document, indent=1)
    summary = {"destino": str(target), "empresas": len(categories), "rankings": len(rankings)}
    print(json.dumps(summary | {"anio_final": last}, ensure_ascii=False))


def _pct(value: float, digits: int = 1) -> str:
    return f"{100 * value:.{digits}f}".replace(".", ",") + " %"


def _usd(value: float) -> str:
    return f"{value:,.0f}".replace(",", ".") + " USD"


def key_findings() -> None:
    """Hallazgos verificados para comunicar: cada cifra se lee del artefacto que la produce, con
    su advertencia, fuente y vista del portal. Si falta un artefacto, el hallazgo se omite."""
    from datetime import date

    plata = config.PLATA / "historico"

    def load(relative):
        path = plata / relative
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None

    def business():
        d = load("empresas/inteligencia.json")
        gap = d["brecha_de_seleccion"]["G"][-1]
        growth = next(r for r in d["crecimiento"]["TEC"] if r["desde"] == 2018)
        curve = next(r for r in d["permanencia"]["curva_desde_la_entrada"]["G"] if r["edad"] == 5)
        net = next(r for r in d["calidad_utilidad_neta"]["por_anio"] if r["anio"] == 2014)
        lower = gap["cohorte"]["proporcion_con_perdidas"] < gap["todas"]["proporcion_con_perdidas"]
        return [
            {"id": "sesgo_de_seleccion", "tema": "Empresas",
             "cifra": f"{_pct(gap['cohorte']['proporcion_con_perdidas'])} frente a "
                      f"{_pct(gap['todas']['proporcion_con_perdidas'])}",
             "texto": f"En {gap['anio']}, la proporción de empresas de comercio con pérdidas es "
                      f"{'menor' if lower else 'mayor'} en la cohorte que entre todas las "
                      "sociedades del sector en el ranking SCVS.",
             "advertencia": "La cohorte reúne a las mayores sociedades que siguen activas en 2025: "
                            "sus indicadores describen a sobrevivientes, no al sector.",
             "fuente": "SCVS, rankings completos y Gold del Observatorio", "vista": "sectores"},
            {"id": "efecto_de_composicion", "tema": "Empresas",
             "cifra": f"{_pct(growth['tcac_agregada_balanceado'])} frente a "
                      f"{_pct(growth['tcac_agregada_no_balanceado'])}",
             "texto": f"Variación anual de las ventas de las {growth['empresas_balanceado']} "
                      f"empresas tecnológicas presentes todos los años entre 2018 y "
                      f"{growth['hasta']}, frente a la del agregado, que suma a las que entran "
                      "después: la diferencia es efecto de composición.",
             "advertencia": "Dólares corrientes; no es una relación causal.",
             "fuente": "Gold del Observatorio (SCVS)", "vista": "sectores"},
            {"id": "permanencia", "tema": "Empresas", "cifra": _pct(curve["presentes"]),
             "texto": "De las sociedades de comercio que entran al ranking SCVS desde 2018, esta "
                      "proporción sigue presentando estados financieros cinco años después.",
             "advertencia": "Salir del ranking no equivale a cerrar; antes de 2018 la fuente casi "
                            "no registra salidas.",
             "fuente": "SCVS, rankings completos 2012–2025", "vista": "sectores"},
            {"id": "calidad_utilidad_neta", "tema": "Calidad de datos",
             "cifra": _pct(net["proporcion_cero"]),
             "texto": "Proporción de empresas de la cohorte con utilidad neta publicada como 0 en "
                      "2014: el margen neto oficial de ese año no describe la rentabilidad.",
             "advertencia": "El Gold no se modifica; la ficha marca cada ejercicio afectado.",
             "fuente": "SCVS, resumen financiero", "vista": "calidad"},
        ]  # fmt: skip

    def talent():
        d = load("inec/enemdu_tic/serie.json")["talento_tic"]
        year = max(d["ediciones"])
        income = d["ediciones"][year]["indicadores"]["ingreso_laboral_medio"]
        tic, rest = income["Especialistas TIC"], income["Resto de ocupados"]
        return [{"id": "talento_tic", "tema": "Talento",
                 "cifra": f"{tic['valor']:,.0f} frente a {rest['valor']:,.0f} USD"
                          .replace(",", "."),
                 "texto": f"Ingreso laboral medio mensual de los especialistas TIC y del resto de "
                          f"ocupados en {year} (IC 95 % de los especialistas: "
                          f"{tic['ic95'][0]:,.0f}–{tic['ic95'][1]:,.0f} USD).".replace(",", "."),
                 "advertencia": f"Estimación muestral (n = {tic['n_muestra']}); la brecha por sexo "
                                "de ese año no es publicable por tamaño de muestra.",
                 "fuente": "INEC, ENEMDU (microdatos)", "vista": "tic"}]  # fmt: skip

    def ai():
        d = load("ia/observatorio.json")["dimensiones"]
        last = d["investigacion"]["serie"][-1]
        solutions = [r for r in d["inversion_publica"]["serie"] if r["tipo"] == "solucion_ia"]
        amount = sum(float(r["monto_adjudicado_usd"] or 0) for r in solutions)
        return [
            {"id": "ia_investigacion", "tema": "Inteligencia artificial",
             "cifra": f"{last['ia_estricta']} trabajos",
             "texto": f"Producción científica de IA con autoría ecuatoriana en {last['anio']} "
                      f"({str(round(last['ia_estricta_por_mil'], 1)).replace('.', ',')} por cada "
                      "mil trabajos), estable en la última década en términos relativos.",
             "advertencia": "Clasificación automática de OpenAlex; las cifras cambian al "
                            "reindexar.",
             "fuente": "OpenAlex (CC0)", "vista": "ia"},
            {"id": "ia_inversion", "tema": "Inteligencia artificial",
             "cifra": f"{sum(r['procesos'] for r in solutions)} procesos",
             "texto": "Contrataciones públicas cuyo objeto es una solución de IA desde 2015, con "
                      f"{_usd(amount)} adjudicados en total.",
             "advertencia": "Regla sobre el objeto del contrato; no hay medición oficial de "
                            "adopción de IA en empresas.",
             "fuente": "SERCOP, OCDS", "vista": "ia"},
        ]  # fmt: skip

    def procurement():
        d = load("sercop/tecnologia/indicadores.json")["estructura_de_mercado"]["por_anio"]
        complete = [y for y in d if int(y) < date.today().year]  # el año en curso es parcial
        year = max(y for y in complete if d[y].get("procesos_con_oferentes_conocidos"))
        row = d[year]
        return [{"id": "competencia", "tema": "Contratación pública",
                 "cifra": _pct(row["un_solo_oferente"]),
                 "texto": f"Procesos de contratación tecnológica de {year} con un solo oferente; "
                          f"los 10 mayores proveedores concentran "
                          f"{_pct(row['participacion_10_mayores_proveedores'])} del monto.",
                 "advertencia": f"Solo procesos con oferentes conocidos "
                                f"({row['procesos_con_oferentes_conocidos']}).",
                 "fuente": "SERCOP, OCDS", "vista": "ecosistema"}]  # fmt: skip

    def innovation():
        t = load("inec/acti/2012_2014.json")["tablas"]
        innovators = t["innovadoras_producto_o_proceso"][0]["filas"][0]["valores"][0]
        software = next(r["valores"][0] for r in t["actividades_de_innovacion"][0]["filas"]
                        if r["categoria"] == "SOFTWARE")  # fmt: skip
        return [{"id": "innovacion", "tema": "Innovación", "cifra": _pct(innovators),
                 "texto": "Empresas con 10 o más personas ocupadas que innovaron en producto o "
                          f"proceso en 2012–2014; {_pct(software)} lo hizo adquiriendo software.",
                 "advertencia": "Única ronda con tabulados abiertos: línea base, no tendencia.",
                 "fuente": "INEC–SENESCYT, encuesta ACTI", "vista": "tic"}]  # fmt: skip

    def government():
        d = load("gobierno_digital/tramites.json")
        n = d["nacional"]
        return [{"id": "gobierno_digital", "tema": "Gobierno digital",
                 "cifra": _pct(n["completos_en_linea"]),
                 "texto": f"De {format(n['tramites'], ',').replace(',', '.')} trámites "
                          "publicados en gob.ec, proporción que se completa en línea.",
                 "advertencia": f"Una sola instantánea ({d['instantanea']}): sin evolución "
                                "temporal.",
                 "fuente": "MINTEL, gob.ec", "vista": "tic"}]  # fmt: skip

    def trade():
        d = load("senae/importaciones_simplificado.json")
        full = [r for r in d["anual"] if r["meses"] == 12]
        base = next(r for r in full if r["anio"] == 2019)
        last = full[-1]
        ratio = last["fob_total_usd"] / base["fob_total_usd"]
        return [{"id": "comercio_transfronterizo", "tema": "Comercio electrónico",
                 "cifra": f"{ratio:.1f} veces".replace(".", ","),
                 "texto": f"Crecimiento del valor FOB importado por courier y régimen simplificado "
                          f"entre 2019 ({_usd(base['fob_total_usd'])}) y {last['anio']} "
                          f"({_usd(last['fob_total_usd'])}).",
                 "advertencia": "Declaraciones aduaneras sin identificar al importador; incluye "
                                "compras de personas y empresas.",
                 "fuente": "SENAE, régimen simplificado (CC BY)", "vista": "tic"}]  # fmt: skip

    def presence():
        d = load("empresas/presencia_tecnologica.json")
        base = d["poblacion"]["TOTAL"]["con_sitio_verificado"]
        totals = [r for r in d["por_categoria"] if r["sector"] == "TOTAL"]
        ai = next(r for r in totals if r["categoria"] == "inteligencia_artificial")
        return [{"id": "presencia_ia", "tema": "Inteligencia artificial",
                 "cifra": f"{ai['ofrece']} empresas",
                 "texto": f"De {base:,} empresas de la cohorte con sitio verificado, cuántas dicen "
                          "ofrecer soluciones de inteligencia artificial en su web o en sus PDF "
                          f"públicos ({ai['declara_usar']} declaran usarla).".replace(",", "."),
                 "advertencia": "Reglas sobre texto publicado, sin validación humana: presencia "
                                "declarada, no adopción comprobada.",
                 "fuente": "Sitios corporativos verificados", "vista": "ia"}]  # fmt: skip

    findings, omitted = [], []
    for builder in (business, talent, ai, presence, procurement, innovation, trade, government):
        try:
            findings += builder()
        except (TypeError, KeyError, StopIteration, IndexError, ValueError) as error:
            omitted.append({"grupo": builder.__name__, "motivo": type(error).__name__})
    document = {
        "fecha": date.today().isoformat(),
        "nota": "Cada cifra se calcula del artefacto que la produce al ejecutar este comando; las "
        "advertencias acompañan a la cifra y no deben omitirse al citarla.",
        "hallazgos": findings,
        "omitidos": omitted,
    }
    target = plata / "hallazgos.json"
    write_json_atomic(target, document, indent=1)
    print(json.dumps({"destino": str(target), "hallazgos": len(findings), "omitidos": omitted},
                     ensure_ascii=False))  # fmt: skip


def technology_presence() -> None:
    """Presencia tecnológica declarada en sitios y documentos de las empresas con sitio verificado
    (experimental): por categoría y nivel (ofrece, declara usar, menciona) y por sector, siempre
    sobre el denominador de empresas con sitio verificado. No es adopción comprobada."""
    from sqlalchemy import create_engine, text

    from etl.procesamiento.technology_adoption import CATEGORIES, LEVELS, merge

    engine = create_engine(config.database_url(), connect_args={"connect_timeout": 5})
    with engine.connect() as connection:
        connection.execute(text("SET TRANSACTION READ ONLY"))
        rows = connection.execute(text("""
            SELECT g.expediente, g.categoria_referencia AS sector,
                   p.estado_descubrimiento = 'verificado' AS verificado,
                   coalesce(p.atributos -> 'tecnologias', '[]'::jsonb) AS web,
                   coalesce((SELECT jsonb_agg(jsonb_build_object(
                                'categoria', h ->> 'valor', 'nivel', h ->> 'nivel',
                                'fuente', d.archivo_origen, 'evidencia', h ->> 'evidencia'))
                             FROM public.registro_empresa_fuente d,
                                  jsonb_array_elements(d.datos -> 'hechos') h
                             WHERE d.fuente = 'documento_web' AND d.expediente = g.expediente
                               AND h ->> 'tipo' = 'tecnologia'), '[]'::jsonb) AS documentos
            FROM public.v_gold_empresa g
            LEFT JOIN public.perfil_empresa p USING (expediente)
            WHERE g.release_key = (SELECT release_key FROM public.v_gold_release WHERE active)
        """)).mappings().all()  # fmt: skip
    engine.dispose()
    totals: dict = defaultdict(lambda: {"empresas": 0, "con_sitio_verificado": 0})
    counts: dict = defaultdict(lambda: defaultdict(int))
    with_any = defaultdict(int)
    for row in rows:
        totals[row["sector"]]["empresas"] += 1
        totals["TOTAL"]["empresas"] += 1
        if not row["verificado"]:
            continue
        totals[row["sector"]]["con_sitio_verificado"] += 1
        totals["TOTAL"]["con_sitio_verificado"] += 1
        merged = merge(list(row["web"]) + list(row["documentos"]))
        if merged:
            with_any[row["sector"]] += 1
            with_any["TOTAL"] += 1
        for item in merged:
            for scope in (row["sector"], "TOTAL"):
                counts[(scope, item["categoria"])][item["nivel"]] += 1
    table = []
    for scope in sorted(totals, key=lambda s: (s != "TOTAL", s)):
        base = totals[scope]["con_sitio_verificado"]
        for category in CATEGORIES:
            levels = counts.get((scope, category), {})
            entry = {"sector": scope, "categoria": category, "base_sitios_verificados": base}
            for level in sorted(LEVELS, key=LEVELS.get, reverse=True):
                entry[level] = levels.get(level, 0)
                entry[f"proporcion_{level}"] = (
                    round(levels.get(level, 0) / base, 4) if base else None
                )
            table.append(entry)
    document = {
        "metodo": "Reglas reproducibles sobre el texto de las páginas capturadas del sitio "
        "verificado y de los PDF públicos que enlaza: un término por categoría y el verbo de los "
        "80 caracteres previos decide el nivel (ofrece, declara usar o menciona). Cada empresa "
        "cuenta una vez por categoría, con su nivel más alto. Evidencia, fuente y fecha por "
        "empresa en la ficha (`atributos.tecnologias`).",
        "poblacion": {k: dict(v) for k, v in totals.items()},
        "con_alguna_evidencia": dict(with_any),
        "por_categoria": table,
        "limites": [
            "Solo empresas de la cohorte con sitio verificado (un sesgo hacia empresas grandes y "
            "con presencia web); no representa a las empresas ecuatorianas ni a la cohorte entera.",
            "Mencionar o declarar una tecnología en la web no prueba su adopción.",
            "Experimental: la precisión de las reglas no se ha validado con anotación humana.",
        ],
    }
    target = config.PLATA / "historico/empresas/presencia_tecnologica.json"
    write_json_atomic(target, document, indent=1)
    print(json.dumps({"destino": str(target), "sitios_verificados":
                      totals["TOTAL"]["con_sitio_verificado"],
                      "con_alguna_evidencia": with_any["TOTAL"]}, ensure_ascii=False))  # fmt: skip


def register(app: typer.Typer) -> None:
    app.command("ecosistema-tecnologico")(technology_ecosystem)
    app.command("modelos-predictivos")(forecasting_models)
    app.command("observatorio-ia")(ai_observatory)
    app.command("herramienta-validacion")(validation_tool)
    app.command("indices-digitales")(digital_maturity_indices)
    app.command("evaluar-contratacion")(score_procurement)
    app.command("inteligencia-empresarial")(business_intelligence)
    app.command("hallazgos")(key_findings)
    app.command("presencia-tecnologica")(technology_presence)
