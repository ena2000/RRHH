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
            "TERMOEK TERMOENCOGIBLES Y EMPAQUES S.A. · RRHH · Reglas actuales del sistema",
            s["subtitle"],
        )
    )
    story.append(HRFlowable(width="100%", thickness=1.2, color=TEAL, spaceAfter=8))

    story.append(Paragraph("1. Qué se hace (resumen)", s["h1"]))
    story.append(
        Paragraph(
            "Se toma el <b>Excel original del rol</b>. Quedan fijos el <b>SUELDO</b> y el "
            "<b>Total Ingresos</b>. Según el caso se agrega <b>BONIFICACIÓN</b> ($350 o $250). "
            "Todo el dinero de horas extra (HORAS EXTRA sin %, 25%, 50% y 100%) pasa "
            "<b>solo al 50%</b>, recalculando las horas. "
            "Si el original trae <b>FONDOS RESERVA</b>, se recalcula; si no, <b>no se inventa</b>. "
            "Luego se ajusta la <b>asistencia</b> para cuadrar con ese rol.",
            s["body"],
        )
    )
    story.append(
        Paragraph(
            "<b>3 casos:</b> (1) bono <b>$350</b> · (2) bono <b>$250</b> · "
            "(3) <b>sin bonificación ni horas extra</b>.",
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
                    Paragraph("Bono $350. Extras solo al 50%. Total igual.", s["cell"]),
                ],
                [
                    Paragraph("<b>2 · $250</b>", s["cell_b"]),
                    Paragraph(
                        "Cualquier otro con <b>más de 48 h</b> extra originales",
                        s["cell"],
                    ),
                    Paragraph("Bono $250. Extras solo al 50%. Total igual.", s["cell"]),
                ],
                [
                    Paragraph("<b>3 · Sin nada</b>", s["cell_b"]),
                    Paragraph("No es de los 4 y <b>no tiene horas extra</b>", s["cell"]),
                    Paragraph(
                        "Rol casi igual. Asistencia: 8 h ~08:30–17:10.",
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
            "<b>Nota:</b> si no es de los 4, tiene extras pero <b>&lt; 48 h</b>: "
            "sin bono nuevo; extras igual solo al 50% (ej. Panta). "
            "Líneas en $0 o 0 h se eliminan.",
            s["note"],
        )
    )

    story.append(Paragraph("3. Fórmulas", s["h1"]))
    story.append(Paragraph("Costo hora base = SUELDO ÷ 240", s["formula"]))
    story.append(Paragraph("Tarifa 50%      = costo hora × 1,50", s["formula"]))
    story.append(Paragraph("Horas al 50%    = Monto extras ÷ Tarifa 50%", s["formula"]))
    story.append(
        Paragraph(
            "FONDOS RESERVA = (SUELDO + BONIFICACIONES + HORAS EXTRA) × 0.0833<br/>"
            "Solo si el rol original ya traía FONDOS RESERVA. Si no aparece, no se agrega.",
            s["formula"],
        )
    )
    story.append(
        Paragraph(
            "Con bono, el dinero que queda es Total − Bono − Sueldo (fondos/extras). "
            "Como el bono sale de las extras, sueldo+bono+HE ≈ la base anterior → "
            "el fondo queda <b>casi igual</b> (± centavos por redondeo a 2 decimales). "
            "El Total Ingresos no cambia.",
            s["body"],
        )
    )

    story.append(Paragraph("4. Caso 1 · Bono $350 — Alexis Guaranda", s["h1"]))
    story.append(
        Paragraph(
            "Uno de los 4 → siempre <b>$350</b>. Sin fondos en el original → no se inventan.",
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
                    Paragraph("HORAS EXTRA (sin %)", s["cell"]),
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
    story.append(Spacer(1, 2 * mm))
    story.append(
        Paragraph(
            "Queda = 980,65 − 350 − 492,02 = <b>$138,63</b> al 50% → ≈ <b>45,08 h</b>",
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

    story.append(Paragraph("5. Caso 2 · Bono $250 — &gt; 48 h (ej. Muñoz)", s["h1"]))
    story.append(
        Paragraph(
            "No es de los 4, supera <b>48 h</b> → <b>$250</b>. Sin fondos en original → no se agregan.",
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
    story.append(Spacer(1, 2 * mm))
    story.append(
        Paragraph(
            "98,50 h &gt; 48 → bono $250. Queda = 866,67 − 250 − 500 = <b>$116,67</b> → <b>37,33 h</b> al 50%",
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

    story.append(Paragraph("6. Cuando el original sí trae FONDOS RESERVA", s["h1"]))
    story.append(
        Paragraph(
            "Ejemplo con bono $250: el fondo se recalcula con × <b>0.0833</b> y suele "
            "quedar casi igual al original (el bono se toma de las extras).",
            s["body"],
        )
    )
    story.append(
        table(
            [
                th_cells(s, "Concepto", "Original", "Ajustado"),
                [
                    Paragraph("SUELDO", s["cell"]),
                    Paragraph("$482,00", s["cell"]),
                    Paragraph("$482,00", s["cell"]),
                ],
                [
                    Paragraph("FONDOS RESERVA", s["cell"]),
                    Paragraph("$72,61", s["cell"]),
                    Paragraph("~$72,61 (× 0.0833)", s["cell"]),
                ],
                [
                    Paragraph("HORAS EXTRA", s["cell"]),
                    Paragraph("50% + 100%", s["cell"]),
                    Paragraph("solo 50%", s["cell"]),
                ],
                [
                    Paragraph("BONIFICACIONES", s["cell"]),
                    Paragraph("—", s["cell"]),
                    Paragraph("<b>$250,00</b>", s["cell_b"]),
                ],
                [
                    Paragraph("<b>Total Ingresos</b>", s["cell_b"]),
                    Paragraph("<b>$944,23</b>", s["cell_b"]),
                    Paragraph("<b>$944,23</b> (igual)", s["cell_b"]),
                ],
            ],
            [5.5 * cm, 5.5 * cm, 6 * cm],
        )
    )

    story.append(Paragraph("7. Caso 3 · Sin bonificación ni horas extra", s["h1"]))
    story.append(
        Paragraph(
            "Sin HE → sin bono nuevo. Rol igual. Asistencia: <b>8 h</b>, entrada ~08:30, "
            "salida ~17:10, comida <b>12:00–14:00</b>. Sin fin de semana ni feriado.",
            s["body"],
        )
    )

    story.append(Paragraph("8. Variante: sin bono, con extras &lt; 48 h — Panta", s["h1"]))
    story.append(
        Paragraph(
            "34,37 h &lt; 48 → sin bono. $121,21 solo al 50% → <b>40,24 h</b>. "
            "Total $603,21 igual. Sin fondos en original → no se agregan.",
            s["body"],
        )
    )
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

    story.append(Paragraph("9. Ajuste de asistencia", s["h1"]))
    for item in [
        "Extras del rol (solo 50%) en días <b>laborables</b> ~06:00–19:00.",
        "<b>Sin</b> sábado, domingo ni feriados oficiales.",
        "<b>Feriados extra:</b> en la app (ej. 15/08/2026, 16/08/2026) se quitan del reporte "
        "y las HE se reparten en los demás días.",
        "Comida solo entre <b>12:00 y 14:00</b> (25 / 30 / 35 min), aunque la entrada sea a las 10:00.",
        "Sin HE: jornada 8 h ~08:30–17:10; Turno noche = No.",
        "Eventos: Entrada → Salida comida → Entrada → Salida (cuadra con Sesiones).",
    ]:
        story.append(Paragraph(f"• {item}", s["bullet"]))
        story.append(Spacer(1, 1.5 * mm))

    story.append(Paragraph("10. Cómo usarlo", s["h1"]))
    for i, step in enumerate(
        [
            "Subir los Excel de roles (originales).",
            "Subir el PDF de asistencia; opcional: feriados extra.",
            "Procesar → roles ajustados + asistencia modificada.",
            "Revisar columna <b>Ajustado</b> y descargar ZIP / Excel.",
            "Si no ves cambios: Ctrl+F5 y volver a procesar.",
            "Misma Wi‑Fi: http://IP-DE-ESTE-PC:43126 (servidor --host 0.0.0.0).",
        ],
        1,
    ):
        story.append(Paragraph(f"<b>{i}.</b> {step}", s["bullet"]))
        story.append(Spacer(1, 1.5 * mm))

    story.append(Spacer(1, 8 * mm))
    story.append(HRFlowable(width="100%", thickness=0.6, color=LINE, spaceAfter=6))
    story.append(
        Paragraph(
            "Documento interno RRHH · $350 / $250 / sin HE · Fondos ×0.0833 "
            "(solo si ya existían) · Comida 12:00–14:00 · Feriados extra.",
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
