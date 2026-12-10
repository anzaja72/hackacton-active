"""Notas de visita en campo (solo funcionario).

- POST /api/visitas/transcribir: recibe el audio y devuelve un BORRADOR de texto. No guarda nada.
- POST /api/visitas: guarda la nota que la persona revisó y confirmó, ligada al inmueble y al lote activo.
- GET  /api/visitas: notas guardadas (todas o las de un inmueble).
- GET  /api/visitas/dictado: si este equipo puede transcribir (si no, la nota se escribe a mano).
"""
from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field

from src.api import auth, routes_datos
from src.ia_local import voz
from src.ia_local.motor import ErrorMotorIA
from src.visitas import almacen

router = APIRouter()
SIN_MOTOR = "No se pudo transcribir en este equipo. Escriba la nota a mano; se guarda igual."


def lote_activo() -> tuple[str, int | None]:
    """(id del lote activo, versión) según lotes/activo.json; «sample» si aún no hay lote aprobado."""
    try:
        d = json.loads((routes_datos.DIR_LOTES / "activo.json").read_text(encoding="utf-8"))
        return str(d.get("lote_id") or "sample"), d.get("version")
    except (OSError, ValueError):
        return "sample", None


def _exige_inmueble(id_inmueble: str) -> str:
    iid = id_inmueble.strip().upper()
    items, _, _ = routes_datos._cargar_inmuebles_enriquecidos()
    if not any(x["id_inmueble"] == iid for x in items):
        raise HTTPException(status_code=404, detail=f"El inmueble {iid} no está en el lote activo.")
    return iid


@router.get("/api/visitas/dictado", tags=["visitas"], summary="¿Este equipo puede transcribir el dictado?")
def estado_dictado(_rol: str = Depends(auth.requiere_funcionario)) -> dict[str, Any]:
    return voz.estado_dictado()


@router.post("/api/visitas/transcribir", tags=["visitas"], summary="Audio → borrador de texto con QVAC en este equipo")
async def transcribir(
    audio: UploadFile = File(...),
    _rol: str = Depends(auth.requiere_funcionario),
) -> dict[str, Any]:
    """Devuelve un borrador para revisar. El audio se procesa en memoria y se descarta; no se guarda nada."""
    datos = await audio.read(voz.TAMANO_MAX_BYTES + 1)
    try:
        res = await asyncio.to_thread(voz.transcribir_nota, datos)
    except voz.ErrorAudio as e:
        raise HTTPException(status_code=e.estado, detail=str(e)) from e
    except ErrorMotorIA as e:
        raise HTTPException(status_code=503, detail=SIN_MOTOR) from e
    return {**res, "guardado": False, "requiere_revision": True}


class NotaNueva(BaseModel):
    id_inmueble: str = Field(..., min_length=3, max_length=20)
    texto: str = Field(..., min_length=almacen.TEXTO_MIN, max_length=almacen.TEXTO_MAX)
    origen: str = Field(default="manual", pattern="^(dictado_qvac|manual)$")
    borrador: str | None = Field(default=None, max_length=almacen.TEXTO_MAX)


@router.post("/api/visitas", status_code=201, tags=["visitas"], summary="Guarda la nota de visita confirmada")
def guardar(cuerpo: NotaNueva, quien: dict = Depends(auth.identidad_funcionario)) -> dict[str, Any]:
    """El funcionario y la fecha los pone el servidor (sesión y reloj local), no el navegador."""
    iid = _exige_inmueble(cuerpo.id_inmueble)
    id_lote, version = lote_activo()
    try:
        return almacen.guardar_nota(
            id_inmueble=iid,
            id_lote=id_lote,
            version_lote=version,
            funcionario=quien["usuario"],
            nombre_funcionario=quien["nombre"],
            texto=cuerpo.texto,
            origen=cuerpo.origen,
            borrador=cuerpo.borrador,
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.get("/api/visitas", tags=["visitas"], summary="Notas de visita guardadas")
def listar(
    id_inmueble: str | None = Query(default=None, max_length=20),
    _rol: str = Depends(auth.requiere_funcionario),
) -> dict[str, Any]:
    notas = almacen.listar_notas(id_inmueble.strip().upper() if id_inmueble else None)
    return {"total": len(notas), "notas": notas}
