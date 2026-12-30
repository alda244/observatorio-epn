"""Los datos personales del recurso MINTEL «2023» no llegan a ninguna superficie pública.

El archivo (cédula, nombre, correo y teléfono de 1.291 personas) se conserva en Bronce sin
procesar. Esta prueba lee esos valores solo en memoria y comprueba que no aparecen en los
artefactos que sirven el API público, la descarga de datos abiertos ni el portal. Nunca
imprime los valores: las aserciones informan solo conteos.
"""

import re
from pathlib import Path

import pytest

from etl import config

ROOT = Path(__file__).resolve().parents[2]
PII_FILE = config.CRUDO / "mintel/enhd/mintel_enhd_2023-da.xlsx"
COLUMNS = {
    "Registre su número de Cédula": "documento",
    "Registre su nombre": "nombre",
    "Registre su correo": "correo",
    "Registre su número de teléfono": "telefono",
    "Registre un correo de contacto": "correo",
}
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
DIGITS = re.compile(r"(?<![\d.])\d{7,10}(?![\d.])")  # sin partes de un decimal


def _personal_values() -> dict[str, set[str]]:
    from python_calamine import CalamineWorkbook

    book = CalamineWorkbook.from_path(str(PII_FILE))
    rows = book.get_sheet_by_name(book.sheet_names[0]).to_python()
    header = [str(c).strip() for c in rows[0]]
    values: dict[str, set[str]] = {"documento": set(), "nombre": set(), "correo": set(),
                                   "telefono": set()}  # fmt: skip
    for name, kind in COLUMNS.items():
        index = header.index(name)
        for row in rows[1:]:
            value = str(row[index]).strip().lower()
            if isinstance(row[index], float) and row[index].is_integer():
                value = str(int(row[index]))
            if kind in ("documento", "telefono"):
                value = re.sub(r"\D", "", value).lstrip("0")
                if len(value) >= 7:
                    values[kind].add(value)
            elif kind == "nombre" and len(value.split()) >= 2 and len(value) >= 8:
                values[kind].add(" ".join(value.split()))
            elif kind == "correo" and "@" in value:
                values[kind].add(value)
    return values


def _public_files() -> list[Path]:
    data = config.DATOS
    files = [ROOT / "portal-datos/index.html"]
    files += sorted((data / "publicacion/abiertos").rglob("*.*"))
    for pattern in ("plata/historico/mintel/**/*.json", "plata/historico/inec/**/*.json",
                    "plata/historico/sri/**/*.json", "plata/historico/sercop/nacional/*.json",
                    "ejecuciones/calidad/*.json", "ejecuciones/vigilancia/*.json"):  # fmt: skip
        files += sorted(data.glob(pattern))
    return [f for f in files if f.is_file() and f.suffix in (".json", ".csv", ".html")]


@pytest.mark.skipif(not PII_FILE.is_file(), reason="Sin el recurso MINTEL con datos personales")
def test_personal_values_never_reach_public_artifacts():
    values = _personal_values()
    assert values["correo"] and values["documento"]  # la prueba debe tener con qué comparar
    files = _public_files()
    assert len(files) > 20
    leaks = {"correo": 0, "documento": 0, "telefono": 0, "nombre": 0}
    for path in files:
        text = path.read_text(encoding="utf-8", errors="ignore").lower()
        leaks["correo"] += len(set(EMAIL.findall(text)) & values["correo"])
        numbers = {n.lstrip("0") for n in DIGITS.findall(text)}
        leaks["documento"] += len(numbers & values["documento"])
        leaks["telefono"] += len(numbers & values["telefono"])
        if path.suffix != ".csv" or "mintel" in path.parts[-2]:
            squeezed = " ".join(text.split())
            leaks["nombre"] += sum(1 for name in values["nombre"] if name in squeezed)
    assert leaks == {"correo": 0, "documento": 0, "telefono": 0, "nombre": 0}


def test_no_public_code_path_reads_the_personal_file():
    """Solo el registro en MANIFEST nombra el archivo; ningún lector ni endpoint lo abre."""
    mentions = []
    for folder in ("api/src", "portal-datos", "etl/src/etl/fuentes", "etl/src/etl/publicacion",
                   "infra/airflow/dags", "analytics"):  # fmt: skip
        for path in (ROOT / folder).rglob("*"):
            if path.is_file() and path.suffix in (".py", ".html", ".sql", ".yml", ".js"):
                if "enhd_2023-da" in path.read_text(encoding="utf-8", errors="ignore"):
                    mentions.append(str(path.relative_to(ROOT)))
    assert mentions == []
