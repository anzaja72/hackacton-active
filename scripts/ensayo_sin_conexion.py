"""Ensayo sin conexión de «Dictar nota de visita» (macOS).

Recorre el trabajo de campo completo con QVAC y sin internet:
  dictar → transcribir en este equipo → corregir → guardar → reiniciar el servidor → comprobar que la
  nota sigue ahí → preguntar por el inmueble y ver los datos que respaldan la respuesta.

Cómo corta la red: el script se relanza dentro del aislamiento de macOS (`sandbox-exec`), que niega
toda salida de red salvo a este mismo equipo, también a los procesos de QVAC. No apaga el wifi.
Antes de seguir comprueba que de verdad no hay salida.

Todo es sintético: el audio lo genera la voz del sistema (`say`) y las notas del ensayo van a una
carpeta temporal (no se mezclan con las notas reales de `data/visitas/`).

Uso:  make ensayo-sin-conexion        (requiere los modelos ya descargados: scripts/descargar_modelos.py)
"""
from __future__ import annotations

import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unicodedata
from pathlib import Path

import httpx

RAIZ = Path(__file__).resolve().parents[1]
DICTADO = (
    "Visita técnica al inmueble. La vivienda tiene grietas en el muro posterior y el terreno presenta humedad. "
    "Viven seis personas, dos son menores de cinco años. Se recomienda revisar el drenaje."
)
PERFIL_SIN_INTERNET = """(version 1)
(allow default)
(deny network-outbound)
(allow network-outbound (remote ip "localhost:*"))
(allow network-outbound (remote unix-socket))
"""
VOCES = ("Paulina", "Mónica", "Flo (Spanish (Mexico))", "Eddy (Spanish (Mexico))")
MODELOS = ("QWEN3_4B_INST_Q4_K_M", "WHISPER_SPANISH_TINY_Q8_0")

resultados: list[tuple[bool, str, str]] = []


def paso(ok: bool, nombre: str, detalle: str = "") -> bool:
    resultados.append((ok, nombre, detalle))
    print(f"  [{'ok' if ok else 'FALLA'}] {nombre}" + (f" — {detalle}" if detalle else ""), flush=True)
    return ok


def hay_internet() -> bool:
    """Intenta salir por dirección IP y por nombre; con el aislamiento ambas deben fallar."""
    for destino in (("1.1.1.1", 443), ("example.com", 443)):
        try:
            socket.create_connection(destino, timeout=3).close()
            return True
        except OSError:
            continue
    return False


def palabras(texto: str) -> list[str]:
    plano = unicodedata.normalize("NFD", texto.lower())
    plano = "".join(c if c.isalnum() or c.isspace() else " " for c in plano if unicodedata.category(c) != "Mn")
    return plano.split()


def audio_sintetico(carpeta: Path) -> Path:
    """Voz del sistema → WAV de 44,1 kHz estéreo (a propósito distinto de lo que QVAC lee: el servidor lo normaliza)."""
    aiff, wav = carpeta / "nota.aiff", carpeta / "nota.wav"
    for voz in VOCES:
        r = subprocess.run(["say", "-v", voz, "-o", str(aiff), DICTADO], capture_output=True)
        if r.returncode == 0 and aiff.exists():
            break
    else:
        raise RuntimeError("No hay una voz en español instalada para generar el audio sintético.")
    subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16@44100", "-c", "2", str(aiff), str(wav)], check=True)
    return wav


class Servidor:
    """La misma API de `make api`, en un puerto libre, con token y carpeta de notas propios del ensayo."""

    def __init__(self, dir_visitas: Path, token: str) -> None:
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.puerto = s.getsockname()[1]
        self.base = f"http://127.0.0.1:{self.puerto}"
        self.entorno = {**os.environ, "FUNCIONARIO_TOKEN": token, "TP_DIR_VISITAS": str(dir_visitas)}
        self.registro = dir_visitas / "servidor.log"
        self.proceso: subprocess.Popen | None = None

    def iniciar(self) -> None:
        with open(self.registro, "ab") as salida:
            self.proceso = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "src.api.app:app", "--host", "127.0.0.1", "--port", str(self.puerto)],
                cwd=RAIZ, env=self.entorno, stdout=salida, stderr=subprocess.STDOUT,
            )
        for _ in range(100):
            try:
                if httpx.get(self.base + "/api/salud", timeout=1).status_code == 200:
                    return
            except httpx.HTTPError:
                time.sleep(0.2)
        raise RuntimeError("El servidor local no arrancó. Vea " + str(self.registro))

    def detener(self) -> None:
        if self.proceso:
            self.proceso.terminate()
            try:
                self.proceso.wait(timeout=15)
            except subprocess.TimeoutExpired:
                self.proceso.kill()
            self.proceso = None


def ensayo() -> int:
    aislado = os.environ.get("TP_ENSAYO_AISLADO") == "1"
    print("\nEnsayo sin conexión · Dictar nota de visita con QVAC\n")

    print("1. Preparación")
    sin_red = not hay_internet()
    paso(sin_red, "Sin salida a internet", "comprobado: no se puede conectar hacia fuera" if sin_red
         else "HAY salida a internet: el ensayo no demuestra el trabajo sin conexión")
    sys.path.insert(0, str(RAIZ))
    from src.ia_local import voz

    for modelo in MODELOS:
        paso(voz._modelo_en_cache(modelo), f"Modelo {modelo} en este equipo", str(voz.DIR_MODELOS_QVAC))
    if not all(ok for ok, _, _ in resultados[1:]):
        print("\nFaltan modelos. Con conexión, ejecute una vez: python scripts/descargar_modelos.py")
        return 1

    carpeta = Path(tempfile.mkdtemp(prefix="tp-ensayo-"))
    token = secrets.token_urlsafe(24)
    cab = {"Authorization": "Bearer " + token}
    servidor = Servidor(carpeta, token)
    try:
        wav = audio_sintetico(carpeta)
        paso(True, "Audio sintético generado con la voz del sistema", f"{wav.stat().st_size // 1024} KB, 44,1 kHz estéreo")
        servidor.iniciar()
        c = httpx.Client(base_url=servidor.base, headers=cab, timeout=120)

        agenda = c.get("/api/plan", params={"medida": "vigilar_controlar_ocupacion"}).json()
        grupos = agenda if isinstance(agenda, list) else agenda.get("grupos", [])
        iid = sorted(grupos, key=lambda g: g["orden"])[0]["ids_inmuebles"][0]
        antes = c.get(f"/api/inmuebles/{iid}").json()
        paso(True, "Primera visita de la agenda de campo", f"{iid} · {antes['puntaje']} puntos · nivel {antes['nivel']}")

        print("\n2. Dictar y transcribir (QVAC, uso 1)")
        paso(httpx.post(servidor.base + "/api/visitas/transcribir", files={"audio": ("nota.wav", b"x")}).status_code == 401,
             "Sin sesión no se transcribe", "401")
        estado = c.get("/api/visitas/dictado").json()
        paso(estado["disponible"], "Motor de voz local disponible", f"{estado['modelo']} en {estado['donde_corre']}")
        with open(wav, "rb") as f:
            r = c.post("/api/visitas/transcribir", files={"audio": ("nota.wav", f, "audio/wav")})
        if not paso(r.status_code == 200, "Transcripción en este equipo", f"HTTP {r.status_code}"):
            print("    ", r.text[:300])
            return 1
        t = r.json()
        dichas, oidas = palabras(DICTADO), set(palabras(t["borrador"]))
        aciertos = sum(1 for p in dichas if p in oidas)
        print(f"     Dictado:  {DICTADO}")
        print(f"     Borrador: {t['borrador']}")
        paso(aciertos / len(dichas) >= 0.8, "El borrador recoge lo dictado",
             f"{aciertos} de {len(dichas)} palabras · {t['duracion_audio_s']} s de audio en {t['tiempo_s']} s · {t['modelo']}")
        paso(t["guardado"] is False and c.get("/api/visitas").json()["total"] == 0, "El borrador no se guarda", "0 notas en el servidor")

        print("\n3. Corregir y guardar (confirmación humana)")
        corregida = t["borrador"] != DICTADO
        g = c.post("/api/visitas", json={"id_inmueble": iid, "texto": DICTADO, "origen": "dictado_qvac", "borrador": t["borrador"]})
        if not paso(g.status_code == 201, "Nota confirmada y guardada", f"HTTP {g.status_code}"):
            print("    ", g.text[:300])
            return 1
        nota = g.json()
        paso(nota["transcripcion_editada"] == corregida, "Queda registrado si la persona corrigió el borrador",
             "corregida" if corregida else "sin cambios")
        paso(all(nota.get(k) for k in ("id_inmueble", "id_lote", "funcionario", "fecha", "texto")), "Nota con inmueble, lote, funcionario y fecha",
             f"{nota['id_inmueble']} · lote {nota['id_lote']} v{nota['version_lote']} · {nota['funcionario']} · {nota['fecha']}")

        print("\n4. Recargar: se reinicia el servidor y se vuelve a leer")
        c.close()
        servidor.detener()
        servidor.iniciar()
        c = httpx.Client(base_url=servidor.base, headers=cab, timeout=120)
        guardadas = c.get("/api/visitas", params={"id_inmueble": iid}).json()
        paso(guardadas["total"] == 1 and guardadas["notas"][0] == nota, "La nota persiste tras reiniciar", nota["id"])
        despues = c.get(f"/api/inmuebles/{iid}").json()
        paso(all(despues[k] == antes[k] for k in ("puntaje", "nivel", "medida", "explicacion")),
             "La nota no cambió el puntaje, el nivel ni la medida",
             f"{despues['puntaje']} puntos · nivel {despues['nivel']} · {nota['estado']}")

        print("\n5. Preguntar por el inmueble (QVAC, uso 2)")
        pregunta = f"¿Por qué {iid} tiene ese puntaje?"
        r = c.post("/api/ia/preguntar", json={"pregunta": pregunta})
        if not paso(r.status_code == 200, "El asistente responde", f"HTTP {r.status_code}"):
            print("    ", r.text[:300])
            return 1
        d = r.json()
        print(f"     Pregunta:  {pregunta}")
        print(f"     Respuesta: {d['respuesta']}")
        paso(d["modo"] == "ia_local" and not d.get("advertencia"), "Respondió QVAC en este equipo",
             f"modo {d['modo']} · {d['tiempo_s']} s" + (f" · {d['advertencia']}" if d.get("advertencia") else ""))
        paso(bool(d["verificada"]), "Cifras verificadas contra los datos")
        paso(len(d["hechos"]) >= 3, "Datos de respaldo a la vista", f"{len(d['hechos'])} datos")
        for h in d["hechos"]:
            print("       ·", " | ".join(str(v) for v in h.values()) if isinstance(h, dict) else h)
        c.close()
    finally:
        servidor.detener()
        if all(ok for ok, _, _ in resultados):
            shutil.rmtree(carpeta, ignore_errors=True)
        else:
            print(f"\nRegistro del servidor del ensayo: {servidor.registro}")

    fallas = [n for ok, n, _ in resultados if not ok]
    print(f"\nResultado: {len(resultados) - len(fallas)} de {len(resultados)} comprobaciones pasan"
          + (" · aislamiento de red de macOS activo" if aislado else " · SIN aislamiento de red"))
    for n in fallas:
        print("  Falla:", n)
    return 1 if fallas else 0


def main() -> int:
    if os.environ.get("TP_ENSAYO_AISLADO") != "1" and "--sin-aislar" not in sys.argv:
        if not shutil.which("sandbox-exec"):
            print("Este equipo no tiene `sandbox-exec`. Desconecte la red a mano y use: python -m scripts.ensayo_sin_conexion --sin-aislar")
            return 2
        entorno = {**os.environ, "TP_ENSAYO_AISLADO": "1"}
        orden = ["sandbox-exec", "-p", PERFIL_SIN_INTERNET, sys.executable, "-m", "scripts.ensayo_sin_conexion"]
        return subprocess.run(orden, cwd=RAIZ, env=entorno).returncode
    return ensayo()


if __name__ == "__main__":
    raise SystemExit(main())
