"""Roles de acceso: funcionario (token) o público."""
import os
from pathlib import Path

from fastapi import Depends, Header, HTTPException


def _token_esperado() -> str:
    t = os.environ.get("FUNCIONARIO_TOKEN")
    if t:
        return t
    env = Path(__file__).resolve().parents[2] / ".env"
    if env.exists():
        for l in env.read_text().splitlines():
            if l.startswith("FUNCIONARIO_TOKEN="):
                return l.split("=", 1)[1].strip()
    return "demo-territorio-previene"


def obtener_rol(authorization: str | None = Header(default=None)) -> str:
    if authorization:
        token = authorization.removeprefix("Bearer ").strip()
        if token == _token_esperado():
            return "funcionario"
    return "publico"


def requiere_funcionario(rol: str = Depends(obtener_rol)) -> str:
    if rol != "funcionario":
        raise HTTPException(status_code=401, detail="Se requiere token de funcionario")
    return rol
