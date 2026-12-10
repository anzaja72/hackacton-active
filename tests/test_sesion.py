"""Usuario y clave del funcionario: sesión, bloqueo, vencimiento y token de servicio."""
import pytest
from fastapi.testclient import TestClient

from src.api import auth
from src.api.app import app

c = TestClient(app)
DEMO = {"usuario": "funcionario.demo", "clave": "Previene-2026"}


def _entrar():
    r = c.post("/api/sesion", json=DEMO)
    assert r.status_code == 200, r.text
    return r.json()


def test_login_correcto_y_estado():
    d = _entrar()
    assert d["usuario"] == "funcionario.demo" and d["expira_en_s"] == 8 * 3600
    assert len(d["token"]) >= 32
    h = {"Authorization": "Bearer " + d["token"]}
    e = c.get("/api/sesion", headers=h).json()
    assert e["rol"] == "funcionario" and e["usuario"] == "funcionario.demo"
    assert c.get("/api/plan", headers=h).status_code in (200, 404, 503)  # autorizado (no 401)


def test_login_incorrecto_mensaje_generico():
    r1 = c.post("/api/sesion", json={"usuario": "funcionario.demo", "clave": "mala"})
    r2 = c.post("/api/sesion", json={"usuario": "no.existe", "clave": "mala"})
    assert r1.status_code == r2.status_code == 401
    assert r1.json() == r2.json() == {"detail": "Usuario o clave incorrectos"}


def test_estado_sin_sesion_es_publico():
    assert c.get("/api/sesion").json()["rol"] == "publico"
    assert c.get("/api/sesion", headers={"Authorization": "Bearer inventado"}).json()["rol"] == "publico"


def test_bloqueo_tras_cinco_fallos():
    for _ in range(5):
        assert c.post("/api/sesion", json={"usuario": "funcionario.demo", "clave": "x"}).status_code == 401
    r = c.post("/api/sesion", json=DEMO)  # incluso con la clave buena queda bloqueado
    assert r.status_code == 429
    assert "intentos" in r.json()["detail"].lower()


def test_bloqueo_vence(monkeypatch):
    for _ in range(5):
        c.post("/api/sesion", json={"usuario": "funcionario.demo", "clave": "x"})
    auth._fallos["funcionario.demo"]["hasta"] -= auth.BLOQUEO_S + 1
    assert c.post("/api/sesion", json=DEMO).status_code == 200


def test_token_vence():
    d = _entrar()
    h = {"Authorization": "Bearer " + d["token"]}
    auth._sesiones[d["token"]]["vence"] -= auth.VIGENCIA_S + 1
    assert c.get("/api/sesion", headers=h).json()["rol"] == "publico"
    assert c.get("/api/inmuebles", headers=h).status_code == 401


def test_salir_cierra_sesion():
    d = _entrar()
    h = {"Authorization": "Bearer " + d["token"]}
    assert c.delete("/api/sesion", headers=h).status_code == 200
    assert c.get("/api/sesion", headers=h).json()["rol"] == "publico"
    assert c.get("/api/inmuebles", headers=h).status_code == 401


def test_sin_variable_el_token_demo_ya_no_sirve(monkeypatch, tmp_path):
    monkeypatch.delenv("FUNCIONARIO_TOKEN", raising=False)
    monkeypatch.setattr(auth, "RAIZ", tmp_path)  # sin .env
    assert auth._token_esperado() is None
    assert auth.obtener_rol("Bearer demo-territorio-previene") == "publico"
    assert auth.obtener_rol("Bearer ") == "publico"


def test_token_de_servicio_con_variable(monkeypatch):
    monkeypatch.setenv("FUNCIONARIO_TOKEN", "token-de-servicio-x")
    assert auth.obtener_rol("Bearer token-de-servicio-x") == "funcionario"
    assert auth.obtener_rol("Bearer otro") == "publico"


@pytest.mark.parametrize("ruta", ["/api/plan", "/api/inmuebles", "/api/indicadores", "/api/lotes", "/api/ia/estado"])
def test_endpoints_de_funcionario_401_sin_sesion(ruta):
    assert c.get(ruta).status_code == 401, ruta


def test_usuario_desde_entorno(monkeypatch):
    sal = "ab" * 16
    monkeypatch.setenv("FUNCIONARIO_USUARIO", "ana.perez")
    monkeypatch.setenv("FUNCIONARIO_CLAVE_HASH", sal + "$" + auth.hash_clave("OtraClave-123", sal))
    assert c.post("/api/sesion", json={"usuario": "ana.perez", "clave": "OtraClave-123"}).status_code == 200
    assert c.post("/api/sesion", json={"usuario": "ana.perez", "clave": "otra"}).status_code == 401
