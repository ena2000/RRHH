import { toArrayBuffer } from "@/lib/excel"
import * as XLSX from "xlsx"
import type { IncomeLine } from "@/lib/types"

export const BAQUE_INGRESOS: [string, number][] = [
  ["SUELDO", 492.02],
  ["HORAS EXTRA", 37.44],
  ["FONDOS RESERVA", 75.74],
  ["HORAS EXTRA (33.50 hrs. al 50%)", 103.02],
  ["HORAS EXTRA (67.50 hrs. al 100%)", 276.76],
  ["Total Ingresos", 984.98],
]

export function createRolWorkbook(options: {
  employeeName: string
  month: string
  ingresos: [string, number][]
  egresos?: [string, number][]
}): XLSX.WorkBook {
  const egresos = options.egresos ?? [
    ["IESS PERSONAL", 45.12],
    ["Total Egresos", 45.12],
  ]

  const rows: (string | number | null)[][] = [
    ["ROL DE PAGOS", null, `MES ${options.month}`],
    ["Empleado:", options.employeeName],
    [null, null, null, null, null],
    [null, "INGRESOS", null, "EGRESOS", null],
  ]

  const max = Math.max(options.ingresos.length, egresos.length)
  for (let i = 0; i < max; i++) {
    const ingreso = options.ingresos[i]
    const egreso = egresos[i]
    rows.push([
      ingreso?.[0] ?? null,
      ingreso ? ingreso[1] : null,
      null,
      egreso?.[0] ?? null,
      egreso ? egreso[1] : null,
    ])
  }

  const sheet = XLSX.utils.aoa_to_sheet(rows)
  for (const address of Object.keys(sheet)) {
    if (address.startsWith("!")) continue
    const cell = sheet[address] as XLSX.CellObject
    if (cell.t === "n") {
      cell.z = "#,##0.00"
    }
  }

  const workbook = XLSX.utils.book_new()
  XLSX.utils.book_append_sheet(workbook, sheet, "Rol")
  return workbook
}

export function workbookToBuffer(workbook: XLSX.WorkBook): ArrayBuffer {
  return toArrayBuffer(XLSX.write(workbook, { bookType: "xlsx", type: "array" }))
}

export function baqueIncomeLines(): IncomeLine[] {
  return BAQUE_INGRESOS.map(([concept, amount]) => {
    if (concept.startsWith("HORAS EXTRA (")) {
      return {
        concept,
        amount,
        kind: "horas_extra_detalle" as const,
        hours: concept.includes("33.50") ? 33.5 : 67.5,
        percent: concept.includes("50%") ? 50 : 100,
        hoursSeparator: "." as const,
      }
    }
    if (concept === "HORAS EXTRA") {
      return { concept, amount, kind: "horas_extra" as const }
    }
    if (concept === "SUELDO") {
      return { concept, amount, kind: "sueldo" as const }
    }
    if (concept === "FONDOS RESERVA") {
      return { concept, amount, kind: "fondos_reserva" as const }
    }
    return { concept, amount, kind: "total" as const }
  })
}
