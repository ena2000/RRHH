"use client"

import { useMemo, useRef, useState } from "react"
import {
  AlertCircle,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  Loader2,
  Upload,
} from "lucide-react"
import JSZip from "jszip"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import {
  Table,
  TableBody,
  TableCell,
  TableFooter,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import {
  buildAdjustedWorkbook,
  downloadArrayBuffer,
  processRolFiles,
} from "@/lib/excel"
import { formatHours, formatMoney, round2 } from "@/lib/money"
import { DEFAULT_OVERTIME_CAP } from "@/lib/redistribute"
import type { IncomeLine, ProcessedRol } from "@/lib/types"
import { cn } from "cn"

const EXAMPLE_FILES = [
  "Rol_8_BAQUE RONQUILLO HECTOR LUIS.xlsx",
  "Rol_8_CASTRO MENDEZ LUIS ALBERTO.xlsx",
  "Rol_8_PEREZ ANDRADE MARIA JOSE.xlsx",
]

export function RolApp() {
  const inputRef = useRef<HTMLInputElement>(null)
  const [cap, setCap] = useState(DEFAULT_OVERTIME_CAP)
  const [dragOver, setDragOver] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [roles, setRoles] = useState<ProcessedRol[]>([])
  const [selectedFile, setSelectedFile] = useState<string | null>(null)

  const selected = roles.find((rol) => rol.fileName === selectedFile) ?? roles[0]
  const changedCount = roles.filter((rol) => rol.adjusted.meta.changed).length
  const bonusTotal = round2(
    roles.reduce((total, rol) => total + rol.adjusted.meta.bonusAmount, 0)
  )

  async function ingestFiles(fileList: File[]) {
    const excelFiles = fileList.filter((file) => /\.(xlsx|xls|xlsm)$/i.test(file.name))
    if (excelFiles.length === 0) {
      setError("Sube archivos Excel (.xls o .xlsx) de roles de pago.")
      return
    }

    setBusy(true)
    setError(null)
    try {
      const processed = await processRolFiles(excelFiles, cap)
      const unreadable = processed.filter((rol) => rol.lines.length === 0)
      if (unreadable.length === processed.length) {
        setError(
          "No encontré un desglose de INGRESOS en esos Excel. Revisa que el rol tenga conceptos como SUELDO u HORAS EXTRA."
        )
        setRoles([])
        return
      }
      setRoles(processed)
      setSelectedFile(processed[0]?.fileName ?? null)
    } catch (caught) {
      setError(
        caught instanceof Error
          ? caught.message
          : "No pude leer uno de los Excel. Prueba guardarlo como .xlsx e inténtalo de nuevo."
      )
    } finally {
      setBusy(false)
    }
  }

  async function loadExamples() {
    setBusy(true)
    setError(null)
    try {
      const files = await Promise.all(
        EXAMPLE_FILES.map(async (name) => {
          const response = await fetch(`/ejemplos/${encodeURIComponent(name)}`)
          if (!response.ok) {
            throw new Error("No pude cargar los roles de ejemplo.")
          }
          const blob = await response.blob()
          return new File([blob], name, {
            type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
          })
        })
      )
      await ingestFiles(files)
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "No pude cargar los ejemplos.")
      setBusy(false)
    }
  }

  function downloadOne(rol: ProcessedRol) {
    const buffer = buildAdjustedWorkbook(rol)
    downloadArrayBuffer(buffer, rol.outputFileName)
  }

  async function downloadAll() {
    if (roles.length === 1 && roles[0]) {
      downloadOne(roles[0])
      return
    }

    const zip = new JSZip()
    for (const rol of roles) {
      zip.file(rol.outputFileName, buildAdjustedWorkbook(rol))
    }
    const blob = await zip.generateAsync({ type: "blob" })
    const url = URL.createObjectURL(blob)
    const link = document.createElement("a")
    link.href = url
    link.download = "roles-ajustados.zip"
    document.body.appendChild(link)
    link.click()
    link.remove()
    URL.revokeObjectURL(url)
  }

  return (
    <div className="mx-auto flex w-full max-w-6xl flex-col gap-6 px-4 py-8 sm:px-6 lg:px-8">
      <header className="space-y-3">
        <p className="text-xs font-semibold tracking-[0.22em] text-emerald-800/80 uppercase">
          Roles de pago
        </p>
        <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
          <div className="max-w-2xl space-y-2">
            <h1 className="font-heading text-3xl leading-tight text-foreground sm:text-4xl">
              Tope de 48 h extra, el resto a bonificaciones
            </h1>
            <p className="text-sm leading-6 text-muted-foreground sm:text-base">
              Sube los Excel de los roles. Si las horas extra desglosadas pasan de 48 h,
              se recortan a ese tope y el valor que sobra queda en{" "}
              <strong className="font-medium text-foreground">BONIFICACIONES</strong>,
              justo debajo. El total de ingresos no se toca.
            </p>
          </div>
          <label className="flex items-center gap-3 rounded-xl border bg-card px-3 py-2 text-sm shadow-sm">
            <span className="text-muted-foreground">Tope de horas</span>
            <Input
              type="number"
              min={1}
              step={1}
              value={cap}
              onChange={(event) => setCap(Number(event.target.value) || 48)}
              className="h-8 w-20 bg-background text-center font-medium"
            />
          </label>
        </div>
      </header>

      <Card className="border-none bg-card/90 shadow-[0_18px_50px_-28px_rgba(28,58,42,0.55)] ring-1 ring-emerald-900/10">
        <CardContent className="pt-1">
          <div
            className={cn(
              "flex min-h-48 cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-4 py-10 text-center transition-colors",
              dragOver
                ? "border-emerald-700 bg-emerald-50"
                : "border-emerald-900/20 bg-emerald-50/40 hover:border-emerald-700/50"
            )}
            onClick={() => inputRef.current?.click()}
            onDragOver={(event) => {
              event.preventDefault()
              setDragOver(true)
            }}
            onDragLeave={() => setDragOver(false)}
            onDrop={(event) => {
              event.preventDefault()
              setDragOver(false)
              void ingestFiles(Array.from(event.dataTransfer.files))
            }}
          >
            <input
              ref={inputRef}
              type="file"
              accept=".xls,.xlsx,.xlsm,application/vnd.ms-excel,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
              multiple
              className="hidden"
              onChange={(event) => {
                void ingestFiles(Array.from(event.target.files ?? []))
                event.target.value = ""
              }}
            />
            <div className="mb-3 flex size-12 items-center justify-center rounded-full bg-emerald-800 text-white">
              {busy ? <Loader2 className="size-5 animate-spin" /> : <Upload className="size-5" />}
            </div>
            <p className="font-medium text-foreground">
              Arrastra aquí todos los roles Excel
            </p>
            <p className="mt-1 max-w-md text-sm text-muted-foreground">
              Sirve .xls y .xlsx. El archivo puede llamarse como{" "}
              <span className="font-mono text-xs">Rol_8_BAQUE RONQUILLO HECTOR LUIS.xls</span>
            </p>
            <div className="mt-4 flex flex-wrap items-center justify-center gap-2">
              <Button
                type="button"
                onClick={(event) => {
                  event.stopPropagation()
                  inputRef.current?.click()
                }}
              >
                Elegir archivos
              </Button>
              <Button
                type="button"
                variant="outline"
                onClick={(event) => {
                  event.stopPropagation()
                  void loadExamples()
                }}
              >
                Probar con 3 roles de ejemplo
              </Button>
            </div>
          </div>
        </CardContent>
      </Card>

      {error ? (
        <Alert variant="destructive">
          <AlertCircle />
          <AlertTitle>No se pudo procesar</AlertTitle>
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      ) : null}

      {roles.length === 0 && !error ? (
        <EmptyGuide />
      ) : null}

      {roles.length > 0 ? (
        <>
          <section className="grid gap-3 sm:grid-cols-3">
            <SummaryStat label="Roles leídos" value={String(roles.length)} />
            <SummaryStat
              label="Superan el tope"
              value={String(changedCount)}
              hint={`${DEFAULT_OVERTIME_CAP} h extra`}
            />
            <SummaryStat
              label="Pasa a bonificaciones"
              value={formatMoney(bonusTotal)}
              hint="Suma de todos los roles"
            />
          </section>

          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <p className="text-sm text-muted-foreground">
              Revisa el desglose y descarga el Excel ya ajustado. Las horas extra sin
              horas en el texto se dejan igual.
            </p>
            <Button onClick={() => void downloadAll()}>
              <Download data-icon="inline-start" />
              {roles.length === 1 ? "Descargar Excel ajustado" : "Descargar todos en ZIP"}
            </Button>
          </div>

          <div className="grid gap-4 lg:grid-cols-[280px_1fr]">
            <Card size="sm" className="h-fit">
              <CardHeader>
                <CardTitle>Empleados</CardTitle>
                <CardDescription>Elige un rol para ver el antes y el después.</CardDescription>
              </CardHeader>
              <CardContent className="flex flex-col gap-1">
                {roles.map((rol) => {
                  const active = selected?.fileName === rol.fileName
                  return (
                    <button
                      key={rol.fileName}
                      type="button"
                      onClick={() => setSelectedFile(rol.fileName)}
                      className={cn(
                        "rounded-lg px-3 py-2 text-left transition-colors",
                        active ? "bg-emerald-800 text-white" : "hover:bg-muted"
                      )}
                    >
                      <span className="block text-sm font-medium">{rol.employeeName}</span>
                      <span
                        className={cn(
                          "mt-0.5 block text-xs",
                          active ? "text-white/70" : "text-muted-foreground"
                        )}
                      >
                        {rol.adjusted.meta.changed
                          ? `${formatHours(rol.adjusted.meta.originalHours)} h → ${formatHours(rol.adjusted.meta.adjustedHours)} h`
                          : `${formatHours(rol.adjusted.meta.originalHours)} h extra`}
                      </span>
                    </button>
                  )
                })}
              </CardContent>
            </Card>

            {selected ? (
              <RolDetail rol={selected} onDownload={() => downloadOne(selected)} />
            ) : null}
          </div>
        </>
      ) : null}
    </div>
  )
}

function RolDetail({
  rol,
  onDownload,
}: {
  rol: ProcessedRol
  onDownload: () => void
}) {
  const { meta } = rol.adjusted
  const originalMap = useMemo(
    () => new Map(rol.adjusted.originalLines.map((line) => [line.concept, line.amount])),
    [rol]
  )

  return (
    <Card>
      <CardHeader className="border-b">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div>
            <CardTitle>{rol.employeeName}</CardTitle>
            <CardDescription className="mt-1">{rol.fileName}</CardDescription>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {meta.changed ? (
              <Badge className="bg-amber-100 text-amber-950">Ajustado</Badge>
            ) : (
              <Badge variant="secondary">Sin cambios</Badge>
            )}
            <Button type="button" variant="outline" size="sm" onClick={onDownload}>
              <Download data-icon="inline-start" />
              Descargar
            </Button>
          </div>
        </div>
      </CardHeader>
      <CardContent className="space-y-4 pt-4">
        <Alert className={meta.changed ? "border-amber-200 bg-amber-50" : undefined}>
          {meta.changed ? <AlertCircle /> : <CheckCircle2 />}
          <AlertTitle>
            {meta.changed
              ? `Horas extra ${formatHours(meta.originalHours)} h → ${formatHours(meta.adjustedHours)} h`
              : "Dentro del tope"}
          </AlertTitle>
          <AlertDescription>{meta.note}</AlertDescription>
        </Alert>

        {meta.changed ? (
          <div className="grid gap-2 rounded-lg bg-muted/60 p-3 text-sm sm:grid-cols-3">
            <MiniFact
              label="Horas extra originales"
              value={`${formatHours(meta.originalHours)} h · ${formatMoney(meta.originalOvertimeAmount)}`}
            />
            <MiniFact
              label="Horas extra que quedan"
              value={`${formatHours(meta.adjustedHours)} h · ${formatMoney(meta.adjustedOvertimeAmount)}`}
            />
            <MiniFact label="BONIFICACIONES" value={formatMoney(meta.bonusAmount)} />
          </div>
        ) : null}

        <div className="grid gap-4 xl:grid-cols-2">
          <BreakdownTable title="Original" lines={rol.adjusted.originalLines} />
          <BreakdownTable
            title="Ajustado"
            lines={rol.adjusted.adjustedLines}
            highlight
            originalMap={originalMap}
          />
        </div>
      </CardContent>
    </Card>
  )
}

function BreakdownTable({
  title,
  lines,
  highlight = false,
  originalMap,
}: {
  title: string
  lines: IncomeLine[]
  highlight?: boolean
  originalMap?: Map<string, number>
}) {
  const total = lines.find((line) => line.kind === "total")
  const body = lines.filter((line) => line.kind !== "total")

  return (
    <div>
      <h3 className="mb-2 text-sm font-medium">{title}</h3>
      <div className="overflow-hidden rounded-lg border bg-background">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Concepto</TableHead>
              <TableHead className="text-right">Valor</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {body.length === 0 ? (
              <TableRow>
                <TableCell colSpan={2} className="text-muted-foreground">
                  No hay líneas de ingresos en este Excel.
                </TableCell>
              </TableRow>
            ) : (
              body.map((line, index) => {
                const changed =
                  highlight &&
                  (line.kind === "bonificaciones" ||
                    line.kind === "horas_extra_detalle" ||
                    (originalMap && originalMap.get(line.concept) !== line.amount))
                return (
                  <TableRow
                    key={`${line.concept}-${index}`}
                    className={cn(
                      line.kind === "bonificaciones" && "bg-amber-50",
                      changed && line.kind === "horas_extra_detalle" && "bg-emerald-50"
                    )}
                  >
                    <TableCell className="whitespace-normal">
                      <span className="block font-medium">{line.concept}</span>
                      {line.hours !== undefined ? (
                        <span className="text-xs text-muted-foreground">
                          {formatHours(line.hours)} h
                          {line.percent ? ` al ${line.percent}%` : ""}
                        </span>
                      ) : null}
                    </TableCell>
                    <TableCell className="text-right font-mono">
                      {formatMoney(line.amount)}
                    </TableCell>
                  </TableRow>
                )
              })
            )}
          </TableBody>
          {total ? (
            <TableFooter>
              <TableRow>
                <TableCell>Total Ingresos</TableCell>
                <TableCell className="text-right font-mono font-semibold">
                  {formatMoney(total.amount)}
                </TableCell>
              </TableRow>
            </TableFooter>
          ) : null}
        </Table>
      </div>
    </div>
  )
}

function SummaryStat({
  label,
  value,
  hint,
}: {
  label: string
  value: string
  hint?: string
}) {
  return (
    <Card size="sm">
      <CardContent className="space-y-1">
        <p className="text-xs tracking-wide text-muted-foreground uppercase">{label}</p>
        <p className="text-2xl font-semibold tracking-tight">{value}</p>
        {hint ? <p className="text-xs text-muted-foreground">{hint}</p> : null}
      </CardContent>
    </Card>
  )
}

function MiniFact({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className="font-medium">{value}</p>
    </div>
  )
}

function EmptyGuide() {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <FileSpreadsheet className="size-4" />
          Cómo queda el desglose
        </CardTitle>
        <CardDescription>
          Ejemplo con el rol de BAQUE RONQUILLO HECTOR LUIS: 33.50 h al 50% + 67.50 h al
          100% = 101 h. El tope es 48 h.
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-4 md:grid-cols-2">
        <ExampleColumn
          title="Como viene el Excel"
          rows={[
            ["HORAS EXTRA (33.50 hrs. al 50%)", "$103.02"],
            ["HORAS EXTRA (67.50 hrs. al 100%)", "$276.76"],
            ["Suma horas extra", "$379.78"],
          ]}
        />
        <ExampleColumn
          title="Como lo deja la app"
          rows={[
            ["HORAS EXTRA (33.50 hrs. al 50%)", "$103.02"],
            ["HORAS EXTRA (14.50 hrs. al 100%)", "$59.45"],
            ["BONIFICACIONES", "$217.31"],
            ["Suma (igual)", "$379.78"],
          ]}
          emphasizeLast
        />
      </CardContent>
    </Card>
  )
}

function ExampleColumn({
  title,
  rows,
  emphasizeLast = false,
}: {
  title: string
  rows: [string, string][]
  emphasizeLast?: boolean
}) {
  return (
    <div className="rounded-lg border bg-background p-3">
      <p className="mb-2 text-sm font-medium">{title}</p>
      <ul className="space-y-1.5 text-sm">
        {rows.map(([label, value], index) => {
          const last = emphasizeLast && index === rows.length - 1
          return (
            <li
              key={label}
              className={cn(
                "flex items-start justify-between gap-3",
                label === "BONIFICACIONES" && "rounded-md bg-amber-50 px-2 py-1 font-medium"
              )}
            >
              <span className={last ? "font-medium" : "text-muted-foreground"}>{label}</span>
              <span className="font-mono">{value}</span>
            </li>
          )
        })}
      </ul>
    </div>
  )
}
