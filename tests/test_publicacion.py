"""Vista ciudadana publicada: solo agregados, lista cerrada de archivos, sin acceso de funcionarios y
subida a Netlify en un solo sentido (equipo local -> sitio público)."""
import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient

from src import publicacion as pub
from src.api.app import app
from src.privacidad import rastros_individuales
from tests.conftest import TOKEN_SERVICIO_PRUEBAS

c = TestClient(app)
AUTH = {"Authorization": "Bearer " + TOKEN_SERVICIO_PRUEBAS}
PAGINAS_FUNCIONARIO = ("ingresar.html", "inicio.html", "index.html.bak", "mapa.html", "plan.html", "campo.html",
                       "calidad.html", "alertas.html", "resumen.html", "simulador.html", "publicar.html")


@pytest.fixture()
def sitio(tmp_path, monkeypatch):
    """Arma el sitio en una carpeta temporal, con bitácora temporal."""
    monkeypatch.setattr(pub, "DESTINO", tmp_path / "sitio_publico")
    monkeypatch.setattr(pub, "DIR_REGISTRO", tmp_path / "registro")
    monkeypatch.setattr(pub, "HISTORIAL", tmp_path / "registro" / "historial.jsonl")
    manifiesto = pub.construir()
    return pub.DESTINO, manifiesto


def test_sitio_solo_trae_paginas_ciudadanas_y_agregados(sitio):
    destino, manifiesto = sitio
    assert pub.revisar_sitio(destino) == []
    nombres = {p.relative_to(destino).as_posix() for p in destino.rglob("*") if p.is_file()}
    assert {"index.html", "publico.html", "terreno3d.html", "img/alcaldia.png", "_redirects", "_headers"} <= nombres
    assert not any(n in nombres for n in PAGINAS_FUNCIONARIO)
    assert not any(n.startswith("estatico/api/") and "/inmuebles" in n for n in nombres)
    for p in (destino / "estatico").rglob("*"):
        if p.is_file():
            assert rastros_individuales(p.read_text(encoding="utf-8")) == [], p
    assert set(manifiesto["archivos"]) == nombres - {"manifiesto.json"}


def test_paginas_marcadas_como_sitio_publico_y_sin_acceso_funcionarios(sitio):
    destino, _ = sitio
    for pagina in ("index.html", "publico.html", "terreno3d.html"):
        html = (destino / pagina).read_text(encoding="utf-8")
        assert 'data-sitio="publico"' in html
        assert "ingresar.html" not in html and "Acceso funcionarios" not in html
    # La cabecera ciudadana (comun.js) no enlaza pantallas de funcionario
    js = (destino / "js" / "comun.js").read_text(encoding="utf-8")
    inicio = js.index("function renderCabeceraPublica")
    cabecera = js[inicio: js.index("function renderBarraSuperior")]
    assert "alcaldia.png" in cabecera and "ingresar" not in cabecera and "/mapa.html" not in cabecera


def test_publicacion_json_sin_quien_publico(sitio):
    destino, _ = sitio
    datos = json.loads((destino / pub.ARCHIVO_PUBLICACION).read_text(encoding="utf-8"))
    assert datos["publicado_en"] and datos["lote"]
    assert "usuario" not in json.dumps(datos)


def test_revision_rechaza_datos_individuales_y_archivos_fuera_de_lista(sitio):
    destino, _ = sitio
    (destino / "estatico" / "api" / "publico" / "resumen.json").write_text('{"x": "INM-00001"}', encoding="utf-8")
    (destino / "ingresar.html").write_text("<html></html>", encoding="utf-8")
    problemas = " | ".join(pub.revisar_sitio(destino))
    assert "identificador de inmueble" in problemas
    assert "ingresar.html: no está en la lista" in problemas


def test_api_publicacion_exige_funcionario():
    assert c.get("/api/publicacion").status_code == 401
    assert c.post("/api/publicacion", json={"subir": False}).status_code == 401


def test_api_publica_ultima_publicacion():
    r = c.get("/api/publico/publicacion")
    assert r.status_code == 200 and "publicado_en" in r.json()


def test_api_arma_paquete_y_deja_constancia(tmp_path, monkeypatch):
    monkeypatch.setattr(pub, "DESTINO", tmp_path / "sitio_publico")
    monkeypatch.setattr(pub, "DIR_REGISTRO", tmp_path / "registro")
    monkeypatch.setattr(pub, "HISTORIAL", tmp_path / "registro" / "historial.jsonl")
    r = c.post("/api/publicacion", json={"subir": False}, headers=AUTH)
    assert r.status_code == 200, r.text
    assert r.json()["subido"] is False and r.json()["archivos"] > 10
    estado = c.get("/api/publicacion", headers=AUTH).json()
    assert estado["ultima"]["lote"] and estado["historial"][0]["usuario"] == "servicio"
    # Solo dice si falta configurar Netlify; nunca devuelve el token
    assert all(isinstance(v, bool) for v in estado["netlify"].values())


def test_subir_sin_configuracion_explica_que_falta(sitio, monkeypatch):
    monkeypatch.setattr(pub, "_leer_env", lambda nombre: None)
    monkeypatch.setattr(pub, "_sitio_netlify", lambda: None)
    with pytest.raises(pub.ErrorPublicacion, match="NETLIFY_AUTH_TOKEN"):
        pub.desplegar()


class _Resp:
    def __init__(self, status, datos):
        self.status_code, self._d = status, datos

    def json(self):
        return self._d


class _NetlifyFalso:
    def __init__(self):
        self.llamadas = []

    def post(self, url, content=None, headers=None):
        self.llamadas.append(("POST", url, content, headers))
        return _Resp(200, {"id": "d1", "state": "uploading"})

    def get(self, url, headers=None):
        self.llamadas.append(("GET", url, None, headers))
        return _Resp(200, {"id": "d1", "state": "ready", "ssl_url": "https://ejemplo.netlify.app"})


def test_desplegar_sube_zip_del_sitio_a_la_api_de_netlify(sitio, monkeypatch):
    destino, manifiesto = sitio
    monkeypatch.setattr(pub, "_leer_env", lambda nombre: {"NETLIFY_AUTH_TOKEN": "tok-prueba"}.get(nombre))
    monkeypatch.setattr(pub, "_sitio_netlify", lambda: "sitio-123")
    monkeypatch.setattr(pub.time, "sleep", lambda s: None)
    falso = _NetlifyFalso()
    r = pub.desplegar(destino, cliente_http=falso)
    assert r == {"id": "d1", "estado": "ready", "url": "https://ejemplo.netlify.app"}
    metodo, url, cuerpo, cab = falso.llamadas[0]
    assert url == "https://api.netlify.com/api/v1/sites/sitio-123/deploys"
    assert cab["Authorization"] == "Bearer tok-prueba" and cab["Content-Type"] == "application/zip"
    nombres = set(zipfile.ZipFile(io.BytesIO(cuerpo)).namelist())
    assert nombres == set(manifiesto["archivos"]) | {"manifiesto.json"}
