"""Rutas FastAPI para gestión de lotes y calidad de datos (P5 y resumen público)."""
from __future__ import annotations

import re
import shutil
import tempfile
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel

from src.api.auth import requiere_funcionario
from src.rutas import lote_activo
from src.limpieza.motor import (
    DIR_LOTES,
    DIR_RAW,
    aprobar_lote,
    listar_lotes,
    obtener_bitacora,
    obtener_cuarentena,
    obtener_informe,
    obtener_informe_publico,
    procesar_lote,
    resolver_cuarentena,
)

router = APIRouter(tags=["calidad-lotes"])


class DecisionCuarentena(BaseModel):
    accion: str
    valor: str | None = None
    regla: str | None = None
    campo: str | None = None
    puntaje_sugerencia: float | None = None


class SolicitudAprobar(BaseModel):
    usuario: str = "funcionario"


def _sanitizar_id(texto: str) -> str:
    limpio = re.sub(r"[^a-zA-Z0-9_-]+", "-", texto.strip()).strip("-")
    return limpio or f"lote-{datetime.now().strftime('%Y%m%d-%H%M%S')}"


def _clasificar_archivo(campo_form: str, nombre_archivo: str) -> str | None:
    clave_c = f"{campo_form} {nombre_archivo}".lower()
    suf = Path(nombre_archivo).suffix.lower()
    if suf not in (".csv", ".xlsx", ".xls", ".geojson", ".json"):
        return None
    if suf in (".geojson", ".json") or "zona" in clave_c:
        return "zonas_amenaza.geojson"
    ext = ".xlsx" if suf in (".xlsx", ".xls") else ".csv"
    if "inmueble" in clave_c:
        return f"inmuebles{ext}"
    if "hogar" in clave_c:
        return f"hogares{ext}"
    if "evento" in clave_c:
        return f"eventos{ext}"
    if "lluvia" in clave_c:
        return f"lluvia{ext}"
    return None


@router.get("/api/lotes")
def api_listar_lotes(_rol: str = Depends(requiere_funcionario)):
    """Lotes cargados y cuál alimenta hoy el mapa, el plan y la vista ciudadana (lotes/activo.json)."""
    return {"lotes": listar_lotes(), "activo": lote_activo()}


@router.post(
    "/api/lotes",
    openapi_extra={
        "requestBody": {
            "content": {
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "properties": {
                            "id_lote": {"type": "string"},
                            "origen": {"type": "string", "description": "Opcional: 'sample' para recargar data/raw"},
                            "inmuebles": {"type": "string", "format": "binary"},
                            "hogares": {"type": "string", "format": "binary"},
                            "eventos": {"type": "string", "format": "binary"},
                            "zonas": {"type": "string", "format": "binary"},
                            "lluvia": {"type": "string", "format": "binary"},
                        },
                    }
                }
            }
        }
    },
)
async def api_cargar_lote(
    request: Request,
    origen: str | None = Query(default=None),
    id_lote: str | None = Query(default=None),
    _rol: str = Depends(requiere_funcionario),
):
    ctype = request.headers.get("content-type", "").lower()
    archivos_subidos: list[tuple[str, str, bytes]] = []

    if "application/json" in ctype:
        datos = await request.json()
        origen = datos.get("origen", origen)
        id_lote = datos.get("id_lote", id_lote)
    elif "multipart/form-data" in ctype or "application/x-www-form-urlencoded" in ctype:
        form = await request.form()
        if "origen" in form and form["origen"]:
            origen = str(form["origen"])
        if "id_lote" in form and form["id_lote"]:
            id_lote = str(form["id_lote"])
        for clave_form, valor in form.multi_items():
            if hasattr(valor, "filename") and getattr(valor, "filename", None):
                contenido = await valor.read()
                if contenido:
                    archivos_subidos.append((clave_form, str(valor.filename), contenido))

    if origen == "sample" and not archivos_subidos:
        lid = _sanitizar_id(id_lote or "sample")
        return procesar_lote(DIR_RAW, lote_id=lid, dir_out=DIR_LOTES / lid)

    if not archivos_subidos:
        raise HTTPException(
            status_code=400,
            detail="Debe adjuntar al menos el archivo de inmuebles (CSV/XLSX) o indicar origen='sample'",
        )

    lid = _sanitizar_id(id_lote or f"lote-{datetime.now().strftime('%Y%m%d-%H%M%S')}")
    with tempfile.TemporaryDirectory() as tmp:
        dir_tmp = Path(tmp)
        guardados = []
        for campo_form, nombre_orig, contenido in archivos_subidos:
            destino_nombre = _clasificar_archivo(campo_form, nombre_orig)
            if destino_nombre is None:
                raise HTTPException(
                    status_code=400,
                    detail=f"Archivo no reconocido '{nombre_orig}'. Use CSV, XLSX o GeoJSON de inmuebles, hogares, eventos, zonas o lluvia.",
                )
            (dir_tmp / destino_nombre).write_bytes(contenido)
            guardados.append(destino_nombre)

        if not any(g.startswith("inmuebles.") for g in guardados):
            shutil.copy2(DIR_RAW / "inmuebles.csv", dir_tmp / "inmuebles.csv")

        try:
            return procesar_lote(dir_tmp, lote_id=lid, dir_out=DIR_LOTES / lid)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/lotes/{lote_id}/calidad")
def api_calidad_lote(lote_id: str, _rol: str = Depends(requiere_funcionario)):
    try:
        return obtener_informe(lote_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/api/lotes/{lote_id}/cuarentena")
def api_cuarentena_lote(lote_id: str, _rol: str = Depends(requiere_funcionario)):
    try:
        return obtener_cuarentena(lote_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/api/lotes/{lote_id}/bitacora")
def api_bitacora_lote(
    lote_id: str,
    regla: str | None = None,
    registro: str | None = None,
    campo: str | None = None,
    destino: str | None = None,
    _rol: str = Depends(requiere_funcionario),
):
    try:
        filas = obtener_bitacora(lote_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if regla:
        filas = [f for f in filas if f["regla"].lower() == regla.lower()]
    if destino:
        filas = [f for f in filas if f["destino"].lower() == destino.lower()]
    if registro:
        q = registro.lower()
        filas = [f for f in filas if q in f["registro"].lower()]
    if campo:
        qc = campo.lower()
        filas = [f for f in filas if qc in f["campo"].lower()]
    return filas


@router.post("/api/lotes/{lote_id}/cuarentena/{registro}")
def api_resolver_cuarentena(
    lote_id: str,
    registro: str,
    decision: DecisionCuarentena,
    _rol: str = Depends(requiere_funcionario),
):
    try:
        return resolver_cuarentena(
            lote_id=lote_id,
            registro=registro,
            accion=decision.accion,
            valor=decision.valor,
            regla=decision.regla,
            campo=decision.campo,
            puntaje_sugerencia=decision.puntaje_sugerencia,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/lotes/{lote_id}/aprobar")
def api_aprobar_lote(
    lote_id: str,
    body: SolicitudAprobar | None = Body(default=None),
    _rol: str = Depends(requiere_funcionario),
):
    usuario = body.usuario if body else "funcionario"
    try:
        return aprobar_lote(lote_id=lote_id, usuario=usuario)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/lotes/{lote_id}/informe")
def api_descargar_informe(
    lote_id: str,
    formato: str = Query(default="json", pattern="^(csv|json)$"),
    _rol: str = Depends(requiere_funcionario),
):
    try:
        inf = obtener_informe(lote_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    if formato == "csv":
        ruta_csv = DIR_LOTES / lote_id / "informe_calidad.csv"
        return Response(
            content=ruta_csv.read_text(encoding="utf-8"),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="informe_calidad_{lote_id}.csv"'},
        )
    return inf


@router.get("/api/publico/calidad")
def api_calidad_publica():
    try:
        return obtener_informe_publico()
    except FileNotFoundError:
        procesar_lote(DIR_RAW, lote_id="sample", dir_out=DIR_LOTES / "sample")
        return obtener_informe_publico()
