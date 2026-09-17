from __future__ import annotations

import time
import uuid
from pathlib import Path

from contextlib import asynccontextmanager

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles

from rrhh.excel import process_rol_files, write_example_files
from rrhh.export_zip import build_zip
from rrhh.models import ProcessedRol
from rrhh.money import round2, sum_amounts
from rrhh.redistribute import DEFAULT_OVERTIME_CAP

ROOT = Path(__file__).resolve().parent.parent
EJEMPLOS = ROOT / "ejemplos"
TEMPLATES = ROOT / "templates"
STATIC = ROOT / "static"

@asynccontextmanager
async def lifespan(_app: FastAPI):
    write_example_files(EJEMPLOS)
    yield


app = FastAPI(title="RRHH — Ajuste de horas extra", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")

BATCHES: dict[str, dict] = {}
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
    return FileResponse(
        path,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename=file_name,
    )


@app.post("/api/procesar")
async def procesar(
    files: list[UploadFile] = File(...),
    cap: float = Form(DEFAULT_OVERTIME_CAP),
):
    excel_files: list[tuple[str, bytes]] = []
    for upload in files:
        name = upload.filename or "rol.xlsx"
        if not name.lower().endswith((".xls", ".xlsx", ".xlsm")):
            continue
        excel_files.append((name, await upload.read()))

    if not excel_files:
        raise HTTPException(status_code=400, detail="Sube archivos Excel (.xls o .xlsx) de roles de pago.")
    if len(excel_files) > 250:
        raise HTTPException(status_code=400, detail="Máximo 250 roles por lote.")

    roles = process_rol_files(excel_files, cap)
    _purge_batches()
    batch_id = uuid.uuid4().hex
    BATCHES[batch_id] = {"created": time.time(), "cap": cap, "roles": roles}

    changed = [rol for rol in roles if rol.adjusted.meta.changed]
    return {
        "batchId": batch_id,
        "cap": cap,
        "count": len(roles),
        "changedCount": len(changed),
        "bonusTotal": round2(sum_amounts([rol.adjusted.meta.bonus_amount for rol in roles])),
        "roles": [rol.preview() for rol in roles],
    }


@app.get("/api/export/{batch_id}.zip")
def export_zip(batch_id: str):
    batch = BATCHES.get(batch_id)
    if not batch:
        raise HTTPException(status_code=404, detail="El lote ya no está disponible. Vuelve a procesar los Excel.")
    roles: list[ProcessedRol] = batch["roles"]
    usable = [rol for rol in roles if not rol.error]
    if not usable:
        raise HTTPException(status_code=400, detail="No hay roles válidos para exportar.")
    payload = build_zip(usable)
    count = len(usable)
    filename = f"roles-ajustados-{count}.zip"
    return Response(
        content=payload,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/export/{batch_id}/{index}.xlsx")
def export_one(batch_id: str, index: int):
    batch = BATCHES.get(batch_id)
    if not batch:
        raise HTTPException(status_code=404, detail="El lote ya no está disponible. Vuelve a procesar los Excel.")
    roles: list[ProcessedRol] = batch["roles"]
    if index < 0 or index >= len(roles):
        raise HTTPException(status_code=404, detail="Rol no encontrado")
    rol = roles[index]
    if rol.error:
        raise HTTPException(status_code=400, detail=rol.error)
    from rrhh.excel import build_adjusted_workbook

    payload = build_adjusted_workbook(rol)
    return Response(
        content=payload,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{rol.output_file_name}"'},
    )


def _purge_batches() -> None:
    now = time.time()
    expired = [key for key, value in BATCHES.items() if now - value["created"] > BATCH_TTL_SECONDS]
    for key in expired:
        BATCHES.pop(key, None)
