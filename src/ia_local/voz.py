"""Dictado de notas de visita: normaliza el audio y lo transcribe en este equipo con QVAC (Whisper en español).

El audio nunca sale del equipo ni se guarda: se convierte en memoria, se transcribe y se descarta.
Lo que devuelve es un BORRADOR: la persona lo revisa y lo corrige antes de guardar la nota.

Formato que QVAC lee bien (comprobado con un audio sintético): PCM de 16 bits, mono, 16 kHz. Otros
formatos (WebM, M4A, WAV estéreo a 44,1 kHz) no se rechazan: se leen como si fueran ese PCM y el
resultado es texto sin sentido. Por eso aquí todo audio se normaliza antes de transcribir.
"""
from __future__ import annotations

import datetime as dt
import io
import json
import re
import shutil
import subprocess
import tempfile
import time
import wave
from pathlib import Path
from typing import Any

import numpy as np

from src.ia_local import motor as _motor
from src.ia_local.motor import ErrorMotorIA, MotorFalso, cargar_config, obtener_motor, qvac_instalado

RAIZ = Path(__file__).resolve().parents[2]
RUTA_LOG = RAIZ / "logs" / "ia_local.log"
DIR_MODELOS_QVAC = Path.home() / ".qvac" / "models"

FRECUENCIA_HZ = 16_000
DURACION_MIN_S = 0.5
DURACION_MAX_S = 120.0
TAMANO_MAX_BYTES = 12 * 1024 * 1024
NIVEL_MINIMO = 0.01  # pico por debajo de esto (1 % de la escala): no hay voz en la grabación


class ErrorAudio(ValueError):
    """El audio recibido no sirve para transcribir. `estado` es el código HTTP que corresponde."""

    def __init__(self, mensaje: str, estado: int = 422) -> None:
        super().__init__(mensaje)
        self.estado = estado


# --- Normalización (pura, salvo la conversión opcional con ffmpeg local) ---------------------------


def _muestras_wav(datos: bytes) -> tuple[np.ndarray, int]:
    """Lee un WAV PCM (8, 16, 24 o 32 bits) y devuelve (muestras mono en [-1, 1], frecuencia)."""
    with wave.open(io.BytesIO(datos), "rb") as w:
        canales, ancho, frecuencia = w.getnchannels(), w.getsampwidth(), w.getframerate()
        crudo = w.readframes(w.getnframes())
    if ancho == 1:
        x = (np.frombuffer(crudo, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    elif ancho == 2:
        x = np.frombuffer(crudo, dtype="<i2").astype(np.float32) / 32768.0
    elif ancho == 3:
        b = np.frombuffer(crudo[: len(crudo) // 3 * 3], dtype=np.uint8).reshape(-1, 3).astype(np.int32)
        v = b[:, 0] | (b[:, 1] << 8) | (b[:, 2] << 16)
        x = np.where(v >= 1 << 23, v - (1 << 24), v).astype(np.float32) / float(1 << 23)
    elif ancho == 4:
        x = np.frombuffer(crudo, dtype="<i4").astype(np.float32) / float(1 << 31)
    else:
        raise ErrorAudio("El audio WAV tiene un tamaño de muestra que no se admite.", 415)
    if canales > 1:
        x = x[: len(x) // canales * canales].reshape(-1, canales).mean(axis=1)
    return x, int(frecuencia)


def _remuestrear(x: np.ndarray, frecuencia: int) -> np.ndarray:
    """Pasa a 16 kHz por interpolación lineal; al bajar la frecuencia suaviza antes para no meter ruido."""
    if frecuencia == FRECUENCIA_HZ or len(x) == 0:
        return x
    razon = frecuencia / FRECUENCIA_HZ
    if razon > 1.5:
        ventana = int(round(razon))
        x = np.convolve(x, np.ones(ventana, dtype=np.float32) / ventana, mode="same")
    n_salida = int(round(len(x) / razon))
    posiciones = np.arange(n_salida, dtype=np.float64) * razon
    return np.interp(posiciones, np.arange(len(x)), x).astype(np.float32)


def _con_ffmpeg(datos: bytes) -> np.ndarray:
    """Convierte con el ffmpeg instalado en este equipo (si existe). No usa la red."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise ErrorAudio(
            "Este formato de audio no se puede leer en este equipo. Grabe de nuevo desde el navegador o escriba la nota.",
            415,
        )
    with tempfile.NamedTemporaryFile(suffix=".audio") as tmp:  # se borra al salir
        tmp.write(datos)
        tmp.flush()
        try:
            r = subprocess.run(
                [ffmpeg, "-nostdin", "-loglevel", "error", "-i", tmp.name,
                 "-f", "s16le", "-ac", "1", "-ar", str(FRECUENCIA_HZ), "pipe:1"],
                capture_output=True, timeout=30, check=False,
            )
        except subprocess.TimeoutExpired as e:
            raise ErrorAudio("No se pudo convertir el audio a tiempo. Grabe una nota más corta.", 422) from e
    if r.returncode != 0 or not r.stdout:
        raise ErrorAudio("El archivo no es un audio que se pueda leer. Grabe de nuevo o escriba la nota.", 415)
    return np.frombuffer(r.stdout[: len(r.stdout) // 2 * 2], dtype="<i2").astype(np.float32) / 32768.0


def normalizar_audio(datos: bytes) -> tuple[bytes, float]:
    """Devuelve (PCM de 16 bits mono a 16 kHz sin cabecera, duración en segundos) o lanza ErrorAudio."""
    if not datos:
        raise ErrorAudio("No llegó ningún audio. Grabe de nuevo o escriba la nota.")
    if len(datos) > TAMANO_MAX_BYTES:
        raise ErrorAudio("El audio es demasiado grande. Grabe notas de hasta 2 minutos.", 413)
    if datos[:4] == b"RIFF" and datos[8:12] == b"WAVE":
        try:
            x, frecuencia = _muestras_wav(datos)
            x = _remuestrear(x, frecuencia)
        except (wave.Error, EOFError):
            x = _con_ffmpeg(datos)  # WAV que no es PCM (por ejemplo, de coma flotante)
    else:
        x = _con_ffmpeg(datos)
    duracion = len(x) / FRECUENCIA_HZ
    if duracion < DURACION_MIN_S:
        raise ErrorAudio("La grabación es muy corta. Mantenga el botón y dicte la nota completa.")
    if duracion > DURACION_MAX_S:
        raise ErrorAudio("La grabación pasa de 2 minutos. Divida la nota en partes más cortas.", 413)
    if float(np.max(np.abs(x))) < NIVEL_MINIMO:
        raise ErrorAudio("No se oyó voz en la grabación. Revise el micrófono o escriba la nota.")
    pcm = (np.clip(x, -1.0, 1.0) * 32767.0).astype("<i2").tobytes()
    return pcm, round(duracion, 2)


def limpiar_transcripcion(texto: str) -> str:
    """Quita marcas del motor («[MÚSICA]») y espacios sobrantes; pone mayúscula inicial. No cambia palabras."""
    t = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", texto or "")
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"\s+([,.;:])", r"\1", t)
    return t[:1].upper() + t[1:] if t else ""


# --- Estado y transcripción -----------------------------------------------------------------------


def _modelo_en_cache(nombre_simbolo: str) -> bool:
    try:
        from tetherto.qvac_sdk import models as qvac_models

        archivo = str(getattr(qvac_models, nombre_simbolo).model_id)
    except Exception:
        return False
    return DIR_MODELOS_QVAC.is_dir() and any(p.name.endswith(archivo) for p in DIR_MODELOS_QVAC.iterdir())


def estado_dictado() -> dict[str, Any]:
    """Indica si se puede dictar en este equipo y, si no, por qué (la nota siempre se puede escribir a mano)."""
    cfg = cargar_config()
    motor = obtener_motor()
    modelo = str(cfg.get("modelo_voz", ""))
    motivo = None
    if not cfg.get("activo", True):
        motivo = "La IA local está apagada en la configuración."
    elif isinstance(motor, MotorFalso):
        if motor.fallar or motor.transcripcion is None:
            motivo = "El motor de voz local no está disponible."
    elif not qvac_instalado():
        motivo = "QVAC no está instalado en este equipo."
    elif not _modelo_en_cache(modelo):
        motivo = "El modelo de voz aún no está descargado. Con conexión, ejecute scripts/descargar_modelos.py una vez."
    return {
        "disponible": motivo is None,
        "motivo": motivo,
        "modelo": modelo,
        "donde_corre": "este equipo",
        "duracion_maxima_s": int(DURACION_MAX_S),
    }


def _registrar(ok: bool, duracion_audio_s: float | None, tiempo_s: float, motivo: str | None) -> None:
    """Solo metadatos operativos: nunca el audio ni el texto transcrito."""
    try:
        RUTA_LOG.parent.mkdir(parents=True, exist_ok=True)
        registro = {
            "fecha_hora": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "evento": "transcripcion_visita",
            "origen": "qvac" if ok else "sin_transcripcion",
            "modelo": str(cargar_config().get("modelo_voz", "")),
            "motivo": motivo,
            "duracion_audio_s": duracion_audio_s,
            "tiempo_s": round(tiempo_s, 3),
        }
        with open(RUTA_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(registro, ensure_ascii=False) + "\n")
    except Exception:
        pass


def transcribir_nota(datos: bytes) -> dict[str, Any]:
    """Audio del navegador → borrador de texto. Lanza ErrorAudio (audio inservible) o ErrorMotorIA (sin motor)."""
    t0 = time.perf_counter()
    duracion = None
    try:
        pcm, duracion = normalizar_audio(datos)
        texto = limpiar_transcripcion(_motor.transcribir(pcm))
        if not re.search(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]{2}", texto):
            raise ErrorAudio("No se entendió la grabación. Dicte de nuevo, más cerca del micrófono, o escriba la nota.")
    except ErrorAudio as e:
        _registrar(False, duracion, time.perf_counter() - t0, "audio")
        raise e
    except ErrorMotorIA:
        _registrar(False, duracion, time.perf_counter() - t0, "motor_no_disponible")
        raise
    except Exception as e:  # tiempo agotado u otro fallo del motor: la nota se escribe a mano
        motivo = "tiempo" if isinstance(e, TimeoutError) or "Timeout" in type(e).__name__ else "error_motor"
        _registrar(False, duracion, time.perf_counter() - t0, motivo)
        raise ErrorMotorIA("La transcripción local no respondió a tiempo.") from e
    tiempo = time.perf_counter() - t0
    _registrar(True, duracion, tiempo, None)
    return {
        "borrador": texto,
        "duracion_audio_s": duracion,
        "tiempo_s": round(tiempo, 2),
        "modelo": str(cargar_config().get("modelo_voz", "")),
        "origen": "qvac",
        "donde_corre": "este equipo",
    }
