import * as fs from "node:fs"
import * as path from "node:path"
import * as XLSX from "xlsx"
import { BAQUE_INGRESOS, createRolWorkbook, workbookToBuffer } from "../lib/sample-rol"

const outDir = path.join(process.cwd(), "public", "ejemplos")
fs.mkdirSync(outDir, { recursive: true })

function writeExample(fileName: string, workbook: XLSX.WorkBook) {
  const buffer = workbookToBuffer(workbook)
  fs.writeFileSync(path.join(outDir, fileName), Buffer.from(buffer))
}

writeExample(
  "Rol_8_BAQUE RONQUILLO HECTOR LUIS.xlsx",
  createRolWorkbook({
    employeeName: "BAQUE RONQUILLO HECTOR LUIS",
    month: "8",
    ingresos: BAQUE_INGRESOS,
  })
)

writeExample(
  "Rol_8_PEREZ ANDRADE MARIA JOSE.xlsx",
  createRolWorkbook({
    employeeName: "PEREZ ANDRADE MARIA JOSE",
    month: "8",
    ingresos: [
      ["SUELDO", 520],
      ["FONDOS RESERVA", 80.08],
      ["HORAS EXTRA (12.00 hrs. al 50%)", 36.9],
      ["HORAS EXTRA (8.00 hrs. al 100%)", 32.8],
      ["Total Ingresos", 669.78],
    ],
  })
)

writeExample(
  "Rol_8_CASTRO MENDEZ LUIS ALBERTO.xlsx",
  createRolWorkbook({
    employeeName: "CASTRO MENDEZ LUIS ALBERTO",
    month: "8",
    ingresos: [
      ["SUELDO", 460],
      ["HORAS EXTRA", 18.4],
      ["FONDOS RESERVA", 70.84],
      ["HORAS EXTRA (20.00 hrs. al 50%)", 61.5],
      ["HORAS EXTRA (55.00 hrs. al 100%)", 225.5],
      ["Total Ingresos", 836.24],
    ],
  })
)

console.log(`Wrote example roles to ${outDir}`)
