"""Publicar la vista ciudadana desde el equipo local (funcionario) y consultar la última publicación."""
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from src import publicacion
from src.api import auth

router = APIRouter()


class SolicitudPublicacion(BaseModel):
    subir: bool = False  # False: solo arma sitio_publico/ para revisarlo; True: además lo sube a Netlify


@router.get("/api/publicacion", tags=["publicacion"], summary="Estado de la vista ciudadana publicada (funcionario)")
def estado(_rol: str = Depends(auth.requiere_funcionario)) -> dict[str, Any]:
    return {
        "ultima": publicacion.ultima_publicacion(),
        "netlify": publicacion.configuracion_netlify(),
        "historial": publicacion.historial(),
        "datos": [{"archivo": rel, "origen": url, "contenido": desc} for url, rel, desc in publicacion.DATOS],
    }


@router.post("/api/publicacion", tags=["publicacion"], summary="Arma la vista ciudadana y, si se pide, la sube a Netlify")
def publicar(cuerpo: SolicitudPublicacion, quien: dict = Depends(auth.identidad_funcionario)) -> dict[str, Any]:
    try:
        return publicacion.publicar(quien["usuario"], subir=cuerpo.subir)
    except publicacion.ErrorPublicacion as e:
        raise HTTPException(status_code=409, detail=str(e)) from e


@router.get("/api/publico/publicacion", tags=["publico"], summary="Fecha y lote de la última publicación ciudadana")
def ultima_publica() -> dict[str, Any]:
    return publicacion.ultima_publicacion() or {"publicado_en": None}
