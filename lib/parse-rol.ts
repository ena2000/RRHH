import { parseLooseNumber } from "@/lib/money"
import type { CellRef, IncomeKind, IncomeLine } from "@/lib/types"

export const OVERTIME_DETAIL_REGEX =
  /horas\s+extras?\s*\(\s*([\d]+(?:[.,]\d+)?)\s*hrs?\.?\s*al\s*(\d+)\s*%\s*\)/i

const SECTION_HEADERS = /^(ingresos|egresos|descuentos|aportes)$/i

export function classifyConcept(concept: string): IncomeKind {
  const normalized = normalizeConcept(concept)

  if (/^total\s+ingresos/.test(normalized)) {
    return "total"
  }
  if (OVERTIME_DETAIL_REGEX.test(concept)) {
    return "horas_extra_detalle"
  }
  if (/^horas\s+extras?$/.test(normalized) || /^h\.?\s*extras?$/.test(normalized)) {
    return "horas_extra"
  }
  if (/^sueldo/.test(normalized) || /^salario/.test(normalized)) {
    return "sueldo"
  }
  if (/fondos?(?:\s+de)?\s+reserva/.test(normalized)) {
    return "fondos_reserva"
  }
  if (/^bonificaciones?$/.test(normalized) || /^bono$/.test(normalized)) {
    return "bonificaciones"
  }
  return "other"
}

export function parseOvertimeDetail(concept: string): {
  hours: number
  percent: number
  hoursSeparator: "." | ","
} | null {
  const match = concept.match(OVERTIME_DETAIL_REGEX)
  if (!match) {
    return null
  }

  const hours = parseLooseNumber(match[1])
  const percent = parseLooseNumber(match[2])
  if (hours === null || percent === null) {
    return null
  }

  return {
    hours,
    percent,
    hoursSeparator: match[1].includes(",") ? "," : ".",
  }
}

export function buildOvertimeLabel(
  hours: number,
  percent: number,
  separator: "." | "," = "."
): string {
  const hoursText =
    separator === "," ? hours.toFixed(2).replace(".", ",") : hours.toFixed(2)
  return `HORAS EXTRA (${hoursText} hrs. al ${percent}%)`
}

export function parseIncomeGrid(grid: unknown[][]): IncomeLine[] {
  const ingresos = findHeader(grid, /^ingresos$/i)
  if (ingresos) {
    const sectionLines = readIngresosSection(grid, ingresos)
    if (sectionLines.some((line) => line.kind === "horas_extra_detalle")) {
      return sectionLines
    }
    if (sectionLines.length > 0) {
      const scanned = scanAllConcepts(grid)
      if (scanned.some((line) => line.kind === "horas_extra_detalle")) {
        return scanned
      }
      return sectionLines
    }
  }
  return scanAllConcepts(grid)
}

function readIngresosSection(grid: unknown[][], header: CellRef): IncomeLine[] {
  const lines: IncomeLine[] = []
  const valueCol = header.c
  const conceptCol = Math.max(0, header.c - 1)
  const startRow = header.r + 1

  for (let r = startRow; r < grid.length; r++) {
    const row = grid[r] ?? []
    const conceptRaw = cellToString(row[conceptCol])
    const valueRaw = row[valueCol]
    const amount = parseLooseNumber(asNumberOrString(valueRaw))

    if (!conceptRaw) {
      if (lines.length > 0 && isMostlyEmpty(row)) {
        const upcoming = nextNonEmptyConcept(grid, r + 1, conceptCol)
        if (!upcoming || SECTION_HEADERS.test(upcoming) || /^total/.test(upcoming)) {
          if (upcoming && /^total\s+ingresos/.test(upcoming)) {
            continue
          }
          break
        }
      }
      continue
    }

    if (SECTION_HEADERS.test(conceptRaw) && !/^ingresos$/i.test(conceptRaw)) {
      break
    }

    if (amount === null) {
      continue
    }

    lines.push(toIncomeLine(conceptRaw, amount, { r, c: conceptCol }, { r, c: valueCol }))

    if (classifyConcept(conceptRaw) === "total") {
      break
    }
  }

  return lines
}

function scanAllConcepts(grid: unknown[][]): IncomeLine[] {
  const lines: IncomeLine[] = []

  for (let r = 0; r < grid.length; r++) {
    const row = grid[r] ?? []
    for (let c = 0; c < row.length; c++) {
      const concept = cellToString(row[c])
      if (!concept) {
        continue
      }

      const kind = classifyConcept(concept)
      const looksLikeIncome =
        kind !== "other" || OVERTIME_DETAIL_REGEX.test(concept)
      if (!looksLikeIncome) {
        continue
      }

      const amountHit = findAmountToTheRight(row, c + 1)
      if (!amountHit) {
        continue
      }

      lines.push(
        toIncomeLine(concept, amountHit.amount, { r, c }, { r, c: amountHit.c })
      )
    }
  }

  return dedupeLines(lines)
}

function toIncomeLine(
  concept: string,
  amount: number,
  conceptCell: CellRef,
  amountCell: CellRef
): IncomeLine {
  const kind = classifyConcept(concept)
  const detail = parseOvertimeDetail(concept)

  return {
    concept: concept.trim(),
    amount,
    kind,
    hours: detail?.hours,
    percent: detail?.percent,
    hoursSeparator: detail?.hoursSeparator,
    conceptCell,
    amountCell,
  }
}

function findHeader(grid: unknown[][], pattern: RegExp): CellRef | null {
  for (let r = 0; r < grid.length; r++) {
    const row = grid[r] ?? []
    for (let c = 0; c < row.length; c++) {
      const text = cellToString(row[c])
      if (text && pattern.test(text)) {
        return { r, c }
      }
    }
  }
  return null
}

function findAmountToTheRight(
  row: unknown[],
  startCol: number
): { amount: number; c: number } | null {
  for (let c = startCol; c < Math.min(row.length, startCol + 4); c++) {
    const amount = parseLooseNumber(asNumberOrString(row[c]))
    if (amount !== null) {
      return { amount, c }
    }
  }
  return null
}

function nextNonEmptyConcept(
  grid: unknown[][],
  startRow: number,
  conceptCol: number
): string | null {
  for (let r = startRow; r < Math.min(grid.length, startRow + 5); r++) {
    const concept = cellToString(grid[r]?.[conceptCol])
    if (concept) {
      return concept
    }
  }
  return null
}

function isMostlyEmpty(row: unknown[]): boolean {
  return row.every((cell) => cell === null || cell === undefined || cell === "")
}

function cellToString(value: unknown): string {
  if (typeof value === "string") {
    return value.replace(/\s+/g, " ").trim()
  }
  return ""
}

function asNumberOrString(value: unknown): string | number | null {
  if (typeof value === "number" || typeof value === "string") {
    return value
  }
  return null
}

function normalizeConcept(concept: string): string {
  return concept
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/\s+/g, " ")
    .trim()
    .toLowerCase()
}

function dedupeLines(lines: IncomeLine[]): IncomeLine[] {
  const seen = new Set<string>()
  return lines.filter((line) => {
    const key = `${line.conceptCell?.r}:${line.conceptCell?.c}:${line.concept}`
    if (seen.has(key)) {
      return false
    }
    seen.add(key)
    return true
  })
}

export function extractEmployeeName(grid: unknown[][], fallback: string): string {
  for (let r = 0; r < Math.min(grid.length, 12); r++) {
    const row = grid[r] ?? []
    for (let c = 0; c < row.length; c++) {
      const text = cellToString(row[c])
      if (/^empleado\s*:?$/i.test(text)) {
        const sameCellName = text.split(/empleado\s*:?/i)[1]?.trim()
        if (sameCellName) {
          return sameCellName
        }
        for (let next = c + 1; next < row.length; next++) {
          const neighbor = cellToString(row[next])
          if (neighbor) {
            return neighbor
          }
        }
      }
      const labeled = text.match(/^empleado\s*:\s*(.+)$/i)
      if (labeled?.[1]) {
        return labeled[1].trim()
      }
    }
  }
  return fallback
}
