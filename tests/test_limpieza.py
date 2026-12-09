"""Suite completa de pruebas del componente de limpieza y calidad de datos.

Incluye:
- Aceptación exacta sobre data/raw/ y validación contra contracts/informe_calidad.schema.json y bitacora.schema.json.
- 1 test unitario por cada una de las 21 reglas del YAML con fixtures reales del sample.
- Prueba de cambio de umbral en YAML sin tocar código.
- Prueba determinista sobre lotes sucios nuevos con varias semillas (15 reglas + bloqueantes).
- Pruebas de API (routes_lotes), privacidad por rol, resolución de cuarentena, sugerencias y aprobación con «Qué cambió».
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pandas as pd
import pytest
import yaml
from fastapi import FastAPI
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator
from shapely.geometry import Point, shape

from src.api.routes_lotes import router as router_lotes
from src.limpieza import (
    cargar_reglas,
    obtener_bitacora,
    obtener_cuarentena,
    poligonos,
    procesar_lote,
    resolver_cuarentena,
    verificar_originales,
)
from tests.fixtures.generar_sucio import generar_sucio

RAIZ = Path(__file__).resolve().parent.parent
DIR_RAW = RAIZ / "data" / "raw"
RUTA_SCHEMA_INF = RAIZ / "contracts" / "informe_calidad.schema.json"
RUTA_SCHEMA_BIT = RAIZ / "contracts" / "bitacora.schema.json"
TOKEN_DEMO = "demo-territorio-previene"
HEADERS_FUNC = {"Authorization": f"Bearer {TOKEN_DEMO}"}


@pytest.fixture(scope="module")
def tablas_raw():
    inm = pd.read_csv(DIR_RAW / "inmuebles.csv", dtype=str, keep_default_na=False, na_values=[""])
    hog = pd.read_csv(DIR_RAW / "hogares.csv", dtype=str, keep_default_na=False, na_values=[""])
    ev = pd.read_csv(DIR_RAW / "eventos_historicos.csv", dtype=str, keep_default_na=False, na_values=[""])
    geo = json.loads((DIR_RAW / "zonas_amenaza.geojson").read_text(encoding="utf-8"))
    return inm, hog, ev, geo


def _armar_minilote(tmp_path: Path, inm: pd.DataFrame, hog_raw: pd.DataFrame, ev: pd.DataFrame | None = None) -> Path:
    d = tmp_path / "entrada"
    d.mkdir(parents=True, exist_ok=True)
    ids = set(inm["id_inmueble"]) if "id_inmueble" in inm.columns else set()
    hog = hog_raw[hog_raw["id_inmueble"].isin(ids)].copy()
    if ev is None:
        ev = pd.DataFrame([
            {
                "id_evento": "EVT-0046",
                "fecha": "2015-05-03",
                "tipo_evento": "Inundación",
                "id_zona": "ZI-02",
                "barrio": "El Carmen",
                "latitud": "10.989778",
                "longitud": "-74.786913",
            }
        ])
    inm.to_csv(d / "inmuebles.csv", index=False)
    hog.to_csv(d / "hogares.csv", index=False)
    ev.to_csv(d / "eventos.csv", index=False)
    return d


# ---------------------------------------------------------------------------
# 1. Aceptación sobre data/raw/ y validación de contratos JSON Schema
# ---------------------------------------------------------------------------
def test_aceptacion_sample_y_contratos(tmp_path, tablas_raw):
    _, _, _, geo = tablas_raw
    dir_lote = tmp_path / "sample"
    inf = procesar_lote(DIR_RAW, lote_id="sample", dir_out=dir_lote)

    # Validar contra contracts/informe_calidad.schema.json
    schema_inf = json.loads(RUTA_SCHEMA_INF.read_text(encoding="utf-8"))
    Draft202012Validator(schema_inf).validate(inf)

    # Validar cada fila de bitácora contra contracts/bitacora.schema.json
    schema_bit = json.loads(RUTA_SCHEMA_BIT.read_text(encoding="utf-8"))
    val_bit = Draft202012Validator(schema_bit)
    filas_bit = obtener_bitacora("sample", dir_lotes=tmp_path)
    assert len(filas_bit) == 190
    for f in filas_bit:
        val_bit.validate(f)

    # Verificar originales intactos por SHA-256
    assert verificar_originales(dir_lote) is True

    # Totales exactos
    t = inf["totales"]
    assert t["inmuebles_entrada"] == 915
    assert t["inmuebles_limpios"] == 910
    assert t["inmuebles_cuarentena"] == 0
    assert t["hogares_limpios"] == 1220
    assert t["eventos_limpios"] == 139
    assert t["correcciones_automaticas"] == 51
    assert t["marcas"] == 138
    assert t["registros_en_cuarentena"] == 1

    # Construcciones 2026
    assert inf["construcciones_2026"] == {"total": 41, "nunca_visitadas": 30, "sin_visita_vigente": 39}

    # Conteos exactos por regla
    esperados = {
        "Q01": 0, "Q02": 0, "Q10": 5, "Q11": 0, "Q20": 3, "Q21": 0,
        "Q30": 6, "Q31": 0, "Q40": 15, "Q41": 22, "Q50": 27, "Q51": 1,
        "Q52": 39, "Q60": 7, "Q61": 19, "Q70": 0, "Q71": 23, "Q72": 0,
        "Q73": 23, "Q80": 0, "Q81": 0,
    }
    obtenidos = {k: v["registros"] for k, v in inf["por_regla"].items()}
    assert obtenidos == esperados
    assert inf["bloqueantes_pendientes"] == 0
    assert len(inf["cuarentena"]) == 1
    assert inf["cuarentena"][0]["registro"] == "EVT-0133"
    assert inf["cuarentena"][0]["regla"] == "Q51"

    # Verificar inmuebles limpios: IDs únicos, 21 barrios canónicos, 37 inciertos, predial 17 dígitos
    inm_l = pd.read_csv(dir_lote / "limpios" / "inmuebles.csv", dtype=str, keep_default_na=False)
    assert len(inm_l) == 910
    assert inm_l["id_inmueble"].nunique() == 910
    assert inm_l["barrio"].nunique() == 21
    assert "Villa Del Sol" not in set(inm_l["barrio"])
    assert "Villa del Sol" in set(inm_l["barrio"])
    assert int((inm_l["incierto"] == "True").sum()) == 37
    # Ningún imputado como Bueno
    inciertos = inm_l[inm_l["incierto"] == "True"]
    assert not ((inciertos["estado_estructural"] == "Bueno") & (inciertos["id_inmueble"].isin(
        [f["registro"] for f in filas_bit if f["regla"] == "Q41"]
    ))).any()
    no_vacios_pred = inm_l.loc[inm_l["codigo_predial"] != "", "codigo_predial"]
    assert (no_vacios_pred.str.len() == 17).all()
    assert no_vacios_pred.str.isdigit().all()

    # Los 3 inmuebles con lat/lon invertidas caen dentro del polígono de su zona tras Q20
    zonas = poligonos(geo)
    for iid in ("INM-00067", "INM-00142", "INM-00259"):
        fila = inm_l[inm_l["id_inmueble"] == iid].iloc[0]
        pt = Point(float(fila["longitud"]), float(fila["latitud"]))
        assert any(g.contains(pt) for pr, g in zonas if pr["id_zona"] == fila["id_zona"])


# ---------------------------------------------------------------------------
# 2. Un test unitario por cada una de las 21 reglas del YAML
# ---------------------------------------------------------------------------
def test_regla_q01_alias_y_columna_faltante_bloquea(tmp_path, tablas_raw):
    inm_raw, hog_raw, _, _ = tablas_raw
    sub = inm_raw[inm_raw["id_inmueble"] == "INM-00001"].copy()
    d_alias = _armar_minilote(tmp_path / "c1", sub.rename(columns={"latitud": "lat", "longitud": "lon"}), hog_raw)
    inf_alias = procesar_lote(d_alias, lote_id="q01_alias", dir_out=tmp_path / "o1")
    assert inf_alias["por_regla"]["Q01"]["marcados"] == 2
    assert inf_alias["bloqueantes_pendientes"] == 0

    d_falta = _armar_minilote(tmp_path / "c2", sub.rename(columns={"num_personas": "No. personas"}), hog_raw)
    inf_falta = procesar_lote(d_falta, lote_id="q01_falta", dir_out=tmp_path / "q01_falta")
    assert inf_falta["por_regla"]["Q01"]["en_cuarentena"] == 1
    assert inf_falta["bloqueantes_pendientes"] == 1
    assert inf_falta["lote"]["estado"] == "bloqueado"
    cuar = obtener_cuarentena("q01_falta", dir_lotes=tmp_path)
    # Verifica que Q01 propone la columna renombrada como sugerencia sin aplicarla sola
    assert cuar[0]["sugerencias"][0]["candidato"] == "No. personas"


def test_regla_q02_tipos_enumeraciones_y_rangos(tmp_path, tablas_raw):
    inm_raw, hog_raw, _, _ = tablas_raw
    sub = inm_raw[inm_raw["id_inmueble"].isin(["INM-00001", "INM-00002", "INM-00003"])].copy()
    sub.loc[sub["id_inmueble"] == "INM-00001", "estado_estructural"] = " regular "
    sub.loc[sub["id_inmueble"] == "INM-00002", "estado_estructural"] = "Pesimo"
    sub.loc[sub["id_inmueble"] == "INM-00003", "num_personas"] = "-4"
    d = _armar_minilote(tmp_path, sub, hog_raw)
    inf = procesar_lote(d, lote_id="q02", dir_out=tmp_path / "q02")
    assert inf["por_regla"]["Q02"]["corregidos"] == 1
    assert inf["por_regla"]["Q02"]["en_cuarentena"] == 2
    cuar = json.loads((tmp_path / "q02" / "cuarentena" / "detalle_cuarentena.json").read_text(encoding="utf-8"))
    item_enum = next(x for x in cuar if x["registro"] == "INM-00002")
    assert len(item_enum["sugerencias"]) >= 1


def test_regla_q10_duplicado_exacto_real(tmp_path, tablas_raw):
    inm_raw, hog_raw, _, _ = tablas_raw
    sub = inm_raw[inm_raw["id_inmueble"] == "INM-00033"].copy()
    assert len(sub) == 2  # duplicado real en data/raw/
    d = _armar_minilote(tmp_path, sub, hog_raw)
    inf = procesar_lote(d, lote_id="q10", dir_out=tmp_path / "q10")
    assert inf["por_regla"]["Q10"]["corregidos"] == 1
    assert inf["totales"]["inmuebles_limpios"] == 1


def test_regla_q11_casi_duplicado_mismo_id_y_distancia(tmp_path, tablas_raw):
    inm_raw, hog_raw, _, _ = tablas_raw
    base = inm_raw[inm_raw["id_inmueble"].isin(["INM-00001", "INM-00002"])].copy()
    mismo_id = base[base["id_inmueble"] == "INM-00001"].copy()
    mismo_id["direccion_aprox"] = "Otra direccion distinta"
    # INM-00002 movido a ~0.5 m de otro punto nuevo INM-90001
    cerca = base[base["id_inmueble"] == "INM-00002"].copy()
    cerca["id_inmueble"] = "INM-90001"
    cerca["latitud"] = str(float(cerca["latitud"].iloc[0]) + 0.000003)
    sub = pd.concat([base, mismo_id, cerca], ignore_index=True)
    hog_ext = pd.concat([
        hog_raw[hog_raw["id_inmueble"].isin(["INM-00001", "INM-00002"])],
        hog_raw[hog_raw["id_inmueble"] == "INM-00002"].assign(id_hogar="HOG-90001", id_inmueble="INM-90001"),
    ], ignore_index=True)
    d = _armar_minilote(tmp_path, sub, hog_ext)
    inf = procesar_lote(d, lote_id="q11", dir_out=tmp_path / "q11")
    assert inf["por_regla"]["Q11"]["en_cuarentena"] == 2


def test_regla_q20_coordenadas_invertidas_reales(tmp_path, tablas_raw):
    inm_raw, hog_raw, _, _ = tablas_raw
    sub = inm_raw[inm_raw["id_inmueble"].isin(["INM-00067", "INM-00142", "INM-00259"])].copy()
    d = _armar_minilote(tmp_path, sub, hog_raw)
    inf = procesar_lote(d, lote_id="q20", dir_out=tmp_path / "q20")
    assert inf["por_regla"]["Q20"]["corregidos"] == 3


def test_regla_q21_coordenadas_fuera_de_area_bloquea(tmp_path, tablas_raw):
    inm_raw, hog_raw, _, _ = tablas_raw
    sub = inm_raw[inm_raw["id_inmueble"] == "INM-00001"].copy()
    sub["latitud"], sub["longitud"] = "4.6097", "-74.0817"
    d = _armar_minilote(tmp_path, sub, hog_raw)
    inf = procesar_lote(d, lote_id="q21", dir_out=tmp_path / "q21")
    assert inf["por_regla"]["Q21"]["en_cuarentena"] == 1
    assert inf["bloqueantes_pendientes"] == 1
    assert inf["lote"]["estado"] == "bloqueado"


def test_regla_q30_barrio_normalizar_reales(tmp_path, tablas_raw):
    inm_raw, hog_raw, _, _ = tablas_raw
    ids_q30 = ["INM-00020", "INM-00045", "INM-00083", "INM-00296", "INM-00483", "INM-00590"]
    sub = inm_raw[inm_raw["id_inmueble"].isin(ids_q30)].copy()
    extra = inm_raw[inm_raw["id_inmueble"] == "INM-00003"].copy()
    extra["barrio"] = "Villa Del Sol"
    d = _armar_minilote(tmp_path, pd.concat([sub, extra], ignore_index=True), hog_raw)
    inf = procesar_lote(d, lote_id="q30", dir_out=tmp_path / "q30")
    assert inf["por_regla"]["Q30"]["corregidos"] == 7
    limpios = pd.read_csv(tmp_path / "q30" / "limpios" / "inmuebles.csv", dtype=str)
    assert limpios.loc[limpios["id_inmueble"] == "INM-00003", "barrio"].iloc[0] == "Villa del Sol"


def test_regla_q31_barrio_desconocido_y_sugerencias(tmp_path, tablas_raw):
    inm_raw, hog_raw, _, _ = tablas_raw
    sub = inm_raw[inm_raw["id_inmueble"] == "INM-00002"].copy()
    sub["barrio"] = "Colina Inexistente Zzz"
    d = _armar_minilote(tmp_path, sub, hog_raw)
    inf = procesar_lote(d, lote_id="q31", dir_out=tmp_path / "q31")
    assert inf["por_regla"]["Q31"]["en_cuarentena"] == 1
    cuar = json.loads((tmp_path / "q31" / "cuarentena" / "detalle_cuarentena.json").read_text(encoding="utf-8"))
    assert 1 <= len(cuar[0]["sugerencias"]) <= 3
    assert cuar[0]["sugerencias"][0]["candidato"] == "La Colina"


def test_regla_q40_vacio_material_real(tmp_path, tablas_raw):
    inm_raw, hog_raw, _, _ = tablas_raw
    sub = inm_raw[inm_raw["material_predominante"].isna()].head(3).copy()
    d = _armar_minilote(tmp_path, sub, hog_raw)
    inf = procesar_lote(d, lote_id="q40", dir_out=tmp_path / "q40")
    assert inf["por_regla"]["Q40"]["corregidos"] == 3
    limpios = pd.read_csv(tmp_path / "q40" / "limpios" / "inmuebles.csv", dtype=str)
    assert (limpios["material_predominante"] == "Materiales recuperados").all()
    assert (limpios["incierto"] == "True").all()


def test_regla_q41_vacio_estado_real(tmp_path, tablas_raw):
    inm_raw, hog_raw, _, _ = tablas_raw
    sub = inm_raw[inm_raw["estado_estructural"].isna()].head(3).copy()
    d = _armar_minilote(tmp_path, sub, hog_raw)
    inf = procesar_lote(d, lote_id="q41", dir_out=tmp_path / "q41")
    assert inf["por_regla"]["Q41"]["corregidos"] == 3
    limpios = pd.read_csv(tmp_path / "q41" / "limpios" / "inmuebles.csv", dtype=str)
    assert (limpios["estado_estructural"] == "Malo").all()
    assert (limpios["incierto"] == "True").all()


def test_regla_q50_visita_antes_de_construccion_real(tmp_path, tablas_raw):
    inm_raw, hog_raw, _, _ = tablas_raw
    vis = pd.to_datetime(inm_raw["fecha_ultima_visita"], errors="coerce")
    anios = pd.to_numeric(inm_raw["anio_construccion_aprox"], errors="coerce")
    sub = inm_raw[vis.notna() & (vis.dt.year < anios)].head(4).copy()
    d = _armar_minilote(tmp_path, sub, hog_raw)
    inf = procesar_lote(d, lote_id="q50", dir_out=tmp_path / "q50")
    assert inf["por_regla"]["Q50"]["marcados"] == 4


def test_regla_q51_evento_futuro_evt0133_real(tmp_path, tablas_raw):
    inm_raw, hog_raw, ev_raw, _ = tablas_raw
    sub_inm = inm_raw[inm_raw["id_inmueble"] == "INM-00001"].copy()
    sub_ev = ev_raw[ev_raw["id_evento"].isin(["EVT-0046", "EVT-0133"])].copy()
    d = _armar_minilote(tmp_path, sub_inm, hog_raw, ev=sub_ev)
    inf = procesar_lote(d, lote_id="q51", dir_out=tmp_path / "q51")
    assert inf["por_regla"]["Q51"]["en_cuarentena"] == 1
    assert inf["totales"]["eventos_limpios"] == 1


def test_regla_q52_construccion_2026_sin_visita_vigente_real(tmp_path, tablas_raw):
    inm_raw, hog_raw, _, _ = tablas_raw
    sub = inm_raw[~inm_raw.duplicated(keep="first") & (inm_raw["anio_construccion_aprox"] == "2026")].copy()
    d = _armar_minilote(tmp_path, sub, hog_raw)
    inf = procesar_lote(d, lote_id="q52", dir_out=tmp_path / "q52")
    assert inf["construcciones_2026"] == {"total": 41, "nunca_visitadas": 30, "sin_visita_vigente": 39}
    assert inf["por_regla"]["Q52"]["marcados"] == 39


def test_regla_q60_nivel_vs_poligono_real(tmp_path, tablas_raw):
    inm_raw, hog_raw, _, geo = tablas_raw
    zonas = poligonos(geo)
    elegidos = []
    for _, r in inm_raw.drop_duplicates().iterrows():
        la, lo = float(r["latitud"]), float(r["longitud"])
        if not (10.90 <= la <= 11.07):
            continue
        en = [(pr["id_zona"], pr["nivel_amenaza"]) for pr, g in zonas if g.contains(Point(lo, la))]
        prop = [n for z, n in en if z == r["id_zona"]]
        npol = "alta" if "alta" in prop else ("media" if "media" in prop else "fuera")
        if (r["nivel_amenaza"] != "baja" and r["nivel_amenaza"] != npol) or (r["nivel_amenaza"] == "baja" and npol != "fuera"):
            elegidos.append(r["id_inmueble"])
    sub = inm_raw[~inm_raw.duplicated(keep="first") & inm_raw["id_inmueble"].isin(elegidos[:3])].copy()
    d = _armar_minilote(tmp_path, sub, hog_raw)
    inf = procesar_lote(d, lote_id="q60", dir_out=tmp_path / "q60")
    assert inf["por_regla"]["Q60"]["marcados"] == 3


def test_regla_q61_inmueble_en_dos_zonas_real(tmp_path, tablas_raw):
    inm_raw, hog_raw, _, geo = tablas_raw
    zonas = poligonos(geo)
    multi = []
    for _, r in inm_raw.drop_duplicates().iterrows():
        la, lo = float(r["latitud"]), float(r["longitud"])
        if not (10.90 <= la <= 11.07):
            continue
        otras = {pr["id_zona"] for pr, g in zonas if g.contains(Point(lo, la)) and pr["id_zona"] != r["id_zona"]}
        if otras:
            multi.append(r["id_inmueble"])
    sub = inm_raw[~inm_raw.duplicated(keep="first") & inm_raw["id_inmueble"].isin(multi[:4])].copy()
    d = _armar_minilote(tmp_path, sub, hog_raw)
    inf = procesar_lote(d, lote_id="q61", dir_out=tmp_path / "q61")
    assert inf["por_regla"]["Q61"]["marcados"] == 4


def test_regla_q70_hogar_sin_inmueble_bloquea(tmp_path, tablas_raw):
    inm_raw, hog_raw, _, _ = tablas_raw
    sub = inm_raw[inm_raw["id_inmueble"] == "INM-00001"].copy()
    d = _armar_minilote(tmp_path, sub, hog_raw)
    hog_d = pd.read_csv(d / "hogares.csv", dtype=str)
    huerfano = hog_d.iloc[[0]].assign(id_hogar="HOG-99999", id_inmueble="INM-99999")
    pd.concat([hog_d, huerfano], ignore_index=True).to_csv(d / "hogares.csv", index=False)
    inf = procesar_lote(d, lote_id="q70", dir_out=tmp_path / "q70")
    assert inf["por_regla"]["Q70"]["en_cuarentena"] == 1
    assert inf["bloqueantes_pendientes"] == 1


def test_regla_q71_inmueble_sin_hogares_real(tmp_path, tablas_raw):
    inm_raw, hog_raw, _, _ = tablas_raw
    sub = inm_raw[~inm_raw.duplicated(keep="first") & (inm_raw["num_hogares"] == "0")].head(5).copy()
    d = _armar_minilote(tmp_path, sub, hog_raw)
    inf = procesar_lote(d, lote_id="q71", dir_out=tmp_path / "q71")
    assert inf["por_regla"]["Q71"]["marcados"] == 5


def test_regla_q72_id_zona_inexistente_bloquea(tmp_path, tablas_raw):
    inm_raw, hog_raw, ev_raw, _ = tablas_raw
    sub = inm_raw[inm_raw["id_inmueble"] == "INM-00001"].copy()
    sub["id_zona"] = "ZZ-99"
    sub_ev = ev_raw.head(1).copy()
    sub_ev["id_zona"] = "ZZ-88"
    d = _armar_minilote(tmp_path, sub, hog_raw, ev=sub_ev)
    inf = procesar_lote(d, lote_id="q72", dir_out=tmp_path / "q72")
    assert inf["por_regla"]["Q72"]["en_cuarentena"] == 2
    assert inf["bloqueantes_pendientes"] == 2


def test_regla_q73_evento_fuera_de_su_zona_real(tmp_path, tablas_raw):
    inm_raw, hog_raw, ev_raw, _ = tablas_raw
    sub = inm_raw[inm_raw["id_inmueble"] == "INM-00001"].copy()
    d = _armar_minilote(tmp_path, sub, hog_raw, ev=ev_raw.copy())
    inf = procesar_lote(d, lote_id="q73", dir_out=tmp_path / "q73")
    assert inf["por_regla"]["Q73"]["marcados"] == 23


def test_regla_q80_codigos_como_texto_17_digitos(tmp_path, tablas_raw):
    inm_raw, hog_raw, _, _ = tablas_raw
    sub = inm_raw[inm_raw["id_inmueble"].isin(["INM-00001", "INM-00002"])].copy()
    sub.loc[sub["id_inmueble"] == "INM-00001", "codigo_predial"] = "99999010137043472.0"
    sub.loc[sub["id_inmueble"] == "INM-00002", "codigo_predial"] = "9.9999E+16"
    d = _armar_minilote(tmp_path, sub, hog_raw)
    inf = procesar_lote(d, lote_id="q80", dir_out=tmp_path / "q80")
    assert inf["por_regla"]["Q80"]["corregidos"] == 1
    assert inf["por_regla"]["Q80"]["marcados"] == 1
    limpios = pd.read_csv(tmp_path / "q80" / "limpios" / "inmuebles.csv", dtype=str)
    assert limpios.loc[limpios["id_inmueble"] == "INM-00001", "codigo_predial"].iloc[0] == "99999010137043472"


def test_regla_q81_cuadre_hogares_inmueble(tmp_path, tablas_raw):
    inm_raw, hog_raw, _, _ = tablas_raw
    sub = inm_raw[inm_raw["id_inmueble"] == "INM-00001"].copy()
    sub["num_personas"] = "9"  # hogar real tiene 3 personas
    d = _armar_minilote(tmp_path, sub, hog_raw)
    inf = procesar_lote(d, lote_id="q81", dir_out=tmp_path / "q81")
    assert inf["por_regla"]["Q81"]["en_cuarentena"] == 1


# ---------------------------------------------------------------------------
# 3. Cambio de umbral en YAML sin tocar código
# ---------------------------------------------------------------------------
def test_cambio_umbral_en_yaml_cambia_resultado_sin_tocar_codigo(tmp_path, tablas_raw):
    inm_raw, hog_raw, _, _ = tablas_raw
    sub = inm_raw[inm_raw["id_inmueble"].isin(["INM-00001", "INM-00002"])].copy()
    # Barrio con similitud ~0.78 (< 0.85 y >= 0.70) contra "San Isidro" y diferencia de 1 persona respecto al hogar
    sub.loc[sub["id_inmueble"] == "INM-00001", "barrio"] = "S. Isdro"
    sub.loc[sub["id_inmueble"] == "INM-00002", "num_personas"] = "5"  # hogar INM-00002 tiene 4
    d = _armar_minilote(tmp_path, sub, hog_raw)

    cfg_estricto = copy.deepcopy(cargar_reglas())
    ruta_yaml_1 = tmp_path / "reglas_estricto.yaml"
    ruta_yaml_1.write_text(yaml.safe_dump(cfg_estricto, allow_unicode=True), encoding="utf-8")
    inf_1 = procesar_lote(d, lote_id="u1", dir_out=tmp_path / "u1", ruta_reglas=ruta_yaml_1)
    assert inf_1["por_regla"]["Q31"]["en_cuarentena"] == 1
    assert inf_1["por_regla"]["Q81"]["en_cuarentena"] == 1

    cfg_flexible = copy.deepcopy(cfg_estricto)
    cfg_flexible["parametros"]["barrio_umbral_similitud"] = 0.70
    cfg_flexible["parametros"]["tolerancia_cuadre_personas"] = 1
    ruta_yaml_2 = tmp_path / "reglas_flexible.yaml"
    ruta_yaml_2.write_text(yaml.safe_dump(cfg_flexible, allow_unicode=True), encoding="utf-8")
    inf_2 = procesar_lote(d, lote_id="u2", dir_out=tmp_path / "u2", ruta_reglas=ruta_yaml_2)
    assert inf_2["por_regla"]["Q31"]["en_cuarentena"] == 0
    assert inf_2["por_regla"]["Q30"]["corregidos"] == 1
    assert inf_2["por_regla"]["Q81"]["en_cuarentena"] == 0


# ---------------------------------------------------------------------------
# 4. Generador de archivo sucio determinista (15 reglas + bloqueantes)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("semilla", [7, 42])
def test_generar_sucio_detecta_exactamente_las_15_reglas(tmp_path, semilla):
    inf_base = procesar_lote(DIR_RAW, lote_id="base", dir_out=tmp_path / "base")
    dir_sucio, inyecciones, _ = generar_sucio(tmp_path / f"in_sucio_{semilla}", semilla=semilla)
    dir_out_sucio = tmp_path / f"out_sucio_{semilla}"
    inf_sucio = procesar_lote(dir_sucio, lote_id=f"sucio_{semilla}", dir_out=dir_out_sucio)

    schema_inf = json.loads(RUTA_SCHEMA_INF.read_text(encoding="utf-8"))
    Draft202012Validator(schema_inf).validate(inf_sucio)
    assert verificar_originales(dir_out_sucio) is True
    assert inf_sucio["bloqueantes_pendientes"] == 6  # Q21(2) + Q70(2) + Q72(2)
    assert inf_sucio["lote"]["estado"] == "bloqueado"

    assert len(inyecciones) == 15
    for regla, n_inyectado in inyecciones.items():
        base_n = inf_base["por_regla"][regla]["registros"]
        sucio_n = inf_sucio["por_regla"][regla]["registros"]
        delta = sucio_n if regla == "Q01" else (sucio_n - base_n)
        assert delta == n_inyectado, f"Regla {regla} (semilla={semilla}): esperado {n_inyectado}, detectado {delta}"


# ---------------------------------------------------------------------------
# 5. API FastAPI (routes_lotes), privacidad, cuarentena y aprobación
# ---------------------------------------------------------------------------
def test_api_lotes_privacidad_cuarentena_y_aprobacion(tmp_path, monkeypatch):
    import src.api.routes_lotes as rl
    import src.limpieza.motor as motor

    dir_lotes_tmp = tmp_path / "lotes"
    dir_clean_tmp = tmp_path / "clean"
    dir_out_tmp = tmp_path / "out"
    monkeypatch.setattr(motor, "DIR_LOTES", dir_lotes_tmp)
    monkeypatch.setattr(motor, "DIR_CLEAN", dir_clean_tmp)
    monkeypatch.setattr(motor, "DIR_OUT", dir_out_tmp)
    monkeypatch.setattr(rl, "DIR_LOTES", dir_lotes_tmp)

    app = FastAPI()
    app.include_router(router_lotes)
    client = TestClient(app)

    # Sin token: endpoints de funcionario responden 401
    assert client.get("/api/lotes").status_code == 401
    assert client.get("/api/lotes/sample/calidad").status_code == 401
    assert client.get("/api/lotes/sample/cuarentena").status_code == 401
    assert client.get("/api/lotes/sample/informe?formato=json").status_code == 401
    assert client.post("/api/lotes/sample/aprobar").status_code == 401

    # Endpoint público funciona sin token y no expone ningún ID ni dato de hogar
    r_pub = client.get("/api/publico/calidad")
    assert r_pub.status_code == 200
    txt_pub = json.dumps(r_pub.json(), ensure_ascii=False)
    assert "INM-" not in txt_pub
    assert "HOG-" not in txt_pub
    assert "EVT-" not in txt_pub
    assert "telefono" not in txt_pub.lower()

    # Subir lote sucio nuevo por multipart POST /api/lotes
    dir_sucio, _, meta = generar_sucio(tmp_path / "carga_sucia", semilla=19)
    with (
        open(dir_sucio / "inmuebles.csv", "rb") as fi,
        open(dir_sucio / "hogares.csv", "rb") as fh,
        open(dir_sucio / "eventos.csv", "rb") as fe,
    ):
        r_post = client.post(
            "/api/lotes",
            headers=HEADERS_FUNC,
            data={"id_lote": "lote-prueba"},
            files={
                "inmuebles": ("inmuebles.csv", fi, "text/csv"),
                "hogares": ("hogares.csv", fh, "text/csv"),
                "eventos": ("eventos.csv", fe, "text/csv"),
            },
        )
    assert r_post.status_code == 200
    inf_cargado = r_post.json()
    assert inf_cargado["bloqueantes_pendientes"] == 6

    # Intento de aprobar con bloqueantes pendientes -> bloqueado (400)
    r_bloq = client.post("/api/lotes/lote-prueba/aprobar", headers=HEADERS_FUNC)
    assert r_bloq.status_code == 400

    # Consultar cuarentena: Q31 trae sugerencias sin aplicarlas solas
    r_cuar = client.get("/api/lotes/lote-prueba/cuarentena", headers=HEADERS_FUNC)
    assert r_cuar.status_code == 200
    items_cuar = r_cuar.json()
    item_q31 = next(x for x in items_cuar if x["regla"] == "Q31")
    assert item_q31["estado"] == "pendiente"
    assert len(item_q31["sugerencias"]) >= 1

    # Aplicar sugerencia en Q31 -> queda registrada en bitácora con nota "sugerencia IA local" y puntaje
    sug_elegida = item_q31["sugerencias"][0]
    r_sug = client.post(
        f"/api/lotes/lote-prueba/cuarentena/{item_q31['registro']}",
        headers=HEADERS_FUNC,
        json={
            "accion": "aplicar_sugerencia",
            "valor": sug_elegida["candidato"],
            "regla": "Q31",
            "campo": "barrio",
            "puntaje_sugerencia": sug_elegida["puntaje"],
        },
    )
    assert r_sug.status_code == 200
    bit_lote = client.get("/api/lotes/lote-prueba/bitacora?regla=Q31", headers=HEADERS_FUNC).json()
    assert any("sugerencia IA local" in f["accion"] for f in bit_lote)

    # Excluir todos los bloqueantes pendientes para habilitar aprobación
    for it in client.get("/api/lotes/lote-prueba/cuarentena", headers=HEADERS_FUNC).json():
        if it["estado"] == "pendiente" and it["severidad"] == "bloquea":
            r_ex = client.post(
                f"/api/lotes/lote-prueba/cuarentena/{it['registro']}",
                headers=HEADERS_FUNC,
                json={"accion": "excluir", "regla": it["regla"], "campo": it["campo"]},
            )
            assert r_ex.status_code == 200

    # Ahora aprobar funciona, versiona el lote, recalcula modelo y devuelve «Qué cambió»
    r_ap = client.post("/api/lotes/lote-prueba/aprobar", headers=HEADERS_FUNC)
    assert r_ap.status_code == 200
    res_ap = r_ap.json()
    assert res_ap["lote"]["estado"] == "aprobado"
    assert res_ap["version"]["version"] >= 1
    assert "que_cambio" in res_ap
    assert res_ap["que_cambio"]["criticos_despues"] > 0

    # Descarga de informe en JSON (valida contrato) y CSV
    r_json = client.get("/api/lotes/lote-prueba/informe?formato=json", headers=HEADERS_FUNC)
    assert r_json.status_code == 200
    schema_inf = json.loads(RUTA_SCHEMA_INF.read_text(encoding="utf-8"))
    Draft202012Validator(schema_inf).validate(r_json.json())

    r_csv = client.get("/api/lotes/lote-prueba/informe?formato=csv", headers=HEADERS_FUNC)
    assert r_csv.status_code == 200
    assert "regla,nombre,severidad" in r_csv.text
