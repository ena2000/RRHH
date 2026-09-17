export function round2(value: number): number {
  return Math.round((value + Number.EPSILON) * 100) / 100
}

export function parseLooseNumber(value: string | number | null | undefined): number | null {
  if (typeof value === "number" && Number.isFinite(value)) {
    return value
  }
  if (typeof value !== "string") {
    return null
  }

  const trimmed = value.trim().replace(/\s/g, "").replace(/^\$/, "")
  if (!trimmed) {
    return null
  }

  const hasComma = trimmed.includes(",")
  const hasDot = trimmed.includes(".")

  let normalized = trimmed
  if (hasComma && hasDot) {
    const lastComma = trimmed.lastIndexOf(",")
    const lastDot = trimmed.lastIndexOf(".")
    if (lastComma > lastDot) {
      normalized = trimmed.replace(/\./g, "").replace(",", ".")
    } else {
      normalized = trimmed.replace(/,/g, "")
    }
  } else if (hasComma) {
    normalized = trimmed.replace(",", ".")
  }

  const parsed = Number(normalized)
  return Number.isFinite(parsed) ? parsed : null
}

export function formatMoney(value: number): string {
  return new Intl.NumberFormat("es-EC", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(value)
}

export function formatHours(value: number, decimalSeparator: "." | "," = "."): string {
  const formatted = value.toFixed(2)
  return decimalSeparator === "," ? formatted.replace(".", ",") : formatted
}

export function sumAmounts(values: number[]): number {
  return round2(values.reduce((total, value) => total + value, 0))
}
