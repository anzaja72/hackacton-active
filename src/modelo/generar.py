"""Entrypoint del modelo: `python -m src.modelo.generar` (make modelo).

Lee data/clean/ (o, si aún no existe, ref/lotes/sample/limpios/), calcula el riesgo con
src.modelo.risk_model y escribe data/out/resultados_inmuebles.csv y .geojson, validados contra
contracts/inmueble_resultado.schema.json. Todo el I/O vive aquí; risk_model es puro.
"""
import json
import sys
import time
from pathlib import Path

import pandas as pd
import yaml
from jsonschema import Draft202012Validator
from shapely.geometry import Point, shape

from src.modelo import risk_model as rm
from src.rutas import DIR_CLEAN, DIR_OUT, DIR_RAW

RAIZ = Path(__file__).resolve().parents[2]
DIR_FALLBACK = RAIZ / "ref" / "lotes" / "sample" / "limpios"  # solo si data/clean/ aún no existe
RUTA_PESOS = RAIZ / "config" / "pesos.yaml"
RUTA_SCHEMA = RAIZ / "contracts" / "inmueble_resultado.schema.json"
RUTA_ZONAS = DIR_RAW / "zonas_amenaza.geojson"  # solo si el lote no trae zonas


def cargar_pesos(ruta=RUTA_PESOS):
    return yaml.safe_load(Path(ruta).read_text(encoding="utf-8"))


def _bool(s):
    """'True'/'False'/vacío → True/False/None."""
    return s.map({"True": True, "False": False, True: True, False: False})


def preparar_filas(dir_clean=None, ruta_zonas=None, pesos=None):
    """Lee inmuebles + hogares limpios y devuelve una lista de dicts listos para risk_model.
    (Pública: @plan la reutiliza para recalcular escenarios.)"""
    pesos = pesos or cargar_pesos()
    d = Path(dir_clean) if dir_clean else (DIR_CLEAN if (DIR_CLEAN / "inmuebles.csv").exists() else DIR_FALLBACK)
    inm = pd.read_csv(d / "inmuebles.csv", dtype=str, keep_default_na=False, na_values=[""])
    hog = pd.read_csv(d / "hogares.csv", dtype=str, keep_default_na=False, na_values=[""])
    for c in ["latitud", "longitud", "distancia_cauce_m", "distancia_vegetacion_m", "pendiente_terreno_pct"]:
        inm[c] = pd.to_numeric(inm[c])
    for c in ["num_pisos", "anio_construccion_aprox", "eventos_previos", "num_personas", "menores_5",
              "adultos_mayores", "personas_discapacidad"]:
        inm[c] = pd.to_numeric(inm[c]).astype(int)
    inm["tiene_alcantarillado"] = _bool(inm.tiene_alcantarillado).fillna(False)
    inm["muro"] = _bool(inm.tiene_muro_contencion)
    inm["construccion_nueva_2026"] = inm.anio_construccion_aprox == 2026
    # visita vigente / incierto: los entrega la limpieza; si faltan se derivan con la misma regla
    if "visita_vigente" in inm:
        inm["visita_vigente"] = _bool(inm.visita_vigente).fillna(False)
    else:
        v = pd.to_datetime(inm.fecha_ultima_visita, errors="coerce")
        inm["visita_vigente"] = v.notna() & (v.dt.year >= inm.anio_construccion_aprox)
    if "incierto" in inm:
        inm["incierto"] = _bool(inm.incierto).fillna(False)
    else:
        inm["incierto"] = inm.material_predominante.isna() | inm.estado_estructural.isna()

    # hogares → inmueble: el peor hogar (SISBÉN y tenencia) y hogares que aceptan notificaciones
    hog["_sis"] = hog.grupo_sisben.map(pesos["SISBEN"])
    hog["_ten"] = hog.tenencia.map(pesos["TENENCIA"])
    hog["_not"] = _bool(hog.acepta_notificaciones).fillna(False).astype(int)
    ah = hog.groupby("id_inmueble").agg(sis_peor=("_sis", "max"), ten_peor=("_ten", "max"), hog_notif=("_not", "sum"))
    inm = inm.merge(ah, on="id_inmueble", how="left")
    inm[["sis_peor", "ten_peor", "hog_notif"]] = inm[["sis_peor", "ten_peor", "hog_notif"]].fillna(0.0)

    # geocerca: polígonos de otras zonas (multiamenaza) y coherencia nivel atributo vs polígono
    ruta_zonas = Path(ruta_zonas) if ruta_zonas else (d / "zonas_amenaza.geojson" if (d / "zonas_amenaza.geojson").exists() else RUTA_ZONAS)
    geo = json.loads(ruta_zonas.read_text(encoding="utf-8"))
    zonas = [(f["properties"], shape(f["geometry"])) for f in geo["features"] if f["properties"].get("elemento") == "zona"]
    filas = []
    for r in inm.to_dict("records"):
        p = Point(r["longitud"], r["latitud"])
        dentro = [(pr["id_zona"], pr["nivel_amenaza"]) for pr, g in zonas if g.contains(p)]
        propios = [n for z, n in dentro if z == r["id_zona"]]
        niv_pol = "alta" if "alta" in propios else ("media" if "media" in propios else "fuera")
        r["otras_amenazas"] = [n for z, n in dentro if z != r["id_zona"]]
        r["incoherencia_nivel"] = (r["nivel_amenaza"] != "baja" and r["nivel_amenaza"] != niv_pol) or \
                                  (r["nivel_amenaza"] == "baja" and niv_pol != "fuera")
        for c in ("material_predominante", "estado_estructural"):
            r[c] = r[c] if isinstance(r[c], str) else None
        filas.append(r)
    return filas


def ejecutar_modelo(dir_clean=None, dir_out=None, pesos=None, ruta_zonas=None):
    """Calcula y escribe los resultados. Devuelve la lista de resultados (dicts del contrato + `impacto`)."""
    t0 = time.time()
    pesos = pesos or cargar_pesos()
    dir_out = Path(dir_out) if dir_out else DIR_OUT
    dir_out.mkdir(parents=True, exist_ok=True)
    filas = preparar_filas(dir_clean, ruta_zonas, pesos)
    res = rm.calcular_todos(filas, pesos)
    notif = {r["id_inmueble"]: int(r["hog_notif"]) for r in filas}

    validador = Draft202012Validator(json.loads(RUTA_SCHEMA.read_text(encoding="utf-8")))
    props = [{k: v for k, v in x.items() if k != "impacto"} for x in res]
    for p in props:
        validador.validate(p)

    planas = []
    for x in res:
        f = {k: v for k, v in x.items() if k not in ("explicacion", "banderas")}
        f["explicacion"] = json.dumps(x["explicacion"], ensure_ascii=False)  # JSON en una celda
        f.update(x["banderas"])
        f["hogares_notificables"] = notif[x["id_inmueble"]]
        planas.append(f)
    pd.DataFrame(planas).to_csv(dir_out / "resultados_inmuebles.csv", index=False)
    geo = dict(type="FeatureCollection", features=[
        dict(type="Feature", geometry=dict(type="Point", coordinates=[p["lon"], p["lat"]]), properties=p) for p in props])
    (dir_out / "resultados_inmuebles.geojson").write_text(json.dumps(geo, ensure_ascii=False), encoding="utf-8")
    dist = pd.Series([x["nivel"] for x in res]).value_counts().reindex(rm.NIVELES_ORDEN, fill_value=0).to_dict()
    print(f"modelo: {len(res)} inmuebles en {time.time() - t0:.1f} s · {dist} → {dir_out}")
    return res


if __name__ == "__main__":
    ejecutar_modelo()
    sys.exit(0)
