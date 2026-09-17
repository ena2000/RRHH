from __future__ import annotations

from copy import copy
from typing import Any

from openpyxl.styles import Alignment, Border, Font, PatternFill, Protection, Side
from openpyxl.styles.colors import Color
from openpyxl.worksheet.worksheet import Worksheet
from openpyxl.cell.cell import Cell
from openpyxl.workbook.workbook import Workbook

try:
    import xlrd
except ImportError:  # pragma: no cover
    xlrd = None

ALIGN_H = {
    0: "general",
    1: "left",
    2: "center",
    3: "right",
    4: "fill",
    5: "justify",
    6: "centerContinuous",
}
ALIGN_V = {0: "top", 1: "center", 2: "bottom", 3: "justify"}
BORDER_STYLES = {
    1: "thin",
    2: "medium",
    3: "dashed",
    4: "dotted",
    5: "thick",
    6: "double",
    7: "hair",
    8: "mediumDashed",
    9: "dashDot",
    10: "mediumDashDot",
    11: "dashDotDot",
    12: "mediumDashDotDot",
    13: "slantDashDot",
}


def copy_cell_style(source: Cell, target: Cell) -> None:
    if source is target:
        return
    target.font = copy(source.font)
    target.border = copy(source.border)
    target.fill = copy(source.fill)
    target.alignment = copy(source.alignment)
    target.protection = copy(source.protection)
    if source.number_format:
        target.number_format = source.number_format


def copy_row_style(sheet: Worksheet, from_row_0: int, to_row_0: int, min_cols: int = 1) -> None:
    max_col = max(sheet.max_column or 1, min_cols)
    for col in range(1, max_col + 1):
        copy_cell_style(sheet.cell(from_row_0 + 1, col), sheet.cell(to_row_0 + 1, col))
    source_dim = sheet.row_dimensions[from_row_0 + 1]
    target_dim = sheet.row_dimensions[to_row_0 + 1]
    if source_dim.height:
        target_dim.height = source_dim.height
    target_dim.hidden = source_dim.hidden


def set_workbook_default_font(workbook: Workbook, name: str = "Arial", size: float = 10) -> None:
    font = Font(name=name or "Arial", size=size or 10)
    try:
        workbook._fonts[0].name = font.name
        workbook._fonts[0].sz = font.size
        workbook._fonts[0].charset = 0
        workbook._fonts[0].scheme = None
    except Exception:
        pass


def apply_xlrd_style(book: Any, source_cell: Any, target: Cell) -> None:
    if xlrd is None:
        return
    xf_index = getattr(source_cell, "xf_index", None)
    if xf_index is None or xf_index >= len(getattr(book, "xf_list", [])):
        return
    xf = book.xf_list[xf_index]
    font = book.font_list[xf.font_index] if xf.font_index < len(book.font_list) else None
    if font is not None:
        color = _xlrd_color(book, font.colour_index)
        target.font = Font(
            name=_font_name(font),
            size=(font.height / 20.0) if font.height else 10,
            bold=bool(font.bold),
            italic=bool(font.italic),
            strike=bool(font.struck_out),
            underline="single" if getattr(font, "underline_type", 0) else None,
            color=color,
            charset=getattr(font, "character_set", 0) or 0,
        )

    alignment = xf.alignment
    target.alignment = Alignment(
        horizontal=ALIGN_H.get(alignment.hor_align, "general"),
        vertical=ALIGN_V.get(alignment.vert_align, "bottom"),
        wrap_text=bool(alignment.text_wrapped),
        text_rotation=alignment.rotation if alignment.rotation < 90 else 255,
        shrink_to_fit=bool(getattr(alignment, "shrink_to_fit", 0)),
        indent=alignment.indent_level,
    )

    target.border = Border(
        left=_side(book, xf.border.left_line_style, xf.border.left_colour_index),
        right=_side(book, xf.border.right_line_style, xf.border.right_colour_index),
        top=_side(book, xf.border.top_line_style, xf.border.top_colour_index),
        bottom=_side(book, xf.border.bottom_line_style, xf.border.bottom_colour_index),
    )

    background = xf.background
    if background.fill_pattern:
        fg = _xlrd_color(book, background.pattern_colour_index) or "FFFFFF"
        bg = _xlrd_color(book, background.background_colour_index) or "FFFFFF"
        fill_type = "solid" if background.fill_pattern == 1 else "gray125"
        target.fill = PatternFill(fill_type=fill_type, fgColor=fg, bgColor=bg)

    fmt = book.format_map.get(xf.format_key)
    if fmt and fmt.format_str:
        target.number_format = fmt.format_str

    target.protection = Protection(
        locked=bool(xf.protection.cell_locked),
        hidden=bool(xf.protection.formula_hidden),
    )


def copy_xlrd_sheet_layout(book: Any, source: Any, sheet: Worksheet) -> None:
    default_width = getattr(source, "defcolwidth", None) or getattr(source, "standardwidth", None)
    if default_width:
        sheet.sheet_format.defaultColWidth = default_width / 256.0

    if hasattr(source, "colinfo_map"):
        for colx, info in source.colinfo_map.items():
            letter = sheet.cell(1, colx + 1).column_letter
            if getattr(info, "width", None):
                sheet.column_dimensions[letter].width = max(info.width / 256.0, 1)
            sheet.column_dimensions[letter].hidden = bool(getattr(info, "hidden", 0))
    if hasattr(source, "rowinfo_map"):
        for rowx, info in source.rowinfo_map.items():
            if getattr(info, "height", None):
                sheet.row_dimensions[rowx + 1].height = info.height / 20.0
            sheet.row_dimensions[rowx + 1].hidden = bool(getattr(info, "hidden", 0))
    for merged in getattr(source, "merged_cells", []):
        rlo, rhi, clo, chi = merged
        sheet.merge_cells(
            start_row=rlo + 1,
            start_column=clo + 1,
            end_row=rhi,
            end_column=chi,
        )
    visibility = getattr(source, "visibility", 0)
    sheet.sheet_state = "hidden" if visibility else "visible"
    sheet.page_setup.orientation = "landscape" if getattr(source, "portrait", 1) == 0 else "portrait"
    if getattr(source, "header_str", None):
        sheet.oddHeader.left.text = str(source.header_str)
    if getattr(source, "footer_str", None):
        sheet.oddFooter.left.text = str(source.footer_str)


def default_font_from_xlrd(book: Any) -> tuple[str, float]:
    fonts = getattr(book, "font_list", [])
    if not fonts:
        return "Arial", 10
    font = fonts[0]
    size = (font.height / 20.0) if getattr(font, "height", None) else 10
    return _font_name(font), size or 10


def _font_name(font: Any) -> str:
    raw = getattr(font, "name", None) or ""
    if isinstance(raw, bytes):
        raw = raw.decode("latin-1", errors="ignore")
    name = str(raw).replace("\x00", "").strip()
    return name or "Arial"


def _side(book: Any, line_style: int, colour_index: int) -> Side | None:
    style = BORDER_STYLES.get(line_style)
    if not style:
        return None
    color = _xlrd_color(book, colour_index)
    return Side(style=style, color=color) if color else Side(style=style)


def _xlrd_color(book: Any, colour_index: int) -> Color | str | None:
    if colour_index in (64, 65, 32767):
        return None
    rgb = getattr(book, "colour_map", {}).get(colour_index)
    if not rgb or rgb[0] is None:
        return None
    return f"{int(rgb[0]):02X}{int(rgb[1]):02X}{int(rgb[2]):02X}"
