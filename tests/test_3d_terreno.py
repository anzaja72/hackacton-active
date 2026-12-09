"""Contrato del terreno 3D: relieve de demostración, Terrarium y vista pública sin inmuebles."""
import json
import re
import struct
import zlib
from pathlib import Path

from fastapi.testclient import TestClient

from scripts.preparar_dem import generar
from src.api.app import app

RAIZ = Path(__file__).resolve().parents[1]
ZONAS = RAIZ / "data" / "raw" / "zonas_amenaza.geojson"
WEB = RAIZ / "web"
c = TestClient(app)

CLAVES = {
    "bbox_lonlat",
    "ancho_px",
    "alto_px",
    "z_min_m",
    "z_max_m",
    "metros_por_pixel_x",
    "metros_por_pixel_y",
    "fuente",
    "es_terreno_real",
    "atribucion",
    "aviso",
}


def _png_rgb(ruta: Path):
    datos = ruta.read_bytes()
    assert datos[:8] == b"\x89PNG\r\n\x1a\n"
    pos = 8
    ancho = alto = None
    idat = b""
    while pos < len(datos):
        n = struct.unpack(">I", datos[pos : pos + 4])[0]
        etiqueta = datos[pos + 4 : pos + 8]
        trozo = datos[pos + 8 : pos + 8 + n]
        if etiqueta == b"IHDR":
            ancho, alto = struct.unpack(">II", trozo[:8])
        elif etiqueta == b"IDAT":
            idat += trozo
        elif etiqueta == b"IEND":
            break
        pos += 12 + n
    crudo = zlib.decompress(idat)
    filas = []
    i = 0
    paso = ancho * 3
    for _ in range(alto):
        assert crudo[i] == 0
        i += 1
        filas.append(crudo[i : i + paso])
        i += paso
    return ancho, alto, filas


def _metros(r, g, b):
    return r * 256 + g + b / 256 - 32768


def _coords(nodo, xs, ys):
    if isinstance(nodo, list) and nodo and isinstance(nodo[0], (int, float)):
        xs.append(float(nodo[0]))
        ys.append(float(nodo[1]))
    elif isinstance(nodo, list):
        for parte in nodo:
            _coords(parte, xs, ys)


def _cuerpo(src: str, nombre: str) -> str:
    hallado = re.search(rf"(?:async )?function {nombre}\b", src)
    assert hallado, nombre
    i = hallado.start()
    resto = src[hallado.end() :]
    sig = re.search(r"\nasync function |\nfunction ", resto)
    assert sig, nombre
    return src[i : hallado.end() + sig.start()]


def test_relieve_sintetico_y_terrarium(tmp_path):
    meta = generar(ZONAS, tmp_path, "sintetico")
    assert CLAVES <= set(meta)
    assert meta["es_terreno_real"] is False
    assert meta["textura_orto"] is None
    assert "Terreno real de referencia" in meta["aviso"]
    w, h, filas = _png_rgb(tmp_path / "terreno_terrarium.png")
    assert (w, h) == (meta["ancho_px"], meta["alto_px"])
    muestras = []
    for fila in filas:
        for i in range(0, len(fila), 3):
            muestras.append(_metros(fila[i], fila[i + 1], fila[i + 2]))
    assert abs(min(muestras) - meta["z_min_m"]) <= 0.5
    assert abs(max(muestras) - meta["z_max_m"]) <= 0.5
    zonas = json.loads(ZONAS.read_text(encoding="utf-8"))
    xs, ys = [], []
    for f in zonas["features"]:
        _coords(f["geometry"]["coordinates"], xs, ys)
    oeste, sur, este, norte = meta["bbox_lonlat"]
    assert min(xs) >= oeste and max(xs) <= este
    assert min(ys) >= sur and max(ys) <= norte


def test_archivos_servidos_y_pagina():
    meta = json.loads((WEB / "datos3d" / "terreno.json").read_text(encoding="utf-8"))
    assert meta["es_terreno_real"] is True
    assert "Copernicus" in meta["atribucion"]
    assert meta["z_max_m"] > 80
    assert (WEB / "datos3d" / "orto.jpg").is_file()
    peso = sum(p.stat().st_size for p in (WEB / "datos3d").iterdir() if p.is_file())
    assert peso < 2_500_000
    pagina = c.get("/terreno3d.html")
    assert pagina.status_code == 200
    assert "Terreno real de referencia · datos de riesgo sintéticos" in pagina.text
    assert 'lang="es-CO"' in pagina.text
    api = c.get("/api/3d/terreno")
    assert api.status_code == 200
    assert api.json()["es_terreno_real"] is True
    js = (WEB / "js" / "terreno3d.js").read_text(encoding="utf-8")
    assert "https://" not in js
    publico = _cuerpo(js, "cargarVistaPublica")
    for vedado in ("/api/inmuebles", "INM-", "telefono", "lat", "lon"):
        assert vedado not in publico
    zona = _cuerpo(js, "htmlZonaPublica")
    for vedado in ("INM-", "telefono", "lat", "lon"):
        assert vedado not in zona
