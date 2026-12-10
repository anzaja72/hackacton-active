"""Pruebas de la app web: páginas, APIs y privacidad de la vista pública."""
import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.api import auth
from src.api.app import app

RAIZ = Path(__file__).resolve().parents[1]
WEB = RAIZ / "web"
from src.rutas import DIR_OUT  # noqa: E402

pytestmark = pytest.mark.skipif(
    not (DIR_OUT / "indicadores.json").exists(),
    reason="ejecute make datos modelo plan",
)

c = TestClient(app)


def _H():
    # Token esperado según auth (entorno, .env o demo), sin fijarlo a mano
    return {"Authorization": "Bearer " + auth._token_esperado()}


PAGINAS = [
    "/", "/index.html", "/mapa.html", "/plan.html", "/alertas.html", "/campo.html",
    "/publico.html", "/calidad.html", "/inicio.html", "/resumen.html", "/simulador.html", "/css/tokens.css", "/css/app.css", "/js/comun.js",
    "/js/simulador.js", "/js/dictado.js",
    "/js/mapa-base.js", "/vendor/leaflet/leaflet.js",
]


@pytest.mark.parametrize("ruta", PAGINAS)
def test_paginas_200(ruta):
    r = c.get(ruta)
    assert r.status_code == 200, ruta
    if ruta.endswith(".html") or ruta == "/":
        if ruta != "/calidad.html":
            assert 'lang="es-CO"' in r.text, ruta


def test_sin_cdn():
    patron = re.compile(r'(src|href)="https?://|fonts\.googleapis|cdn\.tailwindcss')
    for f in sorted(WEB.glob("*.html")):
        assert not patron.search(f.read_text(encoding="utf-8")), f.name


@pytest.mark.parametrize("ruta", [
    "/api/estilos-mapa", "/api/zonas", "/api/publico/resumen", "/api/publico/zonas.geojson",
    "/api/plan/resumen", "/api/alertas", "/api/publico/calidad",
])
def test_api_publica_200(ruta):
    assert c.get(ruta).status_code == 200, ruta


@pytest.mark.parametrize("ruta", ["/api/plan", "/api/inmuebles", "/api/indicadores", "/api/inmuebles/INM-00473"])
def test_api_funcionario(ruta):
    assert c.get(ruta).status_code == 401, ruta
    assert c.get(ruta, headers=_H()).status_code == 200, ruta


def test_api_desconocida_404_json():
    r = c.get("/api/no-existe")
    assert r.status_code == 404
    assert "detail" in r.json()


PROHIBIDAS = {
    "id_inmueble", "id_hogar", "ids_inmuebles", "telefono", "telefono_enmascarado", "lat",
    "lon", "latitud", "longitud", "grupo_sisben", "tenencia",
}


def _claves(o):
    if isinstance(o, dict):
        for k, v in o.items():
            yield k
            yield from _claves(v)
    elif isinstance(o, list):
        for v in o:
            yield from _claves(v)


@pytest.mark.parametrize("ruta", [
    "/api/publico/resumen", "/api/publico/zonas.geojson", "/api/publico/calidad", "/api/alertas",
])
def test_publico_sin_datos_personales(ruta):
    r = c.get(ruta)
    assert r.status_code == 200
    assert not (set(_claves(r.json())) & PROHIBIDAS), ruta
    assert "INM-" not in r.text and "HOG-" not in r.text, ruta


def test_publico_html_no_llama_funcionario():
    for rel in ("publico.html", "js/publico.js"):
        txt = (WEB / rel).read_text(encoding="utf-8")
        for malo in ("/api/inmuebles", '/api/plan"', "/api/indicadores", "Authorization", "apiFetch"):
            assert malo not in txt, f"{rel} contiene {malo}"


def test_ficha_y_css():
    r = c.get("/api/ficha/INM-00473", headers=_H())
    assert r.status_code == 200
    assert "/css/tokens.css" in r.text
    assert c.get("/css/tokens.css").status_code == 200


def test_no_hay_cifras_ni_codigos_en_html_de_pagina():
    # Las páginas A no llevan cifras fijas ni códigos R/Q en el HTML estático
    for rel in ("index.html", "plan.html"):
        cuerpo = re.sub(r"<(script|style)\b.*?</\1>", "", (WEB / rel).read_text(encoding="utf-8"), flags=re.S)
        texto = re.sub(r"<[^>]+>", " ", cuerpo)
        assert not re.search(r"\d", texto), rel
        assert not re.search(r"\b[RQ]\d", texto), rel


def test_badge_lote_no_dice_aprobado_con_lote_pendiente():
    # El arreglo de comun.js usa lote.estado (la API devuelve {lote:{id,estado}})
    js = (WEB / "js/comun.js").read_text(encoding="utf-8")
    assert "lote.estado" in js
    d = c.get("/api/lotes/sample/calidad", headers=_H()).json()
    assert isinstance(d.get("lote"), dict) and "estado" in d["lote"]


def test_cada_pagina_tiene_contenido_principal():
    """Enlace «Saltar al contenido» necesita <main id="contenido"> en cada página."""
    for f in sorted(WEB.glob("*.html")):
        assert 'id="contenido"' in f.read_text(encoding="utf-8"), f.name


def test_raiz_sirve_inicio():
    r = c.get("/")
    assert r.status_code == 200 and "¿Qué va a hacer hoy?" in r.text
