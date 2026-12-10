"""Descarga y verifica en caché local (~/.qvac/models) los modelos de QVAC configurados.

Uso:
    .venv-qvac/bin/python scripts/descargar_modelos.py
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from src.ia_local.motor import cargar_config, detectar_chip, obtener_motor, qvac_instalado


def _progreso(nombre: str):
    ultimo = [-10.0]

    def _cb(p: object) -> None:
        pct = getattr(p, "percentage", None)
        if pct is not None and float(pct) - ultimo[0] >= 10.0:
            ultimo[0] = float(pct)
            print(f"  descargando {nombre}: { float(pct):.0f} %", flush=True)

    return _cb


def main() -> int:
    cfg = cargar_config()
    print(f"== Equipo detectado: {detectar_chip()}")
    if not qvac_instalado():
        print(
            "ERROR: tetherto-qvac-sdk no está instalado. "
            "Instálelo con: uv pip install --python .venv-qvac/bin/python -r requirements-ia.txt",
            file=sys.stderr,
        )
        return 1

    motor = obtener_motor()
    t0 = time.perf_counter()
    print(f"== Cargando modelo de texto: {cfg['modelo_texto']}", flush=True)
    print(f"== Cargando modelo de embeddings: {cfg['modelo_embeddings']}", flush=True)
    print(f"== Cargando modelo de voz (dictado de visitas): {cfg['modelo_voz']}", flush=True)
    cargados = motor.precargar(
        incluir_texto=True,
        incluir_embeddings=True,
        incluir_voz=True,
        on_progress_texto=_progreso(str(cfg["modelo_texto"])),
        on_progress_emb=_progreso(str(cfg["modelo_embeddings"])),
        on_progress_voz=_progreso(str(cfg["modelo_voz"])),
    )
    dt = time.perf_counter() - t0
    print(f"== Modelos listos en caché local ({dt:.1f} s): {', '.join(cargados)}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
