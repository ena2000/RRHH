import { describe, expect, it } from "vitest"
import * as XLSX from "xlsx"
import { buildAdjustedWorkbook, parseRolWorkbook } from "@/lib/excel"
import { redistributeOvertime } from "@/lib/redistribute"
import { BAQUE_INGRESOS, createRolWorkbook, workbookToBuffer } from "@/lib/sample-rol"

describe("excel roundtrip", () => {
  it("writes BONIFICACIONES under overtime and keeps Total Ingresos", () => {
    const workbook = createRolWorkbook({
      employeeName: "BAQUE RONQUILLO HECTOR LUIS",
      month: "8",
      ingresos: BAQUE_INGRESOS,
    })
    const buffer = workbookToBuffer(workbook)
    const parsed = parseRolWorkbook("Rol_8_BAQUE RONQUILLO HECTOR LUIS.xls", buffer)

    expect(parsed.employeeName).toBe("BAQUE RONQUILLO HECTOR LUIS")
    expect(parsed.lines.filter((line) => line.kind === "horas_extra_detalle")).toHaveLength(2)

    const adjusted = redistributeOvertime(parsed.lines, 48)
    const output = buildAdjustedWorkbook({
      ...parsed,
      adjusted,
      outputFileName: "Ajustado_Rol_8_BAQUE RONQUILLO HECTOR LUIS.xlsx",
    })

    const written = XLSX.read(new Uint8Array(output), { type: "array" })
    const grid = XLSX.utils.sheet_to_json(written.Sheets[written.SheetNames[0]], {
      header: 1,
      raw: true,
      defval: null,
    }) as unknown[][]

    const concepts = grid.map((row) => row[0]).filter(Boolean)
    expect(concepts).toContain("BONIFICACIONES")
    expect(concepts).toContain("HORAS EXTRA (14.50 hrs. al 100%)")
    expect(concepts).toContain("HORAS EXTRA (33.50 hrs. al 50%)")

    const bonusRow = grid.find((row) => row[0] === "BONIFICACIONES")
    const overtime100 = grid.find((row) => row[0] === "HORAS EXTRA (14.50 hrs. al 100%)")
    const totalRow = grid.find((row) => row[0] === "Total Ingresos")

    expect(Number(bonusRow?.[1])).toBe(217.31)
    expect(Number(overtime100?.[1])).toBe(59.45)
    expect(Number(totalRow?.[1])).toBe(984.98)

    const bonusIndex = grid.findIndex((row) => row[0] === "BONIFICACIONES")
    const overtimeIndex = grid.findIndex((row) => row[0] === "HORAS EXTRA (14.50 hrs. al 100%)")
    expect(bonusIndex).toBe(overtimeIndex + 1)
  })
})
