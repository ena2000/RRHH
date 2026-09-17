from __future__ import annotations

import re

EXTENSION = re.compile(r"\.(xlsx|xls|xlsm)$", re.I)


def parse_employee_from_filename(file_name: str) -> str:
    without_ext = EXTENSION.sub("", file_name).strip()
    match = re.match(r"^rol[_\s-]*\d+[_\s-]+(.+)$", without_ext, re.I)
    if match:
        return _clean_name(match.group(1))
    return _clean_name(without_ext)


def adjusted_file_name(file_name: str) -> str:
    base = EXTENSION.sub("", file_name).strip()
    if re.match(r"^ajustado[_-]", base, re.I):
        return f"{base}.xlsx"
    return f"Ajustado_{base}.xlsx"


def _clean_name(value: str) -> str:
    return re.sub(r"\s+", " ", value.replace("_", " ")).strip()
