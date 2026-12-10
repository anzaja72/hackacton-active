"""Almacén de notas de visita (archivo local de solo agregar, una nota por línea).

Las notas NO tocan `data/clean` ni `data/out`: no cambian puntajes, niveles ni medidas. Quedan
«pendientes de revisión técnica»; la revisión del lote es el paso que decide si una nota lleva a
cambiar un dato del modelo. El audio del dictado no se guarda.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import secrets
import threading
from pathlib import Path
from typing import Any

from src.rutas import DIR_DATOS

RAIZ = Path(__file__).resolve().parents[2]
# Fuera del repositorio (.gitignore). TP_DIR_VISITAS permite ensayar sin tocar las notas reales.
DIR_VISITAS = Path(os.environ.get("TP_DIR_VISITAS") or DIR_DATOS / "visitas")
ARCHIVO = "notas.jsonl"
ESTADO_PENDIENTE = "pendiente_de_revision_tecnica"
ORIGENES = ("dictado_qvac", "manual")
TEXTO_MIN, TEXTO_MAX = 3, 2000
_cerrojo = threading.Lock()


def _ruta(directorio: Path | None = None) -> Path:
    return Path(directorio or DIR_VISITAS) / ARCHIVO


def guardar_nota(
    *,
    id_inmueble: str,
    id_lote: str,
    version_lote: int | None,
    funcionario: str,
    nombre_funcionario: str,
    texto: str,
    origen: str = "manual",
    borrador: str | None = None,
    directorio: Path | None = None,
) -> dict[str, Any]:
    """Guarda la nota confirmada por la persona y la devuelve. Lanza ValueError si el texto no sirve."""
    confirmado = " ".join((texto or "").split())
    if not TEXTO_MIN <= len(confirmado) <= TEXTO_MAX:
        raise ValueError(f"La nota debe tener entre {TEXTO_MIN} y {TEXTO_MAX} caracteres.")
    if origen not in ORIGENES:
        raise ValueError("Origen de la nota no reconocido.")
    borrador_limpio = " ".join((borrador or "").split()) or None
    if origen == "manual":
        borrador_limpio = None
    ahora = dt.datetime.now().astimezone()
    nota = {
        "id": f"VIS-{ahora:%Y%m%d-%H%M%S}-{secrets.token_hex(3)}",
        "id_inmueble": id_inmueble,
        "id_lote": id_lote,
        "version_lote": version_lote,
        "funcionario": funcionario,
        "nombre_funcionario": nombre_funcionario,
        "fecha": ahora.isoformat(timespec="seconds"),
        "texto": confirmado,
        "origen": origen,
        "borrador_qvac": borrador_limpio,
        "transcripcion_editada": bool(borrador_limpio) and borrador_limpio != confirmado,
        "confirmada_por_persona": True,
        "estado": ESTADO_PENDIENTE,
        "cambia_datos_del_modelo": False,
    }
    ruta = _ruta(directorio)
    with _cerrojo:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        with open(ruta, "a", encoding="utf-8") as f:
            f.write(json.dumps(nota, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())
    return nota


def listar_notas(id_inmueble: str | None = None, directorio: Path | None = None) -> list[dict[str, Any]]:
    """Notas guardadas, de la más reciente a la más antigua (todas o las de un inmueble)."""
    ruta = _ruta(directorio)
    if not ruta.exists():
        return []
    notas = []
    with _cerrojo:
        lineas = ruta.read_text(encoding="utf-8").splitlines()
    for linea in lineas:
        try:
            nota = json.loads(linea)
        except ValueError:
            continue  # una línea dañada no tumba el resto
        if id_inmueble is None or nota.get("id_inmueble") == id_inmueble:
            notas.append(nota)
    return notas[::-1]
