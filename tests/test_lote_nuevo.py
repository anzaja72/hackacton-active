"""La aplicación trabaja con el lote que suba el funcionario, no con el de ejemplo.

Zonas y lluvia salen del lote activo, los códigos prediales partidos se corrigen solos y el asistente
reconoce las localidades que traiga el lote.
"""
import csv
import json
import shutil

import pandas as pd

from src import alertas, rutas
from src.ia_local import enrutador, hechos
from src.limpieza.motor import procesar_lote, publicar_limpios
from src.rutas import DIR_RAW


def _lote_distinto(tmp_path):
    """Copia del lote de ejemplo con otros nombres de zona, un predial partido y lluvia propia."""
    entrada = tmp_path / "entrada"
    entrada.mkdir()
    for nombre in ("inmuebles.csv", "hogares.csv", "eventos_historicos.csv"):
        shutil.copy2(DIR_RAW / nombre, entrada / nombre)
    geo = json.loads((DIR_RAW / "zonas_amenaza.geojson").read_text(encoding="utf-8"))
    for f in geo["features"]:
        f["properties"]["nombre_zona"] = "Zona nueva " + f["properties"]["id_zona"]
    (entrada / "zonas_amenaza.geojson").write_text(json.dumps(geo, ensure_ascii=False), encoding="utf-8")

    inm = pd.read_csv(entrada / "inmuebles.csv", dtype=str)
    ix = inm.index[inm["codigo_predial"].fillna("").str.fullmatch(r"\d{17}")][0]
    predial = inm.at[ix, "codigo_predial"]
    inm.at[ix, "codigo_predial"] = f"{predial[:10]} {predial[10:]}"
    inm.to_csv(entrada / "inmuebles.csv", index=False)

    # Lluvia propia: una sola hora, muy por encima de cualquier umbral, en la estación EST-01
    with open(entrada / "lluvia.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id_estacion", "fecha_hora", "lluvia_mm"])
        w.writerow(["EST-01", "2026-11-03 14:00", "180.0"])
        w.writerow(["EST-01", "2026-11-03 15:00", "no-numero"])

    dir_lote = tmp_path / "lotes" / "nuevo"
    procesar_lote(entrada, lote_id="nuevo", dir_out=dir_lote)
    clean = tmp_path / "clean"
    publicar_limpios(dir_lote, dir_clean=clean)
    return dir_lote, clean, inm.at[ix, "id_inmueble"], predial


def test_zonas_y_lluvia_salen_del_lote_activo(tmp_path, monkeypatch):
    dir_lote, clean, _, _ = _lote_distinto(tmp_path)
    monkeypatch.setattr(rutas, "DIR_CLEAN", clean)
    monkeypatch.setattr(alertas, "DIR_CLEAN", clean)

    assert rutas.ruta_zonas() == clean / "zonas_amenaza.geojson"
    assert all(z["nombre"].startswith("Zona nueva ") for z in alertas.cargar_umbrales().values())

    # La lluvia válida queda con el lote; la que no es número va a cuarentena
    assert len(pd.read_csv(dir_lote / "limpios" / "lluvia.csv")) == 1
    assert len(pd.read_csv(dir_lote / "cuarentena" / "lluvia.csv")) == 1
    res = alertas.calcular_alertas()
    assert [s["lluvia_mm"] for s in res["serie"]] == [180.0]
    con_alerta = [a for a in res["alertas"] if a["horas_sobre_umbral"]]
    assert con_alerta and all(a["id_estacion"] == "EST-01" for a in con_alerta)


def test_sin_lote_limpio_usa_el_ejemplo(tmp_path, monkeypatch):
    monkeypatch.setattr(rutas, "DIR_CLEAN", tmp_path / "vacio")
    monkeypatch.setattr(alertas, "DIR_CLEAN", tmp_path / "vacio")
    assert rutas.ruta_zonas() == DIR_RAW / "zonas_amenaza.geojson"
    assert alertas.ruta_lluvia() == DIR_RAW / "lluvia_horaria_sep2026.csv"


def test_lote_sin_lluvia_no_hereda_la_del_lote_anterior(tmp_path):
    dir_lote, clean, _, _ = _lote_distinto(tmp_path)
    assert (clean / "lluvia.csv").exists()
    (dir_lote / "limpios" / "lluvia.csv").unlink()
    publicar_limpios(dir_lote, dir_clean=clean)
    assert not (clean / "lluvia.csv").exists()


def test_predial_partido_con_espacio_se_corrige_y_queda_en_bitacora(tmp_path):
    dir_lote, _, id_inm, predial = _lote_distinto(tmp_path)
    limpios = pd.read_csv(dir_lote / "limpios" / "inmuebles.csv", dtype=str)
    assert limpios.loc[limpios["id_inmueble"] == id_inm, "codigo_predial"].item() == predial
    bit = pd.read_csv(dir_lote / "bitacora_cambios.csv", dtype=str)
    fila = bit[(bit["regla"] == "Q80") & (bit["registro"] == id_inm)]
    assert fila["valor_nuevo"].tolist() == [predial] and fila["destino"].tolist() == ["bitacora"]


def test_asistente_reconoce_las_localidades_del_lote(monkeypatch):
    lote = ["Localidad Metropolitana", "Localidad Norte-Centro Histórico", "Localidad Riomar",
            "Localidad Suroccidente", "Localidad Suroriente"]
    monkeypatch.setattr(hechos, "catalogo_localidades", lambda: lote)
    t = enrutador.normalizar_texto
    assert enrutador._detectar_localidad(t("¿Cómo está Riomar?")) == "Localidad Riomar"
    assert enrutador._detectar_localidad(t("críticos en la localidad Norte Centro Histórico")) == "Localidad Norte-Centro Histórico"
    assert enrutador._detectar_localidad(t("¿y en el norte?")) == "Localidad Norte-Centro Histórico"
    assert enrutador._detectar_localidad(t("zona suroccidente")) == "Localidad Suroccidente"
    assert enrutador._detectar_localidad(t("¿qué pasa en el centro?")) is None
