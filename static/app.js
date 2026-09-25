const fileInput = document.querySelector("#file")
const drop = document.querySelector("#drop")
const pick = document.querySelector("#pick")
const examplesBtn = document.querySelector("#examples")
const queueBox = document.querySelector("#queue")
const queueList = document.querySelector("#queue-list")
const queueCount = document.querySelector("#queue-count")
const clearQueue = document.querySelector("#clear-queue")
const processBtn = document.querySelector("#process")
const errorBox = document.querySelector("#error")
const results = document.querySelector("#results")
const capInput = document.querySelector("#cap")
const exportZip = document.querySelector("#export-zip")

const pdfInput = document.querySelector("#file-pdf")
const dropPdf = document.querySelector("#drop-pdf")
const pickPdf = document.querySelector("#pick-pdf")
const examplePdf = document.querySelector("#example-pdf")
const pdfQueue = document.querySelector("#pdf-queue")
const pdfName = document.querySelector("#pdf-name")
const clearPdf = document.querySelector("#clear-pdf")
const processPdf = document.querySelector("#process-pdf")
const extraHolidays = document.querySelector("#extra-holidays")
const pdfBatchHint = document.querySelector("#pdf-batch-hint")
const errorPdf = document.querySelector("#error-pdf")
const resultsPdf = document.querySelector("#results-pdf")
const exportAtt = document.querySelector("#export-att")
const exportAttZip = document.querySelector("#export-att-zip")
const exportPack = document.querySelector("#export-pack")
const downloads = document.querySelector("#downloads")
const readyHint = document.querySelector("#ready-hint")
const processCard = document.querySelector("#process-card")

const queue = new Map()
let batch = null
let selected = 0
let pdfFile = null
let attendance = null
let selectedAtt = 0
let packId = null

if (pick) {
  pick.addEventListener("click", (event) => {
    event.stopPropagation()
    fileInput?.click()
  })
}
drop.addEventListener("click", (event) => {
  if (event.target.closest("label, button, input")) return
  fileInput?.click()
})
fileInput.addEventListener("change", () => {
  addFiles(fileInput.files)
  fileInput.value = ""
})
;["dragenter", "dragover"].forEach((name) => {
  drop.addEventListener(name, (event) => {
    event.preventDefault()
    drop.classList.add("over")
  })
})
drop.addEventListener("dragleave", () => drop.classList.remove("over"))
drop.addEventListener("drop", (event) => {
  event.preventDefault()
  drop.classList.remove("over")
  addFiles(event.dataTransfer.files)
})
clearQueue.addEventListener("click", () => {
  queue.clear()
  renderQueue()
})
processBtn.addEventListener("click", () => void procesar())
examplesBtn.addEventListener("click", (event) => {
  event.stopPropagation()
  void loadExamples()
})

if (pickPdf) {
  pickPdf.addEventListener("click", (event) => {
    event.stopPropagation()
    pdfInput?.click()
  })
}
dropPdf.addEventListener("click", (event) => {
  if (event.target.closest("label, button, input")) return
  pdfInput?.click()
})
pdfInput.addEventListener("change", () => {
  const file = pdfInput.files?.[0] || null
  if (file && !/\.pdf$/i.test(file.name)) {
    showPdfError("Ese archivo no es un PDF. Elige ASISTENCIA AGOSTO 2026.pdf (o el del mes).")
    pdfInput.value = ""
    return
  }
  setPdfFile(file)
  pdfInput.value = ""
})
;["dragenter", "dragover"].forEach((name) => {
  dropPdf.addEventListener(name, (event) => {
    event.preventDefault()
    dropPdf.classList.add("over")
  })
})
dropPdf.addEventListener("dragleave", () => dropPdf.classList.remove("over"))
dropPdf.addEventListener("drop", (event) => {
  event.preventDefault()
  dropPdf.classList.remove("over")
  const file = [...event.dataTransfer.files].find((item) => /\.pdf$/i.test(item.name))
  if (!file) {
    showPdfError("Arrastra un PDF de asistencia (no un Excel).")
    return
  }
  showPdfError("")
  setPdfFile(file)
})
clearPdf.addEventListener("click", () => setPdfFile(null))
processPdf.addEventListener("click", () => void procesarPdf())
examplePdf.addEventListener("click", (event) => {
  event.stopPropagation()
  void loadExamplePdf()
})

function addFiles(fileList) {
  for (const file of fileList) {
    if (!/\.(xls|xlsx|xlsm)$/i.test(file.name)) continue
    queue.set(`${file.name}::${file.size}::${file.lastModified}`, file)
  }
  renderQueue()
}

function renderQueue() {
  const files = [...queue.values()]
  queueCount.textContent = String(files.length)
  queueBox.classList.toggle("hidden", files.length === 0)
  queueList.innerHTML = files
    .map(
      (file, index) =>
        `<li><span>${escapeHtml(file.name)}</span><button type="button" data-i="${index}">Quitar</button></li>`
    )
    .join("")
  queueList.querySelectorAll("button").forEach((button) => {
    button.addEventListener("click", () => {
      const keys = [...queue.keys()]
      queue.delete(keys[Number(button.dataset.i)])
      renderQueue()
    })
  })
  refreshReady()
}

function setPdfFile(file) {
  pdfFile = file && /\.pdf$/i.test(file.name) ? file : null
  pdfQueue.classList.toggle("hidden", !pdfFile)
  pdfName.textContent = pdfFile ? pdfFile.name : "PDF listo"
  refreshReady()
}

function refreshPdfHint() {
  refreshReady()
}

function refreshReady() {
  const hasRoles = queue.size > 0
  const hasPdf = Boolean(pdfFile)
  const ready = hasRoles && hasPdf
  if (processBtn) {
    processBtn.disabled = !ready
    processBtn.removeAttribute("hidden")
    processBtn.style.display = "inline-flex"
  }
  if (processCard) {
    processCard.classList.toggle("is-ready", ready)
    processCard.hidden = false
  }
  if (readyHint) {
    if (ready) {
      readyHint.textContent =
        `Listo: ${queue.size} rol(es) y ${pdfFile.name}. Los 4 de prueba llevan $350; el resto, si pasa de 48 h extra, lleva $250. En todos, HORAS EXTRA (25%) y el desglose pasan solo al 50% (también con menos de 48 h). Asistencia solo laborables.`
    } else if (hasRoles) {
      readyHint.textContent = "Ya está el rol. Falta el PDF de asistencia de todos."
    } else if (hasPdf) {
      readyHint.textContent = "Ya está la asistencia. Falta el Excel original del operario."
    } else {
      readyHint.textContent = "Falta el rol y el PDF. Cuando estén los dos, se procesan juntos."
    }
  }
  if (pdfBatchHint) {
    const n = queue.size
    pdfBatchHint.textContent = hasRoles
      ? `Se cruzará con ${n} rol(es) y se les cambiarán las horas a esos operarios en el PDF.`
      : "Este PDF tiene a todos. Las horas se cambian solo a los operarios de los roles que subas."
  }
}

async function loadExamples() {
  const names = [
    "Rol_8_CARLOS BAQUE.xlsx",
    "Rol_8_GUIDO BAQUE.xlsx",
    "Rol_8_HECTOR BAQUE.xlsx",
    "Rol_8_ALEXIS GUARANDA.xlsx",
  ]
  showError("")
  try {
    const files = await Promise.all(
      names.map(async (name) => {
        const response = await fetch(`/ejemplos/${encodeURIComponent(name)}`)
        if (!response.ok) throw new Error("No pude cargar los ejemplos")
        const blob = await response.blob()
        return new File([blob], name, { type: blob.type })
      })
    )
    addFiles(files)
    const pdfName = "ASISTENCIA AGOSTO 2026.pdf"
    const pdfResponse = await fetch(`/ejemplos/${encodeURIComponent(pdfName)}`)
    if (!pdfResponse.ok) throw new Error("No pude cargar el PDF de ejemplo")
    const pdfBlob = await pdfResponse.blob()
    setPdfFile(new File([pdfBlob], pdfName, { type: "application/pdf" }))
    await procesar()
  } catch (error) {
    showError(error.message)
  }
}

async function loadExamplePdf() {
  showPdfError("")
  try {
    const name = "ASISTENCIA AGOSTO 2026.pdf"
    const response = await fetch(`/ejemplos/${encodeURIComponent(name)}`)
    if (!response.ok) throw new Error("No pude cargar el PDF de ejemplo")
    const blob = await response.blob()
    setPdfFile(new File([blob], name, { type: "application/pdf" }))
  } catch (error) {
    showPdfError(error.message)
  }
}

const CHUNK_SIZE = 5

async function procesar() {
  const files = [...queue.values()]
  if (!files.length) {
    showError("Primero agrega el Excel original del operario.")
    return
  }
  if (!pdfFile) {
    showError("También agrega el PDF de asistencia de todos.")
    return
  }
  showError("")
  showPdfError("")
  processBtn.disabled = true
  processBtn.textContent = "Leyendo el rol original y la asistencia…"
  batch = null
  attendance = null
  packId = null

  try {
    const body = new FormData()
    body.set("cap", capInput.value || "48")
    files.forEach((file) => body.append("files", file, file.name))
    body.append("attendance", pdfFile, pdfFile.name)
    if (extraHolidays.value.trim()) body.set("extra_holidays", extraHolidays.value.trim())

    let response
    try {
      response = await fetch("/api/procesar-todo", { method: "POST", body })
    } catch {
      throw new Error(
        "Se perdió la conexión con el programa. Revisa que la ventana siga abierta y vuelve a intentar."
      )
    }
    const data = await response.json().catch(() => ({}))
    if (!response.ok) {
      throw new Error(data.detail || "No pude procesar el rol y la asistencia")
    }
    batch = data
    attendance = data.attendance
    packId = data.packId
    selected = 0
    selectedAtt = 0
    syncAttendanceToRol()
    renderResults()
    renderAttendance()
    avisarErroresDeLectura()
    refreshReady()
  } catch (error) {
    showError(error.message)
  } finally {
    processBtn.textContent = "Procesar rol y ajustar asistencia"
    refreshReady()
  }
}

async function enviarTanda(chunk, batchId) {
  const body = new FormData()
  body.set("cap", capInput.value || "48")
  if (batchId) body.set("batch_id", batchId)
  chunk.forEach((file) => body.append("files", file, file.name))

  let response
  try {
    response = await fetch("/api/procesar", { method: "POST", body })
  } catch {
    throw new Error(
      `Se perdió la conexión con el programa al procesar "${chunk[0].name}". ` +
        "Revisa que la ventana donde corre la app siga abierta y vuelve a intentar."
    )
  }

  const data = await response.json().catch(() => ({}))
  if (!response.ok) {
    throw new Error(data.detail || "No se pudieron procesar los Excel")
  }
  return data
}

async function procesarPdf() {
  if (!pdfFile) {
    showPdfError("Agrega primero el PDF de asistencia.")
    return
  }
  showPdfError("")
  processPdf.disabled = true
  processPdf.textContent = "Leyendo el PDF…"
  const body = new FormData()
  body.append("file", pdfFile, pdfFile.name)
  if (batch?.batchId) body.set("batch_id", batch.batchId)
  if (extraHolidays.value.trim()) body.set("extra_holidays", extraHolidays.value.trim())
  try {
    const response = await fetch("/api/asistencia", { method: "POST", body })
    const data = await response.json().catch(() => ({}))
    if (!response.ok) {
      throw new Error(data.detail || "No pude leer el PDF de asistencia")
    }
    attendance = data
    selectedAtt = 0
    renderAttendance()
  } catch (error) {
    showPdfError(error.message)
  } finally {
    processPdf.disabled = false
    processPdf.textContent = "Ajustar asistencia al rol y armar Excel"
  }
}

function avisarErroresDeLectura() {
  if (!batch) return
  const fallidos = batch.roles.filter((rol) => rol.error)
  if (!fallidos.length) return
  const nombres = fallidos.slice(0, 3).map((rol) => rol.fileName).join(", ")
  const resto = fallidos.length > 3 ? ` y ${fallidos.length - 3} más` : ""
  showError(
    `No pude leer ${fallidos.length} archivo(s): ${nombres}${resto}. ` +
      "Los demás sí se procesaron y puedes exportarlos."
  )
}

function renderResults() {
  results.classList.remove("hidden")
  document.querySelector("#stat-count").textContent = String(batch.count)
  document.querySelector("#stat-changed").textContent = String(batch.changedCount)
  document.querySelector("#stat-bonus").textContent = money(batch.bonusTotal)
  const exportables = batch.count - (batch.errorCount || 0)
  if (exportables === 1) {
    const index = batch.roles.findIndex((rol) => !rol.error)
    exportZip.href = `/api/export/${batch.batchId}/${index}.xlsx`
    exportZip.textContent = "Descargar rol actualizado"
  } else {
    exportZip.href = `/api/export/${batch.batchId}.zip`
    exportZip.textContent = `Descargar ${exportables} roles actualizados`
  }
  if (downloads) {
    const ready = Boolean(batch?.batchId && attendance?.attendanceId)
    downloads.classList.toggle("hidden", !ready)
  }
  if (exportPack && packId) {
    exportPack.href = `/api/paquete/${packId}.zip`
    exportPack.textContent = "Descargar ambos (ZIP)"
  }

  const list = document.querySelector("#employee-list")
  list.innerHTML = batch.roles
    .map((rol, index) => {
      const hours = rol.meta?.original_hours ?? 0
      const changed = rol.meta?.changed
      const bonus = rol.meta?.bonus_amount ?? 0
      return `<button type="button" class="emp ${index === selected ? "active" : ""}" data-i="${index}">
        ${escapeHtml(rol.employeeName)}
        <small>${rol.error ? "Error de lectura" : changed ? `${hours.toFixed(2)} h extra · +$${bonus.toFixed(0)} bono` : `${hours.toFixed(2)} h extra`}</small>
      </button>`
    })
    .join("")
  list.querySelectorAll(".emp").forEach((button) => {
    button.addEventListener("click", () => {
      selected = Number(button.dataset.i)
      syncAttendanceToRol()
      renderResults()
      if (attendance) renderAttendance()
    })
  })
  renderDetail()
}

function syncAttendanceToRol() {
  if (!attendance || !batch?.roles[selected]) return
  const name = batch.roles[selected].employeeName
  const rec = attendance.reconcile.find(
    (row) => namesLoose(row.employeeName, name) || namesLoose(row.attendanceName, name)
  )
  const target = rec?.attendanceName || name
  const index = attendance.employees.findIndex(
    (emp) => namesLoose(emp.name, target) || namesLoose(emp.name, name)
  )
  if (index >= 0) selectedAtt = index
}

function renderDetail() {
  const rol = batch.roles[selected]
  const detail = document.querySelector("#detail")
  if (!rol) {
    detail.innerHTML = ""
    return
  }
  if (rol.error) {
    detail.innerHTML = `<h2>${escapeHtml(rol.employeeName)}</h2><p class="error">${escapeHtml(rol.error)}</p>`
    return
  }
  const meta = rol.meta
  detail.innerHTML = `
    <div class="row-head">
      <div>
        <h2>${escapeHtml(rol.employeeName)}</h2>
        <p class="muted">${escapeHtml(rol.fileName)}</p>
      </div>
      <div>
        <span class="badge ${meta.changed ? "warn" : ""}">${meta.changed ? `+$${Number(meta.bonus_amount || 0).toFixed(0)} bonificación` : "Sin cambios"}</span>
        <a class="btn btn-ghost" href="/api/export/${batch.batchId}/${selected}.xlsx">Descargar este Excel</a>
      </div>
    </div>
    <div class="note">${escapeHtml(meta.note)}</div>
    ${
      meta.changed
        ? `<div class="facts">
            <div><span>Horas extra (recalculadas)</span><strong>${meta.adjusted_hours.toFixed(2)} h · ${money(meta.adjusted_overtime_amount)}</strong></div>
            <div><span>Valor original de extras</span><strong>${meta.original_hours.toFixed(2)} h · ${money(meta.original_overtime_amount)}</strong></div>
            <div><span>BONIFICACIONES</span><strong>${money(meta.bonus_amount)}</strong></div>
          </div>`
        : ""
    }
    <div class="tables">
      ${table("Original", rol.originalLines)}
      ${table("Ajustado", rol.adjustedLines, true)}
    </div>
  `
}

function renderAttendance() {
  resultsPdf.classList.remove("hidden")
  document.querySelector("#stat-att-count").textContent = String(attendance.employeeCount)
  document.querySelector("#stat-att-ot").textContent = String(attendance.overtimeCount)
  document.querySelector("#stat-att-ok").textContent = String(attendance.matchCount)
  document.querySelector("#stat-att-bad").textContent = String(attendance.mismatchCount)
  exportAtt.href = `/api/asistencia/${attendance.attendanceId}.xlsx`
  exportAtt.textContent = `Descargar ${attendance.downloadName || attendance.fileName.replace(/\.pdf$/i, " MODIFICADO.xlsx")}`
  if (exportAttZip) {
    exportAttZip.href = `/api/asistencia/${attendance.attendanceId}/operarios.zip`
    exportAttZip.textContent = `Un Excel por operario (${attendance.employeeCount})`
  }
  document.querySelector("#att-period").textContent =
    `${attendance.company}. ${attendance.periodLabel}. ` +
    (attendance.hasPayrollBatch
      ? `Asistencia modificada: ${attendance.matchCount} operarios coinciden con las horas del rol (50%, 25% y 100%).`
      : "Procesa primero los roles para cruzar esas extras al 50%, 25% y 100%.")

  const list = document.querySelector("#att-employee-list")
  list.innerHTML = attendance.employees
    .map((emp, index) => {
      const extra = emp.extra50 + emp.extra25 + emp.extra100
      const rec = attendance.reconcile.find((row) => namesLoose(row.attendanceName, emp.name) || namesLoose(row.employeeName, emp.name))
      let mark = ""
      if (rec?.hasPayrollOvertime) {
        mark = rec.coincides ? " · coincide con el rol" : " · no coincide"
      } else if (emp.adjustedToRol) {
        mark = " · horas iguales al rol"
      }
      return `<button type="button" class="emp ${index === selectedAtt ? "active" : ""}" data-i="${index}">
        ${escapeHtml(emp.name)}
        <small>${extra.toFixed(2)} h extra · 50% ${emp.extra50.toFixed(2)} · 25% ${emp.extra25.toFixed(2)} · 100% ${emp.extra100.toFixed(2)}${mark}</small>
      </button>`
    })
    .join("")
  list.querySelectorAll(".emp").forEach((button) => {
    button.addEventListener("click", () => {
      selectedAtt = Number(button.dataset.i)
      renderAttendance()
    })
  })
  renderAttDetail()
}

function renderAttDetail() {
  const emp = attendance.employees[selectedAtt]
  const detail = document.querySelector("#att-detail")
  if (!emp) {
    detail.innerHTML = ""
    return
  }
  const rec = attendance.reconcile.find((row) => namesLoose(row.attendanceName, emp.name) || namesLoose(row.employeeName, emp.name))
  const days = emp.days
    .map((day) => {
      const klass = day.extra100 ? "rate-bad" : day.extra25 ? "overtime" : day.extra50 ? "bonus" : ""
      return `<tr class="${klass}">
        <td>${escapeHtml(day.date)}<small class="muted"> ${escapeHtml(day.weekday)}</small></td>
        <td>${escapeHtml(day.clockIn || "—")} – ${escapeHtml(day.clockOut || "—")}</td>
        <td class="num">${day.extra50.toFixed(2)}</td>
        <td class="num">${day.extra25.toFixed(2)}</td>
        <td class="num">${day.extra100.toFixed(2)}</td>
        <td>${escapeHtml(day.note || "")}</td>
      </tr>`
    })
    .join("")

  const recHtml = rec
    ? `<div class="note">${escapeHtml(rec.note)}</div>
       <table>
         <thead><tr><th>%</th><th>Horas del rol</th><th>Horas asistencia</th><th>Diferencia</th></tr></thead>
         <tbody>
           ${rec.rates
             .map(
               (rate) =>
                 `<tr class="${rate.coincides ? "rate-ok" : "rate-bad"}"><td>${rate.percent}%</td>
                  <td class="num">${rate.payroll_hours.toFixed(2)} h</td>
                  <td class="num">${rate.attendance_hours.toFixed(2)} h</td>
                  <td class="num">${rate.delta_hours.toFixed(2)} h</td></tr>`
             )
             .join("")}
         </tbody>
       </table>`
    : `<p class="muted">Este operario no tiene un rol en el primer análisis, o todavía no procesas los Excel.</p>`

  detail.innerHTML = `
    <div class="row-head">
      <div>
        <h2>${escapeHtml(emp.name)}</h2>
        <p class="muted">${escapeHtml(emp.department || "Asistencia")} ${emp.employeeId ? "· " + escapeHtml(emp.employeeId) : ""}</p>
      </div>
      <div>
        <span class="badge ${recBadgeClass(rec, emp)}">${recBadgeText(rec, emp)}</span>
        <a class="btn btn-ghost" href="/api/asistencia/${attendance.attendanceId}/${selectedAtt}.xlsx">Descargar Excel de ${escapeHtml(emp.name)}</a>
      </div>
    </div>
    <div class="facts">
      <div><span>50% del rol</span><strong>${emp.extra50.toFixed(2)} h</strong></div>
      <div><span>25% del rol</span><strong>${emp.extra25.toFixed(2)} h</strong></div>
      <div><span>100% del rol</span><strong>${emp.extra100.toFixed(2)} h</strong></div>
    </div>
    ${recHtml}
    <p class="legend">Amarillo: extra 50%. Verde: se quedó de noche (25%). Rosa: sábado, domingo o feriado (100%).</p>
    <table class="day-table">
      <thead><tr><th>Fecha</th><th>Marcas</th><th>50%</th><th>25%</th><th>100%</th><th>Nota</th></tr></thead>
      <tbody>${days}</tbody>
    </table>
  `
}

function namesLoose(left, right) {
  if (!left || !right) return false
  return String(left).toUpperCase() === String(right).toUpperCase()
}

function table(title, lines, highlight = false) {
  const body = lines.filter((line) => line.kind !== "total")
  const total = lines.find((line) => line.kind === "total")
  const rows = body
    .map((line) => {
      const klass = line.kind === "bonificaciones" ? "bonus" : highlight && line.kind === "horas_extra_detalle" ? "overtime" : ""
      const extra = line.hours != null ? `<small class="muted">${Number(line.hours).toFixed(2)} h${line.percent ? ` al ${line.percent}%` : ""}</small>` : ""
      return `<tr class="${klass}"><td>${escapeHtml(line.concept)}${extra}</td><td class="num">${money(line.amount)}</td></tr>`
    })
    .join("")
  const foot = total
    ? `<tfoot><tr><td>Total Ingresos</td><td class="num">${money(total.amount)}</td></tr></tfoot>`
    : ""
  return `<div><h3>${title}</h3><table><thead><tr><th>Concepto</th><th>Valor</th></tr></thead><tbody>${rows}</tbody>${foot}</table></div>`
}

function recBadgeClass(rec, emp) {
  if (emp.adjustedToRol || (rec && rec.hasPayrollOvertime && rec.coincides)) return "ok"
  if (rec && rec.hasPayrollOvertime && !rec.coincides) return "bad"
  return ""
}

function recBadgeText(rec, emp) {
  if (emp.adjustedToRol) return "Horas iguales al rol"
  if (rec?.hasPayrollOvertime) return rec.coincides ? "Coincide con el rol" : "No coincide"
  return "Solo asistencia (sin rol)"
}

function money(value) {
  return new Intl.NumberFormat("es-EC", { style: "currency", currency: "USD" }).format(Number(value) || 0)
}

function showError(message) {
  errorBox.textContent = message
  errorBox.classList.toggle("hidden", !message)
}

function showPdfError(message) {
  errorPdf.textContent = message
  errorPdf.classList.toggle("hidden", !message)
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
}

refreshReady()
