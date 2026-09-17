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

const queue = new Map()
let batch = null
let selected = 0

pick.addEventListener("click", (event) => {
  event.stopPropagation()
  fileInput.click()
})
drop.addEventListener("click", () => fileInput.click())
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
}

async function loadExamples() {
  const names = [
    "Rol_8_BAQUE RONQUILLO HECTOR LUIS.xlsx",
    "Rol_8_CASTRO MENDEZ LUIS ALBERTO.xlsx",
    "Rol_8_PEREZ ANDRADE MARIA JOSE.xlsx",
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
    await procesar()
  } catch (error) {
    showError(error.message)
  }
}

async function procesar() {
  const files = [...queue.values()]
  if (!files.length) {
    showError("Agrega primero los Excel del mes.")
    return
  }
  showError("")
  processBtn.disabled = true
  processBtn.textContent = `Procesando ${files.length} roles…`
  try {
    const body = new FormData()
    body.set("cap", capInput.value || "48")
    files.forEach((file) => body.append("files", file, file.name))
    const response = await fetch("/api/procesar", { method: "POST", body })
    const data = await response.json()
    if (!response.ok) throw new Error(data.detail || "No se pudieron procesar los Excel")
    batch = data
    selected = 0
    renderResults()
  } catch (error) {
    showError(error.message)
  } finally {
    processBtn.disabled = false
    processBtn.textContent = "Procesar todos los roles"
  }
}

function renderResults() {
  results.classList.remove("hidden")
  document.querySelector("#stat-count").textContent = String(batch.count)
  document.querySelector("#stat-changed").textContent = String(batch.changedCount)
  document.querySelector("#stat-bonus").textContent = money(batch.bonusTotal)
  exportZip.href = `/api/export/${batch.batchId}.zip`
  exportZip.textContent = `Exportar ${batch.count} Excel a ZIP`

  const list = document.querySelector("#employee-list")
  list.innerHTML = batch.roles
    .map((rol, index) => {
      const hours = rol.meta?.original_hours ?? 0
      const changed = rol.meta?.changed
      return `<button type="button" class="emp ${index === selected ? "active" : ""}" data-i="${index}">
        ${escapeHtml(rol.employeeName)}
        <small>${rol.error ? "Error de lectura" : changed ? `${hours.toFixed(2)} h extra · ajustado` : `${hours.toFixed(2)} h extra`}</small>
      </button>`
    })
    .join("")
  list.querySelectorAll(".emp").forEach((button) => {
    button.addEventListener("click", () => {
      selected = Number(button.dataset.i)
      renderResults()
    })
  })
  renderDetail()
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
        <span class="badge ${meta.changed ? "warn" : ""}">${meta.changed ? "Ajustado" : "Sin cambios"}</span>
        <a class="btn btn-ghost" href="/api/export/${batch.batchId}/${selected}.xlsx">Descargar este Excel</a>
      </div>
    </div>
    <div class="note">${escapeHtml(meta.note)}</div>
    ${
      meta.changed
        ? `<div class="facts">
            <div><span>Horas extra originales</span><strong>${meta.original_hours.toFixed(2)} h · ${money(meta.original_overtime_amount)}</strong></div>
            <div><span>Horas extra que quedan</span><strong>${meta.adjusted_hours.toFixed(2)} h · ${money(meta.adjusted_overtime_amount)}</strong></div>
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

function money(value) {
  return new Intl.NumberFormat("es-EC", { style: "currency", currency: "USD" }).format(Number(value) || 0)
}

function showError(message) {
  errorBox.textContent = message
  errorBox.classList.toggle("hidden", !message)
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
}
