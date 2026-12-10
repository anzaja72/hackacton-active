"""Alertas de lluvia: cruza lluvia horaria con umbrales de zonas de amenaza."""
import csv
import json
from pathlib import Path

from src.rutas import DIR_CLEAN, DIR_RAW, ruta_zonas

# Las estaciones son de la red de monitoreo. Las zonas y la lluvia horaria salen del lote activo cuando las trae.
RAW = DIR_RAW


def ruta_lluvia():
    """Lluvia horaria del lote activo si la trajo; si no, la de la red de monitoreo (data/raw)."""
    del_lote = DIR_CLEAN / "lluvia.csv"
    return del_lote if del_lote.exists() else RAW / "lluvia_horaria_sep2026.csv"


def cargar_umbrales():
    """{id_zona: {nombre, tipo, umbral}} (umbral None en zonas ZF)."""
    zonas = {}
    for f in json.load(open(ruta_zonas(), encoding="utf-8"))["features"]:
        p = f["properties"]
        zonas.setdefault(p["id_zona"], {"id_zona": p["id_zona"], "nombre": p["nombre_zona"],
                                        "tipo_amenaza": p["tipo_amenaza"],
                                        "umbral_lluvia_mm_h": p["umbral_lluvia_mm_h"]})
    return zonas


def cargar_estaciones():
    with open(RAW / "estaciones_lluvia.csv", encoding="utf-8", newline="") as f:
        return {r["id_estacion"]: {"id_estacion": r["id_estacion"], "nombre": r["nombre"],
                                   "zonas": [z.strip() for z in r["zonas_cubiertas"].split(",")]}
                for r in csv.DictReader(f)}


def calcular_alertas(desde=None, hasta=None):
    """Devuelve estaciones, serie horaria y alertas por zona (fechas 'YYYY-MM-DD', inclusivas)."""
    zonas, ests = cargar_umbrales(), cargar_estaciones()
    serie = []
    with open(ruta_lluvia(), encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            d = r["fecha_hora"][:10]
            if (desde and d < desde) or (hasta and d > hasta):
                continue
            serie.append({"id_estacion": r["id_estacion"], "fecha_hora": r["fecha_hora"],
                          "lluvia_mm": float(r["lluvia_mm"])})
    por_zona = {}
    for e in ests.values():
        for z in e["zonas"]:
            por_zona[z] = e["id_estacion"]
    alertas = []
    for z, info in sorted(zonas.items()):
        est = por_zona.get(z)
        u = info["umbral_lluvia_mm_h"]
        horas = []
        if u is not None and est:
            horas = [s for s in serie if s["id_estacion"] == est and s["lluvia_mm"] >= u]
        alertas.append({**info, "id_estacion": est, "tiene_umbral": u is not None,
                        "horas_sobre_umbral": len(horas),
                        "eventos": [{"fecha_hora": s["fecha_hora"], "lluvia_mm": s["lluvia_mm"]} for s in horas]})
    return {"estaciones": list(ests.values()), "serie": serie, "alertas": alertas}
