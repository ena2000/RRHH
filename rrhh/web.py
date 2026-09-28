from __future__ import annotations

import logging
import time
import uuid
from pathlib import Path

from contextlib import asynccontextmanager

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from rrhh.asistencia import reconcile_with_roles
from rrhh.asistencia_ajuste import apply_roles_to_attendance
from rrhh.asistencia_excel import (
    attendance_export_name,
    build_attendance_workbook,
    build_employees_zip,
    build_one_employee_workbook,
    employee_export_name,
)
from rrhh.asistencia_pdf import parse_attendance_pdf
from rrhh.asistencia_sample import write_sample_asistencia
from rrhh.excel import build_adjusted_workbook, process_rol_files, write_example_files
from rrhh.export_zip import build_pack_zip, build_zip
from rrhh.feriados import parse_extra_holidays
from rrhh.models import ProcessedRol
from rrhh.money import round2, sum_amounts
from rrhh.redistribute import DEFAULT_OVERTIME_CAP

logger = logging.getLogger("rrhh")

ROOT = Path(__file__).resolve().parent.parent
EJEMPLOS = ROOT / "ejemplos"
TEMPLATES = ROOT / "templates"
STATIC = ROOT / "static"

MAX_FILE_BYTES = 30 * 1024 * 1024
MAX_ROLES_PER_BATCH = 400

@asynccontextmanager
async def lifespan(_app: FastAPI):
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    try:
        write_example_files(EJEMPLOS)
    except OSError:
        logger.warning("No pude actualizar los Excel de ejemplo (archivo en uso).")
    try:
        write_sample_asistencia(EJEMPLOS)
    except OSError:
        logger.warning("No pude actualizar el PDF de ejemplo (archivo en uso).")
    yield


app = FastAPI(title="RRHH — Ajuste de horas extra", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")

BATCHES: dict[str, dict] = {}
ASISTENCIAS: dict[str, dict] = {}
PACKS: dict[str, dict] = {}
BATCH_TTL_SECONDS = 60 * 60


@app.get("/", response_class=HTMLResponse)
def home() -> str:
    return (TEMPLATES / "index.html").read_text(encoding="utf-8")


@app.get("/ejemplos/{file_name}")
def ejemplo(file_name: str):
    base = EJEMPLOS.resolve()
    path = (base / file_name).resolve()
    if path.parent != base or not path.is_file():
        raise HTTPException(status_code=404, detail="Ejemplo no encontrado")
    media = "application/pdf" if path.suffix.lower() == ".pdf" else (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    return FileResponse(path, media_type=media, filename=file_name)


@app.post("/api/procesar")
async def procesar(
    files: list[UploadFile] = File(...),
    cap: float = Form(DEFAULT_OVERTIME_CAP),
    batch_id: str | None = Form(None),
):
    excel_files: list[tuple[str, bytes]] = []
    skipped: list[str] = []
    for upload in files:
        name = upload.filename or "rol.xlsx"
        if not name.lower().endswith((".xls", ".xlsx", ".xlsm")):
            skipped.append(name)
            continue
        data = await upload.read()
        if len(data) > MAX_FILE_BYTES:
            skipped.append(name)
            continue
        excel_files.append((name, data))

    if not excel_files:
        raise HTTPException(
            status_code=400,
            detail="Sube archivos Excel (.xls o .xlsx) de roles de pago.",
        )

    _purge_batches()
    batch = BATCHES.get(batch_id) if batch_id else None
    roles: list[ProcessedRol] = list(batch["roles"]) if batch else []
    if len(roles) + len(excel_files) > MAX_ROLES_PER_BATCH:
        raise HTTPException(
            status_code=400,
            detail=f"Máximo {MAX_ROLES_PER_BATCH} roles por lote.",
        )

    try:
        nuevos = await run_in_threadpool(process_rol_files, excel_files, cap)
    except Exception:
        logger.exception("Falló el procesamiento del lote")
        raise HTTPException(
            status_code=500,
            detail="No pude procesar ese grupo de Excel. Revisa la terminal para ver el detalle.",
        )

    roles.extend(nuevos)
    current_id = batch_id if batch else uuid.uuid4().hex
    BATCHES[current_id] = {"created": time.time(), "cap": cap, "roles": roles}

    for rol in nuevos:
        if rol.error:
            logger.warning("Rol con problema: %s", rol.error)
    logger.info("Lote %s: %d roles en total", current_id[:8], len(roles))

    changed = [rol for rol in roles if rol.adjusted.meta.changed]
    return {
        "batchId": current_id,
        "cap": cap,
        "count": len(roles),
        "changedCount": len(changed),
        "errorCount": len([rol for rol in roles if rol.error]),
        "skipped": skipped,
        "bonusTotal": round2(sum_amounts([rol.adjusted.meta.bonus_amount for rol in roles])),
        "roles": [rol.preview() for rol in roles],
    }


@app.post("/api/procesar-todo")
async def procesar_todo(
    files: list[UploadFile] = File(...),
    attendance: UploadFile = File(...),
    cap: float = Form(DEFAULT_OVERTIME_CAP),
    extra_holidays: str | None = Form(None),
):
    roles_payload = await procesar(files=files, cap=cap, batch_id=None)
    batch_id = roles_payload["batchId"]
    att_payload = await procesar_asistencia(
        file=attendance,
        batch_id=batch_id,
        extra_holidays=extra_holidays,
    )
    pack_id = uuid.uuid4().hex
    PACKS[pack_id] = {
        "created": time.time(),
        "batch_id": batch_id,
        "attendance_id": att_payload["attendanceId"],
    }
    return {
        **roles_payload,
        "attendance": att_payload,
        "attendanceId": att_payload["attendanceId"],
        "packId": pack_id,
        "packName": "rol-y-asistencia.zip",
    }


@app.get("/api/paquete/{pack_id}.zip")
async def export_pack(pack_id: str):
    pack = PACKS.get(pack_id)
    if not pack:
        raise HTTPException(status_code=404, detail="Ese paquete ya no está disponible. Vuelve a procesar.")
    batch = BATCHES.get(pack["batch_id"])
    item = ASISTENCIAS.get(pack["attendance_id"])
    if not batch or not item:
        raise HTTPException(status_code=404, detail="Ese paquete ya no está disponible. Vuelve a procesar.")
    usable = [rol for rol in batch["roles"] if not rol.error]
    if not usable:
        raise HTTPException(status_code=400, detail="No hay roles válidos para exportar.")
    payload = await run_in_threadpool(
        build_pack_zip, usable, item["xlsx"], item["download_name"]
    )
    return Response(
        content=payload,
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="rol-y-asistencia.zip"'},
    )


@app.get("/api/export/{batch_id}.zip")
async def export_zip(batch_id: str):
    batch = BATCHES.get(batch_id)
    if not batch:
        raise HTTPException(status_code=404, detail="El lote ya no está disponible. Vuelve a procesar los Excel.")
    roles: list[ProcessedRol] = batch["roles"]
    usable = [rol for rol in roles if not rol.error]
    if not usable:
        raise HTTPException(status_code=400, detail="No hay roles válidos para exportar.")
    payload = await run_in_threadpool(build_zip, usable)
    filename = f"roles-ajustados-{len(usable)}.zip"
    return Response(
        content=payload,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/export/{batch_id}/{index}.xlsx")
async def export_one(batch_id: str, index: int):
    batch = BATCHES.get(batch_id)
    if not batch:
        raise HTTPException(status_code=404, detail="El lote ya no está disponible. Vuelve a procesar los Excel.")
    roles: list[ProcessedRol] = batch["roles"]
    if index < 0 or index >= len(roles):
        raise HTTPException(status_code=404, detail="Rol no encontrado")
    rol = roles[index]
    if rol.error:
        raise HTTPException(status_code=400, detail=rol.error)

    payload = await run_in_threadpool(build_adjusted_workbook, rol)
    return Response(
        content=payload,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{rol.output_file_name}"'},
    )


@app.post("/api/asistencia")
async def procesar_asistencia(
    file: UploadFile = File(...),
    batch_id: str | None = Form(None),
    extra_holidays: str | None = Form(None),
):
    name = file.filename or "asistencia.pdf"
    if not name.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Sube el PDF de asistencia del mes.")
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="El PDF está vacío.")
    if len(data) > MAX_FILE_BYTES:
        raise HTTPException(status_code=400, detail="El PDF pesa demasiado (máximo 30 MB).")

    _purge_batches()
    year_guess = 2026
    extra = parse_extra_holidays(extra_holidays, year_guess)

    try:
        report = await run_in_threadpool(parse_attendance_pdf, name, data, extra)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        logger.exception("Falló la lectura del PDF de asistencia")
        raise HTTPException(
            status_code=500,
            detail="No pude leer ese PDF. Revisa que tenga texto (no una foto) y vuelve a intentar.",
        ) from None

    extra = parse_extra_holidays(extra_holidays, report.year or year_guess)
    if extra:
        from rrhh.asistencia import classify_report

        report = classify_report(report, extra)

    roles: list[ProcessedRol] = []
    if batch_id and batch_id in BATCHES:
        roles = list(BATCHES[batch_id]["roles"])
        cap = float(BATCHES[batch_id].get("cap") or DEFAULT_OVERTIME_CAP)
        apply_roles_to_attendance(report, roles, cap, extra_holidays=extra)
    reconcile = reconcile_with_roles(report, roles)
    workbook = build_attendance_workbook(report, reconcile)
    download_name = attendance_export_name(name, modified=bool(roles) or report.modified)
    current_id = uuid.uuid4().hex
    ASISTENCIAS[current_id] = {
        "created": time.time(),
        "report": report,
        "reconcile": reconcile,
        "xlsx": workbook,
        "download_name": download_name,
    }
    preview = report.to_preview(reconcile)
    preview["attendanceId"] = current_id
    preview["batchId"] = batch_id
    preview["hasPayrollBatch"] = bool(roles)
    preview["downloadName"] = download_name
    return preview


@app.get("/api/asistencia/{attendance_id}.xlsx")
def export_asistencia(attendance_id: str):
    item = ASISTENCIAS.get(attendance_id)
    if not item:
        raise HTTPException(status_code=404, detail="Esa asistencia ya no está disponible. Vuelve a subir el PDF.")
    return Response(
        content=item["xlsx"],
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{item["download_name"]}"'},
    )


@app.get("/api/asistencia/{attendance_id}/operarios.zip")
def export_asistencia_zip(attendance_id: str):
    item = ASISTENCIAS.get(attendance_id)
    if not item:
        raise HTTPException(status_code=404, detail="Esa asistencia ya no está disponible. Vuelve a subir el PDF.")
    payload = build_employees_zip(item["report"], item["reconcile"])
    stem = item["download_name"].rsplit(".", 1)[0]
    return Response(
        content=payload,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{stem} POR OPERARIO.zip"'},
    )


@app.get("/api/asistencia/{attendance_id}/{index}.xlsx")
def export_one_employee(attendance_id: str, index: int):
    item = ASISTENCIAS.get(attendance_id)
    if not item:
        raise HTTPException(status_code=404, detail="Esa asistencia ya no está disponible. Vuelve a subir el PDF.")
    employees = item["report"].employees
    if index < 0 or index >= len(employees):
        raise HTTPException(status_code=404, detail="Operario no encontrado")
    employee = employees[index]
    payload = build_one_employee_workbook(item["report"], employee, item["reconcile"])
    filename = employee_export_name(item["report"].file_name, employee.name)
    return Response(
        content=payload,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _purge_batches() -> None:
    now = time.time()
    expired = [key for key, value in BATCHES.items() if now - value["created"] > BATCH_TTL_SECONDS]
    for key in expired:
        BATCHES.pop(key, None)
    expired_att = [key for key, value in ASISTENCIAS.items() if now - value["created"] > BATCH_TTL_SECONDS]
    for key in expired_att:
        ASISTENCIAS.pop(key, None)
    expired_packs = [key for key, value in PACKS.items() if now - value["created"] > BATCH_TTL_SECONDS]
    for key in expired_packs:
        PACKS.pop(key, None)
