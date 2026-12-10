"""Sesión de funcionario: POST/GET/DELETE /api/sesion."""
from fastapi import APIRouter, Header
from pydantic import BaseModel, Field

from src.api import auth

router = APIRouter()


class Credenciales(BaseModel):
    usuario: str = Field(max_length=120)
    clave: str = Field(max_length=200)


@router.post("/api/sesion")
def entrar(c: Credenciales):
    return auth.iniciar_sesion(c.usuario.strip(), c.clave)


@router.get("/api/sesion")
def estado(authorization: str | None = Header(default=None)):
    token = auth._token_de(authorization)
    s = auth.sesion_de(token)
    if s:
        return {"rol": "funcionario", "usuario": s["usuario"], "nombre": s["nombre"]}
    if auth.obtener_rol(authorization) == "funcionario":
        return {"rol": "funcionario", "usuario": "servicio", "nombre": "Token de servicio"}
    return {"rol": "publico", "usuario": None, "nombre": None}


@router.delete("/api/sesion")
def salir(authorization: str | None = Header(default=None)):
    auth.cerrar_sesion(auth._token_de(authorization))
    return {"cerrada": True}
