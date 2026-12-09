import csv
from pathlib import Path

import pytest
from fastapi import HTTPException

from src.api.auth import obtener_rol, requiere_funcionario
from src.privacidad import (agregar_publico, enmascarar_telefono, hogares_notificables,
                            minimizar_publico, suprimir, suprimir_texto)

RAW = Path(__file__).resolve().parents[1] / "data" / "raw"


def test_roles(monkeypatch):
    monkeypatch.setenv("FUNCIONARIO_TOKEN", "demo-territorio-previene")
    assert obtener_rol(None) == "publico"
    assert obtener_rol("Bearer malo") == "publico"
    assert obtener_rol("Bearer demo-territorio-previene") == "funcionario"


def test_401_sin_token():
    with pytest.raises(HTTPException) as e:
        requiere_funcionario("publico")
    assert e.value.status_code == 401
    assert requiere_funcionario("funcionario") == "funcionario"


def test_supresion():
    assert suprimir(4) == "<5" and suprimir(5) == 5 and suprimir(0) == 0
    assert suprimir_texto(3) == "menos de 5"
    inm = [{"id_zona": "Z1", "barrio": "A"}] * 3 + [{"id_zona": "Z2", "barrio": "B"}] * 6
    r = agregar_publico(inm)
    assert r["id_zona"] == [{"id_zona": "Z1", "inmuebles": "<5"}, {"id_zona": "Z2", "inmuebles": 6}]


def test_telefono_y_minimizacion():
    assert enmascarar_telefono("3151238037") == "315***8037"
    p = minimizar_publico({"id_inmueble": "x", "id_hogar": "y", "latitud": 1, "longitud": 2, "barrio": "A"})
    assert p == {"barrio": "A"}


def test_notificables_992():
    with open(RAW / "hogares.csv", newline="", encoding="utf-8") as f:
        h = list(csv.DictReader(f))
    assert len(h) == 1220
    assert len(hogares_notificables(h)) == 992
