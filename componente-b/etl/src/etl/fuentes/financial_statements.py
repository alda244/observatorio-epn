"""Balances y catalogos de cuentas SCVS, 2012-2025 completos, capa Plata.

A diferencia de `etl.fuentes.financial_schema` (contrato de produccion 2025, 25
cuentas fijas de un unico ramo), aqui se conservan TODAS las cuentas que cada
"ramo" declara en su propio catalogo cada anio. La auditoria encontro que el
catalogo casi se duplico entre 2012 (346 codigos) y 2018 (639) y que solo
29.5% de los codigos de 2012 sobreviven con el mismo codigo+etiqueta hasta
2025; homologar con un diccionario fijo habria asumido una equivalencia que
la evidencia contradice.

Verificacion adicional (root cause de los nulos masivos 2012-2021 en una
primera version de este modulo): el CODIGO NUMERICO de los 25 conceptos de
`financials.CUENTAS` solo es estable a partir de 2022. Antes, cada "familia"
de catalogo usa una numeracion propia para el MISMO concepto -- ej. "ACTIVO"
es el codigo "1" en 2012-2013 y 2022-2025, pero "TOTAL ACTIVO" es el codigo
"499" en la familia extendida que domina 2014-2021; "INGRESOS DE ACTIVIDADES
ORDINARIAS" es el codigo "41" en 2012-2013 y "401" desde 2018. Por eso la
homologacion busca el codigo POR ETIQUETA NORMALIZADA (`CONCEPT_LABELS`) en
el catalogo propio de cada (anio, ramo), en vez de asumir un codigo fijo:
un alias fijo habria leido la columna equivocada y dejado nulo un concepto
que en realidad si estaba en el archivo, bajo otro numero.

Tambien se confirmo que dentro de un MISMO anio, ramos distintos pueden
reusar el mismo codigo de cuenta para conceptos distintos (ej. "601" es
"15% participacion trabajadores" en el ramo 1 pero "capital suscrito y/o
asignado" en otros ramos de 2012-2023): por eso la busqueda se hace catalogo
por catalogo, nunca comparando codigos entre ramos.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

import polars as pl

from etl.common import guardar_json, log
from etl.fuentes import financial_schema as financials
from etl.procesamiento.shared import (
    CRUDO_SCVS,
    PLATA_HISTORICO,
    decode_latin1,
    money_expr,
    quality_summary,
    write_parquet,
)

ANIOS = tuple(range(2012, 2026))
DESTINO = PLATA_HISTORICO / "scvs" / "estados_financieros"
EDITION_SUFFIX = re.compile(r"^(balances|catalogo)_(\d{4})_(\d+)(?:_(\d{4}-\d{2}-\d{2}))?\.txt$")
SUBTOTAL_SUFFIX = re.compile(r"\s*-->.*$")

# Etiquetas (ya normalizadas: ver `_normalize_label`) que identifican cada
# concepto de `financials.CUENTAS`, verificadas contra los catalogos reales
# de las tres familias observadas (clasica 2012-2013, extendida 2014-2021,
# moderna 2022-2025). Concepto no incluido aqui => no se busca (hoy: las 5
# cuentas con codigo compuesto ya cubiertas por VENTAS_PAIR mas abajo).
CONCEPT_LABELS: dict[str, frozenset[str]] = {
    "activo": frozenset({"ACTIVO", "TOTAL ACTIVO", "TOTAL DEL ACTIVO"}),
    "activo_corriente": frozenset(
        {"ACTIVO CORRIENTE", "TOTAL ACTIVO CORRIENTE", "TOTAL ACTIVOS CORRIENTES"}
    ),
    "efectivo_equivalentes": frozenset(
        {"EFECTIVO Y EQUIVALENTES AL EFECTIVO", "EFECTIVO Y EQUIVALENTES DE EFECTIVO"}
    ),
    "inventarios": frozenset({"INVENTARIOS"}),
    "activo_no_corriente": frozenset(
        {
            "ACTIVO NO CORRIENTE",
            "ACTIVOS NO CORRIENTES",
            "TOTAL ACTIVO NO CORRIENTE",
            "TOTAL ACTIVOS NO CORRIENTES",
        }
    ),
    "pasivo": frozenset({"PASIVO", "TOTAL PASIVO", "TOTAL PASIVOS", "TOTAL DEL PASIVO"}),
    "pasivo_corriente": frozenset(
        {"PASIVO CORRIENTE", "TOTAL PASIVOS CORRIENTES", "TOTAL PASIVOS CORRIENTE"}
    ),
    "pasivo_no_corriente": frozenset(
        {"PASIVO NO CORRIENTE", "TOTAL PASIVOS NO CORRIENTE", "TOTAL PASIVOS NO CORRIENTES"}
    ),
    "patrimonio": frozenset({"PATRIMONIO NETO", "TOTAL PATRIMONIO NETO", "TOTAL PATRIMONIO"}),
    "capital": frozenset({"CAPITAL"}),
    "ingresos_actividades_ordinarias": frozenset({"INGRESOS DE ACTIVIDADES ORDINARIAS"}),
    "ganancia_bruta": frozenset({"GANANCIA BRUTA"}),
    "otros_ingresos": frozenset({"OTROS INGRESOS"}),
    "costo_ventas_produccion": frozenset({"COSTO DE VENTAS Y PRODUCCIÓN"}),
    "gastos": frozenset({"GASTOS"}),
    "sueldos_salarios_remuneraciones": frozenset({"SUELDOS, SALARIOS Y DEMÁS REMUNERACIONES"}),
    "beneficios_sociales_indemnizaciones": frozenset({"BENEFICIOS SOCIALES E INDEMNIZACIONES"}),
    "remuneraciones_otros_trabajadores": frozenset(
        {"REMUNERACIONES A OTROS TRABAJADORES AUTÓNOMOS"}
    ),
    "utilidad_antes_participacion_impuestos": frozenset(
        {
            "GANANCIA (PÉRDIDA) ANTES DE 15% A TRABAJADORES E IMPUESTO A LA RENTA DE "
            "OPERACIONES CONTINUADAS"
        }
    ),
    "participacion_trabajadores": frozenset({"15% PARTICIPACIÓN TRABAJADORES"}),
    "utilidad_antes_impuestos": frozenset({"GANANCIA (PÉRDIDA) ANTES DE IMPUESTOS"}),
    "impuesto_renta_causado": frozenset({"IMPUESTO A LA RENTA CAUSADO"}),
    "utilidad_neta": frozenset({"GANANCIA (PÉRDIDA) NETA DEL PERIODO"}),
}

# "INVENTARIOS" se repite, verificado en 22 (anio, ramo), como el nombre
# literal de una cuenta de DETERIORO dentro de "gastos" (ej. "502012202" =
# ajuste de deterioro de inventarios, no el activo). Sin esta restriccion
# ese homonimo se marcaria como ambiguo con el activo real (10103) y el
# concepto quedaria sin codigo en anios donde si se podia resolver. Se
# exige que el codigo candidato sea, por prefijo, un descendiente del
# codigo YA RESUELTO para `activo_corriente` en ese mismo ramo -- containment
# verificado en el catalogo, no una suposicion sobre el nombre.
CONCEPT_PARENT: dict[str, str] = {
    "inventarios": "activo_corriente",
}

# Totales que se pueden derivar sumando sus dos componentes verificados
# cuando el ramo no declara un codigo propio para el total (ver clean_year).
# Es una identidad contable estandar (activo = activo_corriente + activo_no_
# corriente), no una cuenta inventada; por eso se limita a estos dos pares,
# aprobados explicitamente, y nunca se generaliza a otros conceptos.
DERIVED_FROM_COMPONENTS: dict[str, tuple[str, str]] = {
    "activo": ("activo_corriente", "activo_no_corriente"),
    "pasivo": ("pasivo_corriente", "pasivo_no_corriente"),
}

# Conceptos de gasto de personal que el catalogo moderno (2022-2025) declara
# con un codigo COMPUESTO propio para "ventas" (ej. "5020201"), distinto del
# codigo base (ej. "5020101"). Antes de esa familia el catalogo repite la
# MISMA etiqueta en dos codigos hermanos (ej. clasico 2012: "520101" y
# "520201" dicen ambos "SUELDOS, SALARIOS Y DEMÁS REMUNERACIONES") sin que
# ninguno sea prefijo numerico del otro -- no hay jerarquia verificable en el
# catalogo que diga cual es "de venta": se resuelven solo por coincidencia
# EXACTA de codigo con `financials.CUENTAS`, nunca por orden numerico.
VENTAS_PAIR: dict[str, str] = {
    "sueldos_salarios_remuneraciones": "sueldos_salarios_remuneraciones_ventas",
    "beneficios_sociales_indemnizaciones": "beneficios_sociales_indemnizaciones_ventas",
}
_VENTAS_CODIGO_EXACTO: dict[str, str] = {
    name: code for code, name in financials.CUENTAS.items() if name in VENTAS_PAIR.values()
}


def _normalize_label(label: object) -> str | None:
    """Etiqueta comparable entre catalogos: sin formula de subtotal ni espacios."""
    if not isinstance(label, str):
        return None
    base = SUBTOTAL_SUFFIX.sub("", label)
    base = re.sub(r"\s+", " ", base).strip().upper()
    return base or None


def _parent_by_prefix(candidates: list[str]) -> str | None:
    """El candidato que es prefijo numerico de TODOS los demas, si existe.

    Verifica jerarquia real del catalogo (ej. "52"="GASTOS" es prefijo de
    "5201"/"5202"/"5203"/"5204", sus subtotales por grupo): ese es el total
    agregado, no una eleccion arbitraria. Si los candidatos son hermanos sin
    relacion de prefijo (ej. "61" vs "74": "15% participacion trabajadores"
    de operaciones continuadas vs discontinuadas, ninguno prefijo del otro),
    no hay jerarquia que verificar y no se elige ninguno.
    """
    por_largo = sorted(candidates, key=len)
    menor = por_largo[0]
    if len(menor) < len(por_largo[-1]) and all(c.startswith(menor) for c in por_largo[1:]):
        return menor
    return None


def resolve_ramo_codes(
    catalog: dict[str, str],
) -> tuple[dict[str, str | None], set[str], dict[str, list[str]]]:
    """Codigo de cada concepto DENTRO de este catalogo, buscando por etiqueta.

    Nunca asume un codigo fijo entre ramos o anios, y nunca desempata por
    "el codigo mas chico": cuando una etiqueta aparece en mas de una cuenta,
    solo se resuelve si una de ellas es verificablemente el total agregado de
    las demas (`_parent_by_prefix`). Si no hay esa jerarquia, el concepto
    queda SIN CODIGO para este ramo -- ambiguo, no inventado -- y se reporta
    en `ambiguous` con los candidatos reales para que un contador decida.

    Devuelve (codigo_por_concepto, resueltos_por_jerarquia, ambiguos).
    """
    normalized = {
        code: norm for code, label in catalog.items() if (norm := _normalize_label(label))
    }

    # Los "_ventas" de VENTAS_PAIR solo se resuelven por coincidencia EXACTA
    # con el codigo que `financials.CUENTAS` ya les asigna (valido desde
    # 2022); en familias anteriores ese codigo exacto no existe, y se deja
    # sin resolver en vez de adivinar cual hermano es el de venta.
    codes: dict[str, str | None] = {}
    for name, code in _VENTAS_CODIGO_EXACTO.items():
        codes[name] = code if code in catalog else None
    claimed_by_ventas = {c for c in codes.values() if c is not None}

    resolved_by_hierarchy: set[str] = set()
    ambiguous: dict[str, list[str]] = {}
    for concept, labels in CONCEPT_LABELS.items():
        candidates = [
            code
            for code, norm in normalized.items()
            if norm in labels and code not in claimed_by_ventas
        ]
        parent_code = codes.get(CONCEPT_PARENT.get(concept, ""))
        if parent_code and len(candidates) > 1:
            # Restringe a cuentas que son, por prefijo, descendientes del
            # codigo YA RESUELTO del concepto padre -- containment verificado
            # en el catalogo. Descarta homonimos de otra seccion (ver
            # docstring de CONCEPT_PARENT) en vez de marcarlos ambiguos.
            dentro_del_padre = [c for c in candidates if c.startswith(parent_code)]
            if dentro_del_padre:
                candidates = dentro_del_padre
        candidates = sorted(candidates, key=lambda c: (len(c), c))
        if len(candidates) == 1:
            codes[concept] = candidates[0]
        elif len(candidates) > 1:
            parent = _parent_by_prefix(candidates)
            codes[concept] = parent
            if parent is not None:
                resolved_by_hierarchy.add(concept)
            else:
                ambiguous[concept] = candidates
        else:
            codes[concept] = None
    return codes, resolved_by_hierarchy, ambiguous


@dataclass(frozen=True)
class Edition:
    year: int
    date: str | None
    balances: tuple[Path, ...]
    catalogs: tuple[Path, ...]


@dataclass
class YearResult:
    year: int
    edition: str | None
    ramos: int
    rows_in: int
    rows_accepted: int
    rows_rejected: int
    rejection_reasons: dict
    cuentas_en_catalogo: int
    quality: dict = field(default_factory=dict)
    other_editions: tuple[str, ...] = ()


def _ramo_number(path: Path) -> str:
    m = EDITION_SUFFIX.match(path.name)
    if not m:
        raise ValueError(f"Nombre de archivo fuera de convencion: {path.name}")
    return m.group(3)


def _editions(year: int) -> dict[str | None, Edition]:
    """Agrupa balances_<anio>_N[_<fecha>].txt y su catalogo por edicion."""
    folder = CRUDO_SCVS / "estados_financieros" / str(year)
    groups: dict[str | None, dict[str, list[Path]]] = {}
    for path in sorted(folder.glob("*.txt")):
        m = EDITION_SUFFIX.match(path.name)
        if not m:
            continue
        kind, file_year, _, date = m.groups()
        if int(file_year) != year:
            continue
        groups.setdefault(date, {"balances": [], "catalogo": []})
        groups[date][kind if kind == "catalogo" else "balances"].append(path)
    return {
        date: Edition(year, date, tuple(sorted(g["balances"])), tuple(sorted(g["catalogo"])))
        for date, g in groups.items()
    }


def _canonical_edition(year: int) -> tuple[Edition, tuple[str, ...]]:
    editions = _editions(year)
    if not editions:
        raise FileNotFoundError(f"No hay estados financieros organizados para {year}")
    dated = sorted(d for d in editions if d is not None)
    latest = dated[-1] if dated else None
    return editions[latest], tuple(d for d in dated if d != latest)


def read_catalog(path: Path) -> dict[str, str]:
    return financials.leer_catalogo(path)


def _catalogs_by_ramo(paths: tuple[Path, ...]) -> dict[str, dict[str, str]]:
    return {_ramo_number(p): read_catalog(p) for p in paths}


def _read_ramo(path: Path, catalog: dict[str, str], ramo: str) -> pl.DataFrame:
    """Lee un archivo de balances como texto crudo; nada se castea todavia."""
    buffer = decode_latin1(path)
    header = buffer.getvalue().split(b"\n", 1)[0].decode("utf-8").rstrip("\r").split("\t")
    buffer.seek(0)
    frame = pl.read_csv(
        buffer,
        separator="\t",
        quote_char=None,
        encoding="utf8",
        infer_schema=False,
        row_index_name="source_row",
        row_index_offset=2,
    )
    rename = dict(zip(header[:7], financials.IDENTIFICACION, strict=True))
    rename |= {
        c: "cuenta_" + c.removeprefix("CUENTA_") for c in header[7:] if c.startswith("CUENTA_")
    }
    return frame.rename(rename).with_columns(pl.lit(ramo).alias("ramo"))


def clean_year(year: int) -> tuple[pl.DataFrame, pl.DataFrame, YearResult]:
    edition, other_editions = _canonical_edition(year)
    catalogs_by_ramo = _catalogs_by_ramo(edition.catalogs)
    all_codes = set().union(*catalogs_by_ramo.values()) if catalogs_by_ramo else set()

    ramos = [
        _read_ramo(p, catalogs_by_ramo.get(_ramo_number(p), {}), _ramo_number(p))
        for p in edition.balances
    ]
    wide = pl.concat(ramos, how="diagonal")
    rows_in = wide.height

    cuenta_cols = [c for c in wide.columns if c.startswith("cuenta_")]
    unknown = [c for c in cuenta_cols if c.removeprefix("cuenta_") not in all_codes]
    if unknown:
        log.warning(
            "%s: %s columnas CUENTA_ sin entrada en ningun catalogo de ramo", year, len(unknown)
        )

    frame = wide.with_columns(
        pl.col("anio").cast(pl.Int64, strict=False),
        pl.col("expediente").cast(pl.Int64, strict=False),
        pl.col("nombre").str.strip_chars(),
        pl.col("rama_actividad").str.strip_chars(),
        pl.col("descripcion_rama").str.strip_chars(),
        pl.col("ciiu").str.strip_chars().str.to_uppercase(),
        pl.col("ruc").alias("ruc_original"),
        pl.when(pl.col("ruc").str.strip_chars().str.contains(r"^\d{13}$"))
        .then(pl.col("ruc").str.strip_chars())
        .otherwise(None)
        .alias("ruc"),
    )
    frame = frame.with_columns(*(pl.col(c).alias("raw_" + c) for c in cuenta_cols))
    frame = frame.with_columns(*(money_expr(c).alias(c) for c in cuenta_cols))

    invalid_token = (
        pl.any_horizontal(
            *(
                pl.col("raw_" + c).is_not_null()
                & (pl.col("raw_" + c).str.strip_chars() != "")
                & pl.col(c).is_null()
                for c in cuenta_cols
            )
        )
        if cuenta_cols
        else pl.lit(False)
    )

    # Alias de las 25 cuentas de uso frecuente: el codigo de cada concepto se
    # resuelve POR RAMO (`resolve_ramo_codes`, buscando por etiqueta, nunca
    # fijo -- ver docstring del modulo). Un mismo concepto puede leer una
    # columna "cuenta_<codigo>" distinta segun el ramo de la fila.
    concept_names = sorted(set(financials.CUENTAS.values()) | set(VENTAS_PAIR.values()))
    code_by_ramo: dict[str, dict[str, str | None]] = {}
    hierarchy_by_ramo: dict[str, set[str]] = {}
    ambiguous_by_ramo: dict[str, dict[str, list[str]]] = {}
    for ramo, catalog in catalogs_by_ramo.items():
        code_by_ramo[ramo], hierarchy_by_ramo[ramo], ambiguous_by_ramo[ramo] = resolve_ramo_codes(
            catalog
        )

    alias_exprs = []
    sin_codigo_por_ramo: dict[str, list[str]] = {}
    for concept in concept_names:
        expr = pl.lit(None)
        resolved_anywhere = False
        for ramo, codes in code_by_ramo.items():
            code = codes.get(concept)
            col = "cuenta_" + code if code else None
            if col is None or col not in frame.columns:
                sin_codigo_por_ramo.setdefault(ramo, []).append(concept)
                continue
            resolved_anywhere = True
            expr = pl.when(pl.col("ramo") == ramo).then(pl.col(col)).otherwise(expr)
        if resolved_anywhere:
            alias_exprs.append(expr.alias(concept))
    if alias_exprs:
        frame = frame.with_columns(*alias_exprs)

    # Totales derivados: cuando un ramo no declara un codigo propio para el
    # TOTAL (ej. "activo") pero si declara, por separado, sus dos componentes
    # verificados ("activo_corriente" + "activo_no_corriente"), se calcula la
    # suma -- identidad contable estandar, no un valor inventado -- y se deja
    # constancia por fila de que es derivado, nunca mezclado en silencio con
    # el total reportado directamente por la fuente.
    derivado_por_ramo: dict[str, list[str]] = {}
    for concept, (comp1, comp2) in DERIVED_FROM_COMPONENTS.items():
        ramos_derivables = [
            ramo
            for ramo, codes in code_by_ramo.items()
            if codes.get(concept) is None and codes.get(comp1) and codes.get(comp2)
        ]
        flag_col = concept + "_derivado"
        if not ramos_derivables or comp1 not in frame.columns or comp2 not in frame.columns:
            frame = frame.with_columns(pl.lit(False).alias(flag_col))
            continue
        for ramo in ramos_derivables:
            derivado_por_ramo.setdefault(ramo, []).append(concept)
        es_derivable = (
            pl.col("ramo").is_in(ramos_derivables)
            & pl.col(comp1).is_not_null()
            & pl.col(comp2).is_not_null()
        )
        suma = pl.col(comp1) + pl.col(comp2)
        if concept in frame.columns:
            frame = frame.with_columns(
                pl.when(es_derivable).then(suma).otherwise(pl.col(concept)).alias(concept)
            )
        else:
            frame = frame.with_columns(pl.when(es_derivable).then(suma).alias(concept))
        frame = frame.with_columns(es_derivable.alias(flag_col))

    has_core = {"activo", "pasivo", "patrimonio"} <= set(frame.columns)
    balance_mismatch = (
        (
            (pl.col("activo") - pl.col("pasivo") - pl.col("patrimonio")).abs()
            > Decimal(str(financials.TOLERANCIA_BALANCE))
        ).fill_null(False)
        if has_core
        else pl.lit(False)
    )
    negative_asset = (
        (pl.col("activo") < 0).fill_null(False) if "activo" in frame.columns else pl.lit(False)
    )
    negative_liability = (
        (pl.col("pasivo") < 0).fill_null(False) if "pasivo" in frame.columns else pl.lit(False)
    )

    duplicate_key = pl.col("expediente").is_duplicated()
    # source_row es la posicion fisica en el archivo: siempre distinta entre
    # filas, aunque el resto de la fila sea idéntico. Se excluye para que una
    # fila repetida tal cual en la fuente se detecte como duplicado exacto.
    comparable_cols = sorted(c for c in frame.columns if c != "source_row")
    exact_duplicate_row = (
        pl.struct(comparable_cols).is_duplicated()
        & pl.struct(comparable_cols).is_first_distinct().not_()
    )

    frame = frame.with_columns(
        invalid_token.alias("cifra_invalida"),
        balance_mismatch.alias("balance_descuadrado"),
        negative_asset.alias("activo_negativo"),
        negative_liability.alias("pasivo_negativo"),
        duplicate_key.alias("expediente_duplicado"),
    )

    bad_identity = (
        pl.col("expediente").is_null()
        | (pl.col("expediente") <= 0)
        | (pl.col("anio") != year).fill_null(True)
    )
    frame = frame.with_columns(
        pl.when(bad_identity)
        .then(pl.lit("identidad_invalida"))
        .when(exact_duplicate_row)
        .then(pl.lit("duplicado_exacto"))
        .otherwise(None)
        .alias("rejection_reason")
    )

    accepted = frame.filter(pl.col("rejection_reason").is_null()).drop("rejection_reason")
    rejected = frame.filter(pl.col("rejection_reason").is_not_null())
    reasons = rejected.group_by("rejection_reason").len().to_dicts() if rejected.height else []

    quality = quality_summary(
        accepted, [n for n in financials.CUENTAS.values() if n in accepted.columns]
    )
    quality["expediente_duplicado"] = int(accepted["expediente_duplicado"].sum())
    quality["balance_descuadrado"] = int(accepted["balance_descuadrado"].sum())
    quality["cifra_invalida"] = int(accepted["cifra_invalida"].sum())
    quality["activo_negativo"] = (
        int(accepted["activo_negativo"].sum()) if "activo_negativo" in accepted else 0
    )
    quality["pasivo_negativo"] = (
        int(accepted["pasivo_negativo"].sum()) if "pasivo_negativo" in accepted else 0
    )
    quality["homologacion"] = {
        "conceptos_sin_codigo_por_ramo": {
            ramo: sorted(conceptos) for ramo, conceptos in sin_codigo_por_ramo.items()
        },
        "conceptos_resueltos_por_jerarquia_por_ramo": {
            ramo: sorted(h) for ramo, h in hierarchy_by_ramo.items() if h
        },
        "conceptos_ambiguos_sin_jerarquia_por_ramo": {
            ramo: amb for ramo, amb in ambiguous_by_ramo.items() if amb
        },
        "conceptos_derivados_de_componentes_por_ramo": derivado_por_ramo,
    }

    result = YearResult(
        year=year,
        edition=edition.date,
        ramos=len(edition.balances),
        rows_in=rows_in,
        rows_accepted=accepted.height,
        rows_rejected=rejected.height,
        rejection_reasons={r["rejection_reason"]: r["len"] for r in reasons},
        cuentas_en_catalogo=len(all_codes),
        quality=quality,
        other_editions=other_editions,
    )
    return accepted, rejected, result


def homologation_table(
    catalogs_by_year_ramo: dict[tuple[int, str], dict[str, str]],
) -> pl.DataFrame:
    """Codigo+etiqueta por anio Y ramo, sin fusionar catalogos de ramos distintos.

    Marca si el PAR (codigo, etiqueta) -- no solo el codigo -- ya existia en
    algun ramo de 2012 o de 2018, que son los dos puntos de quiebre que
    encontro la auditoria (346 -> 639 codigos).
    """
    pairs_2012 = {
        (c, lbl)
        for (y, _r), cat in catalogs_by_year_ramo.items()
        if y == 2012
        for c, lbl in cat.items()
    }
    pairs_2018 = {
        (c, lbl)
        for (y, _r), cat in catalogs_by_year_ramo.items()
        if y == 2018
        for c, lbl in cat.items()
    }
    codes_2012 = {c for c, _ in pairs_2012}
    codes_2018 = {c for c, _ in pairs_2018}
    rows = []
    for (year, ramo), catalog in sorted(catalogs_by_year_ramo.items()):
        for code, label in catalog.items():
            rows.append(
                {
                    "anio": year,
                    "ramo": ramo,
                    "codigo": code,
                    "etiqueta": label,
                    "codigo_en_2012": code in codes_2012,
                    "codigo_y_etiqueta_en_2012": (code, label) in pairs_2012,
                    "codigo_en_2018": code in codes_2018,
                    "codigo_y_etiqueta_en_2018": (code, label) in pairs_2018,
                }
            )
    return pl.DataFrame(rows)


def run() -> list[YearResult]:
    results: list[YearResult] = []
    catalogs_by_year_ramo: dict[tuple[int, str], dict[str, str]] = {}
    for year in ANIOS:
        accepted, rejected, result = clean_year(year)
        edition, _ = _canonical_edition(year)
        for ramo, catalog in _catalogs_by_ramo(edition.catalogs).items():
            catalogs_by_year_ramo[(year, ramo)] = catalog

        year_dir = DESTINO / str(year)
        provenance = {
            "fuente": "SCVS estados financieros por ramo",
            "anio": year,
            "edicion": result.edition,
            "otras_ediciones": list(result.other_editions),
            "archivos_balance": [p.name for p in edition.balances],
            "archivos_catalogo": [p.name for p in edition.catalogs],
        }
        write_parquet(accepted, year_dir / "financieros.parquet", provenance)
        if rejected.height:
            write_parquet(rejected, year_dir / "financieros_rechazados.parquet", provenance)
        guardar_json(year_dir / "calidad.json", result_dict(result))
        results.append(result)
        log.info(
            "financieros %s (ed. %s): %s filas -> %s aceptadas, %s rechazadas",
            year,
            result.edition or "unica",
            result.rows_in,
            result.rows_accepted,
            result.rows_rejected,
        )

    homologation = homologation_table(catalogs_by_year_ramo)
    write_parquet(
        homologation,
        DESTINO / "homologacion_cuentas.parquet",
        {"fuente": "catalogos oficiales SCVS por anio y ramo", "anios": list(ANIOS)},
    )
    guardar_json(DESTINO / "resumen.json", {"anios": [result_dict(r) for r in results]})
    return results


def result_dict(result: YearResult) -> dict:
    return {
        "anio": result.year,
        "edicion": result.edition,
        "otras_ediciones": list(result.other_editions),
        "ramos": result.ramos,
        "filas_entrada": result.rows_in,
        "filas_aceptadas": result.rows_accepted,
        "filas_rechazadas": result.rows_rejected,
        "motivos_rechazo": result.rejection_reasons,
        "cuentas_en_catalogo": result.cuentas_en_catalogo,
        "calidad": result.quality,
    }


if __name__ == "__main__":
    run()
