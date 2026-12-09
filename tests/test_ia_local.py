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
    assert len(FIXTURE_PREGUNTAS) == 10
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
        ver = verificar(datos["plantilla"], datos["hechos"], datos["primera_prioridad"])
        assert ver["verificada"], f"Plantilla no verificada en {caso['id']}: {ver}"

    # Las 8 intenciones quedan cubiertas por las 10 preguntas de referencia
    assert intenciones_vistas == set(INTENCIONES)


def test_motor_falso_que_inventa_cifra_cae_a_plantilla():
    """Si el motor inventa un número ausente en los hechos (ej. 999), reintenta 1 vez y usa plantilla."""
    motor = MotorFalso(respuesta_fija="Atienda primero ZI-01: hay 999 inmuebles por mitigar.")
    usar_motor(motor)

    res = responder_pregunta("¿Qué zona atiendo primero en inundación?")
    jsonschema.validate(instance=res, schema=SCHEMA_RESPUESTA)
    assert motor.llamadas_redactar == 2  # intento inicial + 1 reintento
    assert res["modo"] == "plantilla"
    assert res["verificada"] is True
    assert "999" not in res["respuesta"]
    assert res["respuesta"].startswith("Atienda primero ZI-01")


def test_motor_falso_que_altera_orden_prioridad_cae_a_plantilla():
    """Si todas las cifras existen en los hechos pero nombra ZI-05 antes de ZI-01, usa plantilla."""
    motor = MotorFalso(
        respuesta_fija=(
            "Atienda primero ZI-05 con 46 inmuebles y 288 personas, "
            "y después ZI-01 con 50 inmuebles y 290 personas."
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
        respuesta_fija="Atienda primero ZI-01 (50 inmuebles) y luego ZI-07 (46 inmuebles)."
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
            "Atienda primero ZI-01 con 999 inmuebles.",
            "Atienda primero ZI-01: se propone mitigar 50 inmuebles con 290 personas.",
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
    """La intención meta_plan siempre responde con plantilla fija para preservar el rango 109–136."""
    motor = MotorFalso(respuesta_fija="Bajan 136 inmuebles críticos.")
    usar_motor(motor)

    res = responder_pregunta("¿Cuántos inmuebles críticos bajan de nivel si se ejecuta el plan?")
    jsonschema.validate(instance=res, schema=SCHEMA_RESPUESTA)
    assert motor.llamadas_redactar == 0
    assert res["modo"] == "plantilla"
    assert "109" in res["respuesta"] and "136" in res["respuesta"]
    assert "641" in res["respuesta"] and "849" in res["respuesta"]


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
        respuesta_fija="En los 153 inmuebles críticos hay 193 menores de 5 años y 100 adultos mayores.",
        herramienta_orquestar=("vulnerables_critico", {}),
    )
    usar_motor(motor)

    res = responder_pregunta("Cuénteme sobre la niñez y abuelos expuestos hoy")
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
        MotorFalso(respuesta_fija="Atienda primero ZI-01: 50 inmuebles y 290 personas.")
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
        MotorFalso(respuesta_fija="Atienda primero ZI-01: 50 inmuebles y 290 personas.")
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
