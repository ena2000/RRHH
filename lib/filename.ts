const EXTENSION = /\.(xlsx|xls|xlsm)$/i

export function parseEmployeeFromFilename(fileName: string): string {
  const withoutExt = fileName.replace(EXTENSION, "").trim()
  const rolMatch = withoutExt.match(/^rol[_\s-]*\d+[_\s-]+(.+)$/i)
  if (rolMatch?.[1]) {
    return cleanName(rolMatch[1])
  }
  return cleanName(withoutExt)
}

export function adjustedFileName(fileName: string): string {
  const base = fileName.replace(EXTENSION, "").trim()
  if (/^ajustado[_-]/i.test(base)) {
    return `${base}.xlsx`
  }
  return `Ajustado_${base}.xlsx`
}

function cleanName(value: string): string {
  return value.replace(/[_]+/g, " ").replace(/\s+/g, " ").trim()
}
