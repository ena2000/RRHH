export type CellRef = {
  r: number
  c: number
}

export type IncomeKind =
  | "sueldo"
  | "horas_extra"
  | "horas_extra_detalle"
  | "fondos_reserva"
  | "bonificaciones"
  | "total"
  | "other"

export type IncomeLine = {
  concept: string
  amount: number
  kind: IncomeKind
  hours?: number
  percent?: number
  hoursSeparator?: "." | ","
  conceptCell?: CellRef
  amountCell?: CellRef
  sheetName?: string
}

export type AdjustmentMeta = {
  changed: boolean
  originalHours: number
  adjustedHours: number
  originalOvertimeAmount: number
  adjustedOvertimeAmount: number
  bonusAmount: number
  cap: number
  note: string
}

export type AdjustedRol = {
  originalLines: IncomeLine[]
  adjustedLines: IncomeLine[]
  meta: AdjustmentMeta
}

export type ParsedRol = {
  fileName: string
  employeeName: string
  sheetName: string
  lines: IncomeLine[]
  workbook: ArrayBuffer
}

export type ProcessedRol = ParsedRol & {
  adjusted: AdjustedRol
  outputFileName: string
}
