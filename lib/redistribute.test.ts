import { describe, expect, it } from "vitest"
import { parseEmployeeFromFilename } from "@/lib/filename"
import { parseIncomeGrid, parseOvertimeDetail } from "@/lib/parse-rol"
import {
  DEFAULT_OVERTIME_CAP,
  incomeSumExcludingTotal,
  redistributeOvertime,
} from "@/lib/redistribute"
import type { IncomeLine } from "@/lib/types"

function baqueLines(): IncomeLine[] {
  return [
    { concept: "SUELDO", amount: 492.02, kind: "sueldo" },
    { concept: "HORAS EXTRA", amount: 37.44, kind: "horas_extra" },
    { concept: "FONDOS RESERVA", amount: 75.74, kind: "fondos_reserva" },
    {
      concept: "HORAS EXTRA (33.50 hrs. al 50%)",
      amount: 103.02,
      kind: "horas_extra_detalle",
      hours: 33.5,
      percent: 50,
      hoursSeparator: ".",
      conceptCell: { r: 7, c: 0 },
      amountCell: { r: 7, c: 1 },
    },
    {
      concept: "HORAS EXTRA (67.50 hrs. al 100%)",
      amount: 276.76,
      kind: "horas_extra_detalle",
      hours: 67.5,
      percent: 100,
      hoursSeparator: ".",
      conceptCell: { r: 8, c: 0 },
      amountCell: { r: 8, c: 1 },
    },
    { concept: "Total Ingresos", amount: 984.98, kind: "total" },
  ]
}

describe("redistributeOvertime", () => {
  it("splits BAQUE overtime over 48h into hours extra + BONIFICACIONES without changing the total", () => {
    const result = redistributeOvertime(baqueLines(), DEFAULT_OVERTIME_CAP)

    expect(result.meta.changed).toBe(true)
    expect(result.meta.originalHours).toBe(101)
    expect(result.meta.adjustedHours).toBe(48)
    expect(result.meta.originalOvertimeAmount).toBe(379.78)

    const adjusted50 = result.adjustedLines.find((line) => line.percent === 50)
    const adjusted100 = result.adjustedLines.find((line) => line.percent === 100)
    const bonus = result.adjustedLines.find((line) => line.kind === "bonificaciones")
    const total = result.adjustedLines.find((line) => line.kind === "total")
    const unlabeled = result.adjustedLines.find((line) => line.kind === "horas_extra")

    expect(adjusted50?.hours).toBe(33.5)
    expect(adjusted50?.amount).toBe(103.02)
    expect(adjusted50?.concept).toBe("HORAS EXTRA (33.50 hrs. al 50%)")

    expect(adjusted100?.hours).toBe(14.5)
    expect(adjusted100?.amount).toBe(59.45)
    expect(adjusted100?.concept).toBe("HORAS EXTRA (14.50 hrs. al 100%)")

    expect(bonus?.amount).toBe(217.31)
    expect(bonus?.concept).toBe("BONIFICACIONES")
    expect(unlabeled?.amount).toBe(37.44)
    expect(total?.amount).toBe(984.98)

    const bonusIndex = result.adjustedLines.findIndex((line) => line.kind === "bonificaciones")
    const lastOvertimeIndex = result.adjustedLines.findIndex((line) => line.percent === 100)
    expect(bonusIndex).toBe(lastOvertimeIndex + 1)

    expect(result.meta.bonusAmount + result.meta.adjustedOvertimeAmount).toBe(379.78)
    expect(incomeSumExcludingTotal(result.adjustedLines)).toBe(984.98)
  })

  it("does not change a rol whose overtime hours are within the cap", () => {
    const lines: IncomeLine[] = [
      { concept: "SUELDO", amount: 500, kind: "sueldo" },
      {
        concept: "HORAS EXTRA (10.00 hrs. al 50%)",
        amount: 30,
        kind: "horas_extra_detalle",
        hours: 10,
        percent: 50,
      },
      {
        concept: "HORAS EXTRA (20.00 hrs. al 100%)",
        amount: 80,
        kind: "horas_extra_detalle",
        hours: 20,
        percent: 100,
      },
      { concept: "Total Ingresos", amount: 610, kind: "total" },
    ]

    const result = redistributeOvertime(lines, 48)
    expect(result.meta.changed).toBe(false)
    expect(result.adjustedLines).toEqual(lines)
  })

  it("drops a 100% line entirely when 50% hours already fill the cap", () => {
    const lines: IncomeLine[] = [
      { concept: "SUELDO", amount: 400, kind: "sueldo" },
      {
        concept: "HORAS EXTRA (50.00 hrs. al 50%)",
        amount: 150,
        kind: "horas_extra_detalle",
        hours: 50,
        percent: 50,
        conceptCell: { r: 4, c: 0 },
      },
      {
        concept: "HORAS EXTRA (12.00 hrs. al 100%)",
        amount: 48,
        kind: "horas_extra_detalle",
        hours: 12,
        percent: 100,
        conceptCell: { r: 5, c: 0 },
      },
      { concept: "Total Ingresos", amount: 598, kind: "total" },
    ]

    const result = redistributeOvertime(lines, 48)
    expect(result.adjustedLines.some((line) => line.percent === 100)).toBe(false)
    expect(result.adjustedLines.find((line) => line.percent === 50)?.hours).toBe(48)
    expect(result.meta.bonusAmount).toBeGreaterThan(0)
    expect(incomeSumExcludingTotal(result.adjustedLines)).toBe(598)
  })

  it("adds overflow to an existing BONIFICACIONES line", () => {
    const lines: IncomeLine[] = [
      { concept: "SUELDO", amount: 400, kind: "sueldo" },
      {
        concept: "HORAS EXTRA (60.00 hrs. al 100%)",
        amount: 240,
        kind: "horas_extra_detalle",
        hours: 60,
        percent: 100,
      },
      { concept: "BONIFICACIONES", amount: 10, kind: "bonificaciones" },
      { concept: "Total Ingresos", amount: 650, kind: "total" },
    ]

    const result = redistributeOvertime(lines, 48)
    const bonuses = result.adjustedLines.filter((line) => line.kind === "bonificaciones")
    expect(bonuses).toHaveLength(1)
    expect(bonuses[0]?.amount).toBe(58)
    expect(incomeSumExcludingTotal(result.adjustedLines)).toBe(650)
  })
})

describe("parseOvertimeDetail", () => {
  it("reads hours with a dot or a comma", () => {
    expect(parseOvertimeDetail("HORAS EXTRA (33.50 hrs. al 50%)")).toEqual({
      hours: 33.5,
      percent: 50,
      hoursSeparator: ".",
    })
    expect(parseOvertimeDetail("HORAS EXTRAS (67,50 hrs al 100%)")).toEqual({
      hours: 67.5,
      percent: 100,
      hoursSeparator: ",",
    })
  })
})

describe("parseIncomeGrid", () => {
  it("reads an INGRESOS column like the sample rol", () => {
    const grid = [
      ["ROL DE PAGOS", null, "MES 8"],
      ["Empleado:", "BAQUE RONQUILLO HECTOR LUIS"],
      [],
      [null, "INGRESOS"],
      ["SUELDO", 492.02],
      ["HORAS EXTRA", 37.44],
      ["FONDOS RESERVA", 75.74],
      ["HORAS EXTRA (33.50 hrs. al 50%)", 103.02],
      ["HORAS EXTRA (67.50 hrs. al 100%)", 276.76],
      ["Total Ingresos", 984.98],
    ]

    const lines = parseIncomeGrid(grid)
    expect(lines.map((line) => line.concept)).toEqual([
      "SUELDO",
      "HORAS EXTRA",
      "FONDOS RESERVA",
      "HORAS EXTRA (33.50 hrs. al 50%)",
      "HORAS EXTRA (67.50 hrs. al 100%)",
      "Total Ingresos",
    ])
    expect(lines.at(-1)?.kind).toBe("total")
    expect(lines.find((line) => line.concept === "FONDOS RESERVA")?.kind).toBe(
      "fondos_reserva"
    )
    expect(lines.find((line) => line.kind === "horas_extra_detalle")?.hours).toBe(33.5)
  })
})

describe("parseEmployeeFromFilename", () => {
  it("extracts the name from a Rol_8_... filename", () => {
    expect(parseEmployeeFromFilename("Rol_8_BAQUE RONQUILLO HECTOR LUIS.xls")).toBe(
      "BAQUE RONQUILLO HECTOR LUIS"
    )
  })
})
