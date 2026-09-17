from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

IncomeKind = Literal[
    "sueldo",
    "horas_extra",
    "horas_extra_detalle",
    "fondos_reserva",
    "bonificaciones",
    "total",
    "other",
]


@dataclass
class CellRef:
    r: int
    c: int


@dataclass
class IncomeLine:
    concept: str
    amount: float
    kind: IncomeKind
    hours: float | None = None
    percent: int | None = None
    hours_separator: Literal[".", ","] = "."
    concept_cell: CellRef | None = None
    amount_cell: CellRef | None = None
    sheet_name: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        return data


@dataclass
class AdjustmentMeta:
    changed: bool
    original_hours: float
    adjusted_hours: float
    original_overtime_amount: float
    adjusted_overtime_amount: float
    bonus_amount: float
    cap: float
    note: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AdjustedRol:
    original_lines: list[IncomeLine]
    adjusted_lines: list[IncomeLine]
    meta: AdjustmentMeta


@dataclass
class ProcessedRol:
    file_name: str
    employee_name: str
    sheet_name: str
    original_bytes: bytes
    output_file_name: str
    adjusted: AdjustedRol
    error: str | None = None
    lines: list[IncomeLine] = field(default_factory=list)

    def preview(self) -> dict[str, Any]:
        return {
            "fileName": self.file_name,
            "employeeName": self.employee_name,
            "outputFileName": self.output_file_name,
            "error": self.error,
            "meta": self.adjusted.meta.to_dict() if self.adjusted else None,
            "originalLines": [line.to_dict() for line in self.adjusted.original_lines],
            "adjustedLines": [line.to_dict() for line in self.adjusted.adjusted_lines],
        }
