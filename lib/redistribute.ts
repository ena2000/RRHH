import { buildOvertimeLabel } from "@/lib/parse-rol"
import { round2, sumAmounts } from "@/lib/money"
import type { AdjustedRol, AdjustmentMeta, IncomeLine } from "@/lib/types"

export const DEFAULT_OVERTIME_CAP = 48

export function redistributeOvertime(
  lines: IncomeLine[],
  cap = DEFAULT_OVERTIME_CAP
): AdjustedRol {
  const originalLines = lines.map((line) => ({ ...line }))
  const overtimeLines = originalLines.filter((line) => line.kind === "horas_extra_detalle")
  const originalHours = round2(overtimeLines.reduce((total, line) => total + (line.hours ?? 0), 0))
  const originalOvertimeAmount = sumAmounts(overtimeLines.map((line) => line.amount))

  if (overtimeLines.length === 0 || originalHours <= cap) {
    return {
      originalLines,
      adjustedLines: originalLines,
      meta: unchangedMeta(originalHours, originalOvertimeAmount, cap),
    }
  }

  const ranked = rankOvertimeLines(overtimeLines)
  let remainingHours = cap
  const reducedByOriginal = new Map<IncomeLine, IncomeLine>()

  for (const line of ranked) {
    const originalHoursForLine = line.hours ?? 0
    const keepHours = round2(Math.min(originalHoursForLine, remainingHours))
    remainingHours = round2(remainingHours - keepHours)

    if (keepHours <= 0 || originalHoursForLine <= 0) {
      continue
    }

    const rate = line.amount / originalHoursForLine
    const amount = round2(keepHours * rate)
    reducedByOriginal.set(line, {
      ...line,
      hours: keepHours,
      amount,
      concept: buildOvertimeLabel(keepHours, line.percent ?? 100, line.hoursSeparator),
    })
  }

  const reduced = [...reducedByOriginal.values()]

  const adjustedOvertimeAmount = sumAmounts(reduced.map((line) => line.amount))
  const bonusAmount = round2(originalOvertimeAmount - adjustedOvertimeAmount)
  const adjustedHours = round2(reduced.reduce((total, line) => total + (line.hours ?? 0), 0))

  const adjustedLines = rebuildLines(originalLines, reducedByOriginal, bonusAmount)
  const originalTotal = totalIngresos(originalLines)
  const adjustedTotal = totalIngresos(adjustedLines)

  if (originalTotal !== null && adjustedTotal !== null && originalTotal !== adjustedTotal) {
    const totalLine = adjustedLines.find((line) => line.kind === "total")
    if (totalLine) {
      // Keep the original total cell; the breakdown already absorbs rounding in BONIFICACIONES.
      totalLine.amount = originalTotal
    }
  }

  const meta: AdjustmentMeta = {
    changed: true,
    originalHours,
    adjustedHours,
    originalOvertimeAmount,
    adjustedOvertimeAmount,
    bonusAmount,
    cap,
    note: `Se conservan ${formatCap(adjustedHours)} h de horas extra (tope ${cap} h) y ${formatMoneyPlain(bonusAmount)} pasa a BONIFICACIONES. El total de ingresos no cambia.`,
  }

  return { originalLines, adjustedLines, meta }
}

function rankOvertimeLines(lines: IncomeLine[]): IncomeLine[] {
  return [...lines].sort((a, b) => overtimeRank(a) - overtimeRank(b))
}

function overtimeRank(line: IncomeLine): number {
  if (line.percent === 50) return 0
  if (line.percent === 100) return 1
  return 2
}

function rebuildLines(
  originalLines: IncomeLine[],
  reducedByOriginal: Map<IncomeLine, IncomeLine>,
  bonusAmount: number
): IncomeLine[] {
  const result: IncomeLine[] = []
  let lastOvertimeIndex = -1
  let existingBonusIndex = -1

  for (const line of originalLines) {
    if (line.kind === "horas_extra_detalle") {
      const reduced = reducedByOriginal.get(line)
      if (!reduced) {
        continue
      }
      result.push(reduced)
      lastOvertimeIndex = result.length - 1
      continue
    }

    if (line.kind === "bonificaciones") {
      existingBonusIndex = result.length
    }

    result.push({ ...line })
  }

  if (bonusAmount > 0) {
    if (existingBonusIndex >= 0) {
      result[existingBonusIndex] = {
        ...result[existingBonusIndex],
        amount: round2(result[existingBonusIndex].amount + bonusAmount),
      }
    } else {
      const bonusLine: IncomeLine = {
        concept: "BONIFICACIONES",
        amount: bonusAmount,
        kind: "bonificaciones",
      }
      const insertAt =
        lastOvertimeIndex >= 0
          ? lastOvertimeIndex + 1
          : insertBeforeTotalIndex(result)
      result.splice(insertAt, 0, bonusLine)
    }
  }

  return result
}

function insertBeforeTotalIndex(lines: IncomeLine[]): number {
  const totalIndex = lines.findIndex((line) => line.kind === "total")
  return totalIndex >= 0 ? totalIndex : lines.length
}

function totalIngresos(lines: IncomeLine[]): number | null {
  const totalLine = lines.find((line) => line.kind === "total")
  if (totalLine) {
    return round2(totalLine.amount)
  }

  const income = lines.filter((line) => line.kind !== "total")
  if (income.length === 0) {
    return null
  }
  return sumAmounts(income.map((line) => line.amount))
}

function unchangedMeta(
  originalHours: number,
  originalOvertimeAmount: number,
  cap: number
): AdjustmentMeta {
  return {
    changed: false,
    originalHours,
    adjustedHours: originalHours,
    originalOvertimeAmount,
    adjustedOvertimeAmount: originalOvertimeAmount,
    bonusAmount: 0,
    cap,
    note:
      originalHours === 0
        ? "No hay líneas de horas extra con horas desglosadas."
        : `Las horas extra (${formatCap(originalHours)} h) no superan el tope de ${cap} h.`,
  }
}

function formatCap(hours: number): string {
  return hours.toFixed(2)
}

function formatMoneyPlain(value: number): string {
  return `$${value.toFixed(2)}`
}

export function incomeSumExcludingTotal(lines: IncomeLine[]): number {
  return sumAmounts(lines.filter((line) => line.kind !== "total").map((line) => line.amount))
}
