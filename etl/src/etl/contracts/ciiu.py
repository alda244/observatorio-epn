"""Clasificación de cohorte v1; no constituye concordancia entre revisiones."""

import re
from dataclasses import dataclass

from etl import config

VERSION = "1.0.0"
EXCEPTIONS = frozenset({"K6430.10", "K6611.10"})
PATTERN = re.compile(r"[A-U](?:\d{2}(?:\d(?:\d(?:\.\d{1,2})?)?)?)?")


@dataclass(frozen=True)
class Classification:
    original: str
    normalized: str
    institution: str
    revision: str
    rule_version: str
    category: str | None
    status: str


def classify(code: str, *, institution: str, revision: str) -> Classification:
    if (
        not isinstance(code, str)
        or not isinstance(institution, str)
        or not institution.strip()
        or not isinstance(revision, str)
        or not revision.strip()
    ):
        raise ValueError("Código original, institución y revisión requeridos")
    normalized = code.strip().upper()
    category = None
    status = "invalid"
    if PATTERN.fullmatch(normalized):
        category = (
            "TEC"
            if normalized.startswith(config.PREFIJOS_TEC)
            else normalized[0]
            if normalized[0] in config.SECCIONES
            else None
        )
        status = "unresolved" if normalized in EXCEPTIONS else "prefix_only"
    return Classification(code, normalized, institution, revision, VERSION, category, status)
