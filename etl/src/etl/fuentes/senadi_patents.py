"""Solicitudes de propiedad industrial presentadas al SENADI, 2011–2021 (CC BY 4.0).

Hechos comprobados el 26-12-2026 sobre el recurso «SENADI_ReporteSolicitudesIngresadasPT»
del catálogo nacional (ficha numero-de-solicitudes-de-patentes-de-invencion):
- Una hoja por año con una fila por solicitud: fecha de presentación, país de origen del
  titular, modalidad (patente de invención, patente PCT, modelo de utilidad, diseño industrial,
  esquemas de trazado) y sector tecnológico. No trae solicitantes ni datos personales.
- 2021 llega hasta el 30 de septiembre. El sector falta en 2017 y 2018 y se escribe con
  variantes («FARMACEÚTICO», «FARMACEUTICA»); se normaliza con `SECTORS`.
- Mide solicitudes, no concesiones ni innovación efectiva. La ficha de junio de 2022 repite el
  mismo archivo (mismo tamaño) sin licencia declarada y no se usa.
"""

from __future__ import annotations

import hashlib
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

MODALITIES = {
    "PATENTES DE INVENCION PCT": "Patente de invención (vía PCT)",
    "PATENTE DE INVENCION": "Patente de invención (vía nacional)",
    "MODELO DE UTILIDAD": "Modelo de utilidad",
    "DISENO INDUSTRIAL": "Diseño industrial",
    "ESQUEMAS DE TRAZADO": "Esquema de trazado de circuitos",
}
SECTORS = (  # prefijo normalizado → sector; gana el primero que coincide
    ("QUIMICA FARMACEUTICA", "Farmacéutica"),
    ("FARMACEUTIC", "Farmacéutica"),
    ("BIOTECNOLOG", "Biotecnología"),
    ("BIOTEGNOLOG", "Biotecnología"),
    ("AGROQUIMIC", "Agroquímica"),
    ("QUIMIC", "Química"),
    ("INGENIERIA MECANICA", "Ingeniería mecánica"),
    ("INGENIERIA", "Ingeniería (sin detalle)"),
    ("INGNIERIA", "Ingeniería (sin detalle)"),
    ("ELECTRICA", "Eléctrica y electromecánica"),
    ("COMPUTO", "Cómputo y comunicación"),
)
NO_SECTOR = "Sin sector informado"


def _plain(value) -> str:
    text = unicodedata.normalize("NFKD", " ".join(str(value).split()).upper())
    return "".join(c for c in text if not unicodedata.combining(c))


def sector(value) -> str:
    text = _plain(value)
    return next((name for prefix, name in SECTORS if text.startswith(prefix)), NO_SECTOR)


def read_applications(path: Path) -> list[dict]:
    """Solicitudes de todas las hojas anuales con fecha, residencia, modalidad y sector."""
    from python_calamine import CalamineWorkbook

    book = CalamineWorkbook.from_path(str(path))
    result = []
    for name in book.sheet_names:
        rows = book.get_sheet_by_name(name).to_python()
        header = [_plain(c) for c in rows[0]]
        date = header.index("FECHA DE PRESENTACION")
        country = header.index("PAIS")
        modality = header.index("MODALIDAD")
        area = next(i for i, c in enumerate(header) if c.startswith("SECTOR"))
        for row in rows[1:]:
            day = str(row[date]).strip()[:10]
            if not day[:4].isdigit():
                continue
            origin = _plain(row[country])
            result.append({
                "fecha": day,
                "hoja": name,
                "residencia": "Ecuador" if origin == "ECUADOR" else "Exterior",
                "pais": origin.title(),
                "modalidad": MODALITIES.get(_plain(row[modality]), _plain(row[modality])),
                "sector": sector(row[area]),
            })  # fmt: skip
    return result


def aggregate(path: Path) -> dict:
    applications = read_applications(path)
    by_year: dict[str, list[dict]] = defaultdict(list)
    for application in applications:
        by_year[application["fecha"][:4]].append(application)
    years = {}
    for year, rows in sorted(by_year.items()):
        months = sorted({r["fecha"][5:7] for r in rows})
        residents = [r for r in rows if r["residencia"] == "Ecuador"]
        years[year] = {
            "solicitudes": len(rows),
            "residentes": len(residents),
            "no_residentes": len(rows) - len(residents),
            "meses": [months[0], months[-1]],
            "completo": len(months) == 12,
            "por_modalidad": dict(Counter(r["modalidad"] for r in rows).most_common()),
            "residentes_por_modalidad": dict(
                Counter(r["modalidad"] for r in residents).most_common()
            ),
            "por_sector": dict(Counter(r["sector"] for r in rows).most_common()),
            "paises_principales": dict(Counter(r["pais"] for r in rows).most_common(5)),
        }
    sheets_off = sum(1 for r in applications if r["hoja"] != r["fecha"][:4])
    return {
        "fuente": "Servicio Nacional de Derechos Intelectuales (SENADI), solicitudes de "
        "propiedad industrial presentadas",
        "ficha": "https://www.datosabiertos.gob.ec/dataset/"
        "numero-de-solicitudes-de-patentes-de-invencion",
        "licencia": "CC-BY-4.0",
        "archivo": path.name,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "unidad": "Solicitudes presentadas (no concesiones)",
        "solicitudes": len(applications),
        "fechas_fuera_de_su_hoja": sheets_off,
        "anios": years,
        "limites": (
            "Cuenta solicitudes presentadas, no patentes concedidas ni innovación efectiva. La "
            "residencia es el país de origen del titular. 2021 llega hasta septiembre. El sector "
            "falta en 2017 y 2018 y en los diseños industriales. En 2018 las solicitudes de "
            "residentes casi triplican las de los demás años (324 frente a 102–169), por los "
            "diseños industriales (246), sin explicación en la ficha; se conserva el valor "
            "publicado."
        ),
    }
