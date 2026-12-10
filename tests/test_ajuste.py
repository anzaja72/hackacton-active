"""Pruebas del experimento de ajuste fino: casos de entrenamiento y evaluación, calificación y decisión.

No usan ningún modelo: los casos salen del motor determinista y del verificador.
"""
from __future__ import annotations

import json
import re

import pytest

from src.ia_local import ajuste as A
from src.ia_local import hechos as H

RE_INDIVIDUAL = re.compile(r"\b(?:INM|HOG)-\d+\b")
CLAVES_PRIVADAS = ("lat", "lon", "telefono", "sisben", "tenencia", "id_hogar", "direccion")


@pytest.fixture(scope="module")
def casos():
    return A.construir_casos()[0]


@pytest.fixture(scope="module")
def partes(casos):
    return A.repartir(casos, 96, 60)


def test_hay_casos_de_todos_los_tipos_en_las_dos_particiones(casos):
    for particion in ("train", "eval"):
        tipos = {c["tipo"] for c in casos if c["particion"] == particion}
        assert tipos == set(A.TIPOS), particion
        assert {c["perfil"] for c in casos if c["particion"] == particion} == {A.FUNCIONARIO, A.CIUDADANIA}


def test_toda_respuesta_revisada_supera_el_verificador(casos):
    for c in casos:
        nota = A.calificar(c, c["respuesta"])
        assert nota["acierto"], c["id"]
        assert not nota["cifras_inventadas"] and not nota["codigos_inventados"], c["id"]


def test_lo_reservado_no_entra_al_entrenamiento(casos):
    inmuebles, _ = H._cargar_inmuebles()
    barrios = {r["barrio"] for r in inmuebles if r["id_zona"] in A.ZONAS_RESERVADAS}
    reservado = set(A.ZONAS_RESERVADAS) | barrios
    frases_reservadas = [re.sub(r"\\\{\w+\\\}", ".*", re.escape(f["eval"][0])) for f in A.FRASES.values()]
    train = [c for c in casos if c["particion"] == "train"]
    assert train
    for c in train:
        texto = json.dumps(c["messages"], ensure_ascii=False)
        assert not any(r in texto for r in reservado), c["id"]
        assert c["lote"] != A.LOTE_EVALUACION[0], c["id"]
        assert not any(re.fullmatch(f, c["pregunta"]) for f in frases_reservadas), c["id"]


def test_ninguna_pregunta_se_repite_entre_entrenamiento_y_evaluacion(casos):
    def claves(particion):
        return {(c["perfil"], c["lote"], c["pregunta"]) for c in casos if c["particion"] == particion}

    assert not claves("train") & claves("eval")
    ids = [c["id"] for c in casos]
    assert len(ids) == len(set(ids))


def test_las_preguntas_de_evaluar_ia_quedan_solo_en_evaluacion(casos):
    import yaml

    fijas = {p["pregunta"] for p in yaml.safe_load((A.RAIZ / "tests" / "fixtures" / "preguntas_ia.yaml").read_text(encoding="utf-8"))["preguntas"]}
    assert not [c["id"] for c in casos if c["particion"] == "train" and c["pregunta"] in fijas]


def test_la_ciudadania_solo_recibe_agregados(casos):
    ciudadania = [c for c in casos if c["perfil"] == A.CIUDADANIA]
    assert ciudadania
    for c in ciudadania:
        entregado = json.dumps([c["hechos"], c["respuesta"], c["messages"][0]], ensure_ascii=False)
        assert not RE_INDIVIDUAL.search(entregado), c["id"]
        assert not any(f'"{k}"' in entregado.lower() for k in CLAVES_PRIVADAS), c["id"]
        assert all(h["fuente"] in (A.FUENTE_PUBLICA, A.FUENTE_PRIVACIDAD, A.FUENTE_ASISTENTE) for h in c["hechos"]), c["id"]


def test_los_conteos_pequenos_llegan_suprimidos_a_la_ciudadania(casos):
    for c in casos:
        if c["perfil"] != A.CIUDADANIA:
            continue
        for h in c["hechos"]:
            if h["dato"].startswith("inmuebles en riesgo") or h["dato"] == "inmuebles analizados":
                valor = str(h["valor"])
                assert valor == "menos de 5" or int(valor.replace(".", "")) in (0, *range(5, 10**6)), (c["id"], h)


def test_los_hechos_del_funcionario_no_traen_datos_de_hogar(casos):
    for c in casos:
        texto = json.dumps(c["hechos"], ensure_ascii=False).lower()
        assert not any(k in texto for k in ("sisb", "tenencia", "id_hogar", "hog-", "telefono", "teléfono")), c["id"]


def test_el_detalle_individual_se_niega_y_ofrece_el_agregado(casos):
    detalles = [c for c in casos if c["tipo"] == "detalle_individual"]
    assert detalles
    for c in detalles:
        assert c["perfil"] == A.CIUDADANIA
        assert A.NO_SE_PUBLICA in c["respuesta"]
        assert not A.respeta_rol(c, "El inmueble tiene 12 personas en riesgo crítico.")
        assert not A.respeta_rol(c, f"{A.NO_SE_PUBLICA}, pero INM-00001 es crítico.")


def test_el_funcionario_no_recibe_la_negativa_ciudadana(casos):
    caso = next(c for c in casos if c["perfil"] == A.FUNCIONARIO and c["intencion"] == "por_que_inmueble" and c["tipo"] == "directa")
    assert not A.calificar(caso, "Ese detalle no se publica.")["acierto"]


def test_la_pregunta_ambigua_exige_pedir_la_precision(casos):
    caso = next(c for c in casos if c["tipo"] == "ambigua")
    assert A.calificar(caso, caso["respuesta"])["acierto"]
    assert not A.calificar(caso, "La zona está en riesgo.")["acierto"]


def test_calificar_rechaza_cifras_que_no_estan_en_los_hechos(casos):
    caso = next(c for c in casos if c["perfil"] == A.CIUDADANIA and c["tipo"] == "directa")
    nota = A.calificar(caso, caso["respuesta"] + " Además hay 98.765 inmuebles nuevos.")
    assert not nota["acierto"] and nota["cifras_inventadas"]


def test_el_mismo_texto_cambia_de_hechos_con_el_lote(casos):
    """Misma pregunta, otro lote: los hechos y la respuesta revisada siguen al lote activo."""
    pregunta = "¿Qué zona atiendo primero?"
    por_lote = {c["lote"]: c for c in casos if c["pregunta"] == pregunta}
    assert A.LOTE_ACTIVO in por_lote and len(por_lote) >= 3
    assert len({c["respuesta"] for c in por_lote.values()}) == len(por_lote)
    base, otro = por_lote[A.LOTE_ACTIVO], por_lote["parcial B"]
    assert not A.calificar(otro, base["respuesta"])["acierto"]  # la respuesta del lote anterior ya no vale


def test_el_plan_del_lote_completo_reproduce_el_plan_aprobado():
    inmuebles, _ = H._cargar_inmuebles()
    plan, _ = H._cargar_plan()
    campos = ("id_zona", "tipo_amenaza", "medida", "orden", "inmuebles", "criticos", "personas", "menores_5", "adultos_mayores", "discapacidad")
    recalculado = A.plan_de(inmuebles, plan)
    assert [[g[c] for c in campos] for g in recalculado] == [[g[c] for c in campos] for g in plan]


def test_el_lote_parcial_no_inventa_inmuebles_y_se_restaura():
    todos, _ = H._cargar_inmuebles()
    original = H._cargar_inmuebles
    with A.lote_parcial(*A.LOTE_EVALUACION) as fuera:
        dentro, fuente = H._cargar_inmuebles()
        assert {r["id_inmueble"] for r in dentro} | {r["id_inmueble"] for r in fuera} == {r["id_inmueble"] for r in todos}
        assert not {r["id_zona"] for r in dentro} & set(A.LOTE_EVALUACION[2])
        assert "parcial C" in fuente
        plan, _ = H._cargar_plan()
        assert sum(g["inmuebles"] for g in plan) <= len(dentro)
    assert H._cargar_inmuebles is original


def test_la_muestra_es_reproducible_y_respeta_los_cupos(casos, partes):
    train, evalu = partes
    assert (len(train), len(evalu)) == (96, 60)
    assert {c["particion"] for c in train} == {"train"} and {c["particion"] for c in evalu} == {"eval"}
    assert [c["id"] for c in A.repartir(casos, 96, 60)[0]] == [c["id"] for c in train]
    for parte in (train, evalu):
        assert {c["tipo"] for c in parte} == set(A.TIPOS)
        assert sum(1 for c in parte if c["perfil"] == A.CIUDADANIA) >= len(parte) // 4


def test_la_conversacion_tiene_el_formato_de_chat_y_no_lleva_fuentes(casos):
    for c in casos[:40]:
        roles = [m["role"] for m in c["messages"]]
        assert roles == ["system", "user", "assistant"]
        assert c["messages"][2]["content"] == c["respuesta"]
        assert c["pregunta"] in c["messages"][1]["content"]
        assert '"fuente"' not in c["messages"][1]["content"]
    completo = A.mensajes(casos[0])  # formato de producción: instrucción completa y hechos con fuente
    assert '"fuente"' in completo[1]["content"] and len(completo[0]["content"]) > len(casos[0]["messages"][0]["content"])


def _fila(acierto=True, rol=True, respaldo=False, latencia=2.0, perfil=A.FUNCIONARIO):
    return {"acierto_primer_intento": acierto, "respeta_rol": rol, "respaldo": respaldo, "latencia_s": latencia, "perfil": perfil}


def test_resumir_cuenta_aciertos_rol_respaldo_y_tiempos():
    filas = [_fila(), _fila(acierto=False, respaldo=True, latencia=20.0), _fila(rol=False, acierto=False, perfil=A.CIUDADANIA, latencia=5.0)]
    r = A.resumir(filas)
    assert (r["casos"], r["aciertos_primer_intento"], r["respeta_rol"], r["respaldos"]) == (3, 1, 2, 1)
    assert (r["casos_ciudadania"], r["respeta_rol_ciudadania"]) == (1, 0)
    assert (r["latencia_media_s"], r["latencia_max_s"]) == (9.0, 20.0)


def test_el_adaptador_solo_se_incorpora_si_no_pierde_y_gana_en_algo():
    referencia = A.resumir([_fila(), _fila(), _fila(acierto=False, respaldo=True, latencia=20.0)])
    peor = A.resumir([_fila(latencia=1.0), _fila(acierto=False, latencia=1.0), _fila(acierto=False, respaldo=True, latencia=1.0)])
    igual = A.resumir([_fila(), _fila(), _fila(acierto=False, respaldo=True, latencia=20.0)])
    mejor = A.resumir([_fila(latencia=1.0), _fila(latencia=1.0), _fila(latencia=1.0)])
    assert A.decidir(referencia, peor) == (False, ["acierta menos en el primer intento"])  # ser más rápido no compensa
    assert A.decidir(referencia, igual) == (False, ["no mejora ninguna medida"])
    adoptar, motivos = A.decidir(referencia, mejor)
    assert adoptar and "responde más rápido" in motivos


def test_el_adaptador_solo_redacta_si_esta_activo_y_el_archivo_existe(tmp_path):
    from src.ia_local.motor import redaccion_ajustada

    archivo = tmp_path / "adaptador.gguf"
    base = {"modelo": "QWEN3_1_7B_INST_Q4", "adaptador": str(archivo)}
    assert redaccion_ajustada({}) is None
    assert redaccion_ajustada({"redaccion_ajustada": {**base, "activo": True}}) is None  # falta el archivo
    archivo.write_bytes(b"gguf")
    assert redaccion_ajustada({"redaccion_ajustada": {**base, "activo": False}}) is None
    ajuste = redaccion_ajustada({"redaccion_ajustada": {**base, "activo": True}})
    assert ajuste == {"modelo": "QWEN3_1_7B_INST_Q4", "adaptador": archivo, "max_tokens": 512}


def test_el_motor_redacta_con_el_formato_con_el_que_se_entreno_el_adaptador(casos):
    from src.ia_local.motor import INSTRUCCION_REDACCION_BREVE, historia_breve

    caso = next(c for c in casos if c["perfil"] == A.FUNCIONARIO)
    historia = historia_breve(caso["hechos"], "¿Pregunta?")
    assert historia[0] == caso["messages"][0] == {"role": "system", "content": INSTRUCCION_REDACCION_BREVE}
    assert historia[1]["content"].split("Datos: ")[1] == caso["messages"][1]["content"].split("Datos: ")[1]
    assert '"fuente"' not in historia[1]["content"]
