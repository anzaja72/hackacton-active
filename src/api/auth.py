"""Acceso local: usuario y clave del funcionario, sesiones en memoria y roles.

QVAC no trae autenticación de usuarios, así que se resuelve aquí, en el propio
servidor, con la biblioteca estándar. Las claves se guardan solo como hash
PBKDF2-SHA256 con sal; nunca se registran claves ni tokens en los logs.
"""
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from pathlib import Path

from fastapi import Depends, Header, HTTPException

RAIZ = Path(__file__).resolve().parents[2]
ARCHIVO_USUARIOS = RAIZ / "config" / "usuarios.json"
ITERACIONES = 200_000
VIGENCIA_S = 8 * 3600
MAX_INTENTOS = 5
BLOQUEO_S = 5 * 60

_cerrojo = threading.Lock()
_sesiones: dict[str, dict] = {}          # token -> {usuario, nombre, vence}
_fallos: dict[str, dict] = {}            # usuario -> {n, hasta}


def _leer_env(nombre: str) -> str | None:
    v = os.environ.get(nombre)
    if v:
        return v
    env = RAIZ / ".env"
    if env.exists():
        for l in env.read_text(encoding="utf-8").splitlines():
            if l.startswith(nombre + "="):
                return l.split("=", 1)[1].strip() or None
    return None


def _token_esperado() -> str | None:
    """Token de servicio para scripts y pruebas. Solo existe si se define
    FUNCIONARIO_TOKEN de forma explícita (entorno o .env); no hay valor por defecto."""
    return _leer_env("FUNCIONARIO_TOKEN")


def hash_clave(clave: str, sal_hex: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", clave.encode("utf-8"), bytes.fromhex(sal_hex), ITERACIONES).hex()


def cargar_usuarios() -> dict[str, dict]:
    usuarios: dict[str, dict] = {}
    try:
        for u in json.loads(ARCHIVO_USUARIOS.read_text(encoding="utf-8")):
            usuarios[u["usuario"]] = u
    except (OSError, ValueError, KeyError, TypeError):
        pass
    nombre = _leer_env("FUNCIONARIO_USUARIO")
    sal_hash = _leer_env("FUNCIONARIO_CLAVE_HASH")
    if nombre and sal_hash and "$" in sal_hash:
        sal, h = sal_hash.split("$", 1)
        usuarios[nombre] = {"usuario": nombre, "nombre": nombre, "sal": sal, "hash": h, "rol": "funcionario"}
    return usuarios


def _verificar(usuario: dict, clave: str) -> bool:
    try:
        calculado = hash_clave(clave, usuario["sal"])
    except (ValueError, KeyError):
        return False
    return hmac.compare_digest(calculado, usuario.get("hash", ""))


def iniciar_sesion(nombre_usuario: str, clave: str) -> dict:
    """Devuelve la sesión nueva o lanza HTTPException (401 genérico, 429 por bloqueo)."""
    ahora = time.time()
    with _cerrojo:
        f = _fallos.get(nombre_usuario)
        if f and f["hasta"] > ahora:
            espera = int((f["hasta"] - ahora) // 60) + 1
            raise HTTPException(
                status_code=429,
                detail=f"Demasiados intentos fallidos. Espere {espera} minuto(s) e intente de nuevo.",
            )
        if f and f["hasta"] and f["hasta"] <= ahora:
            _fallos.pop(nombre_usuario, None)
    u = cargar_usuarios().get(nombre_usuario)
    # Se calcula el hash aunque el usuario no exista, para no revelar su existencia por tiempo.
    if u:
        ok = _verificar(u, clave)
    else:
        hash_clave(clave, "00" * 16)
        ok = False
    with _cerrojo:
        if not ok:
            f = _fallos.setdefault(nombre_usuario, {"n": 0, "hasta": 0})
            f["n"] += 1
            if f["n"] >= MAX_INTENTOS:
                f["hasta"] = ahora + BLOQUEO_S
                f["n"] = 0
            raise HTTPException(status_code=401, detail="Usuario o clave incorrectos")
        _fallos.pop(nombre_usuario, None)
        token = secrets.token_urlsafe(32)
        _sesiones[token] = {"usuario": u["usuario"], "nombre": u.get("nombre", u["usuario"]), "vence": ahora + VIGENCIA_S}
    return {"token": token, "usuario": u["usuario"], "nombre": u.get("nombre", u["usuario"]), "expira_en_s": VIGENCIA_S}


def sesion_de(token: str) -> dict | None:
    if not token:
        return None
    with _cerrojo:
        s = _sesiones.get(token)
        if not s:
            return None
        if s["vence"] <= time.time():
            _sesiones.pop(token, None)
            return None
        return s


def cerrar_sesion(token: str) -> None:
    with _cerrojo:
        _sesiones.pop(token, None)


def _token_de(authorization: str | None) -> str:
    if not authorization:
        return ""
    return authorization.removeprefix("Bearer ").strip()


def obtener_rol(authorization: str | None = Header(default=None)) -> str:
    token = _token_de(authorization)
    if token:
        if sesion_de(token):
            return "funcionario"
        servicio = _token_esperado()
        if servicio and hmac.compare_digest(token.encode(), servicio.encode()):
            return "funcionario"
    return "publico"


def identidad_funcionario(authorization: str | None = Header(default=None)) -> dict:
    """Quién hace la solicitud (usuario y nombre de la sesión). 401 si no es funcionario."""
    s = sesion_de(_token_de(authorization))
    if s:
        return {"usuario": s["usuario"], "nombre": s["nombre"]}
    if obtener_rol(authorization) == "funcionario":
        return {"usuario": "servicio", "nombre": "Token de servicio"}
    raise HTTPException(status_code=401, detail="Se requiere iniciar sesión como funcionario")


def requiere_funcionario(rol: str = Depends(obtener_rol)) -> str:
    if rol != "funcionario":
        raise HTTPException(status_code=401, detail="Se requiere iniciar sesión como funcionario")
    return rol
