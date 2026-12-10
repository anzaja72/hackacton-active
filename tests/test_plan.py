"""Pruebas del plan por grupo (reglas R1-R5, orden, metas y sensibilidad) y de la validación histórica."""
import json
from pathlib import Path

import pandas as pd
import pytest
from jsonschema import Draft202012Validator

from src.modelo import risk_model as rm
from src.modelo.generar import cargar_pesos, preparar_filas
from src.plan.generar import (
    RUTA_EVENTOS_RAW,
    RUTA_SCHEMA_GRUPO,
    RUTA_SCHEMA_INDICADORES,
    cargar_indicadores,
    cargar_plan,
    ejecutar_plan,
)
from src.plan.reglas import asignar_medida, efecto_post_plan, no_mitigable, regla_de
from src.validacion.validar import auc, auc_por_amenaza, spearman, validar

RAIZ = Path(__file__).resolve().parent.parent
LIMPIOS = RAIZ / "ref" / "lotes" / "sample" / "limpios"
REF_PLAN = RAIZ / "ref" / "resultados_preliminares" / "plan_por_grupo.csv"


@pytest.fixture(scope="module")
def pesos():
    return cargar_pesos()


@pytest.fixture(scope="module")
def filas(pesos):
    return preparar_filas(LIMPIOS, pesos=pesos)


@pytest.fixture(scope="module")
def salida_plan(tmp_path_factory):
    d_out = tmp_path_factory.mktemp("out_plan")
    res = ejecutar_plan(dir_clean=LIMPIOS, dir_out=d_out)
    return d_out, res["grupos"], res["indicadores"]


def _inmueble_base(**cambios) -> dict:
    base = dict(
        id_inmueble="INM-TEST",
        id_zona="ZD-01",
        tipo_amenaza="deslizamiento",
        barrio="Loma Verde",
        localidad="Localidad Suroccidente",
        latitud=10.95,
        longitud=-74.82,
        nivel_amenaza="alta",
        distancia_cauce_m=150.0,
        distancia_vegetacion_m=120.0,
        pendiente_terreno_pct=42.0,
        tipo_ocupacion="Informal",
        material_predominante="Madera",
        num_pisos=1,
        anio_construccion_aprox=2015,
        estado_estructural="Malo",
        tiene_alcantarillado=False,
        muro=False,
        eventos_previos=3,
        num_personas=5,
        menores_5=1,
        adultos_mayores=1,
        personas_discapacidad=0,
        construccion_nueva_2026=False,
        visita_vigente=True,
        incierto=False,
        incoherencia_nivel=False,
        otras_amenazas=[],
        sis_peor=1.0,
        ten_peor=1.0,
        hog_notif=1,
    )
    base.update(cambios)
    return base


def test_contratos_y_archivos_generados(salida_plan):
    d_out, grupos, indicadores = salida_plan
    assert (d_out / "plan_por_grupo.json").exists()
    assert (d_out / "plan_por_grupo.csv").exists()
    assert (d_out / "indicadores.json").exists()

    val_grupo = Draft202012Validator(json.loads(RUTA_SCHEMA_GRUPO.read_text(encoding="utf-8")))
    for g in grupos:
        val_grupo.validate(g)

    val_ind = Draft202012Validator(json.loads(RUTA_SCHEMA_INDICADORES.read_text(encoding="utf-8")))
    val_ind.validate(indicadores)

    assert cargar_plan(d_out) == grupos
    assert cargar_indicadores(d_out) == indicadores
    df_csv = pd.read_csv(d_out / "plan_por_grupo.csv")
    assert len(df_csv) == len(grupos) == 53


def test_cada_inmueble_en_exactamente_un_grupo(salida_plan):
    _, grupos, _ = salida_plan
    claves = [(g["id_zona"], g["tipo_amenaza"], g["medida"]) for g in grupos]
    assert len(claves) == len(set(claves)) == 53

    todos_ids = [iid for g in grupos for iid in g["ids_inmuebles"]]
    assert len(todos_ids) == 910
    assert len(set(todos_ids)) == 910

    prohibidos = ("pendiente_terreno_pct", "distancia_cauce_m", "sin_muro", "visita_vigente", "R1", "R2", "R3", "R4", "R5")
    for g in grupos:
        assert g["inmuebles"] == len(g["ids_inmuebles"]) > 0
        assert g["regla"].startswith(("R1", "R2", "R3", "R4", "R5"))
        assert len(g["justificacion"]) > 20
        for token in prohibidos:
            assert token not in g["justificacion"]


def test_conteos_de_medidas_y_reubicar_solo_r2_con_personas(salida_plan, filas):
    _, grupos, _ = salida_plan
    por_medida = {}
    personas_reubicar = 0
    filas_por_id = {r["id_inmueble"]: r for r in filas}

    for g in grupos:
        por_medida[g["medida"]] = por_medida.get(g["medida"], 0) + g["inmuebles"]
        if g["medida"] == "reubicar":
            personas_reubicar += g["personas"]
            assert g["regla"].startswith("R2:")
            assert g["criticos"] == g["inmuebles"]
            assert g["personas"] > 0
            for iid in g["ids_inmuebles"]:
                r = filas_por_id[iid]
                assert r["num_personas"] > 0
                assert no_mitigable(r)

    assert por_medida == dict(
        mitigar=443,
        reubicar=36,
        vigilar_controlar_ocupacion=54,
        comunicar=377,
    )
    assert personas_reubicar == 219


def test_reglas_r1_a_r5_unitarias():
    # R1 tiene prioridad sobre crítico no mitigable si es construcción 2026 sin visita vigente
    r1 = _inmueble_base(construccion_nueva_2026=True, visita_vigente=False)
    assert asignar_medida(r1, "critico")[:2] == ("vigilar_controlar_ocupacion", "R1")

    # R2 por ladera >= 40 %, alta, informal/malo, >= 2 eventos, crítico y personas > 0
    r2_ladera = _inmueble_base()
    assert asignar_medida(r2_ladera, "critico")[:2] == ("reubicar", "R2")

    # Si no hay personas (num_personas == 0) o el nivel es alto (no crítico), NO se reubica -> R3 (mitigar)
    assert asignar_medida(_inmueble_base(num_personas=0), "critico")[:2] == ("mitigar", "R3")
    assert asignar_medida(r2_ladera, "alto")[:2] == ("mitigar", "R3")

    # R2 por inundación alta a <= 30 m del cauce y >= 2 eventos
    r2_ronda = _inmueble_base(tipo_amenaza="inundacion", distancia_cauce_m=25.0, pendiente_terreno_pct=5.0)
    assert asignar_medida(r2_ronda, "critico")[:2] == ("reubicar", "R2")
    assert asignar_medida(_inmueble_base(tipo_amenaza="inundacion", distancia_cauce_m=35.0), "critico")[:2] == ("mitigar", "R3")

    # R4: medio/bajo en amenaza alta sin visita vigente
    r4 = _inmueble_base(visita_vigente=False, nivel_amenaza="alta")
    assert regla_de(r4, "medio") == "R4"
    assert asignar_medida(r4, "medio")[0] == "vigilar_controlar_ocupacion"

    # R5: medio/bajo con visita vigente o amenaza no alta
    assert asignar_medida(_inmueble_base(visita_vigente=True), "medio")[:2] == ("comunicar", "R5")
    assert asignar_medida(_inmueble_base(visita_vigente=False, nivel_amenaza="media"), "bajo")[:2] == ("comunicar", "R5")


def test_orden_por_impacto_y_comunicar_al_final_igual_a_referencia(salida_plan):
    _, grupos, _ = salida_plan
    assert [g["orden"] for g in grupos] == list(range(1, 54))

    es_comunicar = [g["medida"] == "comunicar" for g in grupos]
    primer_comunicar = es_comunicar.index(True)
    assert not any(es_comunicar[:primer_comunicar])
    assert all(es_comunicar[primer_comunicar:])

    imp_acciones = [g["impacto"] for g in grupos[:primer_comunicar]]
    imp_comunicar = [g["impacto"] for g in grupos[primer_comunicar:]]
    assert imp_acciones == sorted(imp_acciones, reverse=True)
    assert imp_comunicar == sorted(imp_comunicar, reverse=True)

    # La referencia preliminar no trae el factor. Inundación y deslizamiento no cambian
    # de tamaño; el incendio sube de puntaje. El orden global sí puede moverse.
    ref = pd.read_csv(REF_PLAN)
    df_calc = pd.DataFrame(grupos)
    both = df_calc.merge(ref, on=["id_zona", "medida"], suffixes=("_c", "_r"))
    assert len(both) == len(df_calc) == len(ref)
    otros = both[both["tipo_amenaza_c"] != "incendio_forestal"]
    assert (otros["inmuebles_c"] == otros["inmuebles_r"]).all()
    assert (otros["personas_c"] == otros["personas_r"]).all()
    fuego = both[both["tipo_amenaza_c"] == "incendio_forestal"]
    assert (fuego["puntaje_medio_c"] >= fuego["puntaje_medio_r"]).all()


def test_meta_efecto_completo_y_mitad_de_referencia(salida_plan, pesos):
    _, _, indicadores = salida_plan
    assert indicadores["por_nivel"]["critico"] == dict(
        inmuebles=179, personas=1104, menores_5=229, adultos_mayores=114, discapacidad=24
    )
    assert indicadores["vulnerables_en_critico"] == dict(
        menores_5=229, adultos_mayores=114, discapacidad=24
    )
    assert indicadores["meta"]["efecto_completo"] == dict(
        criticos_que_bajan=160, reubicados=36, personas_que_salen=1003
    )
    assert indicadores["meta"]["efecto_mitad"] == dict(
        criticos_que_bajan=122, reubicados=36, personas_que_salen=735
    )

    # Verificar recálculo por variables en los 3 tipos de amenaza (completo < mitad < base)
    for tipo in ("inundacion", "deslizamiento", "incendio_forestal"):
        r = _inmueble_base(tipo_amenaza=tipo, distancia_cauce_m=40.0, pendiente_terreno_pct=30.0, distancia_vegetacion_m=20.0)
        base = round(rm.puntaje(r, pesos)[0], 1)
        p_mitad, _ = efecto_post_plan(r, pesos, "mitigar", base, efecto=0.5)
        p_comp, _ = efecto_post_plan(r, pesos, "mitigar", base, efecto=1.0)
        assert p_comp < p_mitad < base
    assert efecto_post_plan(_inmueble_base(), pesos, "reubicar", 85.0) == (None, "reubicado")
    assert efecto_post_plan(_inmueble_base(), pesos, "comunicar", 45.0)[0] == 45.0


def test_validacion_auc_calibracion_y_spearman(filas, pesos):
    registros = []
    for r in filas:
        p_con, a_val, _, _ = rm.puntaje(r, pesos, usar_eventos=True)
        p_sin, _, _, _ = rm.puntaje(r, pesos, usar_eventos=False)
        registros.append(dict(
            id_inmueble=r["id_inmueble"],
            id_zona=r["id_zona"],
            tipo_amenaza=r["tipo_amenaza"],
            eventos_previos=r["eventos_previos"],
            puntaje=round(p_con, 1),
            A=a_val,
            puntaje_sin_eventos=p_sin,
        ))
    df_val = pd.DataFrame(registros)
    ev_raw = pd.read_csv(RUTA_EVENTOS_RAW)
    val = validar(df_val, ev_raw, lambda p: rm.nivel(p, pesos))

    assert val["auc"] == 0.566
    desglose = auc_por_amenaza(df_val)
    assert desglose["auc_amenaza_sola"] == 0.586
    assert desglose["auc_inundacion"] == 0.568
    assert desglose["auc_deslizamiento"] == 0.568
    assert desglose["auc_incendio_forestal"] == 0.484

    cal = val["calibracion"]
    assert sum(cal[n]["inmuebles"] for n in ("critico", "alto", "medio", "bajo")) == 910
    pcts = [cal[n]["pct_con_2o_mas_eventos"] for n in ("critico", "alto", "medio", "bajo")]
    assert pcts == [53.8, 51.3, 43.9, 37.2]

    sp = val["spearman_zona"]
    assert sp["n_zonas"] == 14
    assert sp["spearman_puntaje_medio_sin_eventos_vs_eventos"] == -0.163
    assert sp["spearman_pct_critico_alto_vs_eventos"] == 0.011

    # Casos borde
    assert auc(pd.Series([10.0, 20.0]), pd.Series([True, True])) is None
    assert spearman(pd.Series([1.0, 2.0]), pd.Series([2.0, 3.0])) is None


def test_ejecucion_por_defecto_con_data_clean(tmp_path):
    res = ejecutar_plan(dir_out=tmp_path)
    assert len(res["grupos"]) == 53
    assert res["indicadores"]["limpieza"].get("Q10") == 5
    assert res["indicadores"]["limpieza"].get("Q51") == 1


# --- Detalle por escenario (Mitad / Completo): desglose vulnerable y niveles después del plan ---


def test_escenarios_del_plan_con_desglose_vulnerable_y_niveles(salida_plan):
    d_out, _, indicadores = salida_plan
    esc = json.loads((d_out / "escenarios_plan.json").read_text(encoding="utf-8"))
    assert set(esc) == {"efecto_completo", "efecto_mitad"}
    total = sum(v["inmuebles"] for v in indicadores["por_nivel"].values())
    for clave in esc:
        e = esc[clave]
        # mismas cifras que la meta del contrato: un solo cálculo
        for campo, valor in indicadores["meta"][clave].items():
            assert e[campo] == valor
        assert sum(e["por_nivel_despues"].values()) == total  # cada inmueble una sola vez
        assert e["por_nivel_despues"]["reubicado"] == e["reubicados"]
        assert e["por_nivel_despues"]["critico"] == indicadores["por_nivel"]["critico"]["inmuebles"] - e["criticos_que_bajan"]
        for grupo in ("menores_5", "adultos_mayores", "discapacidad"):
            assert 0 <= e[grupo] <= indicadores["vulnerables_en_critico"][grupo]

    # Cifras de referencia del lote de ejemplo (rangos que muestra el tablero)
    assert {k: esc["efecto_mitad"][k] for k in ("menores_5", "adultos_mayores", "discapacidad")} == dict(
        menores_5=145, adultos_mayores=73, discapacidad=10
    )
    assert {k: esc["efecto_completo"][k] for k in ("menores_5", "adultos_mayores", "discapacidad")} == dict(
        menores_5=213, adultos_mayores=103, discapacidad=23
    )
    assert esc["efecto_mitad"]["por_nivel_despues"] == dict(critico=57, alto=220, medio=450, bajo=147, reubicado=36)
    assert esc["efecto_completo"]["por_nivel_despues"] == dict(critico=19, alto=117, medio=528, bajo=210, reubicado=36)


def test_detalle_de_escenario_no_cuenta_dos_veces_y_respeta_la_seleccion(filas, pesos):
    from src.plan.reglas import detalle_escenario

    res = {x["id_inmueble"]: x for x in rm.calcular_todos(filas, pesos)}
    todo = detalle_escenario(filas, res, pesos, efecto=1.0)
    assert detalle_escenario(filas + filas[:50], res, pesos, efecto=1.0) == todo  # inmuebles repetidos

    assert {k: todo[k] for k in ("criticos_que_bajan", "reubicados", "personas_que_salen")} == dict(
        criticos_que_bajan=160, reubicados=36, personas_que_salen=1003
    )

    nada = detalle_escenario(filas, res, pesos, efecto=1.0, ids_intervenidos=set())
    assert nada["criticos_que_bajan"] == 0 and nada["personas_que_salen"] == 0 and nada["por_nivel_despues"]["reubicado"] == 0
    assert nada["por_nivel_despues"]["critico"] == sum(1 for x in res.values() if x["nivel"] == "critico")

    mitad_ids = {r["id_inmueble"] for r in filas[: len(filas) // 2]}
    resto_ids = {r["id_inmueble"] for r in filas} - mitad_ids
    a = detalle_escenario(filas, res, pesos, efecto=1.0, ids_intervenidos=mitad_ids)
    b = detalle_escenario(filas, res, pesos, efecto=1.0, ids_intervenidos=resto_ids)
    for campo in ("criticos_que_bajan", "reubicados", "personas_que_salen", "menores_5", "adultos_mayores", "discapacidad"):
        assert a[campo] + b[campo] == todo[campo]


def test_ruta_de_escenarios_exige_sesion_y_coincide_con_indicadores():
    from fastapi.testclient import TestClient

    from src.api import auth
    from src.api.app import app

    cliente = TestClient(app)
    assert cliente.get("/api/plan/escenarios").status_code == 401
    cab = {"Authorization": "Bearer " + auth._token_esperado()}
    esc = cliente.get("/api/plan/escenarios", headers=cab)
    assert esc.status_code == 200
    meta = cliente.get("/api/indicadores", headers=cab).json()["meta"]
    for clave, datos in meta.items():
        for campo, valor in datos.items():
            assert esc.json()[clave][campo] == valor
        assert set(esc.json()[clave]) >= {"menores_5", "adultos_mayores", "discapacidad", "por_nivel_despues"}
