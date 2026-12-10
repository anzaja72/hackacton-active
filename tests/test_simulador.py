"""Simulador de inversión: costos trazables al archivo de referencia, selección por presupuesto y efecto con el motor del plan."""
import csv
import hashlib
import json

import pytest
from fastapi.testclient import TestClient

from scripts.exportar_estatico import permitido
from src.api import auth, routes_datos
from src.api.app import app
from src.modelo import risk_model as rm
from src.modelo.generar import RUTA_PESOS, cargar_pesos, preparar_filas
from src.plan import simulador as sim
from src.plan.generar import cargar_escenarios
from src.plan.reglas import agrupar_plan

cliente = TestClient(app)
RUTA_COSTOS = routes_datos.RAIZ / "data" / "raw" / "costos_referencia.csv"
MUCHO = 10**12


@pytest.fixture(scope="module")
def base():
    pesos = cargar_pesos()
    filas = preparar_filas(routes_datos._dir_clean_efectivo(), pesos=pesos)
    resultados = rm.calcular_todos(filas, pesos)
    config = sim.cargar_config()
    return dict(
        pesos=pesos, filas=filas, res={x["id_inmueble"]: x for x in resultados},
        grupos=agrupar_plan(filas, resultados), config=config, costos=sim.cargar_costos(routes_datos.RAIZ / config["fuente_costos"]),
    )


def _simular(b, presupuesto, **kw):
    return sim.simular(b["grupos"], b["filas"], b["res"], b["pesos"], b["costos"], b["config"], presupuesto_cop=presupuesto, **kw)


def _todo_levantado(b, cantidad=100):
    """Una cantidad medida para cada obra por levantar (en inundación basta una de las dos opciones)."""
    cantidades = {}
    for g in b["grupos"]:
        vistas = set()
        for c in b["config"]["conceptos"]:
            if c["cantidad"] != "levantamiento" or c["medida"] != g["medida"] or c.get("tipo_amenaza") not in (None, g["tipo_amenaza"]):
                continue
            if c.get("alternativa") in vistas:
                continue
            vistas.add(c.get("alternativa") or c["intervencion"])
            cantidades.setdefault(sim.clave_grupo(g), {})[c["intervencion"]] = cantidad
    return cantidades


@pytest.fixture
def cab():
    return {"Authorization": "Bearer " + auth._token_esperado()}


def test_los_costos_unitarios_y_unidades_salen_del_archivo_de_referencia(base):
    with open(RUTA_COSTOS, encoding="utf-8") as f:
        archivo = {r["intervencion"]: r for r in csv.DictReader(f)}
    d = _simular(base, MUCHO, cantidades=_todo_levantado(base))
    lineas = [l for g in d["grupos"] for l in g["lineas"]]
    assert lineas and {l["intervencion"] for l in lineas} == set(archivo)  # se usan los 8 renglones y ninguno más
    for l in lineas:
        ref = archivo[l["intervencion"]]
        assert l["costo_unitario_cop"] == int(ref["costo_referencia_cop"]) and l["unidad"] == ref["unidad"]
        assert l["fuente"] == "data/raw/costos_referencia.csv"
        if l["cantidad"] is not None:
            assert l["subtotal_cop"] == round(l["cantidad"] * l["costo_unitario_cop"])


def test_las_cantidades_salen_de_los_datos_del_lote(base):
    filas = {r["id_inmueble"]: r for r in base["filas"]}
    d = _simular(base, 0)
    por_clave = {g["clave"]: g for g in d["grupos"]}
    for g in base["grupos"]:
        lineas = {l["intervencion"]: l for l in por_clave[sim.clave_grupo(g)]["lineas"]}
        if g["medida"] == "reubicar":
            assert lineas["Reubicación de vivienda (VIP/VIS)"]["cantidad"] == g["inmuebles"] == len(g["ids_inmuebles"])
        if g["medida"] == "vigilar_controlar_ocupacion":
            sin_visita = sum(1 for i in g["ids_inmuebles"] if not filas[i]["visita_vigente"])
            assert lineas["Visita técnica de evaluación"]["cantidad"] == sin_visita
        if g["medida"] == "mitigar":
            no_bueno = sum(1 for i in g["ids_inmuebles"] if filas[i]["estado_estructural"] != "Bueno")
            assert lineas["Mejoramiento estructural de vivienda"]["cantidad"] == no_bueno
        if g["medida"] == "comunicar":
            assert not lineas and por_clave[sim.clave_grupo(g)]["decision"] == "sin_costo_referencia"


def test_sin_metros_ni_hectareas_el_costo_queda_pendiente_de_levantamiento(base):
    d = _simular(base, MUCHO)  # ni con todo el dinero entra un grupo cuyo costo no se conoce
    mitigar = [g for g in d["grupos"] if g["medida"] == "mitigar"]
    assert len(mitigar) == 14
    for g in mitigar:
        assert g["estado_costo"] == "pendiente" and g["costo_cop"] is None and g["decision"] == "pendiente_levantamiento"
        assert g["pendientes"] and all(l["subtotal_cop"] is None for l in g["lineas"] if l["estado"] == sim.PENDIENTE)
        unidades = {p["unidad"] for p in g["pendientes"]}
        assert unidades <= {"metro lineal", "metro lineal/año", "hectárea"}
    assert d["resumen"]["pendiente_levantamiento"] == 14
    por_levantar = [v for v in d["verificaciones_pendientes"] if v.startswith("Levantar en terreno")]
    assert len(por_levantar) == 3  # una línea por tipo de obra: cauce, ladera y cortafuego
    assert sum(v.count("ZI-") + v.count("ZD-") + v.count("ZF-") for v in por_levantar) == 14


def test_al_digitar_la_cantidad_medida_el_grupo_se_puede_costear(base):
    clave = "ZD-04|deslizamiento|mitigar"
    solo_muro = _simular(base, MUCHO, cantidades={clave: {"Muro de contención en ladera": 120}})
    g = next(x for x in solo_muro["grupos"] if x["clave"] == clave)
    assert g["decision"] == "pendiente_levantamiento" and [p["intervencion"] for p in g["pendientes"]] == ["Drenaje y manejo de aguas en ladera"]

    d = _simular(base, MUCHO, cantidades={clave: {"Muro de contención en ladera": 120, "Drenaje y manejo de aguas en ladera": 80}})
    g = next(x for x in d["grupos"] if x["clave"] == clave)
    mejoramiento = next(l for l in g["lineas"] if l["intervencion"] == "Mejoramiento estructural de vivienda")
    assert g["decision"] == "entra" and g["costo_cop"] == 120 * 3_200_000 + 80 * 650_000 + mejoramiento["subtotal_cop"]
    assert sum(l["digitada"] for l in g["lineas"]) == 2
    assert any("Cantidades digitadas" in v and "ZD-04" in v for v in d["verificaciones_pendientes"])

    # inundación: limpieza o canalización son opciones; con una basta y la otra no se cobra
    clave_i = "ZI-01|inundacion|mitigar"
    d = _simular(base, MUCHO, cantidades={clave_i: {"Limpieza y mantenimiento de cauce": 800}})
    g = next(x for x in d["grupos"] if x["clave"] == clave_i)
    assert g["decision"] == "entra" and {l["estado"] for l in g["lineas"]} == {"calculado", "no incluida"}


@pytest.mark.parametrize(
    "cantidades",
    [
        {"ZZ-99|inundacion|mitigar": {"Muro de contención en ladera": 10}},
        {"ZD-04|deslizamiento|mitigar": {"Mejoramiento estructural de vivienda": 1}},  # esa cantidad sale de los datos
        {"ZD-04|deslizamiento|mitigar": {"Franja cortafuego y limpieza de vegetación": 2}},
        {"ZD-04|deslizamiento|mitigar": {"Muro de contención en ladera": 0}},
        {"ZD-04|deslizamiento|mitigar": {"Muro de contención en ladera": -5}},
    ],
)
def test_cantidades_digitadas_invalidas_se_rechazan(base, cantidades, cab):
    with pytest.raises(ValueError):
        _simular(base, MUCHO, cantidades=cantidades)
    assert cliente.post("/api/plan/simular", json={"presupuesto_cop": MUCHO, "cantidades": cantidades}, headers=cab).status_code == 422


def test_el_presupuesto_decide_que_entra_en_el_orden_tecnico(base):
    costeables = [g for g in _simular(base, 0)["grupos"] if g["estado_costo"] == "completo"]
    primero = costeables[0]
    assert [g["orden"] for g in costeables] == sorted(g["orden"] for g in costeables)

    justo = _simular(base, primero["costo_cop"])
    assert [g["orden"] for g in justo["grupos"] if g["decision"] == "entra"] == [primero["orden"]]
    assert justo["saldo_cop"] == 0 and justo["costo_seleccionado_cop"] == primero["costo_cop"]

    falta_uno = _simular(base, primero["costo_cop"] - 1)
    g = next(x for x in falta_uno["grupos"] if x["orden"] == primero["orden"])
    assert g["decision"] == "no_cabe" and g["falta_cop"] == 1
    # el que no cabe queda pendiente y se sigue con los siguientes del orden técnico que sí caben
    entran = [x for x in falta_uno["grupos"] if x["decision"] == "entra"]
    assert entran and all(x["orden"] > primero["orden"] for x in entran)

    for presupuesto in (0, 500_000_000, 2_000_000_000, 6_000_000_000):
        d = _simular(base, presupuesto)
        entran = [x for x in d["grupos"] if x["decision"] == "entra"]
        assert d["costo_seleccionado_cop"] == sum(x["costo_cop"] for x in entran) <= presupuesto
        assert d["saldo_cop"] == presupuesto - d["costo_seleccionado_cop"]
        assert sum(d["resumen"].values()) == len(base["grupos"])
        for x in d["grupos"]:
            if x["decision"] == "no_cabe":
                assert x["falta_cop"] > 0
    todo = _simular(base, MUCHO)
    assert todo["resumen"]["no_cabe"] == 0 and todo["costo_seleccionado_cop"] == todo["costo_total_costeable_cop"]


def test_mas_presupuesto_nunca_saca_menos_personas_de_critico(base):
    cantidades = _todo_levantado(base)
    anteriores = (-1, -1)
    for presupuesto in (0, 10**9, 5 * 10**9, 2 * 10**10, MUCHO):
        d = _simular(base, presupuesto, cantidades=cantidades)
        actuales = (d["efecto"]["efecto_mitad"]["personas_que_salen"], d["efecto"]["efecto_completo"]["personas_que_salen"])
        assert actuales[0] <= actuales[1]
        assert actuales[0] >= anteriores[0] or presupuesto == 0
        anteriores = actuales


def test_con_todo_el_plan_financiado_el_efecto_es_el_del_plan(base):
    """Mismo motor: si entra todo lo que tiene efecto, las cifras son las de la pantalla del plan."""
    d = _simular(base, MUCHO, cantidades=_todo_levantado(base))
    assert d["resumen"]["pendiente_levantamiento"] == 0 and d["resumen"]["no_cabe"] == 0
    plan = cargar_escenarios(routes_datos.DIR_OUT)
    for escenario in ("efecto_mitad", "efecto_completo"):
        assert d["efecto"][escenario] == plan[escenario]
    assert d["efecto"]["efecto_completo"]["personas_que_salen"] == 1003 and d["efecto"]["efecto_mitad"]["personas_que_salen"] == 735


def test_solo_reubicacion_y_visitas_dan_el_mismo_efecto_en_los_dos_escenarios(base):
    d = _simular(base, MUCHO)  # sin levantamiento solo entran reubicación y visitas
    assert {g["medida"] for g in d["grupos"] if g["decision"] == "entra"} == {"reubicar", "vigilar_controlar_ocupacion"}
    completo, mitad = d["efecto"]["efecto_completo"], d["efecto"]["efecto_mitad"]
    assert completo == mitad and completo["criticos_que_bajan"] == completo["reubicados"] == 36
    reubicados = [g for g in base["grupos"] if g["medida"] == "reubicar"]
    assert completo["personas_que_salen"] == sum(g["personas"] for g in reubicados)
    assert d["costo_por_persona_que_sale_cop"]["efecto_completo"] == round(d["costo_seleccionado_cop"] / completo["personas_que_salen"])
    assert _simular(base, 0)["costo_por_persona_que_sale_cop"] == {"efecto_mitad": None, "efecto_completo": None}


def test_inmuebles_y_personas_cubiertos_por_dos_intervenciones_cuentan_una_vez(base):
    reubicar = next(g for g in base["grupos"] if g["medida"] == "reubicar")
    # los mismos inmuebles reciben además una visita técnica: dos intervenciones, las mismas personas
    visita = dict(reubicar, medida="vigilar_controlar_ocupacion", orden=reubicar["orden"] + 1)
    d = sim.simular([reubicar, visita], base["filas"], base["res"], base["pesos"], base["costos"], base["config"], presupuesto_cop=MUCHO)
    assert [g["decision"] for g in d["grupos"]] == ["entra", "entra"]
    assert d["cobertura"]["inmuebles"] == reubicar["inmuebles"] and d["cobertura"]["personas"] == reubicar["personas"]
    assert d["cobertura"]["menores_5"] == reubicar["menores_5"]
    solo = sim.simular([reubicar], base["filas"], base["res"], base["pesos"], base["costos"], base["config"], presupuesto_cop=MUCHO)
    assert d["efecto"] == solo["efecto"]
    assert d["efecto"]["efecto_completo"]["personas_que_salen"] == reubicar["personas"]

    # un grupo de mitigación tiene dos renglones (obra y mejoramiento) sobre los mismos inmuebles
    mitigar = next(g for g in base["grupos"] if g["tipo_amenaza"] == "incendio_forestal" and g["medida"] == "mitigar")
    d = _simular(base, MUCHO, id_zona=mitigar["id_zona"], cantidades={sim.clave_grupo(mitigar): {"Franja cortafuego y limpieza de vegetación": 3}})
    entra = next(g for g in d["grupos"] if g["clave"] == sim.clave_grupo(mitigar))
    assert entra["decision"] == "entra" and len([l for l in entra["lineas"] if l["cantidad"]]) == 2
    visitas = next(g for g in base["grupos"] if g["id_zona"] == mitigar["id_zona"] and g["medida"] == "vigilar_controlar_ocupacion")
    assert d["cobertura"]["personas"] == mitigar["personas"] + visitas["personas"]


def test_por_zona_solo_cuenta_esa_zona(base):
    d = _simular(base, MUCHO, id_zona="ZI-01")
    assert {g["id_zona"] for g in d["grupos"]} == {"ZI-01"}
    assert sum(d["antes"]["por_nivel"].values()) == sum(1 for r in base["filas"] if r["id_zona"] == "ZI-01")
    assert sum(d["efecto"]["efecto_completo"]["por_nivel_despues"].values()) == sum(d["antes"]["por_nivel"].values())
    ciudad = _simular(base, MUCHO)
    assert sum(ciudad["antes"]["por_nivel"].values()) == len(base["filas"]) == 910


def test_el_factor_de_incendio_se_presenta_y_no_se_toca(cab):
    pesos_antes = hashlib.sha256(RUTA_PESOS.read_bytes()).hexdigest()
    salidas_antes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(routes_datos.DIR_OUT.glob("*")) if p.is_file()}
    r = cliente.post("/api/plan/simular", json={"presupuesto_cop": 3_000_000_000}, headers=cab)
    assert r.status_code == 200
    f = r.json()["factor_incendio"]
    assert f["valor"] == cargar_pesos()["SEVERIDAD"]["incendio_forestal"] == 1.0
    assert f["modificado_por_el_simulador"] is False and "Decisión documentada" in f["decision"]
    assert f["formula"] == "A' = 1 − (1 − A) × (1 − factor)" and "pesos.yaml" in f["donde"]
    assert hashlib.sha256(RUTA_PESOS.read_bytes()).hexdigest() == pesos_antes
    assert {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(routes_datos.DIR_OUT.glob("*")) if p.is_file()} == salidas_antes


def test_ficha_del_escenario_trae_lote_reglas_supuestos_y_verificaciones(cab):
    d = cliente.post("/api/plan/simular", json={"presupuesto_cop": 3_000_000_000}, headers=cab).json()
    activo = json.loads((routes_datos.DIR_LOTES / "activo.json").read_text(encoding="utf-8"))
    assert d["lote"] == f"{activo['lote_id']} v{activo['version']}"
    assert d["reglas"] and all(r[:2] in ("R1", "R2", "R3", "R4", "R5") for r in d["reglas"])
    assert len(d["supuestos"]) >= 5 and d["verificaciones_pendientes"]
    assert d["fuente_costos"] == "data/raw/costos_referencia.csv" and len(d["costos_referencia"]) == 8
    assert len(d["zonas"]) == 14 and all(g["nombre_zona"] for g in d["grupos"])
    assert "ids_inmuebles" not in json.dumps(d)


def test_el_simulador_exige_sesion_y_no_viaja_en_el_paquete_ciudadano(cab):
    cuerpo = {"presupuesto_cop": 1_000_000_000}
    assert cliente.post("/api/plan/simular", json=cuerpo).status_code == 401
    assert cliente.post("/api/plan/simular", json=cuerpo, headers={"Authorization": "Bearer estatico-demo"}).status_code == 401
    assert cliente.post("/api/plan/simular", json={"presupuesto_cop": -1}, headers=cab).status_code == 422
    assert cliente.post("/api/plan/simular", json={**cuerpo, "id_zona": "ZZ-99"}, headers=cab).status_code == 404
    assert not permitido("api/plan/simular.json")
