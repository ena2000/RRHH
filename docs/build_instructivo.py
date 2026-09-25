"""Genera el PDF instructivo del ajuste de roles y asistencia."""

from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm, mm
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

OUT = Path(__file__).with_name("Instructivo_ajuste_roles_asistencia.pdf")

NAVY = colors.HexColor("#1B3A4B")
TEAL = colors.HexColor("#0D7377")
LIGHT = colors.HexColor("#F4F7F8")
LINE = colors.HexColor("#D0D7DE")
MUTED = colors.HexColor("#4A5568")


def styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "T",
            parent=base["Title"],
            fontName="Helvetica-Bold",
            fontSize=18,
            textColor=NAVY,
            alignment=TA_CENTER,
            spaceAfter=6,
            leading=22,
        ),
        "subtitle": ParagraphStyle(
            "S",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=10,
            textColor=MUTED,
            alignment=TA_CENTER,
            spaceAfter=14,
            leading=13,
        ),
        "h1": ParagraphStyle(
            "H1",
            parent=base["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=12,
            textColor=TEAL,
            spaceBefore=12,
            spaceAfter=6,
            leading=15,
        ),
        "body": ParagraphStyle(
            "B",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9.5,
            textColor=colors.HexColor("#1A202C"),
            alignment=TA_JUSTIFY,
            leading=13,
            spaceAfter=5,
        ),
        "bullet": ParagraphStyle(
            "Bu",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9.5,
            textColor=colors.HexColor("#1A202C"),
            leading=12,
            leftIndent=4,
        ),
        "formula": ParagraphStyle(
            "F",
            parent=base["Normal"],
            fontName="Courier",
            fontSize=9,
            textColor=NAVY,
            backColor=LIGHT,
            leading=12,
            leftIndent=8,
            rightIndent=8,
            spaceBefore=4,
            spaceAfter=6,
            borderPadding=6,
        ),
        "note": ParagraphStyle(
            "N",
            parent=base["Normal"],
            fontName="Helvetica-Oblique",
            fontSize=9,
            textColor=MUTED,
            alignment=TA_LEFT,
            leading=12,
            spaceBefore=4,
            spaceAfter=6,
        ),
        "footer": ParagraphStyle(
            "Ft",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8,
            textColor=MUTED,
            alignment=TA_CENTER,
        ),
        "cell": ParagraphStyle(
            "C",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8.5,
            textColor=colors.HexColor("#1A202C"),
            leading=11,
        ),
        "cell_b": ParagraphStyle(
            "CB",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8.5,
            textColor=colors.HexColor("#1A202C"),
            leading=11,
        ),
        "th": ParagraphStyle(
            "TH",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=9,
            textColor=colors.white,
            alignment=TA_CENTER,
            leading=12,
        ),
        "caption": ParagraphStyle(
            "Cap",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=10,
            textColor=NAVY,
            spaceBefore=6,
            spaceAfter=4,
            leading=13,
        ),
    }


def th_cells(s, *labels):
    """Encabezados de tabla en blanco sobre fondo navy (legibles)."""
    return [Paragraph(label, s["th"]) for label in labels]


def table(data, col_widths):
    t = Table(data, colWidths=col_widths, hAlign="LEFT")
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("BACKGROUND", (0, 1), (-1, -1), colors.white),
                ("TEXTCOLOR", (0, 1), (-1, -1), colors.HexColor("#1A202C")),
                ("ALIGN", (0, 0), (-1, 0), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("BOX", (0, 0), (-1, -1), 1.0, NAVY),
                ("LINEBELOW", (0, 0), (-1, 0), 1.2, TEAL),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, LINE),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                ("TOPPADDING", (0, 0), (-1, 0), 7),
                ("BOTTOMPADDING", (0, 0), (-1, 0), 7),
                ("TOPPADDING", (0, 1), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 1), (-1, -1), 5),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
            ]
        )
    )
    return t


def build():
    s = styles()
    story = []

    story.append(Paragraph("Instructivo: ajuste de roles y asistencia", s["title"]))
    story.append(
        Paragraph(
            "TERMOEK TERMOENCOGIBLES Y EMPAQUES S.A. · RRHH · Cómo se modifican "
            "las horas extra y la asistencia",
            s["subtitle"],
        )
    )
    story.append(HRFlowable(width="100%", thickness=1.2, color=TEAL, spaceAfter=8))

    story.append(Paragraph("1. Qué se hace (resumen)", s["h1"]))
    story.append(
        Paragraph(
            "Se toma el <b>Excel original del rol</b> de cada operario. Se deja fijo el "
            "<b>SUELDO</b> y el <b>Total Ingresos</b>. Según el caso se agrega una "
            "<b>BONIFICACIÓN</b>. Todo el dinero de horas extra (línea HORAS EXTRA sin %, "
            "25%, 50% y 100%) se concentra <b>solo al 50%</b>, recalculando las horas "
            "para que el monto en dólares no cambie. Luego se ajusta el "
            "<b>PDF de asistencia</b> para que las marcaciones cuadren con ese rol.",
            s["body"],
        )
    )
    story.append(
        Paragraph(
            "<b>Hay 3 casos de uso:</b> (1) bono <b>$350</b>, (2) bono <b>$250</b>, "
            "(3) <b>sin bonificación ni horas extra</b>. "
            "Siempre: sueldo fijo y Total Ingresos fijo.",
            s["note"],
        )
    )

    story.append(Paragraph("2. Los 3 casos de uso", s["h1"]))
    story.append(
        table(
            [
                th_cells(s, "Caso", "Cuándo", "Qué pasa en el rol"),
                [
                    Paragraph("<b>1 · $350</b>", s["cell_b"]),
                    Paragraph(
                        "Carlos Baque, Guido Baque, Héctor Baque o Alexis Guaranda",
                        s["cell"],
                    ),
                    Paragraph(
                        "Bono $350. Extras (si hay) solo al 50%. Total igual.",
                        s["cell"],
                    ),
                ],
                [
                    Paragraph("<b>2 · $250</b>", s["cell_b"]),
                    Paragraph(
                        "Cualquier otro con <b>más de 48 h</b> extra originales",
                        s["cell"],
                    ),
                    Paragraph(
                        "Bono $250. Extras solo al 50%. Total igual.",
                        s["cell"],
                    ),
                ],
                [
                    Paragraph("<b>3 · Sin nada</b>", s["cell_b"]),
                    Paragraph(
                        "No es de los 4, y <b>no tiene horas extra</b> (ni bono nuevo)",
                        s["cell"],
                    ),
                    Paragraph(
                        "Rol casi igual (sueldo / total). "
                        "Asistencia: jornada normal 8 h ~08:30–17:10.",
                        s["cell"],
                    ),
                ],
            ],
            [3.2 * cm, 6.5 * cm, 7.3 * cm],
        )
    )
    story.append(Spacer(1, 3 * mm))
    story.append(
        Paragraph(
            "<b>Nota:</b> si no es de los 4, tiene extras pero <b>no llega a 48 h</b>: "
            "tampoco hay bono nuevo; el dinero de extras igual pasa solo al 50% "
            "(ejemplo Panta más abajo). Las líneas en $0 o 0 h se eliminan.",
            s["note"],
        )
    )

    story.append(Paragraph("3. Fórmulas de tarifa", s["h1"]))
    story.append(Paragraph("Costo hora base = SUELDO ÷ 240", s["formula"]))
    story.append(Paragraph("Tarifa 50%      = costo hora × 1,50", s["formula"]))
    story.append(
        Paragraph(
            "Ejemplo con sueldo <b>$482</b>: costo hora = 482 ÷ 240 = <b>$2,0083/h</b>; "
            "tarifa 50% = 2,0083 × 1,50 = <b>$3,0125/h</b>.",
            s["body"],
        )
    )

    story.append(Paragraph("4. Cómo se recalculan las horas al 50% (casos 1 y 2, o extras sin bono)", s["h1"]))
    story.append(
        Paragraph(
            "Monto extras = suma de montos de extras originales<br/>"
            "(HORAS EXTRA sin % + 25% + 50% + 100%)",
            s["formula"],
        )
    )
    story.append(Paragraph("Horas al 50% = Monto extras ÷ Tarifa 50%", s["formula"]))
    story.append(
        Paragraph(
            "Si hay bono: el presupuesto que queda es "
            "<b>Total Ingresos − Bono − Sueldo</b> (fondos/extras). "
            "Ese dinero de extras también termina solo al 50%.",
            s["body"],
        )
    )
    story.append(
        Paragraph(
            "Por qué pueden subir las horas: el mismo dinero, pagado solo al 50% "
            "(más barato por hora que el 100%), necesita más horas para no cambiar el total.",
            s["note"],
        )
    )

    # —— CASO 1 ——
    story.append(Paragraph("5. Caso 1 · Bono $350 — Alexis Guaranda", s["h1"]))
    story.append(
        Paragraph(
            "Es uno de los 4 de prueba → siempre <b>$350</b> en BONIFICACIONES. "
            "Sueldo y Total Ingresos fijos. La línea <b>HORAS EXTRA</b> (sin %, el 25%) "
            "y el 100% pasan al 50%.",
            s["body"],
        )
    )
    story.append(Paragraph("Original (resumen)", s["caption"]))
    story.append(
        table(
            [
                th_cells(s, "Concepto", "Horas", "Valor"),
                [Paragraph("SUELDO", s["cell"]), Paragraph("—", s["cell"]), Paragraph("$492,02", s["cell"])],
                [
                    Paragraph("HORAS EXTRA (sin %, = 25%)", s["cell"]),
                    Paragraph("—", s["cell"]),
                    Paragraph("$49,92", s["cell"]),
                ],
                [
                    Paragraph("HORAS EXTRA 50%", s["cell"]),
                    Paragraph("36,00", s["cell"]),
                    Paragraph("$110,70", s["cell"]),
                ],
                [
                    Paragraph("HORAS EXTRA 100%", s["cell"]),
                    Paragraph("80,00", s["cell"]),
                    Paragraph("$328,01", s["cell"]),
                ],
                [
                    Paragraph("<b>Total Ingresos</b>", s["cell_b"]),
                    Paragraph("", s["cell"]),
                    Paragraph("<b>$980,65</b>", s["cell_b"]),
                ],
            ],
            [8 * cm, 3.5 * cm, 4.5 * cm],
        )
    )
    story.append(Spacer(1, 3 * mm))
    story.append(Paragraph("Presupuesto tras el bono:", s["body"]))
    story.append(
        Paragraph(
            "Queda para extras = Total − Bono − Sueldo<br/>"
            "                 = 980,65 − 350 − 492,02 = <b>$138,63</b>",
            s["formula"],
        )
    )
    story.append(
        Paragraph(
            "Tarifa 50% = 492,02 ÷ 240 × 1,50 ≈ $3,0751/h<br/>"
            "Horas 50%  = 138,63 ÷ 3,0751 ≈ <b>45,08 h</b>",
            s["formula"],
        )
    )
    story.append(Paragraph("Ajustado", s["caption"]))
    story.append(
        table(
            [
                th_cells(s, "Concepto", "Horas", "Valor"),
                [Paragraph("SUELDO", s["cell"]), Paragraph("—", s["cell"]), Paragraph("$492,02", s["cell"])],
                [
                    Paragraph("HORAS EXTRA 50%", s["cell"]),
                    Paragraph("<b>45,08</b>", s["cell_b"]),
                    Paragraph("<b>$138,63</b>", s["cell_b"]),
                ],
                [
                    Paragraph("BONIFICACIONES", s["cell"]),
                    Paragraph("—", s["cell"]),
                    Paragraph("<b>$350,00</b>", s["cell_b"]),
                ],
                [
                    Paragraph("<b>Total Ingresos</b>", s["cell_b"]),
                    Paragraph("", s["cell"]),
                    Paragraph("<b>$980,65</b> (igual)", s["cell_b"]),
                ],
            ],
            [8 * cm, 3.5 * cm, 4.5 * cm],
        )
    )
    story.append(
        Paragraph(
            "HORAS EXTRA sin % y el 100% quedan en $0 y se quitan del rol. "
            "La asistencia se arma para coincidir con esas <b>45,08 h</b> al 50%.",
            s["note"],
        )
    )

    # —— CASO 2 ——
    story.append(Paragraph("6. Caso 2 · Bono $250 — operario &gt; 48 h (ej. Muñoz)", s["h1"]))
    story.append(
        Paragraph(
            "No es de los 4, pero supera <b>48 h</b> extra → <b>$250</b> en BONIFICACIONES. "
            "Misma lógica: sueldo y total fijos; extras solo al 50%.",
            s["body"],
        )
    )
    story.append(Paragraph("Original (resumen)", s["caption"]))
    story.append(
        table(
            [
                th_cells(s, "Concepto", "Horas", "Valor"),
                [Paragraph("SUELDO", s["cell"]), Paragraph("—", s["cell"]), Paragraph("$500,00", s["cell"])],
                [
                    Paragraph("HORAS EXTRA (sin %)", s["cell"]),
                    Paragraph("—", s["cell"]),
                    Paragraph("$12,50", s["cell"]),
                ],
                [
                    Paragraph("HORAS EXTRA 50%", s["cell"]),
                    Paragraph("54,00", s["cell"]),
                    Paragraph("$168,75", s["cell"]),
                ],
                [
                    Paragraph("HORAS EXTRA 100%", s["cell"]),
                    Paragraph("44,50", s["cell"]),
                    Paragraph("$185,42", s["cell"]),
                ],
                [
                    Paragraph("<b>Total Ingresos</b>", s["cell_b"]),
                    Paragraph("", s["cell"]),
                    Paragraph("<b>$866,67</b>", s["cell_b"]),
                ],
            ],
            [8 * cm, 3.5 * cm, 4.5 * cm],
        )
    )
    story.append(Spacer(1, 3 * mm))
    story.append(
        Paragraph(
            "Horas extra originales: 54 + 44,50 = <b>98,50 h</b> (&gt; 48 → bono $250).",
            s["body"],
        )
    )
    story.append(
        Paragraph(
            "Queda para extras = Total − Bono − Sueldo<br/>"
            "                 = 866,67 − 250 − 500 = <b>$116,67</b>",
            s["formula"],
        )
    )
    story.append(
        Paragraph(
            "Tarifa 50% = 500 ÷ 240 × 1,50 = $3,125/h<br/>"
            "Horas 50%  = 116,67 ÷ 3,125 = <b>37,33 h</b>",
            s["formula"],
        )
    )
    story.append(Paragraph("Ajustado", s["caption"]))
    story.append(
        table(
            [
                th_cells(s, "Concepto", "Horas", "Valor"),
                [Paragraph("SUELDO", s["cell"]), Paragraph("—", s["cell"]), Paragraph("$500,00", s["cell"])],
                [
                    Paragraph("HORAS EXTRA 50%", s["cell"]),
                    Paragraph("<b>37,33</b>", s["cell_b"]),
                    Paragraph("<b>$116,67</b>", s["cell_b"]),
                ],
                [
                    Paragraph("BONIFICACIONES", s["cell"]),
                    Paragraph("—", s["cell"]),
                    Paragraph("<b>$250,00</b>", s["cell_b"]),
                ],
                [
                    Paragraph("<b>Total Ingresos</b>", s["cell_b"]),
                    Paragraph("", s["cell"]),
                    Paragraph("<b>$866,67</b> (igual)", s["cell_b"]),
                ],
            ],
            [8 * cm, 3.5 * cm, 4.5 * cm],
        )
    )
    story.append(
        Paragraph(
            "HORAS EXTRA sin % y el 100% quedan en $0 y se quitan del Excel ajustado. "
            "La asistencia se arma para coincidir con esas <b>37,33 h</b> al 50%.",
            s["note"],
        )
    )

    # —— CASO 3 ——
    story.append(Paragraph("7. Caso 3 · Sin bonificación ni horas extra", s["h1"]))
    story.append(
        Paragraph(
            "Operario que <b>no</b> es de los 4, <b>no</b> tiene líneas de horas extra "
            "y por tanto <b>no</b> recibe bono nuevo. El rol de ingresos queda esencialmente "
            "igual (sueldo + lo que ya tuviera, sin HE).",
            s["body"],
        )
    )
    story.append(Paragraph("Original = Ajustado", s["caption"]))
    story.append(
        table(
            [
                th_cells(s, "Concepto", "Valor"),
                [Paragraph("SUELDO", s["cell"]), Paragraph("$480,00", s["cell"])],
                [
                    Paragraph("<b>Total Ingresos</b>", s["cell_b"]),
                    Paragraph("<b>$480,00</b>", s["cell_b"]),
                ],
            ],
            [10 * cm, 6 * cm],
        )
    )
    story.append(Spacer(1, 2 * mm))
    story.append(
        Paragraph(
            "<b>En asistencia:</b> como no hay extras que cuadrar, se deja jornada normal "
            "<b>8 h</b> en días laborables: entrada ~<b>08:30</b> (07:50 / 08:05 / 08:15), "
            "salida ~<b>17:04–17:14</b>, con comida en Eventos. "
            "Sin sábado, domingo ni feriado. <b>Turno noche = No</b> "
            "(se corrigen marcaciones incompletas o “noche” por olvido de marca).",
            s["body"],
        )
    )
    story.append(
        Paragraph(
            "Ejemplos típicos en el PDF: personas que aparecen con turnos noche y 25% "
            "pero no ganan HE en el rol → se normalizan a estas 8 h de oficina.",
            s["note"],
        )
    )

    # —— Variante sin bono pero con extras ——
    story.append(Paragraph("8. Variante: sin bono, pero sí tiene extras (&lt; 48 h) — Panta", s["h1"]))
    story.append(
        Paragraph(
            "No es Caso 3 (porque sí hay HE). No llega a 48 h → <b>sin bono</b>, "
            "pero el dinero de extras igual pasa <b>solo al 50%</b>.",
            s["body"],
        )
    )
    story.append(Paragraph("Original", s["caption"]))
    story.append(
        table(
            [
                th_cells(s, "Concepto", "Horas", "Valor"),
                [Paragraph("SUELDO", s["cell"]), Paragraph("—", s["cell"]), Paragraph("$482,00", s["cell"])],
                [
                    Paragraph("HORAS EXTRA 50%", s["cell"]),
                    Paragraph("16,77", s["cell"]),
                    Paragraph("$50,52", s["cell"]),
                ],
                [
                    Paragraph("HORAS EXTRA 100%", s["cell"]),
                    Paragraph("17,60", s["cell"]),
                    Paragraph("$70,69", s["cell"]),
                ],
                [
                    Paragraph("<b>Total Ingresos</b>", s["cell_b"]),
                    Paragraph("", s["cell"]),
                    Paragraph("<b>$603,21</b>", s["cell_b"]),
                ],
            ],
            [8 * cm, 3.5 * cm, 4.5 * cm],
        )
    )
    story.append(Spacer(1, 3 * mm))
    story.append(
        Paragraph(
            "Extras: 16,77 + 17,60 = <b>34,37 h</b> (&lt; 48 → sin bono).",
            s["body"],
        )
    )
    story.append(Paragraph("Monto extras = 50,52 + 70,69 = $121,21", s["formula"]))
    story.append(Paragraph("Tarifa 50%   = 482 ÷ 240 × 1,50 = $3,0125/h", s["formula"]))
    story.append(Paragraph("Horas 50%    = 121,21 ÷ 3,0125 ≈ 40,24 h", s["formula"]))
    story.append(Paragraph("Ajustado", s["caption"]))
    story.append(
        table(
            [
                th_cells(s, "Concepto", "Horas", "Valor"),
                [Paragraph("SUELDO", s["cell"]), Paragraph("—", s["cell"]), Paragraph("$482,00", s["cell"])],
                [
                    Paragraph("HORAS EXTRA 50%", s["cell"]),
                    Paragraph("<b>40,24</b>", s["cell_b"]),
                    Paragraph("<b>$121,21</b>", s["cell_b"]),
                ],
                [
                    Paragraph("<b>Total Ingresos</b>", s["cell_b"]),
                    Paragraph("", s["cell"]),
                    Paragraph("<b>$603,21</b> (igual)", s["cell_b"]),
                ],
            ],
            [8 * cm, 3.5 * cm, 4.5 * cm],
        )
    )
    story.append(
        Paragraph(
            "Sin línea BONIFICACIONES. El 100% se elimina ($0).",
            s["note"],
        )
    )

    story.append(Paragraph("9. Ajuste de asistencia (todos los casos)", s["h1"]))
    bullets = [
        "Con extras del rol (casos 1, 2 o variante Panta): repartir solo el <b>50%</b> en laborables ~06:00–19:00.",
        "<b>Sin</b> jornada en sábado, domingo ni feriados.",
        "Entrada variable + comida ~20–30 min en Eventos (±2–5 min).",
        "Caso 3 (sin HE): jornada <b>8 h</b> ~08:30–17:10, sin extras, Turno noche = No.",
        "Sesiones y Eventos deben coincidir.",
    ]
    for item in bullets:
        story.append(Paragraph(f"• {item}", s["bullet"]))
        story.append(Spacer(1, 1.5 * mm))

    story.append(Paragraph("10. Cómo usarlo en la aplicación", s["h1"]))
    steps = [
        "Abrir la app RRHH y subir los Excel de roles (originales).",
        "Subir el PDF de asistencia del periodo.",
        "Procesar: se generan roles ajustados + asistencia modificada.",
        "Revisar columna <b>Ajustado</b> (no el Original) y descargar el ZIP / Excel.",
        "Si no ves cambios: Ctrl+F5 y volver a procesar.",
    ]
    for i, step in enumerate(steps, 1):
        story.append(Paragraph(f"<b>{i}.</b> {step}", s["bullet"]))
        story.append(Spacer(1, 1.5 * mm))

    story.append(Spacer(1, 8 * mm))
    story.append(HRFlowable(width="100%", thickness=0.6, color=LINE, spaceAfter=6))
    story.append(
        Paragraph(
            "Documento interno RRHH · 3 casos: $350 · $250 · sin bonificación ni horas extra.",
            s["footer"],
        )
    )

    doc = SimpleDocTemplate(
        str(OUT),
        pagesize=A4,
        leftMargin=1.8 * cm,
        rightMargin=1.8 * cm,
        topMargin=1.6 * cm,
        bottomMargin=1.6 * cm,
        title="Instructivo ajuste roles y asistencia",
        author="RRHH TERMOEK",
    )
    doc.build(story)
    return OUT


if __name__ == "__main__":
    path = build()
    print(path)
