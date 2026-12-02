"""Consultas de datos: conteos (CU-08) y series (CU-09).

Estas preguntas no se responden con texto recuperado sino con cifras de la API
de B, y el número nunca pasa por el LLM: la respuesta se arma aquí, con una
cita por fuente. Las funciones ``interpretar_*`` traducen la pregunta a los
filtros exactos de ``GET /v1/empresas`` y son puras, para poder evaluarlas.
"""

from __future__ import annotations

import re
import unicodedata

# Valores exactos que acepta el filtro ``provincia`` de la API (mayúsculas, sin tildes salvo la Ñ).
PROVINCIAS = (
    "AZUAY", "BOLIVAR", "CARCHI", "CAÑAR", "CHIMBORAZO", "COTOPAXI", "EL ORO", "ESMERALDAS",
    "GALAPAGOS", "GUAYAS", "IMBABURA", "LOJA", "LOS RIOS", "MANABI", "MORONA SANTIAGO", "NAPO",
    "ORELLANA", "PASTAZA", "PICHINCHA", "SANTA ELENA", "SANTO DOMINGO DE LOS TSACHILAS",
    "SUCUMBIOS", "TUNGURAHUA", "ZAMORA CHINCHIPE",
)
GRUPOS = {  # patrón en la pregunta -> (grupo de la API, nombre para la respuesta)
    r"tecnol[oó]gic|software|telecomunicaci|\btic\b|inform[aá]tic": ("TEC", "tecnológicas"),
    r"comerci": ("G", "de comercio"),
    r"manufactur|industria|f[aá]brica|fabricante": ("C", "manufactureras"),
    r"profesional|consultor|cient[ií]fic": ("M", "de actividades profesionales"),
    r"financier|aseguradora|seguros|banc": ("K", "financieras y de seguros"),
}
TAMANOS = {
    r"\bgrandes?\b": ("grande", "grandes"),
    r"\bmedianas?\b": ("mediana", "medianas"),
    r"\bpeque[ñn]as?\b|\bmicro": ("micro_pequena", "micro o pequeñas"),
}
METRICAS = {  # patrón -> (campo de cifras, nombre, es monetaria)
    r"emplead|trabajador|personal": ("empleados", "Empleados declarados", False),
    r"utilidad|ganancia": ("utilidad_neta", "Utilidad neta", True),
    r"patrimonio": ("patrimonio", "Patrimonio", True),
    r"\bactivos?\b": ("activo", "Activo", True),
    r"ingreso": ("ingreso_total", "Ingreso total", True),
}
RE_CONTEO = re.compile(
    r"\b(cu[aá]nt[ao]s|n[uú]mero de|cantidad de)\s+(\w+\s+){0,2}?"
    r"(empresas|compa[ñn][ií]as|tecnol[oó]gicas|comercios|manufactureras|industrias|financieras"
    r"|aseguradoras|negocios|consultoras)\b",
    re.I,
)
RE_SERIE = re.compile(
    r"evoluci|c[oó]mo (han |ha )?(cambi|creci|evolucion|vari)|crecimiento|tendencia|hist[oó]ric"
    r"|a lo largo|por a[ñn]o|a[ñn]o a a[ñn]o|entre (19|20)\d\d y (19|20)\d\d|desde (19|20)\d\d",
    re.I,
)
RE_ANIO = re.compile(r"\b(?:19|20)\d\d\b")


def _norm(t: str) -> str:
    """Minúsculas y sin tildes, conservando la ñ."""
    t = t.lower().replace("ñ", "\0")
    t = "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")
    return t.replace("\0", "ñ")


def es_conteo(pregunta: str) -> bool:
    return bool(RE_CONTEO.search(pregunta))


def es_serie(pregunta: str) -> bool:
    return bool(RE_SERIE.search(pregunta))


def interpretar_conteo(pregunta: str) -> tuple[dict, list[str]]:
    """Filtros de ``GET /v1/empresas`` y las piezas de la descripción en la respuesta."""
    q = _norm(pregunta)
    filtros: dict[str, str] = {}
    partes: list[str] = []
    for patron, (grupo, nombre) in GRUPOS.items():
        if re.search(_norm(patron), q):
            filtros["grupo"] = grupo
            partes.append(nombre)
            break
    for patron, (tamano, nombre) in TAMANOS.items():
        if re.search(_norm(patron), q):
            filtros["tamano"] = tamano
            partes.append(nombre)
            break
    # La provincia más larga primero, para que "santo domingo de los tsachilas" gane a otras.
    for prov in sorted(PROVINCIAS, key=len, reverse=True):
        nombre = _norm(prov)
        cortos = {"santo domingo de los tsachilas": r"santo domingo", "los rios": r"los r[ií]os"}
        patron = cortos.get(nombre, re.escape(nombre))
        if re.search(rf"\b{patron}\b", q):
            filtros["provincia"] = prov
            partes.append(f"con sede en la provincia de {lugar(prov)}")
            break
    return filtros, partes


def interpretar_serie(pregunta: str, disponibles: list[int]) -> tuple[str, str, bool, list[int]]:
    """Campo, nombre, si es monetaria y años pedidos (dentro de los disponibles)."""
    q = _norm(pregunta)
    campo, nombre, monetaria = "ventas", "Ventas", True
    for patron, valor in METRICAS.items():
        if re.search(_norm(patron), q):
            campo, nombre, monetaria = valor
            break
    anios = sorted({int(a) for a in RE_ANIO.findall(pregunta)})
    if len(anios) >= 2:
        pedidos = [a for a in disponibles if anios[0] <= a <= anios[-1]]
    elif len(anios) == 1 and re.search(r"desde", q):
        pedidos = [a for a in disponibles if a >= anios[0]]
    else:
        pedidos = list(disponibles)
    return campo, nombre, monetaria, pedidos


def lugar(nombre: str) -> str:
    """'SANTO DOMINGO DE LOS TSACHILAS' -> 'Santo Domingo de los Tsachilas'."""
    menores = {"de", "del", "la", "las", "los", "el"}
    palabras = nombre.lower().split()
    return " ".join(p if (i and p in menores) else p.capitalize() for i, p in enumerate(palabras))


def miles(n: float) -> str:
    return f"{n:,.0f}".replace(",", ".")


def usd(v: float) -> str:
    return f"USD {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def porcentaje(v: float) -> str:
    return f"{v:+.1f} %".replace(".", ",")
