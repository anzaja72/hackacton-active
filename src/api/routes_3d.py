"""Terreno de la vista 3D. Solo metadatos: no recalcula el riesgo."""
import json
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import JSONResponse

router = APIRouter()
RAIZ = Path(__file__).resolve().parents[2]


def _ruta_terreno() -> Path | None:
    for ruta in (RAIZ / "web" / "datos3d" / "terreno.json", RAIZ / "data" / "3d" / "terreno.json"):
        if ruta.is_file():
            return ruta
    return None


@router.get("/api/3d/terreno", tags=["3d"], summary="Metadatos del terreno de referencia")
def obtener_terreno():
    ruta = _ruta_terreno()
    if ruta is None:
        return JSONResponse({"detail": "Todavía no hay terreno generado."}, status_code=404)
    return json.loads(ruta.read_text(encoding="utf-8"))
