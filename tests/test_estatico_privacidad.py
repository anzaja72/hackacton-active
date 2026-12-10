"""El paquete ciudadano (web/estatico) se publica sin control de acceso: solo trae recursos de una lista
explícita (agregados por barrio o zona, polígonos, alertas y recursos de interfaz), nunca registros por
inmueble ni por hogar. El detalle por inmueble se sirve solo desde la API local, con sesión."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from scripts import exportar_estatico as exp
from src.api.app import app

RAIZ = Path(__file__).resolve().parents[1]
ESTATICO = RAIZ / "web" / "estatico"
requiere_paquete = pytest.mark.skipif(not ESTATICO.is_dir(), reason="web/estatico no está generado")
cliente = TestClient(app)


@pytest.fixture
def cab_funcionario():
    from src.api import auth

    return {"Authorization": "Bearer " + auth._token_esperado()}


def _archivos():
    return sorted(r for r in ESTATICO.rglob("*") if r.is_file())


# --- Todo el paquete generado -----------------------------------------------------------------------


@requiere_paquete
def test_todo_el_paquete_esta_en_la_lista_de_permitidos_y_sin_registros_individuales():
    """Recorre TODOS los archivos (JSON, GeoJSON y cualquier otro), no una muestra."""
    assert _archivos(), "El paquete está vacío"
    problemas = exp.revisar_paquete(ESTATICO)
    assert not problemas, "El paquete ciudadano trae datos que no debe publicar:\n" + "\n".join(problemas[:20])


@requiere_paquete
def test_el_paquete_no_trae_rutas_por_inmueble_ni_fichas():
    relativas = {r.relative_to(ESTATICO).as_posix() for r in _archivos()}
    assert not [r for r in relativas if r.startswith(("api/inmuebles", "api/ficha"))]
    assert not [r for r in relativas if r.endswith((".html", ".csv"))]
    assert not [r for r in relativas if "/cuarentena" in r or "/bitacora" in r or "/informe" in r]
    assert not (ESTATICO / "api" / "inmuebles.json").exists()
    assert not (ESTATICO / "api" / "inmuebles.geojson").exists()


def _recorrer(nodo):
    """Entrega todos los diccionarios de un JSON, a cualquier profundidad."""
    if isinstance(nodo, dict):
        yield nodo
        for v in nodo.values():
            yield from _recorrer(v)
    elif isinstance(nodo, list):
        for v in nodo:
            yield from _recorrer(v)


@requiere_paquete
def test_json_y_geojson_solo_traen_poligonos_y_agregados():
    """Lee cada JSON/GeoJSON como datos (no como texto): sin puntos, sin llaves por inmueble u hogar."""
    llaves_prohibidas = {
        "id_inmueble", "ids_inmuebles", "id_hogar", "hogares", "hogares_resumen", "direccion", "direccion_aprox",
        "lat", "lon", "latitud", "longitud", "telefono", "grupo_sisben", "sisben", "tenencia", "jefe_hogar",
    }
    revisados = 0
    for ruta in _archivos():
        if ruta.suffix not in (".json", ".geojson"):
            continue
        revisados += 1
        for d in _recorrer(json.loads(ruta.read_text(encoding="utf-8"))):
            malas = llaves_prohibidas & set(d)
            assert not malas, f"{ruta.relative_to(RAIZ)}: llaves por inmueble u hogar {sorted(malas)}"
            if d.get("type") == "Feature":
                tipo = (d.get("geometry") or {}).get("type")
                assert tipo in ("Polygon", "MultiPolygon", "LineString", "MultiLineString"), (
                    f"{ruta.relative_to(RAIZ)}: geometría {tipo} (solo polígonos de zona y cauces)"
                )
    assert revisados >= 10


@requiere_paquete
def test_el_paquete_conserva_los_agregados_que_usa_la_interfaz():
    for rel in (
        "api/publico/resumen.json", "api/publico/zonas.geojson", "api/alertas.json", "api/plan/resumen.json",
        "api/plan.json", "api/plan/escenarios.json", "api/indicadores.json", "api/ia/respuestas.json",
        "api/3d/terreno.json", "api/estilos-mapa.json",
    ):
        assert (ESTATICO / rel).is_file(), rel
    plan = json.loads((ESTATICO / "api" / "plan.json").read_text(encoding="utf-8"))
    assert plan and all("ids_inmuebles" not in g for g in plan)
    # conteos pequeños suprimidos: ningún entero entre 1 y 4 en los campos de personas
    for g in plan:
        for campo in ("inmuebles", "personas", "menores_5", "adultos_mayores", "discapacidad", "criticos"):
            assert g[campo] == "<5" or g[campo] == 0 or g[campo] >= 5, (g["orden"], campo, g[campo])
    banco = json.loads((ESTATICO / "api" / "ia" / "respuestas.json").read_text(encoding="utf-8"))
    assert all(e["intencion"] != "por_que_inmueble" for e in banco["preguntas"])


# --- La lista de permitidos y el revisor -----------------------------------------------------------


def test_lista_de_permitidos_rechaza_recursos_por_inmueble():
    for rel in (
        "api/inmuebles.json", "api/inmuebles.geojson", "api/inmuebles/INM-00473.json", "api/ficha/INM-00473.html",
        "api/lotes/sample/cuarentena.json", "api/lotes/sample/bitacora.json", "api/lotes/sample/informe.csv",
        "api/hogares.json", "api/otro.json",
    ):
        assert not exp.permitido(rel), rel
    for rel in ("api/publico/resumen.json", "api/publico/zonas.geojson", "api/alertas.json", "api/lotes/sample/calidad.json"):
        assert exp.permitido(rel), rel


@pytest.mark.parametrize(
    "texto",
    [
        '{"id_inmueble": "X"}',
        '{"zona": "ZI-01", "ejemplo": "INM-00473"}',
        '{"type": "Feature", "geometry": {"type": "Point", "coordinates": [-74.8, 10.9]}}',
        '{"hogares": [{"num_personas": 4}]}',
        '{"lat": 10.9, "lon": -74.8}',
        '{"telefono": "pendiente"}',
        '{"ids_inmuebles": []}',
    ],
)
def test_el_revisor_detecta_registros_individuales(texto):
    assert exp.hallazgos_privacidad("api/publico/resumen.json", texto)


def test_el_revisor_acepta_agregados_y_poligonos():
    texto = json.dumps(
        {"por_zona": [{"id_zona": "ZI-01", "inmuebles": 50, "personas": "<5"}],
         "geo": {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": []}}}
    )
    assert exp.hallazgos_privacidad("api/publico/resumen.json", texto) == []


def test_el_exportador_se_niega_a_escribir_un_recurso_por_inmueble(tmp_path, monkeypatch):
    monkeypatch.setattr(exp, "DESTINO", tmp_path)
    with pytest.raises(SystemExit):
        exp.guardar_json("/api/inmuebles", [{"zona": "ZI-01"}])  # fuera de la lista
    with pytest.raises(SystemExit):
        exp.guardar_json("/api/plan", [{"orden": 1, "ids_inmuebles": ["INM-00001"]}])  # en la lista, con ids
    assert not list(tmp_path.rglob("*"))
    exp.guardar_json("/api/plan", [{"orden": 1, "inmuebles": 50}])
    assert (tmp_path / "api" / "plan.json").is_file()


def test_supresion_de_conteos_pequenos_en_escenarios_y_simulaciones():
    esc = exp.suprimir_escenarios({"efecto_mitad": {"criticos_que_bajan": 3, "personas_que_salen": 4, "discapacidad": 2, "menores_5": 9}})
    assert esc["efecto_mitad"] == {"criticos_que_bajan": 3, "personas_que_salen": "<5", "discapacidad": "<5", "menores_5": 9}
    sim = exp.suprimir_simulacion({"id_zona": "ZD-05", "hogares_notificables": 41, "por_canal": {"Llamada": 4, "SMS": 8}})
    assert sim["por_canal"] == {"Llamada": "<5", "SMS": 8} and sim["hogares_notificables"] == 41


# --- La API local exige sesión para el detalle por inmueble ----------------------------------------


@pytest.mark.parametrize(
    "ruta",
    [
        "/api/inmuebles",
        "/api/inmuebles?medida=vigilar_controlar_ocupacion",
        "/api/inmuebles.geojson",
        "/api/inmuebles/INM-00473",
        "/api/ficha/INM-00473",
        "/api/plan",
        "/api/plan/escenarios",
        "/api/indicadores",
    ],
)
def test_api_local_exige_sesion_para_el_detalle_por_inmueble(ruta):
    assert cliente.get(ruta).status_code == 401
    assert cliente.get(ruta, headers={"Authorization": "Bearer token-inventado"}).status_code == 401
    # el «token» de la demostración publicada no abre nada en el servidor local
    assert cliente.get(ruta, headers={"Authorization": "Bearer estatico-demo"}).status_code == 401


def test_api_local_entrega_el_detalle_con_sesion(cab_funcionario):
    inm = cliente.get("/api/inmuebles/INM-00473", headers=cab_funcionario)
    assert inm.status_code == 200 and inm.json()["id_inmueble"] == "INM-00473"
    assert "hogares" in inm.json()
    assert cliente.get("/api/ficha/INM-00473", headers=cab_funcionario).status_code == 200
    geo = cliente.get("/api/inmuebles.geojson", headers=cab_funcionario).json()
    assert geo["features"] and geo["features"][0]["geometry"]["type"] == "Point"


def test_rutas_publicas_no_traen_registros_por_inmueble():
    for ruta in ("/api/publico/resumen", "/api/plan/resumen", "/api/publico/zonas.geojson", "/api/alertas", "/api/zonas"):
        resp = cliente.get(ruta)
        assert resp.status_code == 200, ruta
        assert exp.hallazgos_privacidad("api/publico/resumen.json", resp.text) == [], ruta
