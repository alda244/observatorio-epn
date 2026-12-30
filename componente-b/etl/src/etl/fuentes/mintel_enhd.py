"""Encuesta (registro) Nacional de Habilidades Digitales del MINTEL: agregados descriptivos.

Hechos comprobados el 26-12-2026 sobre los recursos del catálogo nacional:
- Es un registro voluntario en línea (envíos del 13-08-2021 al 14-10-2021) de 1.291
  respuestas de microempresarios, ciudadanos, artesanos, pymes, organizaciones de economía
  popular y solidaria y entidades públicas. No tiene ponderadores: describe a quienes
  respondieron y no a una población.
- El recurso etiquetado «2023» contiene la misma recolección de 2021 (mismas respuestas)
  con columnas personales (cédula, nombre, correo, teléfono, RUC). No se procesa.
Por eso hay una sola observación: no se comparan años ni se proyecta.
"""

from __future__ import annotations

import csv
import hashlib
import io
from pathlib import Path

TYPE = "Registre su tipo de empresa / organización / ciudadano:"
QUESTIONS = {
    "conocimiento_computacion": "¿Tiene conocimientos de computación y navegación en internet?",
    "ventas_internet": "¿Realiza ventas por Internet?*",
    "pagina_web": "¿Tiene página web de su negocio/empresa/organización?",
    "firma_electronica": "¿Utiliza firma electrónica, para realizar compras, ventas, firmas de "
    "contratos, etc?",
    "estrategia_transformacion_digital": "¿Dispone de una estrategia de transformación digital? *",
    "conoce_iot": "¿Conoce las oportunidades que el IOT (Internet de las cosas) puede aportar en "
    "su trabajo y empresa?* ",
    "conoce_big_data": "¿Conoce las oportunidades que el SMALL DATA y BIG DATA  (Datos masivos) "
    "pueden aportar en su trabajo y empresa?* ",
    "conoce_ia": "¿Conoce las oportunidades que el IA (Inteligencia artificial) puede aportar en "
    "su trabajo y empresa?* ",
}
LABELS = {
    "conocimiento_computacion": "Tiene conocimientos de computación e internet",
    "ventas_internet": "Vende por internet",
    "pagina_web": "Tiene página web",
    "firma_electronica": "Usa firma electrónica",
    "estrategia_transformacion_digital": "Tiene estrategia de transformación digital",
    "conoce_iot": "Conoce oportunidades del internet de las cosas",
    "conoce_big_data": "Conoce oportunidades de los datos masivos",
    "conoce_ia": "Conoce oportunidades de la inteligencia artificial",
}
PERSONAL = ("cédula", "cedula", "nombre", "correo", "teléfono", "telefono", "ruc")
MIN_GROUP = 20  # grupos más pequeños se suprimen (confidencialidad y fiabilidad)


def _match(header: list[str], question: str) -> int:
    wanted = " ".join(question.split()).lower()
    for index, name in enumerate(header):
        if " ".join(name.split()).lower().startswith(wanted[:70]):
            return index
    raise ValueError(f"Pregunta no encontrada en el archivo: {question[:60]}")


def aggregate(path: Path) -> dict:
    """Proporción de «Si» sobre respuestas válidas («Si»/«No») por tipo y total."""
    raw = path.read_bytes()
    text = raw.decode("utf-8-sig") if raw.startswith(b"\xef\xbb\xbf") else raw.decode("latin-1")
    rows = list(csv.reader(io.StringIO(text), delimiter=";"))
    header, records = rows[0], [r for r in rows[1:] if any(c.strip() for c in r)]
    personal = [h for h in header if any(f"registre su {p}" in h.lower() for p in PERSONAL)]
    if personal:
        raise ValueError(f"El archivo tiene columnas personales; no se procesa: {personal[:3]}")
    type_index = header.index(TYPE)
    columns = {key: _match(header, q) for key, q in QUESTIONS.items()}
    groups: dict[str, list[list[str]]] = {}
    for record in records:
        groups.setdefault(record[type_index].strip() or "Sin tipo", []).append(record)

    def shares(subset):
        result = {}
        for key, index in columns.items():
            valid = [r[index].strip() for r in subset if r[index].strip() in ("Si", "No")]
            yes = sum(1 for v in valid if v == "Si")
            result[key] = {
                "respuestas_validas": len(valid),
                "si": yes,
                "proporcion": round(yes / len(valid), 4) if valid else None,
            }
        return result

    published = {name: len(rows_) for name, rows_ in groups.items() if len(rows_) >= MIN_GROUP}
    suppressed = {name: len(rows_) for name, rows_ in groups.items() if len(rows_) < MIN_GROUP}
    return {
        "fuente": "Ministerio de Telecomunicaciones y de la Sociedad de la Información (MINTEL), "
        "Encuesta Nacional de Habilidades Digitales",
        "ficha": "https://www.datosabiertos.gob.ec/dataset/encuesta-nacional-habilidades-digitales",
        "licencia": "CC-BY-4.0",
        "archivo": path.name,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "periodo": "envíos del 13-08-2021 al 14-10-2021",
        "poblacion": "Respuestas voluntarias a un registro en línea (n = "
        f"{len(records)}); sin ponderadores: no representa a empresas ni hogares del país",
        "respuestas": len(records),
        "grupos": published,
        "grupos_suprimidos": suppressed,
        "minimo_por_grupo": MIN_GROUP,
        "indicadores": LABELS,
        "total": shares(records),
        "por_tipo": {name: shares(groups[name]) for name in published},
        "limites": (
            "Una sola recolección (2021): el recurso «2023» del catálogo repite las mismas "
            "respuestas con datos personales y no se usa. Sin ponderadores ni marco muestral: "
            "proporciones descriptivas de quienes respondieron, sin comparación entre años ni "
            "proyección. «Conoce oportunidades» mide conocimiento declarado, no adopción."
        ),
    }
