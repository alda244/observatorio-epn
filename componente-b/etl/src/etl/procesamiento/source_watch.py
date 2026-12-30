"""Vigilancia de fuentes: archivos nuevos o modificados, integridad, frescura y calidad.

No reprocesa nada: informa qué cambió y qué está desactualizado para que una persona autorice
el DAG que corresponda. El SHA-256 solo se recalcula cuando cambian el tamaño o la fecha de un
archivo, de modo que la vigilancia diaria no relee los paquetes grandes."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import date
from pathlib import Path

# Días entre publicaciones según la frecuencia real de cada fuente; un margen del 20 % evita
# alertas por retrasos menores del emisor.
FREQUENCY_DAYS = {
    "scvs": 31,  # directorio de compañías mensual; ranking anual con actualizaciones
    "sri": 31,  # catastro de RUC mensual
    "sercop": 31,  # datos abiertos OCDS mensuales
    "proecuador": 31,
    "inec": 366,  # REEM y ENESEM anuales
    "bce": 92,  # cuentas nacionales trimestrales
    "reguladores": 92,
}
IGNORED = {"MANIFEST.csv", "README.md"}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def scan_files(root: Path, previous: dict[str, dict]) -> tuple[dict[str, dict], dict[str, list]]:
    """Estado actual de los archivos y cambios frente al estado anterior."""
    state: dict[str, dict] = {}
    changes: dict[str, list] = {"nuevos": [], "modificados": [], "eliminados": []}
    for path in sorted(p for p in root.rglob("*") if p.is_file() and p.name not in IGNORED):
        key = path.relative_to(root).as_posix()
        stat = path.stat()
        old = previous.get(key)
        if old and old["size"] == stat.st_size and old["mtime"] == stat.st_mtime_ns:
            state[key] = old
            continue
        digest = _sha256(path)
        state[key] = {"size": stat.st_size, "mtime": stat.st_mtime_ns, "sha256": digest}
        if old is None:
            changes["nuevos"].append(key)
        elif old["sha256"] != digest:
            changes["modificados"].append(key)
    changes["eliminados"] = sorted(set(previous) - set(state))
    return state, changes


def manifest_integrity(manifest: list[dict], state: dict[str, dict]) -> list[dict]:
    """Archivos registrados en MANIFEST.csv que faltan o cuyo SHA-256 ya no coincide."""
    issues = []
    for row in manifest:
        if "eliminado" in (row.get("nota") or "").lower():
            continue  # retiro documentado y autorizado en el propio manifiesto
        current = state.get(row["archivo"])
        if current is None:
            issues.append({"archivo": row["archivo"], "problema": "falta"})
        elif row.get("sha256") and current["sha256"] != row["sha256"]:
            issues.append({"archivo": row["archivo"], "problema": "sha256_distinto"})
    return issues


def freshness(state: dict[str, dict], manifest: list[dict], today: date) -> dict[str, dict]:
    """Antigüedad de la descarga más reciente de cada fuente frente a su frecuencia."""
    newest: dict[str, date] = {}
    for row in manifest:
        source = row["archivo"].split("/", 1)[0]
        try:
            downloaded = date.fromisoformat(row["fecha_descarga"])
        except (KeyError, ValueError):
            continue
        newest[source] = max(newest.get(source, downloaded), downloaded)
    for key, info in state.items():
        source = key.split("/", 1)[0]
        modified = date.fromtimestamp(info["mtime"] / 1e9)
        if source not in {r["archivo"].split("/", 1)[0] for r in manifest}:
            newest[source] = max(newest.get(source, modified), modified)
    result = {}
    for source, frequency in FREQUENCY_DAYS.items():
        if source not in newest:
            result[source] = {"estado": "sin_datos", "frecuencia_dias": frequency}
            continue
        age = (today - newest[source]).days
        result[source] = {
            "ultima_descarga": newest[source].isoformat(),
            "antiguedad_dias": age,
            "frecuencia_dias": frequency,
            "estado": "desactualizada" if age > frequency * 1.2 else "vigente",
        }
    return result


def quality_alerts(current: dict, previous: dict | None, *, tolerance: float = 0.05) -> list[dict]:
    """Caídas de cobertura o calidad mayores que la tolerancia frente a la ejecución anterior,
    y cualquier diferencia entre el descubrimiento y la base."""
    alerts = []
    if current.get("diferencias_csv_base"):
        alerts.append(
            {
                "nivel": "critico",
                "indicador": "diferencias_csv_base",
                "valor": current["diferencias_csv_base"],
            }
        )
    for name in ("empresas_cohorte", "sitios_verificados", "perfiles_ricos_o_completos"):
        before, now = (previous or {}).get(name), current.get(name)
        if before and now is not None and now < before * (1 - tolerance):
            alerts.append({"nivel": "critico", "indicador": name, "antes": before, "despues": now})
    return alerts


# Estructura de los archivos tabulares: columnas del encabezado de cada CSV (también dentro de un
# ZIP). Se calcula solo para archivos nuevos o modificados y se compara con la versión anterior
# del mismo archivo o, si es nuevo, con el archivo hermano de nombre equivalente (otro año).
def _header(lines: list[bytes]) -> list[str] | None:
    if not lines:
        return None
    raw = lines[0]
    for encoding in ("utf-8-sig", "latin-1"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    text = text.strip()
    delimiter = max((";", ",", "|", "\t"), key=text.count)
    columns = [c.strip().strip('"').lower() for c in text.split(delimiter)]
    return columns if len(columns) > 1 else None


def structure_signature(path: Path) -> dict[str, list[str]] | None:
    """Columnas por archivo CSV (clave `.` para un CSV suelto o el nombre del miembro del ZIP)."""
    import zipfile

    suffix = path.suffix.lower()
    if suffix in {".csv", ".txt"}:
        with path.open("rb") as stream:
            columns = _header([stream.readline()])
        return {".": columns} if columns else None
    if suffix == ".zip":
        try:
            with zipfile.ZipFile(path) as archive:
                signature = {}
                for info in archive.infolist():
                    if not info.filename.lower().endswith((".csv", ".txt")):
                        continue
                    with archive.open(info) as stream:
                        columns = _header([stream.readline()])
                    if columns:
                        signature[re.sub(r"\d+", "#", Path(info.filename).name)] = columns
                return signature or None
        except zipfile.BadZipFile:
            return None
    return None


def _pattern(key: str) -> str:
    return re.sub(r"\d+", "#", key)


def structure_changes(
    changed: list[str], state: dict[str, dict], previous: dict[str, dict]
) -> list[dict]:
    """Columnas añadidas o eliminadas frente a la versión anterior o al archivo hermano."""
    result = []
    for key in changed:
        current = state.get(key, {}).get("estructura")
        if not current:
            continue
        reference_key = key if previous.get(key, {}).get("estructura") else None
        if reference_key is None:
            siblings = [
                k
                for k, v in previous.items()
                if k != key and v.get("estructura") and _pattern(k) == _pattern(key)
            ]
            reference_key = max(siblings) if siblings else None
        if reference_key is None:
            continue
        reference = previous[reference_key]["estructura"]
        for member in sorted(set(current) | set(reference)):
            before, now = reference.get(member), current.get(member)
            if before is None or now is None:
                result.append(
                    {
                        "archivo": key,
                        "referencia": reference_key,
                        "miembro": member,
                        "cambio": "miembro_nuevo" if before is None else "miembro_ausente",
                    }
                )
            elif before != now:
                result.append(
                    {
                        "archivo": key,
                        "referencia": reference_key,
                        "miembro": member,
                        "columnas_nuevas": [c for c in now if c not in before],
                        "columnas_ausentes": [c for c in before if c not in now],
                        "orden_distinto": sorted(before) == sorted(now),
                    }
                )
    return result


SCVS_DEPENDENCIES = [
    "observatorio_gold_materialization (aprobación explícita)",
    "observatorio_gold_deployment (activación manual; la automática sigue deshabilitada)",
]
SCVS_VALIDATIONS = [
    "etl historico validar-plata",
    "filas rechazadas del ranking por año",
    "pruebas vistas SQL del Gold candidato",
    "etl historico auditar-calidad-financiera",
]

# Qué DAG procesa cada carpeta de `crudo/`, sus parámetros, lo que depende de él y cómo se valida.
# Ninguna ruta activa un Gold: la materialización y la activación siguen siendo pasos aprobados.
ROUTES = [
    *[
        {
            "prefijos": (f"scvs/{folder}/",),
            "dag_id": "observatorio_scvs_silver",
            "conf": {"approve_reprocessing": True, "registry_only": False, "scope": scope},
            "dependencias": SCVS_DEPENDENCIES,
            "impacto": "Plata SCVS de todos los años; el Gold activo no cambia hasta una nueva "
            "materialización y activación aprobadas.",
            "validaciones": SCVS_VALIDATIONS,
            "valida_sin_escribir": True,
        }
        for folder, scope in (
            ("estados_financieros", "financial_statements"),
            ("rankings", "rankings"),
            ("atributos", "attributes"),
        )
    ],
    {
        "prefijos": ("sri/ventas/",),
        "dag_id": "observatorio_bce_context",
        "conf": {"approve_reprocessing": True, "scope": "sri_sales"},
        "dependencias": [],
        "impacto": "Serie de ventas y compras del formulario 104 (contexto económico) del API.",
        "validaciones": [
            "esquema contra la edición del diccionario y claves únicas (rechazo con diagnóstico)",
            "filas por año y meses cubiertos en sri/ventas/calidad.json",
        ],
    },
    {
        "prefijos": (
            "mintel/nmcis/",
            "gobec/",
            "sri/SRI_Prestadores",
            "sri/SRI_PRESTADORES",
            "sri/SRI_MERCADOS",
            "sri/SRI_Mercados",
            "sri/SRI_AGREGADORES",
            "sri/SRI_Agregadores",
        ),
        "dag_id": "observatorio_bce_context",
        "conf": {"approve_reprocessing": True, "scope": "digital_services"},
        "dependencias": [],
        "impacto": "Ciudades inteligentes (MINTEL) y catastros de economía digital (SRI) en la "
        "vista TIC y en los datos abiertos.",
        "validaciones": [
            "columnas asignadas con el diccionario de la misma edición (NMCIS)",
            "sin RUC de personas naturales en los catastros del SRI",
        ],
    },
    {
        "prefijos": ("sercop/json/",),
        "dag_id": "observatorio_bce_context",
        "conf": {"approve_reprocessing": True, "scope": "sercop_technology"},
        "dependencias": [],
        "impacto": "Contratación pública tecnológica (CPC por ítem) en la vista TIC y en los "
        "datos abiertos.",
        "validaciones": ["muestra estratificada para validación humana", "atípicos verificados"],
    },
    {
        "prefijos": ("sri/", "sercop/"),
        "dag_id": "observatorio_scvs_silver",
        "conf": {"approve_reprocessing": True, "registry_only": True},
        "valida_sin_escribir": True,
        "dependencias": [
            "observatorio_company_profiles (opcional: nuevos dominios SERCOP)",
            "observatorio_bce_context con scope=sercop_national (agregado nacional SERCOP)",
        ],
        "impacto": "Registros SRI y SERCOP vinculados por RUC en registro_empresa_fuente; "
        "fichas y contratación pública del API.",
        "validaciones": [
            "etl historico cruzar-ruc sri|sercop (vínculos por RUC)",
            "etl historico auditar-fuentes-empresa",
        ],
    },
    {
        "prefijos": ("scvs/directorio/", "proecuador/", "web/"),
        "dag_id": "observatorio_company_profiles",
        "conf": {"approve_profiles": True},
        "dependencias": [],
        "impacto": "Directorio SCVS, descubrimiento de dominios y perfiles corporativos.",
        "validaciones": [
            "etl historico evaluar-perfiles",
            "diferencias CSV-base = 0 en la vigilancia",
        ],
    },
    {
        "prefijos": ("inec/reem/",),
        "dag_id": "observatorio_inec_context",
        "conf": {"approve_reprocessing": True, "scope": "reem"},
        "dependencias": [],
        "impacto": "Contexto REEM del API.",
        "validaciones": ["REEM: filas rechazadas y claves duplicadas"],
        "valida_sin_escribir": True,
    },
    {
        "prefijos": ("inec/",),
        "dag_id": "observatorio_inec_context",
        "conf": {"approve_reprocessing": True, "scope": "tabulations"},
        "dependencias": [],
        "impacto": "Tabulados REEM, ENESEM y serie TIC del API.",
        "validaciones": [
            "enesem: cuadro 1-A reproducido",
            "enesem-tic: validación contra el cuadro oficial 1-A de cada edición",
        ],
        "valida_sin_escribir": True,
    },
    {
        "prefijos": ("mintel/",),
        "dag_id": "observatorio_bce_context",
        "conf": {"approve_reprocessing": True, "scope": "digital_skills"},
        "dependencias": [],
        "impacto": "Registro de habilidades digitales del MINTEL en la vista TIC.",
        "validaciones": ["sin columnas personales en el recurso procesado", "grupos ≥ 20"],
    },
    {
        "prefijos": ("senadi/",),
        "dag_id": "observatorio_bce_context",
        "conf": {"approve_reprocessing": True, "scope": "innovation"},
        "dependencias": [],
        "impacto": "Solicitudes de propiedad industrial en la vista TIC y en los datos abiertos.",
        "validaciones": ["una fila por solicitud; meses cubiertos por año"],
    },
    {
        "prefijos": ("bce/",),
        "dag_id": "observatorio_bce_context",
        "conf": {"approve_reprocessing": True},
        "dependencias": [],
        "impacto": "Contexto macroeconómico citado.",
        "validaciones": ["años de PIB publicados frente al año en curso"],
        "valida_sin_escribir": True,
    },
]


def processing_plan(changes: dict[str, list], structure: list[dict]) -> list[dict]:
    """Propuesta de procesamiento por DAG a partir de los archivos nuevos o modificados.

    Es solo una propuesta: no ejecuta nada. Cada entrada indica archivos afectados, parámetros
    sugeridos (sin `approved_by` ni `reason`, que pone la persona que autoriza), dependencias,
    impacto y validaciones. Columnas o miembros ausentes bloquean la propuesta hasta su revisión;
    columnas nuevas o un orden distinto solo se informan."""
    affected = [*changes.get("nuevos", []), *changes.get("modificados", [])]
    blocked = {
        s["archivo"]
        for s in structure
        if s.get("columnas_ausentes") or s.get("cambio") == "miembro_ausente"
    }
    plan: dict[tuple[str, str], dict] = {}
    unrouted = []
    for key in affected:
        route = next((r for r in ROUTES if key.startswith(r["prefijos"])), None)
        if route is None:
            unrouted.append(key)
            continue
        entry = plan.setdefault(
            (route["dag_id"], json.dumps(route["conf"], sort_keys=True)),
            {
                "dag_id": route["dag_id"],
                "conf_sugerida": route["conf"]
                | ({"validate_only": True} if route.get("valida_sin_escribir") else {})
                | {"approved_by": "", "reason": ""},
                "valida_sin_escribir": bool(route.get("valida_sin_escribir")),
                "archivos": [],
                "dependencias": route["dependencias"],
                "impacto": route["impacto"],
                "validaciones": route["validaciones"],
                "bloqueado_por_estructura": [],
            },
        )
        entry["archivos"].append(key)
        if key in blocked:
            entry["bloqueado_por_estructura"].append(key)
    proposals = list(plan.values())
    for entry in proposals:
        entry["estado"] = (
            "requiere_revision_de_estructura"
            if entry["bloqueado_por_estructura"]
            else "listo_para_validacion"
        )
        first = (
            "Ejecutar con validate_only=true y revisar las validaciones."
            if entry["valida_sin_escribir"]
            else "Revisar los archivos afectados (este DAG no tiene modo de solo validación)."
        )
        steps = [
            first,
            "Autorizar con approve_*=true, approved_by y reason.",
            *entry["dependencias"],
        ]
        entry["pasos"] = [f"{i}. {step}" for i, step in enumerate(steps, 1)]
    if unrouted:
        proposals.append(
            {
                "dag_id": None,
                "archivos": unrouted,
                "estado": "revision_manual",
                "impacto": "Fuente sin DAG de procesamiento (contexto o archivo auxiliar).",
            }
        )
    return proposals
