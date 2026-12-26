"""Catastros del SRI sobre economía digital: prestadores de servicios digitales del exterior,
mercados en línea y agregadores de pago (CC BY 4.0, fichas de metadatos PM-16, PM-11 y PM-10).

Son registros administrativos de retención del IVA, no mediciones de ventas en línea:
- Prestadores de servicios digitales: lista que usan los emisores de tarjetas para saber a
  qué comercios del exterior retener el IVA. Un mismo prestador aparece con varias grafías
  (los descriptores con que figura en los cobros), así que se cuentan nombres normalizados.
- Mercados en línea y agregadores de pago: sociedades calificadas por el SRI como agentes de
  retención desde la fecha indicada.
La categoría de cada prestador es una clasificación propia por palabras clave de la
descripción publicada por el SRI; las reglas están en `CATEGORIES` y son reproducibles. En
una revisión manual de 60 entradas al azar (26-12-2026) hubo 3 errores claros y 2 casos
ambiguos: sirve para describir la composición del catastro, no para clasificar un prestador.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
import unicodedata
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

PROVIDERS = "SRI_Prestadores_Servicios_Digitales.csv"
MARKETPLACES = "SRI_MERCADOSENLINEA.csv"
AGGREGATORS = "SRI_AGREGADORESPAGO.csv"
# Orden significativo: gana la primera categoría cuyas palabras aparecen en la descripción.
CATEGORIES = (
    ("Apuestas y juegos de azar", ("apuesta", "casino", "azar", "loteria", "poker", "bingo")),
    ("Videojuegos", ("videojuego", "juego", "gaming")),
    ("Salud y bienestar", ("fitness", "entrenamiento", "entrenador", "salud", "meditacion",
                           "bienestar", "nutricion")),
    ("Educación", ("educa", "curso", "aprendizaje", "idioma", "ingles", "ensenanza", "alumno",
                   "capacita", "clase", "formacion", "seminario")),
    ("Transporte, viajes y movilidad", ("transporte", "movilidad", "taxi", "conductor", "viaje",
                                        "excursion", "hotel", "reserva", "turis", "vuelo")),
    ("Finanzas y pagos", ("financ", "divisa", "pago", "inversion", "cripto", "banca",
                          "trading", "bolsa de valores", "fondos")),
    ("Entrega de comida y compras", ("comida", "alimento", "delivery",
                                     "compra", "tienda", "supermercado", "mercado",
                                     "marketplace")),
    ("Audiovisual y música", ("streaming", "video", "musica", "audiovisual", "pelicula",
                              "television", "transmision", "podcast", "audio", "multimedia")),
    ("Conectividad y telecomunicaciones", ("esim", "conectividad", "internet por satelite",
                                           "telefon", "llamada", "conferencia", "vpn")),
    ("Noticias, lectura y contenidos", ("noticia", "periodico", "revista", "libro", "lectura",
                                        "contenido", "blog")),
    ("Citas y redes sociales", ("citas", "social", "comunidad", "mensajeria")),
    ("Publicidad y marketing", ("publicidad", "marketing", "anuncio")),
    ("Software, nube y seguridad", ("software", "nube", "antivirus", "seguridad", "hosting",
                                    "alojamiento", "dominio", "almacen", "certificado",
                                    "aplicacion", "programa", "herramienta", "plataforma",
                                    "informatic", "web", "diseno", "edicion", "sistema",
                                    "foto", "imagen", "encuesta", "contabilidad", "inventario",
                                    "archivo", "base de datos", "datos", "servidor")),
)  # fmt: skip
OTHER = "Otros servicios digitales"


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c))


def normalized_name(name: str) -> str:
    """Clave para agrupar grafías de un mismo prestador («NETFLIX», «Netflix», «NEtflix»)."""
    return re.sub(r"[^a-z0-9]", "", _plain(name))


def category(description: str) -> str:
    """Primera categoría con una palabra clave al inicio de alguna palabra de la descripción
    (así «formacion» no coincide dentro de «informacion» ni «curso» dentro de «recursos»)."""
    text = " " + re.sub(r"[^a-z0-9]+", " ", _plain(description))
    return next((name for name, words in CATEGORIES if any(f" {w}" in text for w in words)),
                OTHER)  # fmt: skip


def _excel_date(value: str) -> str | None:
    value = value.strip()
    if not value:
        return None
    if value.isdigit():
        return (date(1899, 12, 30) + timedelta(days=int(value))).isoformat()
    day, month, year = (int(p) for p in value.split("/"))
    return date(year, month, day).isoformat()


def _lines(path: Path) -> list[str]:
    raw = path.read_bytes()
    text = raw.decode("utf-8-sig") if raw.startswith(b"\xef\xbb\xbf") else raw.decode("latin-1")
    return [line for line in text.splitlines() if line.strip()]


def providers(path: Path) -> dict:
    rows = [line.rstrip(";").split("|") for line in _lines(path)[1:]]
    names: dict[str, set] = defaultdict(set)
    first: dict[str, str] = {}
    for row in rows:
        key = normalized_name(row[0])
        if not key:
            continue
        names[key].add(category(row[1]))
        first.setdefault(key, category(row[1]))
    by_category = Counter(category(r[1]) for r in rows)
    distinct = Counter(first.values())
    domiciled = sum(1 for r in rows if r[4].strip().upper() == "SI")
    registered = [_excel_date(r[6]) for r in rows if r[5].strip().upper() == "SI"]
    return {
        "archivo": path.name,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "entradas": len(rows),
        "prestadores_distintos": len(names),
        "descripciones_distintas": len({r[1].strip() for r in rows}),
        "nombres_con_varias_categorias": sum(1 for v in names.values() if len(v) > 1),
        "domiciliados_o_establecimiento_permanente": domiciled,
        "registrados_en_sri": len(registered),
        "fechas_registro_sri": sorted(d for d in registered if d),
        "con_marca_comision": sum(1 for r in rows if r[3].strip()),
        "por_categoria": [
            {"categoria": name, "entradas": by_category[name], "prestadores": distinct[name]}
            for name, _ in sorted(by_category.items(), key=lambda kv: (-kv[1], kv[0]))
        ],
    }


def designations(path: Path) -> dict:
    """Sociedades calificadas (mercados en línea o agregadores de pago) y su fecha de inicio."""
    rows = list(csv.reader(io.StringIO("\n".join(_lines(path))), delimiter=";"))[1:]
    entries = [
        {"ruc": r[0].strip(), "razon_social": " ".join(r[1].split()), "desde": _excel_date(r[3])}
        for r in rows
    ]
    natural = [e for e in entries if len(e["ruc"]) == 13 and e["ruc"][2] in "012345"]
    if natural:
        raise ValueError(f"RUC de persona natural en {path.name}; no se procesa")
    shared = [ruc for ruc, n in Counter(e["ruc"] for e in entries).items() if n > 1]
    by_year = Counter(e["desde"][:4] for e in entries)
    return {
        "archivo": path.name,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "sociedades": len(entries),
        "ruc_repetidos_con_otra_razon_social": shared,
        "por_anio_de_inicio": dict(sorted(by_year.items())),
        "registro": sorted(entries, key=lambda e: (e["desde"], e["razon_social"])),
    }


def build(folder: Path) -> dict:
    return {
        "fuente": "Servicio de Rentas Internas (SRI), catastros publicados en datos abiertos",
        "licencia": "CC-BY-4.0",
        "unidad": "Prestadores y sociedades registrados; no mide ventas ni usuarios",
        "prestadores_servicios_digitales": providers(folder / PROVIDERS),
        "mercados_en_linea": designations(folder / MARKETPLACES),
        "agregadores_de_pago": designations(folder / AGGREGATORS),
        "clasificacion": {
            "metodo": "Palabras clave sobre la descripción del SRI; gana la primera categoría "
            "que coincide. Clasificación propia, no oficial.",
            "reglas": {name: list(words) for name, words in CATEGORIES},
        },
        "limites": (
            "Registros de retención del IVA: indican qué plataformas y sociedades están "
            "identificadas por el SRI, no cuánto venden ni cuántos usuarios tienen. El catastro "
            "de prestadores no tiene fecha por entrada (solo 5 registros voluntarios con fecha), "
            "así que no permite series temporales. Dos RUC aparecen con dos razones sociales "
            "distintas en el catastro de mercados en línea; se conservan tal como se publican."
        ),
    }
