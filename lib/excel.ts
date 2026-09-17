import * as XLSX from "xlsx"
import { extractEmployeeName, parseIncomeGrid } from "@/lib/parse-rol"
import { adjustedFileName, parseEmployeeFromFilename } from "@/lib/filename"
import { redistributeOvertime } from "@/lib/redistribute"
import type { IncomeLine, ParsedRol, ProcessedRol } from "@/lib/types"

export async function processRolFiles(
  files: File[],
  cap: number
): Promise<ProcessedRol[]> {
  const processed: ProcessedRol[] = []

  for (const file of files) {
    const workbook = await file.arrayBuffer()
    const parsed = parseRolWorkbook(file.name, workbook)
    const adjusted = redistributeOvertime(parsed.lines, cap)
    processed.push({
      ...parsed,
      adjusted,
      outputFileName: adjustedFileName(file.name),
    })
  }

  return processed
}

export function parseRolWorkbook(fileName: string, data: ArrayBuffer): ParsedRol {
  const workbook = readWorkbook(data)
  const sheetName = pickSheet(workbook)
  const sheet = workbook.Sheets[sheetName]
  const grid = XLSX.utils.sheet_to_json(sheet, {
    header: 1,
    raw: true,
    defval: null,
    blankrows: true,
  }) as unknown[][]

  const fallbackName = parseEmployeeFromFilename(fileName)
  const lines = parseIncomeGrid(grid).map((line) => ({ ...line, sheetName }))

  return {
    fileName,
    employeeName: extractEmployeeName(grid, fallbackName),
    sheetName,
    lines,
    workbook: data,
  }
}

export function buildAdjustedWorkbook(rol: ProcessedRol): ArrayBuffer {
  const workbook = readWorkbook(rol.workbook)
  const sheet = workbook.Sheets[rol.sheetName]
  applyAdjustedLines(sheet, rol.adjusted.originalLines, rol.adjusted.adjustedLines)
  return workbookToArrayBuffer(workbook)
}

export function readWorkbook(data: ArrayBuffer): XLSX.WorkBook {
  return XLSX.read(new Uint8Array(data), { type: "array", cellDates: true, raw: true })
}

function applyAdjustedLines(
  sheet: XLSX.WorkSheet,
  originalLines: IncomeLine[],
  adjustedLines: IncomeLine[]
) {
  const originalOvertime = originalLines.filter((line) => line.kind === "horas_extra_detalle")
  const adjustedOvertime = adjustedLines.filter((line) => line.kind === "horas_extra_detalle")
  const originalKeys = new Set(originalOvertime.map(cellKey))
  const keptKeys = new Set(adjustedOvertime.map(cellKey))

  for (const line of originalOvertime) {
    if (!line.conceptCell || !line.amountCell) {
      continue
    }
    if (!keptKeys.has(cellKey(line))) {
      writeCell(sheet, line.conceptCell, "")
      writeCell(sheet, line.amountCell, "")
    }
  }

  for (const line of adjustedOvertime) {
    if (!line.conceptCell || !line.amountCell) {
      continue
    }
    writeCell(sheet, line.conceptCell, line.concept)
    writeNumericCell(sheet, line.amountCell, line.amount)
  }

  const originalBonus = originalLines.find((line) => line.kind === "bonificaciones")
  const adjustedBonus = adjustedLines.find((line) => line.kind === "bonificaciones")

  if (adjustedBonus && originalBonus?.conceptCell && originalBonus.amountCell) {
    writeNumericCell(sheet, originalBonus.amountCell, adjustedBonus.amount)
    return
  }

  if (!adjustedBonus || originalBonus) {
    return
  }

  const lastOvertime =
    [...originalOvertime].reverse().find((line) => originalKeys.has(cellKey(line))) ??
    originalOvertime.at(-1)

  const insertAt = (lastOvertime?.conceptCell?.r ?? findLastIncomeRow(originalLines)) + 1
  insertRow(sheet, insertAt)

  const conceptCol = lastOvertime?.conceptCell?.c ?? 0
  const amountCol = lastOvertime?.amountCell?.c ?? conceptCol + 1
  writeCell(sheet, { r: insertAt, c: conceptCol }, "BONIFICACIONES")
  writeNumericCell(sheet, { r: insertAt, c: amountCol }, adjustedBonus.amount)
}

function findLastIncomeRow(lines: IncomeLine[]): number {
  const withCells = lines.filter((line) => line.kind !== "total" && line.conceptCell)
  return withCells.at(-1)?.conceptCell?.r ?? 0
}

function cellKey(line: IncomeLine): string {
  return `${line.conceptCell?.r ?? "x"}:${line.conceptCell?.c ?? "x"}:${line.percent ?? ""}`
}

function writeCell(sheet: XLSX.WorkSheet, ref: { r: number; c: number }, value: string | number) {
  const address = XLSX.utils.encode_cell(ref)
  const previous = sheet[address] as XLSX.CellObject | undefined
  sheet[address] = {
    ...previous,
    t: typeof value === "number" ? "n" : "s",
    v: value,
    w: undefined,
  }
  expandRange(sheet, ref)
}

function writeNumericCell(sheet: XLSX.WorkSheet, ref: { r: number; c: number }, value: number) {
  const address = XLSX.utils.encode_cell(ref)
  const previous = sheet[address] as XLSX.CellObject | undefined
  sheet[address] = {
    ...previous,
    t: "n",
    v: value,
    z: previous?.z || "#,##0.00",
    w: undefined,
  }
  expandRange(sheet, ref)
}

function expandRange(sheet: XLSX.WorkSheet, ref: { r: number; c: number }) {
  const range = XLSX.utils.decode_range(sheet["!ref"] || "A1")
  if (ref.r > range.e.r) range.e.r = ref.r
  if (ref.c > range.e.c) range.e.c = ref.c
  if (ref.r < range.s.r) range.s.r = ref.r
  if (ref.c < range.s.c) range.s.c = ref.c
  sheet["!ref"] = XLSX.utils.encode_range(range)
}

export function insertRow(sheet: XLSX.WorkSheet, insertAt: number) {
  const range = XLSX.utils.decode_range(sheet["!ref"] || "A1")

  for (let r = range.e.r; r >= insertAt; r--) {
    for (let c = range.s.c; c <= range.e.c; c++) {
      const from = XLSX.utils.encode_cell({ r, c })
      const to = XLSX.utils.encode_cell({ r: r + 1, c })
      if (sheet[from]) {
        sheet[to] = sheet[from]
        delete sheet[from]
      } else if (sheet[to]) {
        delete sheet[to]
      }
    }
  }

  range.e.r += 1
  sheet["!ref"] = XLSX.utils.encode_range(range)

  if (sheet["!merges"]) {
    sheet["!merges"] = sheet["!merges"].map((merge) => ({
      s: {
        r: merge.s.r >= insertAt ? merge.s.r + 1 : merge.s.r,
        c: merge.s.c,
      },
      e: {
        r: merge.e.r >= insertAt ? merge.e.r + 1 : merge.e.r,
        c: merge.e.c,
      },
    }))
  }

  if (sheet["!rows"]) {
    const rows = [...sheet["!rows"]]
    rows.splice(insertAt, 0, {})
    sheet["!rows"] = rows
  }
}

function pickSheet(workbook: XLSX.WorkBook): string {
  for (const name of workbook.SheetNames) {
    const sheet = workbook.Sheets[name]
    const text = XLSX.utils.sheet_to_csv(sheet).toLowerCase()
    if (text.includes("ingresos") || text.includes("horas extra")) {
      return name
    }
  }
  return workbook.SheetNames[0]
}

function workbookToArrayBuffer(workbook: XLSX.WorkBook): ArrayBuffer {
  return toArrayBuffer(XLSX.write(workbook, { bookType: "xlsx", type: "array" }))
}

export function toArrayBuffer(generated: unknown): ArrayBuffer {
  if (generated instanceof ArrayBuffer) {
    return generated
  }
  if (ArrayBuffer.isView(generated)) {
    const view = generated as ArrayBufferView
    const copy = new Uint8Array(view.byteLength)
    copy.set(new Uint8Array(view.buffer, view.byteOffset, view.byteLength))
    return copy.buffer
  }
  if (Array.isArray(generated)) {
    return Uint8Array.from(generated as number[]).buffer
  }
  throw new Error("No pude serializar el Excel ajustado.")
}

export function downloadArrayBuffer(buffer: ArrayBuffer, fileName: string) {
  const blob = new Blob([new Uint8Array(buffer)], {
    type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  })
  const url = URL.createObjectURL(blob)
  const link = document.createElement("a")
  link.href = url
  link.download = fileName
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}
