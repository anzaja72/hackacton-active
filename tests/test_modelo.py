"""Pruebas del modelo de riesgo: distribución de referencia, contrato, monotonía, rango, explicaciones y tiempo."""
import json
import time
from pathlib import Path

import pandas as pd
import pytest
from jsonschema import Draft202012Validator

from src.modelo import risk_model as rm
from src.modelo.generar import RUTA_SCHEMA, cargar_pesos, ejecutar_modelo, preparar_filas

RAIZ = Path(__file__).resolve().parent.parent
REF = RAIZ / "ref" / "resultados_preliminares" / "resultados_inmuebles.csv"
# Las pruebas usan siempre la muestra limpia de ref/ (estable aunque data/clean/ cambie).
LIMPIOS = RAIZ / "ref" / "lotes" / "sample" / "limpios"


@pytest.fixture(scope="module")
def pesos():
    return cargar_pesos()


@pytest.fixture(scope="module")
def filas(pesos):
    return preparar_filas(LIMPIOS, pesos=pesos)


@pytest.fixture(scope="module")
def resultados(tmp_path_factory):
    return ejecutar_modelo(dir_clean=LIMPIOS, dir_out=tmp_path_factory.mktemp("out"))


def test_distribucion_de_referencia(resultados):
    conteo = pd.Series([x["nivel"] for x in resultados]).value_counts().to_dict()
    assert conteo == dict(critico=179, alto=330, medio=254, bajo=147)


def test_puntaje_y_niveles_iguales_a_la_referencia(resultados):
    """Inundación y deslizamiento siguen la referencia preliminar. El incendio sube por el factor de severidad."""
    ref = pd.read_csv(REF).set_index("id_inmueble")
    for x in resultados:
        base = ref.loc[x["id_inmueble"]]
        if x["tipo_amenaza"] == "incendio_forestal":
            assert x["A"] == 1.0
            assert x["puntaje"] >= base["puntaje"]
        else:
            assert x["puntaje"] == base["puntaje"]
            assert x["nivel"] == base["nivel"]
            assert x["medida"] == base["medida"]


def test_medidas_de_referencia(resultados):
    medidas = pd.Series([x["medida"] for x in resultados]).value_counts().to_dict()
    assert medidas == dict(mitigar=443, comunicar=377, vigilar_controlar_ocupacion=54, reubicar=36)


def test_contrato_y_archivos(tmp_path):
    res = ejecutar_modelo(dir_clean=LIMPIOS, dir_out=tmp_path)
    validador = Draft202012Validator(json.loads(RUTA_SCHEMA.read_text(encoding="utf-8")))
    geo = json.loads((tmp_path / "resultados_inmuebles.geojson").read_text(encoding="utf-8"))
    assert len(geo["features"]) == len(res) == len(pd.read_csv(tmp_path / "resultados_inmuebles.csv"))
    for f in geo["features"]:
        validador.validate(f["properties"])
    assert [f["properties"]["posicion"] for f in geo["features"]] == list(range(1, len(res) + 1))


def test_puntaje_en_rango_y_tres_explicaciones(resultados):
    for x in resultados:
        assert 0 <= x["puntaje"] <= 100
        assert len(x["explicacion"]) == 3
        assert all(0 <= x[k] <= 1 for k in ("A", "VF", "VS"))
        pts = [e["puntos"] for e in x["explicacion"]]
        assert pts == sorted(pts, reverse=True)


def test_monotonia_empeorar_estado_nunca_baja_el_puntaje(filas, pesos):
    for r in filas[:300]:
        p = [rm.puntaje({**r, "estado_estructural": e}, pesos)[0] for e in ("Bueno", "Regular", "Malo")]
        assert p[0] <= p[1] <= p[2]


def test_monotonia_material_y_personas(filas, pesos):
    for r in filas[:200]:
        mats = sorted(pesos["MAT"], key=pesos["MAT"].get)
        p = [rm.puntaje({**r, "material_predominante": m}, pesos)[0] for m in mats]
        assert p == sorted(p)
        assert rm.puntaje({**r, "num_personas": r["num_personas"] + 1}, pesos)[0] >= rm.puntaje(r, pesos)[0]


def test_pesos_no_cambian_nada_en_el_codigo(filas, pesos):
    """Cambiar el peso en el dict cambia el resultado: los pesos viven en la configuración."""
    r = filas[0]
    otros = {**pesos, "W_V": dict(fisica=0.9, social=0.1)}
    assert rm.puntaje(r, pesos)[0] != rm.puntaje(r, otros)[0]


def test_recalculo_menor_a_2_segundos(filas, pesos):
    t0 = time.time()
    rm.calcular_todos(filas, pesos)
    assert time.time() - t0 < 2
