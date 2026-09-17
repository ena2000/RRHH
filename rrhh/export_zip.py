from __future__ import annotations

import io
from zipfile import ZIP_DEFLATED, ZipFile

from rrhh.excel import build_adjusted_workbook
from rrhh.models import ProcessedRol


def build_zip(roles: list[ProcessedRol]) -> bytes:
    buffer = io.BytesIO()
    used_names: dict[str, int] = {}
    with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
        for rol in roles:
            if rol.error:
                continue
            name = unique_name(rol.output_file_name, used_names)
            archive.writestr(name, build_adjusted_workbook(rol))
    return buffer.getvalue()


def unique_name(file_name: str, used: dict[str, int]) -> str:
    count = used.get(file_name, 0)
    used[file_name] = count + 1
    if count == 0:
        return file_name
    stem, dot, ext = file_name.partition(".")
    return f"{stem}_{count}{dot}{ext}"
