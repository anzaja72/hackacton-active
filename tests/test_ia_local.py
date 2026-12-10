"""Pruebas de IA local con QVAC: enrutador, hechos, verificador, API, privacidad y sugerencias."""
from __future__ import annotations

import csv
import json
from pathlib import Path

import jsonschema
import numpy as np
import pytest
import yaml
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.api.routes_ia import router as router_ia
from src.ia_local import hechos as mod_hechos
from src.ia_local.enrutador import INTENCIONES, enrutar
from src.ia_local.hechos import obtener_hechos
from src.ia_local.motor import (
    MotorFalso,
    configurar_ia,
    qvac_instalado,
    restaurar_motor,
    usar_motor,
)
from src.rutas import DIR_OUT
from src.ia_local.sugerencias import limpiar_cache_sugerencias, sugerir
from src.ia_local.verificador import (
    RUTA_LOG,
    formatear_es_co,
    numeros,
    responder_pregunta,
    verificar,
)

RAIZ = Path(__file__).resolve().parents[1]
SCHEMA_RESPUESTA = json.loads(
    (RAIZ / "contracts" / "respuesta_ia.schema.json").read_text(encoding="utf-8")
)
FIXTURE_PREGUNTAS = yaml.safe_load(
    (RAIZ / "tests" / "fixtures" / "preguntas_ia.yaml").read_text(encoding="utf-8")
)["preguntas"]


@pytest.fixture(autouse=True)
def _aislar_motor():
    """Garantiza aislamiento de configuración, motor y caché entre tests."""
    configurar_ia(None)
    restaurar_motor()
    limpiar_cache_sugerencias()
    yield
    configurar_ia(None)
    restaurar_motor()
    limpiar_cache_sugerencias()


@pytest.fixture()
def app_cliente() -> TestClient:
    app = FastAPI()
    app.include_router(router_ia)
    return TestClient(app)


def test_10_preguntas_enrutadas_sin_ia_y_hechos_esperados():
    """Las 10 preguntas de referencia se enrutan por reglas (sin IA) y traen sus hechos exactos."""
    assert len(FIXTURE_PREGUNTAS) >= 10
    intenciones_vistas = set()
    for caso in FIXTURE_PREGUNTAS:
        intencion, params = enrutar(caso["pregunta"])
        assert intencion == caso["intencion"], f"Fallo en {caso['id']}: {intencion}"
        intenciones_vistas.add(intencion)

        datos = obtener_hechos(intencion, params)
        blob = json.dumps(datos["hechos"], ensure_ascii=False)
        for esperado in caso["hechos_esperados"]:
            assert str(esperado) in blob, f"Falta {esperado!r} en hechos de {caso['id']}: {blob}"

        # La plantilla fija de cada intención debe verificarse a sí misma al 100 %
        ver = verificar(
            datos["plantilla"], datos["hechos"], datos["primera_prioridad"], datos.get("obligatorios")
        )
        assert ver["verificada"], f"Plantilla no verificada en {caso['id']}: {ver}"
        for texto in caso.get("respuesta_contiene", []):
            assert texto in datos["plantilla"], f"{caso['id']}: falta {texto!r}"
        for texto in caso.get("respuesta_no_contiene", []):
            assert texto not in datos["plantilla"], f"{caso['id']}: sobra {texto!r}"

    # Las 9 intenciones quedan cubiertas por las preguntas de referencia
    assert intenciones_vistas == set(INTENCIONES)


def test_motor_falso_que_inventa_cifra_cae_a_plantilla():
    """Si el motor inventa un número ausente en los hechos (ej. 999), reintenta 1 vez y usa plantilla."""
    motor = MotorFalso(respuesta_fija="Prioridad 1: ZI-01, con 999 inmuebles por mitigar.")
    usar_motor(motor)

    res = responder_pregunta("¿Qué zona atiendo primero en inundación?")
    jsonschema.validate(instance=res, schema=SCHEMA_RESPUESTA)
    assert motor.llamadas_redactar == 2  # intento inicial + 1 reintento
    assert res["modo"] == "plantilla"
    assert res["verificada"] is True
    assert "999" not in res["respuesta"]
    assert res["respuesta"].startswith("Prioridades del plan")


def test_motor_falso_que_altera_orden_prioridad_cae_a_plantilla():
    """Si todas las cifras existen en los hechos pero nombra ZI-05 antes de ZI-01, usa plantilla."""
    motor = MotorFalso(
        respuesta_fija=(
            "Prioridad 1: ZI-05 con 46 inmuebles y 288 personas. "
            "Prioridad 2: ZI-01 con 50 inmuebles y 290 personas. "
            "Prioridad 3: ZI-04 con 44 inmuebles y 241 personas."
        )
    )
    usar_motor(motor)

    res = responder_pregunta("¿Qué zona atiendo primero?")
    jsonschema.validate(instance=res, schema=SCHEMA_RESPUESTA)
    assert motor.llamadas_redactar == 2
    assert res["modo"] == "plantilla"
    assert res["verificada"] is True
    assert res["respuesta"].index("ZI-01") < res["respuesta"].index("ZI-05")


def test_motor_falso_que_inventa_codigo_zona_cae_a_plantilla():
    """Si menciona una zona no presente en los hechos (ej. ZI-07 en top 3), usa plantilla."""
    motor = MotorFalso(
        respuesta_fija="Prioridad 1: ZI-01 (50 inmuebles) y luego ZI-07 (46 inmuebles)."
    )
    usar_motor(motor)

    res = responder_pregunta("¿Qué zona atiendo primero?")
    jsonschema.validate(instance=res, schema=SCHEMA_RESPUESTA)
    assert res["modo"] == "plantilla"
    assert "ZI-07" not in res["respuesta"]


def test_reintento_exitoso_en_segundo_intento_conserva_ia_local():
    """Si el primer intento inventa una cifra pero el reintento cumple, devuelve modo ia_local."""
    motor = MotorFalso(
        respuestas=[
            "Prioridad 1: ZI-01 con 999 inmuebles.",
            "Prioridades del plan para inundación. Prioridad 1: ZI-01 con 50 inmuebles y 290 personas. "
            "Prioridad 2: ZI-05 con 46 inmuebles y 288 personas. "
            "Prioridad 3: ZI-04 con 44 inmuebles y 241 personas.",
        ]
    )
    usar_motor(motor)

    res = responder_pregunta("¿Qué zona atiendo primero en inundación?")
    jsonschema.validate(instance=res, schema=SCHEMA_RESPUESTA)
    assert motor.llamadas_redactar == 2
    assert res["modo"] == "ia_local"
    assert res["verificada"] is True
    assert "50" in res["respuesta"]


def test_meta_plan_siempre_usa_plantilla_con_rango_completo():
    """La intención meta_plan siempre responde con plantilla fija para no perder el rango calculado."""
    motor = MotorFalso(respuesta_fija="Bajan 136 inmuebles críticos.")
    usar_motor(motor)

    res = responder_pregunta("¿Cuántos inmuebles críticos bajan de nivel si se ejecuta el plan?")
    jsonschema.validate(instance=res, schema=SCHEMA_RESPUESTA)
    assert motor.llamadas_redactar == 0
    assert res["modo"] == "plantilla"
    assert "122" in res["respuesta"] and "160" in res["respuesta"]
    assert "735" in res["respuesta"] and "1.003" in res["respuesta"]


def test_activo_false_responde_plantilla_en_todas_las_preguntas():
    """Con activo: false en configuración, la app funciona completa en modo plantilla."""
    configurar_ia({"activo": False})
    motor = MotorFalso(respuesta_fija="No debería llamarse")
    usar_motor(motor)

    for caso in FIXTURE_PREGUNTAS:
        res = responder_pregunta(caso["pregunta"])
        jsonschema.validate(instance=res, schema=SCHEMA_RESPUESTA)
        assert res["modo"] == "plantilla"
        assert res["verificada"] is True
    assert motor.llamadas_redactar == 0


def test_orquestacion_cuando_reglas_no_reconocen_y_guia_fuera_de_alcance():
    """Si las reglas no reconocen la frase, usa orquestar (completion_orchestrate) y verifica cifras."""
    motor = MotorFalso(
        respuesta_fija=(
            "En los 179 inmuebles críticos viven 1.104 personas, entre ellas 229 menores de 5 años, "
            "114 adultos mayores y 24 personas con discapacidad."
        ),
        herramienta_orquestar=("vulnerables_critico", {}),
    )
    usar_motor(motor)

    res = responder_pregunta("Cuénteme sobre los más frágiles expuestos hoy")
    jsonschema.validate(instance=res, schema=SCHEMA_RESPUESTA)
    assert motor.llamadas_orquestar == 1
    assert res["intencion"] == "vulnerables_critico"
    assert res["modo"] == "ia_local"
    assert res["verificada"] is True

    # Pregunta ajena al dominio -> mensaje guía sin respuestas libres de conocimiento general
    motor_fuera = MotorFalso(herramienta_orquestar=None)
    usar_motor(motor_fuera)
    fuera = responder_pregunta("¿Quién ganó el partido de fútbol de ayer?")
    jsonschema.validate(instance=fuera, schema=SCHEMA_RESPUESTA)
    assert fuera["intencion"] == "fuera_de_alcance"
    assert fuera["modo"] == "plantilla"
    assert "Todavía no sé responder eso" in fuera["respuesta"]


def test_alertas_no_disponible_degrada_limpio(monkeypatch: pytest.MonkeyPatch):
    """Si el módulo de alertas no está disponible, responde 'no disponible' sin fallar."""
    monkeypatch.setattr(mod_hechos, "_llamar_alertas", lambda: None)
    usar_motor(MotorFalso())
    res = responder_pregunta("¿Qué alertas de lluvia hubo en septiembre?")
    jsonschema.validate(instance=res, schema=SCHEMA_RESPUESTA)
    assert res["intencion"] == "alertas_lluvia"
    assert res["modo"] == "plantilla"
    assert "no disponible" in res["respuesta"].lower()


def test_privacidad_hechos_y_no_registro_de_pregunta():
    """Nunca incluye teléfonos, SISBÉN, tenencia ni id_hogar; nunca registra el texto de la pregunta."""
    usar_motor(
        MotorFalso(
            respuesta_fija=(
                "Prioridades del plan. Prioridad 1: ZI-01 con 50 inmuebles y 290 personas. "
                "Prioridad 2: ZI-05 con 46 inmuebles y 288 personas. "
                "Prioridad 3: ZI-04 con 44 inmuebles y 241 personas."
            )
        )
    )
    marcador = "SECRETO_PREGUNTA_NO_GUARDAR_4291"
    responder_pregunta(f"¿Qué zona atiendo primero? {marcador}")

    if RUTA_LOG.exists():
        contenido_log = RUTA_LOG.read_text(encoding="utf-8")
        assert marcador not in contenido_log
        assert "pregunta" not in contenido_log

    # Probar incluso inmuebles cuyo top-3 contrafactual contiene sisben (INM-00154) o tenencia (INM-00680)
    prohibidos = ("sisben", "sisbén", "tenencia", "id_hogar", "telefono", "teléfono", "hog-")
    for id_inm in ("INM-00473", "INM-00154", "INM-00680"):
        datos = obtener_hechos("por_que_inmueble", {"id_inmueble": id_inm})
        texto = json.dumps(datos, ensure_ascii=False).lower()
        for p in prohibidos:
            assert p not in texto, f"Dato sensible {p!r} expuesto en {id_inm}"


def test_formateador_y_extractor_numeros_es_co():
    """Formatea decimales con coma y miles con punto sin alterar códigos ni el año 2026."""
    bruto = "El inmueble INM-00473 en ZI-07 subió a 88.7 puntos en 2026 entre 1220 hogares."
    fmt = formatear_es_co(bruto)
    assert "88,7" in fmt
    assert "1.220" in fmt
    assert "2026" in fmt
    assert "INM-00473" in fmt and "ZI-07" in fmt
    assert numeros(fmt) == {88.7, 2026.0, 1220.0}


def test_api_preguntar_y_estado_exigen_token_funcionario(app_cliente: TestClient):
    """POST /api/ia/preguntar y GET /api/ia/estado responden 401 sin token y validan schema con token."""
    usar_motor(
        MotorFalso(
            respuesta_fija=(
                "Prioridades del plan. Prioridad 1: ZI-01 con 50 inmuebles y 290 personas. "
                "Prioridad 2: ZI-05 con 46 inmuebles y 288 personas. "
                "Prioridad 3: ZI-04 con 44 inmuebles y 241 personas."
            )
        )
    )

    r_sin = app_cliente.post("/api/ia/preguntar", json={"pregunta": "¿Qué zona atiendo primero?"})
    assert r_sin.status_code == 401

    r_mal = app_cliente.post(
        "/api/ia/preguntar",
        headers={"Authorization": "Bearer token-invalido"},
        json={"pregunta": "¿Qué zona atiendo primero?"},
    )
    assert r_mal.status_code == 401

    r_est_sin = app_cliente.get("/api/ia/estado")
    assert r_est_sin.status_code == 401

    cabecera = {"Authorization": "Bearer demo-territorio-previene"}
    r_ok = app_cliente.post(
        "/api/ia/preguntar",
        headers=cabecera,
        json={"pregunta": "¿Qué zona atiendo primero?"},
    )
    assert r_ok.status_code == 200
    cuerpo = r_ok.json()
    jsonschema.validate(instance=cuerpo, schema=SCHEMA_RESPUESTA)
    assert cuerpo["modo"] == "ia_local"
    assert cuerpo["verificada"] is True

    r_est = app_cliente.get("/api/ia/estado", headers=cabecera)
    assert r_est.status_code == 200
    est = r_est.json()
    for campo in (
        "activo",
        "modelos_cargados",
        "modo",
        "donde_corre",
        "chip",
        "velocidad_ultima_s",
        "llamadas_externas_ia",
    ):
        assert campo in est
    assert est["llamadas_externas_ia"] == 0
    assert est["donde_corre"] == "este equipo"


def test_sugerencias_promedio_nunca_maximo_y_fallback_texto():
    """Verifica que sugerir usa el PROMEDIO (no el máximo), funciona sin QVAC y no muta entradas."""
    with open(RAIZ / "data" / "raw" / "inmuebles.csv", encoding="utf-8") as f:
        filas = list(csv.DictReader(f))
    columnas = list(filas[0].keys())
    barrios = sorted({r["barrio"] for r in filas if r["barrio"] != r["barrio"].upper()})

    # 1. Sin QVAC (activo: false) -> fuente 'texto', acierta columnas y barrios sin mutar nada
    configurar_ia({"activo": False})
    copia_cols = list(columnas)
    casos_texto = [
        ("No. personas", columnas, "num_personas"),
        ("material pred.", columnas, "material_predominante"),
        ("estado de la estructura", columnas, "estado_estructural"),
        ("año de construcción", columnas, "anio_construccion_aprox"),
        ("lat", columnas, "latitud"),
        ("Esperansa Alta", barrios, "La Esperanza"),
        ("VILLA PARAISO", barrios, "Villa Paraíso"),
        ("Bº Las Palmas", barrios, "Las Palmas"),
        ("loma verd", barrios, "Loma Verde"),
    ]
    for valor, cands, esperado in casos_texto:
        top = sugerir(valor, cands, k=3)
        assert top, f"Sin sugerencias para {valor}"
        assert top[0][0] == esperado
        assert all(fte == "texto" for _, _, fte in top)
    assert columnas == copia_cols

    # 2. Demostración matemática de PROMEDIO vs MÁXIMO (caso §14.7: 'Esperansa Alta')
    # Si un embedding falso favoreciera 'Alto Bonito' (coseno=0.95) sobre 'La Esperanza' (coseno=0.68),
    # el MÁXIMO escogería 'Alto Bonito' (0.95), pero el PROMEDIO escoge 'La Esperanza' ((0.615+0.68)/2=0.65 > (0.32+0.95)/2=0.635).
    configurar_ia({"activo": True})
    limpiar_cache_sugerencias()

    def _emb_sesgado(textos: list[str]) -> np.ndarray:
        vecs = []
        for t in textos:
            tl = t.casefold()
            if "esperansa" in tl:
                vecs.append([1.0, 0.0])
            elif "alto bonito" in tl:
                vecs.append([0.95, 0.3122])  # coseno ~ 0.95 con consulta
            elif "la esperanza" in tl:
                vecs.append([0.70, 0.7141])  # coseno ~ 0.70 con consulta
            else:
                vecs.append([0.1, 0.995])
        return np.asarray(vecs, dtype=np.float32)

    usar_motor(MotorFalso(embeddings_fn=_emb_sesgado))
    top_prom = sugerir("Esperansa Alta", ["La Esperanza", "Alto Bonito", "San Rafael"], k=3)
    assert top_prom[0][0] == "La Esperanza"
    assert top_prom[0][2] == "ia_local"

    # 3. Si QVAC SDK está instalado, validar con EmbeddingGemma 300M real sobre los 9 casos
    if qvac_instalado():
        restaurar_motor()
        limpiar_cache_sugerencias()
        for valor, cands, esperado in casos_texto:
            top_real = sugerir(valor, cands, k=3)
            assert top_real and top_real[0][0] == esperado, f"Fallo real en {valor}: {top_real}"
            assert top_real[0][2] == "ia_local"


def test_sugerencias_columnas_renombradas_en_generar_sucio(tmp_path: Path):
    """Sobre el lote sucio de tests/fixtures/generar_sucio.py, cada columna renombrada recibe la correcta en top 3."""
    from tests.fixtures.generar_sucio import generar_sucio

    with open(RAIZ / "data" / "raw" / "inmuebles.csv", encoding="utf-8") as f:
        columnas_canonicas = list(next(csv.DictReader(f)).keys())

    dir_sucio, _, _ = generar_sucio(
        dir_salida=tmp_path / "lote_sucio",
        semilla=42,
        faltar_columna_obligatoria=True,
    )
    ruta_inm_sucio = dir_sucio / "inmuebles.csv"
    bytes_antes = ruta_inm_sucio.read_bytes()
    with open(ruta_inm_sucio, encoding="utf-8") as f:
        columnas_sucias = list(next(csv.DictReader(f)).keys())

    faltantes = [c for c in columnas_canonicas if c not in columnas_sucias]
    renombradas = [c for c in columnas_sucias if c not in columnas_canonicas]
    assert len(renombradas) == 5

    esperadas = {
        "lat": "latitud",
        "lon": "longitud",
        "material": "material_predominante",
        "zona": "id_zona",
        "No. personas": "num_personas",
    }
    for col_sucia in renombradas:
        top3 = [cand for cand, _, _ in sugerir(col_sucia, columnas_canonicas, k=3)]
        assert esperadas[col_sucia] in top3, f"{col_sucia} no sugirió {esperadas[col_sucia]}: {top3}"

    # También en sentido inverso (como llama Q01 en limpieza: columna faltante -> candidatas extras)
    inverso = {v: k for k, v in esperadas.items()}
    for col_faltante in faltantes:
        top3_inv = [cand for cand, _, _ in sugerir(col_faltante, renombradas, k=3)]
        assert inverso[col_faltante] in top3_inv

    # Nunca modifica el archivo original
    assert ruta_inm_sucio.read_bytes() == bytes_antes


def test_cero_dependencias_o_imports_de_ia_en_la_nube():
    """Comprueba la regla dura del reto QVAC: 0 librerías de IA en la nube en deps o código."""
    prohibidas = ("openai", "anthropic", "google-generativeai", "google.genai", "openrouter", "cohere")
    archivos = [
        RAIZ / "requirements.txt",
        RAIZ / "requirements-ia.txt",
        RAIZ / "src" / "api" / "routes_ia.py",
        *sorted((RAIZ / "src" / "ia_local").glob("*.py")),
    ]
    for ruta in archivos:
        texto = ruta.read_text(encoding="utf-8").lower()
        for lib in prohibidas:
            assert lib not in texto, f"Referencia prohibida {lib!r} encontrada en {ruta}"


# ---------------------------------------------------------------------------
# Punto 4 del cliente: alcance correcto, respuesta completa y respuesta fuera de alcance
# ---------------------------------------------------------------------------

def _total_criticos_menores_5() -> int:
    with open(DIR_OUT / "resultados_inmuebles.csv", encoding="utf-8", newline="") as f:
        return sum(int(float(r["menores_5"] or 0)) for r in csv.DictReader(f) if r["nivel"] == "critico")


def test_ninos_por_incendio_no_es_el_total_de_todas_las_amenazas():
    """«Niños en riesgo crítico por incendio» se calcula con el filtro; 229 es el total de todas las amenazas."""
    configurar_ia({"activo": False})
    total = _total_criticos_menores_5()
    res = responder_pregunta("¿Cuántos niños hay en riesgo crítico por incendio?")
    jsonschema.validate(instance=res, schema=SCHEMA_RESPUESTA)
    assert res["intencion"] == "vulnerables_critico"
    por_tipo = {}
    with open(DIR_OUT / "resultados_inmuebles.csv", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r["nivel"] == "critico":
                por_tipo[r["tipo_amenaza"]] = por_tipo.get(r["tipo_amenaza"], 0) + int(float(r["menores_5"] or 0))
    assert sum(por_tipo.values()) == total
    esperado = por_tipo["incendio_forestal"]
    assert esperado != total
    assert f"Hay {esperado} menores de 5 años" in res["respuesta"]
    assert f"Hay {total} " not in res["respuesta"]
    assert "incendio de cobertura vegetal" in res["respuesta"]
    # el total solo aparece como contexto explícito, nunca como respuesta al filtro
    assert "en toda la ciudad" in res["respuesta"]


def test_verificador_rechaza_respuesta_que_atribuye_el_total_al_filtro():
    """Una redacción que dice «incendio» sin que los hechos lo separen se rechaza y cae a la automática."""
    # Hechos del total (sin separar por amenaza), como los daría una pregunta sin filtro
    datos = obtener_hechos("vulnerables_critico", {})
    ver = verificar(
        "Hay 229 niños en riesgo crítico por incendio.",
        datos["hechos"],
        None,
        datos["obligatorios"],
    )
    assert ver["alcance_ok"] is False
    assert ver["verificada"] is False

    # Si el motor redacta así sobre una pregunta con alcance, el flujo usa la plantilla verificada
    motor = MotorFalso(respuesta_fija="Hay 38 menores de 5 años por incendio y 229 en total en Villa Linda.")
    usar_motor(motor)
    res = responder_pregunta("¿Cuántos niños hay en riesgo crítico por incendio?")
    assert res["modo"] == "plantilla"
    assert "Villa Linda" not in res["respuesta"]


def test_alcance_sin_dato_separado_lo_dice_y_no_atribuye_el_total():
    """Si el dato no se puede separar por el filtro, la respuesta lo dice y muestra el total."""
    configurar_ia({"activo": False})
    res = responder_pregunta("¿Cuántos inmuebles críticos bajan de nivel por incendio?")
    jsonschema.validate(instance=res, schema=SCHEMA_RESPUESTA)
    assert res["intencion"] == "meta_plan"
    assert res["respuesta"].startswith("No tengo ese dato separado por incendio de cobertura vegetal")
    assert "En total" in res["respuesta"]
    assert res["verificada"] is True
    assert any(h["dato"] == "alcance solicitado sin dato separado" for h in res["hechos"])


def test_alcance_por_zona_barrio_y_localidad():
    """El enrutador detecta zona, barrio y localidad y los hechos se calculan con ese filtro."""
    configurar_ia({"activo": False})
    inm, _ = mod_hechos.inmuebles_cacheados()

    r_zona = responder_pregunta("¿Cuántos niños en riesgo crítico hay en la zona ZI-01?")
    esperado_zona = sum(r["menores_5"] for r in inm if r["id_zona"] == "ZI-01" and r["nivel"] == "critico")
    assert f"Hay {esperado_zona} menores de 5 años" in r_zona["respuesta"]
    assert "zona ZI-01" in r_zona["respuesta"]

    r_barrio = responder_pregunta("¿Cuántos adultos mayores en riesgo crítico hay en Villa Linda?")
    esperado_barrio = sum(
        r["adultos_mayores"] for r in inm if r["barrio"] == "Villa Linda" and r["nivel"] == "critico"
    )
    assert f"Hay {esperado_barrio} adultos mayores" in r_barrio["respuesta"]
    assert "barrio Villa Linda" in r_barrio["respuesta"]

    r_loc = responder_pregunta("¿Cuántas personas en riesgo crítico por deslizamiento hay en la localidad Suroccidente?")
    esperado_loc = sum(
        r["personas"]
        for r in inm
        if r["localidad"] == "Localidad Suroccidente" and r["tipo_amenaza"] == "deslizamiento" and r["nivel"] == "critico"
    )
    assert f"Hay {esperado_loc} personas" in r_loc["respuesta"]
    assert "Localidad Suroccidente" in r_loc["respuesta"]

    r_inexistente = responder_pregunta("¿Cuántos niños en riesgo crítico hay en la zona ZI-99?")
    assert "No hay inmuebles" in r_inexistente["respuesta"]


def test_prioridades_completas_en_tercera_persona():
    """La respuesta lista todas las prioridades (3) con «Prioridades», sin primera persona."""
    configurar_ia({"activo": False})
    res = responder_pregunta("¿Qué zona atiendo primero?")
    jsonschema.validate(instance=res, schema=SCHEMA_RESPUESTA)
    texto = res["respuesta"]
    assert texto.startswith("Prioridades del plan")
    for n, zona in enumerate(("ZI-01", "ZI-05", "ZI-04"), start=1):
        assert f"Prioridad {n}: {zona}" in texto
    assert texto.index("ZI-01") < texto.index("ZI-05") < texto.index("ZI-04")
    for prohibido in ("atiendo", "Atienda primero", "La zona que atiendo"):
        assert prohibido not in texto
    # cada prioridad está respaldada por un hecho con su fuente
    assert sum(1 for h in res["hechos"] if h["dato"].startswith("prioridad ")) == 3
    assert all(h["fuente"] for h in res["hechos"])


def test_redaccion_del_modelo_que_omite_prioridades_cae_a_la_plantilla():
    """Una redacción verdadera pero incompleta (solo ZI-01) se descarta: debe traer las 3 prioridades."""
    motor = MotorFalso(respuesta_fija="La zona de mayor prioridad es ZI-01, con 50 inmuebles y 290 personas.")
    usar_motor(motor)
    res = responder_pregunta("¿Qué zona atiendo primero?")
    jsonschema.validate(instance=res, schema=SCHEMA_RESPUESTA)
    assert res["modo"] == "plantilla"
    assert "ZI-05" in res["respuesta"] and "ZI-04" in res["respuesta"]
    assert "sin" not in (res["advertencia"] or "").lower() or res["advertencia"]


def test_redaccion_en_primera_persona_se_rechaza():
    """«La zona que atiendo primero…» no pasa el verificador de estilo."""
    motor = MotorFalso(
        respuesta_fija=(
            "La zona que atiendo primero es ZI-01 con 50 inmuebles y 290 personas; luego ZI-05 con "
            "46 inmuebles y 288 personas y ZI-04 con 44 inmuebles y 241 personas."
        )
    )
    usar_motor(motor)
    res = responder_pregunta("¿Qué zona atiendo primero?")
    assert res["modo"] == "plantilla"
    assert "atiendo" not in res["respuesta"]


def test_pregunta_fuera_de_alcance_da_guia_y_no_inventa():
    """Una pregunta ajena al dominio devuelve la guía con ejemplos, nunca una cifra."""
    configurar_ia({"activo": False})
    for pregunta in ("¿Quién ganó el partido de ayer?", "¿Cuál es la capital de Francia?"):
        res = responder_pregunta(pregunta)
        jsonschema.validate(instance=res, schema=SCHEMA_RESPUESTA)
        assert res["intencion"] == "fuera_de_alcance"
        assert res["modo"] == "plantilla"
        assert res["hechos"] == []
        assert "Todavía no sé responder eso" in res["respuesta"]


def test_etiqueta_visible_de_deslizamiento_en_respuestas():
    """En pantalla el deslizamiento se llama «Deslizamiento (remoción en masa)»."""
    configurar_ia({"activo": False})
    res = responder_pregunta("¿Cuáles son las zonas prioritarias en deslizamiento?")
    assert "deslizamiento (remoción en masa)" in res["respuesta"]
    resumen = responder_pregunta("¿Cuál es el resumen de la zona ZD-04?")
    assert "deslizamiento (remoción en masa)" in resumen["respuesta"]


def test_verificador_rechaza_barrio_mal_escrito_o_ajeno():
    """Un barrio que no está en los hechos (o con la ortografía alterada) invalida la redacción."""
    hechos = [{"dato": "inmueble y ubicación", "valor": "INM-00473 en barrio Las Garzas, zona ZI-07", "fuente": "x"}]
    assert verificar("El inmueble está en barrio Las Garzas, zona ZI-07.", hechos, "INM-00473")["alcance_ok"]
    assert not verificar("El inmueble está en barrio Las Garjas, zona ZI-07.", hechos, "INM-00473")["alcance_ok"]
    assert not verificar("El inmueble está en Villa Linda, zona ZI-07.", hechos, "INM-00473")["alcance_ok"]


# --- Evaluación, límite total de la solicitud y origen de cada respuesta ---


def test_minimo_de_evaluacion_es_el_80_por_ciento_redondeado_hacia_arriba():
    from scripts.evaluar_ia import minimo_aprobados

    assert minimo_aprobados(13) == 11
    assert minimo_aprobados(10) == 8
    assert minimo_aprobados(11) == 9
    assert minimo_aprobados(len(FIXTURE_PREGUNTAS)) == 12


def test_evaluacion_aplica_respuesta_contiene_y_no_contiene_a_la_respuesta_final():
    from scripts.evaluar_ia import evaluar_caso

    caso = next(c for c in FIXTURE_PREGUNTAS if c["id"] == "Q11")
    datos = obtener_hechos(*enrutar(caso["pregunta"]))
    base = {
        "modo": "ia_local", "intencion": "vulnerables_critico", "verificada": True, "hechos": datos["hechos"],
    }
    origen = {"origen": "qvac", "motivo_respaldo": None, "intentos": 1}
    buena = {**base, "respuesta": "Hay 38 menores de 5 años en riesgo crítico por incendio de cobertura vegetal."}
    assert evaluar_caso(caso, buena, origen, 1.0, 20.0)["exito"]

    sin_frase = {**base, "respuesta": "En riesgo crítico por incendio de cobertura vegetal hay 38 niños menores."}
    assert not evaluar_caso(caso, sin_frase, origen, 1.0, 20.0)["exito"]
    con_total = {**base, "respuesta": "Hay 229 en la ciudad y 38 menores de 5 años por incendio de cobertura vegetal."}
    assert not evaluar_caso(caso, con_total, origen, 1.0, 20.0)["exito"]
    # fuera del límite o con plantilla de respaldo tampoco aprueba
    assert not evaluar_caso(caso, buena, origen, 21.0, 20.0)["exito"]
    respaldo = {**buena, "modo": "plantilla"}
    assert not evaluar_caso(caso, respaldo, {"origen": "plantilla_respaldo", "motivo_respaldo": "tiempo", "intentos": 1}, 1.0, 20.0)["exito"]


def test_limite_de_tiempo_cubre_la_solicitud_completa_incluido_el_reintento():
    """Con el tiempo casi agotado tras el primer intento no hay reintento: plantilla y motivo «tiempo»."""
    import time as _time

    from src.ia_local.verificador import responder_con_origen

    class MotorLento(MotorFalso):
        def redactar(self, hechos, pregunta, limite_s=None):
            self.limites = getattr(self, "limites", []) + [limite_s]
            _time.sleep(0.4)
            return super().redactar(hechos, pregunta)

    configurar_ia({"tiempo_maximo_s": 1.3})
    motor = MotorLento(respuesta_fija="Prioridad 1: ZI-01, con 999 inmuebles por mitigar en la zona.")
    usar_motor(motor)
    t0 = _time.perf_counter()
    res, origen = responder_con_origen("¿Qué zona atiendo primero?")
    assert _time.perf_counter() - t0 < 1.3
    assert motor.llamadas_redactar == 1  # no cabe un segundo intento
    assert 0 < motor.limites[0] <= 1.3  # al motor se le pasa lo que queda, no el máximo completo
    assert res["modo"] == "plantilla" and res["verificada"] is True
    assert origen == {"origen": "plantilla_respaldo", "motivo_respaldo": "tiempo", "intentos": 1}
    assert "tiempo límite" in res["advertencia"]


def test_origen_de_la_respuesta_se_registra_sin_el_texto_de_la_pregunta():
    from src.ia_local.verificador import responder_con_origen

    usar_motor(MotorFalso(respuesta_fija="Hay 38 menores de 5 años en riesgo crítico por incendio de cobertura vegetal."))
    marcador = "MARCA_PRIVADA_7731"
    res, origen = responder_con_origen(f"¿Cuántos niños hay en riesgo crítico por incendio? {marcador}")
    assert res["modo"] == "ia_local" and origen["origen"] == "qvac" and origen["motivo_respaldo"] is None

    _, prevista = responder_con_origen("¿Cuántos inmuebles críticos bajan de nivel si se ejecuta el plan?")
    assert prevista["origen"] == "plantilla_prevista" and prevista["motivo_respaldo"] is None

    usar_motor(MotorFalso(respuesta_fija="Hay 999 menores de 5 años en riesgo crítico por incendio de cobertura vegetal."))
    res_r, respaldo = responder_con_origen("¿Cuántos niños hay en riesgo crítico por incendio?")
    assert res_r["modo"] == "plantilla"
    assert respaldo["origen"] == "plantilla_respaldo" and respaldo["motivo_respaldo"] == "verificacion"

    usar_motor(MotorFalso(fallar=True))
    _, caido = responder_con_origen("¿Qué zona atiendo primero?")
    assert caido["origen"] == "plantilla_respaldo" and caido["motivo_respaldo"] == "motor_no_disponible"

    ultimas = [json.loads(l) for l in RUTA_LOG.read_text(encoding="utf-8").splitlines()[-4:]]
    assert [u["origen"] for u in ultimas] == ["qvac", "plantilla_prevista", "plantilla_respaldo", "plantilla_respaldo"]
    assert [u["motivo_respaldo"] for u in ultimas] == [None, None, "verificacion", "motor_no_disponible"]
    assert marcador not in RUTA_LOG.read_text(encoding="utf-8")


def test_al_modelo_solo_se_le_pasan_los_hechos_de_lo_que_se_pregunto():
    vistos: dict[str, list] = {}

    def _capturar(hechos, pregunta):
        vistos["hechos"] = hechos
        vistos["pregunta"] = pregunta
        return "Hay 38 menores de 5 años en riesgo crítico por incendio de cobertura vegetal."

    usar_motor(MotorFalso(respuesta_fija=_capturar))
    res = responder_pregunta("¿Cuántos niños hay en riesgo crítico por incendio?")
    assert res["modo"] == "ia_local"
    assert [h["valor"] for h in vistos["hechos"]] == [38]
    assert "incendio de cobertura vegetal" in vistos["hechos"][0]["dato"]
    assert "229" not in json.dumps(vistos["hechos"])  # el total de la ciudad no llega al modelo
    assert "«38 menores de 5 años»" not in res["respuesta"] and "menores de 5 años" in vistos["pregunta"]
    # los datos de respaldo que ve la persona siguen completos
    assert any(h["valor"] == 229 for h in res["hechos"])

    # Una cifra suelta o la pregunta repetida no pasan: debe ser una frase
    for mala in ("38", "¿Cuántos niños hay en riesgo crítico por incendio? 38."):
        usar_motor(MotorFalso(respuesta_fija=mala))
        assert responder_pregunta("¿Cuántos niños hay en riesgo crítico por incendio?")["modo"] == "plantilla"


def test_pregunta_por_varios_grupos_vulnerables_no_se_reduce_a_uno():
    intencion, params = enrutar(
        "¿Cuántos menores de 5 años, adultos mayores y personas con discapacidad están en riesgo crítico?"
    )
    assert intencion == "vulnerables_critico"
    assert params["grupo"] is None
    assert params["grupos"] == ["menores_5", "adultos_mayores", "discapacidad"]
    datos = obtener_hechos(intencion, params)
    assert [h["valor"] for h in datos["hechos_modelo"]] == [229, 114, 24]
    assert datos["obligatorios"] == ["229", "114", "24"]
    assert not datos["plantilla"].startswith("Hay 229")

    usar_motor(MotorFalso(respuesta_fija="229 menores de 5 años, 114 adultos mayores y 24 personas con discapacidad están en riesgo crítico."))
    res = responder_pregunta("¿Cuántos menores de 5 años, adultos mayores y personas con discapacidad están en riesgo crítico?")
    assert res["modo"] == "ia_local"


def test_explicacion_de_inmueble_exige_puntaje_y_tres_variables():
    """Regla 4: el puntaje es explicable; una redacción sin las 3 variables no pasa."""
    usar_motor(MotorFalso(respuesta_fija="INM-00473 es crítico porque tiene 88,7 puntos (nivel crítico) por inundación."))
    res = responder_pregunta("¿Por qué INM-00473 es crítico?")
    assert res["modo"] == "plantilla"
    assert "Las 3 variables que más suben su puntaje" in res["respuesta"]
