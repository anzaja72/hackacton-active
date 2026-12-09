"""Entrypoint CLI: `python -m src.limpieza.procesar` (make datos).

Procesa data/raw/ -> lotes/sample/ y publica los archivos limpios en data/clean/.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from src.limpieza.motor import DIR_CLEAN, DIR_LOTES, DIR_RAW, procesar_lote, publicar_limpios


def ejecutar_limpieza(
    dir_raw: Path | str = DIR_RAW,
    dir_clean: Path | str = DIR_CLEAN,
    dir_lote: Path | str | None = None,
    lote_id: str = "sample",
) -> dict:
    """Procesa el lote base y escribe los datos limpios en data/clean/."""
    destino_lote = Path(dir_lote) if dir_lote else (DIR_LOTES / lote_id)
    inf = procesar_lote(dir_raw, lote_id=lote_id, dir_out=destino_lote)
    publicar_limpios(destino_lote, dir_clean=dir_clean)

    base_lotes = destino_lote.parent
    ruta_ver = base_lotes / "versiones.json"
    if not ruta_ver.exists():
        reg_v1 = {
            "version": 1,
            "lote_id": lote_id,
            "huella": inf["lote"]["huella"],
            "fecha": inf["lote"]["fecha"],
            "aprobado_por": "sistema",
            "inmuebles_limpios": inf["totales"]["inmuebles_limpios"],
        }
        ruta_ver.write_text(json.dumps([reg_v1], ensure_ascii=False, indent=2), encoding="utf-8")
        (base_lotes / "activo.json").write_text(json.dumps(reg_v1, ensure_ascii=False, indent=2), encoding="utf-8")

    t = inf["totales"]
    print(
        f"limpieza [{lote_id}]: {t['inmuebles_entrada']} -> {t['inmuebles_limpios']} inmuebles limpios · "
        f"{t['correcciones_automaticas']} correcciones · {t['marcas']} marcas · "
        f"{t['registros_en_cuarentena']} en cuarentena → {dir_clean}"
    )
    return inf


if __name__ == "__main__":
    ejecutar_limpieza()
    sys.exit(0)
