"""Semántica v1: un cero observado nunca prueba ausencia de reporte."""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation


@dataclass(frozen=True)
class Measure:
    value: Decimal | None
    status: str
    evidence: str | None = None

    def __post_init__(self):
        if self.status not in {"observed", "missing", "not_reported", "not_applicable"}:
            raise ValueError("Estado de medida inválido")
        if self.status == "observed":
            if not isinstance(self.value, Decimal) or not self.value.is_finite():
                raise ValueError("Observado requiere decimal finito, incluido cero")
        elif self.value is not None:
            raise ValueError("Ausencia no puede contener un valor observado")
        if self.status in {"not_reported", "not_applicable"} and (
            not isinstance(self.evidence, str) or not self.evidence.strip()
        ):
            raise ValueError("La ausencia declarada requiere evidencia de edición/campo")

    @classmethod
    def parse(cls, value, *, status=None, evidence=None):
        """No interpreta cero como faltante ni una bandera legacy como evidencia."""
        if status is None:
            status = "missing" if value is None else "observed"
        if value is not None:
            if isinstance(value, bool):
                raise ValueError("Booleano no es medida monetaria")
            try:
                value = Decimal(str(value))
            except InvalidOperation as exc:
                raise ValueError("Medida no numérica") from exc
        return cls(value, status, evidence)
