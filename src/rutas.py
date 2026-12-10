"""Dónde están los datos del lote activo.

- data/raw/: datos de entrada del reto (lote de ejemplo, costos, estaciones y lluvia de la red). Solo se leen.
- data/clean/ y data/out/: el lote activo, limpio, y sus resultados (modelo, plan, indicadores).
  Cambian cada vez que un funcionario aprueba un lote.
- lotes/: cada lote subido con su informe de calidad, bitácora y cuarentena.

TP_DIR_DATOS y TP_DIR_LOTES permiten apuntar el estado a otra carpeta. Las pruebas lo usan para trabajar
siempre sobre el lote de referencia sin tocar ni depender del lote que esté activo en el equipo.
"""
import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DIR_RAW = RAIZ / "data" / "raw"
DIR_DATOS = Path(os.environ.get("TP_DIR_DATOS") or RAIZ / "data")
DIR_CLEAN = DIR_DATOS / "clean"
DIR_OUT = DIR_DATOS / "out"
DIR_LOTES = Path(os.environ.get("TP_DIR_LOTES") or RAIZ / "lotes")


def ruta_zonas(dir_clean: Path | str | None = None) -> Path:
    """Zonas de amenaza del lote activo (polígonos, nombres, niveles y umbrales de lluvia)."""
    activo = Path(dir_clean or DIR_CLEAN) / "zonas_amenaza.geojson"
    return activo if activo.exists() else DIR_RAW / "zonas_amenaza.geojson"


def lote_activo() -> str:
    """Id del lote aprobado que alimenta data/clean y data/out («sample» si nunca se aprobó otro)."""
    import json

    try:
        return str(json.loads((DIR_LOTES / "activo.json").read_text(encoding="utf-8")).get("lote_id") or "sample")
    except (OSError, ValueError):
        return "sample"
