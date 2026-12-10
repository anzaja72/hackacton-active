"""Dictado de notas de visita: audio normalizado, borrador de QVAC, confirmación humana y persistencia local."""
import hashlib
import io
import json
import time
import wave

import numpy as np
import pytest
from fastapi.testclient import TestClient

from src.api import auth, routes_datos
from src.api.app import app
from src.ia_local import MotorFalso, configurar_ia, restaurar_motor, usar_motor, voz
from src.visitas import almacen

cliente = TestClient(app)
BORRADOR = "visita tecnica al inmueble, la vivienda tiene grietas en el muro posterior"


def _wav(duracion_s=1.5, frecuencia=16000, canales=1, amplitud=0.4, ancho=2) -> bytes:
    """Tono sintético (no es voz real): sirve para probar formato, duración y nivel."""
    t = np.arange(int(duracion_s * frecuencia)) / frecuencia
    onda = amplitud * np.sin(2 * np.pi * 220 * t)
    if ancho == 2:
        datos = (onda * 32767).astype("<i2")
    else:
        datos = ((onda * 127) + 128).astype(np.uint8)
    datos = np.repeat(datos[:, None], canales, axis=1).reshape(-1)
    salida = io.BytesIO()
    with wave.open(salida, "wb") as w:
        w.setnchannels(canales)
        w.setsampwidth(ancho)
        w.setframerate(frecuencia)
        w.writeframes(datos.tobytes())
    return salida.getvalue()


@pytest.fixture
def cab():
    return {"Authorization": "Bearer " + auth._token_esperado()}


@pytest.fixture(autouse=True)
def _entorno(tmp_path, monkeypatch):
    monkeypatch.setattr(almacen, "DIR_VISITAS", tmp_path / "visitas")
    monkeypatch.setattr(voz, "RUTA_LOG", tmp_path / "ia_local.log")
    yield
    restaurar_motor()
    configurar_ia(None)


@pytest.fixture
def motor():
    m = MotorFalso(transcripcion=BORRADOR)
    usar_motor(m)
    return m


def _enviar_audio(datos, cabeceras):
    return cliente.post("/api/visitas/transcribir", headers=cabeceras, files={"audio": ("nota.wav", datos, "audio/wav")})


# --- Normalización del audio ----------------------------------------------------------------------


def test_wav_de_16k_mono_pasa_sin_cambiar_de_duracion():
    pcm, duracion = voz.normalizar_audio(_wav(1.5))
    assert duracion == 1.5 and len(pcm) == 2 * 16000 * 1.5


@pytest.mark.parametrize("frecuencia,canales,ancho", [(44100, 2, 2), (48000, 1, 2), (8000, 1, 2), (22050, 2, 1)])
def test_otros_wav_se_llevan_a_16k_mono_de_16_bits(frecuencia, canales, ancho):
    pcm, duracion = voz.normalizar_audio(_wav(2.0, frecuencia=frecuencia, canales=canales, ancho=ancho))
    assert duracion == pytest.approx(2.0, abs=0.01)
    assert len(pcm) == pytest.approx(2 * 16000 * 2.0, abs=4)
    x = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768
    assert 0.2 < float(np.max(np.abs(x))) <= 1.0  # el tono sigue ahí, sin saturar


@pytest.mark.parametrize(
    "datos,estado,fragmento",
    [
        (b"", 422, "No llegó ningún audio"),
        (_wav(0.2), 422, "muy corta"),
        (_wav(1.5, amplitud=0.0), 422, "No se oyó voz"),
        (_wav(125.0, frecuencia=8000), 413, "2 minutos"),
        (b"esto no es audio" * 50, 415, ""),
        (b"x" * (voz.TAMANO_MAX_BYTES + 1), 413, "demasiado grande"),
    ],
)
def test_audio_que_no_sirve_se_rechaza_con_mensaje_claro(datos, estado, fragmento):
    with pytest.raises(voz.ErrorAudio) as e:
        voz.normalizar_audio(datos)
    assert e.value.estado == estado and fragmento in str(e.value)


def test_limpieza_del_borrador_no_cambia_palabras():
    assert voz.limpiar_transcripcion("  [MÚSICA] visita  tecnica , al inmueble .") == "Visita tecnica, al inmueble."
    assert voz.limpiar_transcripcion(" . ") == "."


# --- Transcripción: borrador, nunca guardado -----------------------------------------------------


def test_transcribir_exige_sesion(motor):
    assert _enviar_audio(_wav(), {}).status_code == 401
    assert _enviar_audio(_wav(), {"Authorization": "Bearer estatico-demo"}).status_code == 401
    assert motor.audios_transcritos == []


def test_transcribir_devuelve_un_borrador_y_no_guarda_nada(motor, cab):
    r = _enviar_audio(_wav(2.0, frecuencia=44100, canales=2), cab)
    assert r.status_code == 200
    d = r.json()
    assert d["borrador"] == "Visita tecnica al inmueble, la vivienda tiene grietas en el muro posterior"
    assert d["guardado"] is False and d["requiere_revision"] is True
    assert d["origen"] == "qvac" and d["donde_corre"] == "este equipo" and d["modelo"] == "WHISPER_SPANISH_TINY_Q8_0"
    assert d["duracion_audio_s"] == pytest.approx(2.0, abs=0.01)
    # al motor llega PCM de 16 kHz mono, sin cabecera
    assert motor.audios_transcritos == [pytest.approx(2 * 16000 * 2.0, abs=4)]
    assert not (almacen.DIR_VISITAS / almacen.ARCHIVO).exists()
    assert cliente.get("/api/visitas", headers=cab).json() == {"total": 0, "notas": []}
    # el registro solo trae metadatos: ni el texto ni el audio
    log = voz.RUTA_LOG.read_text(encoding="utf-8")
    assert json.loads(log.splitlines()[-1])["evento"] == "transcripcion_visita"
    assert "grietas" not in log


def test_sin_motor_de_voz_se_pide_escribir_a_mano(cab):
    usar_motor(MotorFalso(fallar=True))
    r = _enviar_audio(_wav(), cab)
    assert r.status_code == 503 and "Escriba la nota a mano" in r.json()["detail"]
    assert cliente.get("/api/visitas/dictado", headers=cab).json()["disponible"] is False
    configurar_ia({"activo": False})
    usar_motor(MotorFalso(transcripcion=BORRADOR))
    assert _enviar_audio(_wav(), cab).status_code == 503


def test_audio_invalido_responde_con_el_motivo(motor, cab):
    r = _enviar_audio(_wav(1.5, amplitud=0.0), cab)
    assert r.status_code == 422 and "No se oyó voz" in r.json()["detail"]
    usar_motor(MotorFalso(transcripcion=" . "))
    r = _enviar_audio(_wav(), cab)
    assert r.status_code == 422 and "No se entendió" in r.json()["detail"]


def test_estado_del_dictado(motor, cab):
    assert cliente.get("/api/visitas/dictado").status_code == 401
    d = cliente.get("/api/visitas/dictado", headers=cab).json()
    assert d["disponible"] is True and d["motivo"] is None and d["duracion_maxima_s"] == 120


# --- Guardar la nota confirmada -------------------------------------------------------------------


def test_guardar_exige_sesion_e_inmueble_del_lote(cab):
    cuerpo = {"id_inmueble": "INM-00473", "texto": "Grietas en el muro posterior."}
    assert cliente.post("/api/visitas", json=cuerpo).status_code == 401
    assert cliente.get("/api/visitas").status_code == 401
    r = cliente.post("/api/visitas", json={**cuerpo, "id_inmueble": "INM-99999"}, headers=cab)
    assert r.status_code == 404 and "no está en el lote activo" in r.json()["detail"]
    assert cliente.post("/api/visitas", json={**cuerpo, "texto": "  "}, headers=cab).status_code == 422
    assert cliente.post("/api/visitas", json={**cuerpo, "origen": "otro"}, headers=cab).status_code == 422
    assert cliente.get("/api/visitas", headers=cab).json()["total"] == 0


def test_nota_dictada_corregida_y_guardada_persiste_con_inmueble_lote_funcionario_y_fecha():
    auth._sesiones["tok-ana"] = {"usuario": "ana.perez", "nombre": "Ana Pérez", "vence": time.time() + 600}
    cab_ana = {"Authorization": "Bearer tok-ana"}
    r = cliente.post(
        "/api/visitas",
        headers=cab_ana,
        json={
            "id_inmueble": "inm-00473",
            "texto": "Visita técnica al inmueble. La vivienda tiene grietas en el muro posterior.",
            "origen": "dictado_qvac",
            "borrador": "Visita tecnica al inmueble, la vivienda tiene grietas en el muro posterior",
            # lo que sigue lo fija el servidor: el navegador no puede imponerlo
            "funcionario": "otra.persona", "fecha": "2020-01-01", "estado": "aprobada", "cambia_datos_del_modelo": True,
        },
    )
    assert r.status_code == 201
    nota = r.json()
    lote = json.loads((routes_datos.DIR_LOTES / "activo.json").read_text(encoding="utf-8"))
    assert nota["id"].startswith("VIS-") and nota["id_inmueble"] == "INM-00473"
    assert nota["id_lote"] == lote["lote_id"] and nota["version_lote"] == lote["version"]
    assert nota["funcionario"] == "ana.perez" and nota["nombre_funcionario"] == "Ana Pérez"
    assert nota["fecha"][:4] != "2020" and "T" in nota["fecha"]
    assert nota["origen"] == "dictado_qvac" and nota["transcripcion_editada"] is True
    assert nota["confirmada_por_persona"] is True
    assert nota["estado"] == "pendiente_de_revision_tecnica" and nota["cambia_datos_del_modelo"] is False

    # «Recargar»: se lee de nuevo desde el archivo del servidor
    guardadas = cliente.get("/api/visitas?id_inmueble=INM-00473", headers=cab_ana).json()
    assert guardadas["total"] == 1 and guardadas["notas"][0] == nota
    assert almacen.listar_notas("INM-00001") == []
    assert json.loads((almacen.DIR_VISITAS / almacen.ARCHIVO).read_text(encoding="utf-8").splitlines()[0]) == nota


def test_nota_manual_no_lleva_borrador_y_el_orden_es_de_la_mas_reciente(cab):
    primera = cliente.post("/api/visitas", headers=cab, json={"id_inmueble": "INM-00473", "texto": "Primera nota.", "borrador": "x y z"}).json()
    segunda = cliente.post("/api/visitas", headers=cab, json={"id_inmueble": "INM-00473", "texto": "Segunda nota."}).json()
    assert primera["origen"] == "manual" and primera["borrador_qvac"] is None and primera["transcripcion_editada"] is False
    assert primera["funcionario"] == "servicio"
    assert [n["id"] for n in cliente.get("/api/visitas", headers=cab).json()["notas"]] == [segunda["id"], primera["id"]]


def test_la_nota_no_cambia_los_datos_que_calculan_el_riesgo(cab):
    def huellas():
        return {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for carpeta in (routes_datos.DIR_OUT, routes_datos.DIR_CLEAN)
            for p in sorted(carpeta.glob("*"))
            if p.is_file()
        }

    antes = cliente.get("/api/inmuebles/INM-00473", headers=cab).json()
    huella_antes = huellas()
    assert huella_antes
    r = cliente.post("/api/visitas", headers=cab, json={"id_inmueble": "INM-00473", "texto": "El muro cedió: riesgo muy alto, reubicar ya."})
    assert r.status_code == 201
    despues = cliente.get("/api/inmuebles/INM-00473", headers=cab).json()
    assert huellas() == huella_antes
    for campo in ("puntaje", "nivel", "medida", "explicacion"):
        assert despues[campo] == antes[campo]
