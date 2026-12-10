"""Voz local (macOS) y música original para el recorrido. No llama a ningún servicio."""
from __future__ import annotations

import json
import math
import subprocess
import wave
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
VOZ = RAIZ / "public" / "voz"
FPS = 30
PAUSA = 0.28  # silencio entre frases, en la línea de tiempo

# La voz lleva los números en palabras para que la síntesis no los parta.
# El subtítulo lleva la cifra como se ve en la pantalla.
CUES = [
    {
        "id": "abre-1",
        "toma": None,
        "criterio": "Territorio Previene",
        "voz": "Territorio Previene ayuda a decidir dónde actuar primero: inundación, deslizamiento e incendio.",
        "subtitulo": "Territorio Previene ayuda a decidir dónde actuar primero: inundación, deslizamiento e incendio.",
    },
    {
        "id": "abre-2",
        "toma": None,
        "criterio": "Territorio Previene",
        "voz": "Los datos de esta demostración son sintéticos. Todo corre en el equipo de la oficina, sin una nube de inteligencia artificial.",
        "subtitulo": "Datos sintéticos. Todo corre en el equipo de la oficina, sin una nube de inteligencia artificial.",
    },
    {
        "id": "tablero-1",
        "toma": "tablero",
        "criterio": "Impacto · 25 %",
        "voz": "Impacto. Es el criterio que más pesa en el reto de prevención: veinticinco por ciento.",
        "subtitulo": "Impacto. Es el criterio que más pesa: 25 %.",
    },
    {
        "id": "tablero-2",
        "toma": "tablero",
        "criterio": "Impacto · 25 %",
        "voz": "Hay ciento setenta y nueve inmuebles en riesgo crítico. Allí viven mil ciento cuatro personas: doscientos veintinueve menores de cinco años, ciento catorce adultos mayores y veinticuatro personas con discapacidad.",
        "subtitulo": "179 inmuebles en riesgo crítico. Viven 1.104 personas: 229 menores de 5 años, 114 adultos mayores y 24 con discapacidad.",
    },
    {
        "id": "tablero-3",
        "toma": "tablero",
        "criterio": "Impacto · 25 %",
        "voz": "La meta del plan es un rango. Bajan de nivel entre ciento veintidós y ciento sesenta inmuebles críticos, y salen de riesgo crítico entre setecientas treinta y cinco y mil tres personas.",
        "subtitulo": "La meta es un rango: bajan entre 122 y 160 inmuebles críticos, y salen entre 735 y 1.003 personas.",
    },
    {
        "id": "plan-1",
        "toma": "plan",
        "criterio": "Plan · 15 %",
        "voz": "El plan ordena cincuenta y tres grupos por impacto. Cada uno trae la medida y la regla que la justifica: mitigar, reubicar, vigilar o comunicar.",
        "subtitulo": "53 grupos en orden de impacto. Cada uno trae la medida y la regla: mitigar, reubicar, vigilar o comunicar.",
    },
    {
        "id": "sim-1",
        "toma": "simulador",
        "criterio": "Plan · 15 % y bonus de costeo",
        "voz": "El simulador cubre el costeo. Con un presupuesto, recorre ese mismo orden.",
        "subtitulo": "El simulador cubre el costeo. Con un presupuesto, recorre el mismo orden.",
    },
    {
        "id": "sim-2",
        "toma": "simulador",
        "criterio": "Plan · 15 % y bonus de costeo",
        "voz": "Muestra qué grupos entran, cuáles no caben y qué obra sigue pendiente de levantamiento, porque la cantidad no está en los datos. No inventa cifras.",
        "subtitulo": "Qué entra, qué no cabe y qué sigue pendiente de levantamiento. Si el dato no está, no inventa la cifra.",
    },
    {
        "id": "calidad-1",
        "toma": "calidad",
        "criterio": "Calidad técnica · 25 %",
        "voz": "Antes del puntaje está la limpieza: veintiuna reglas, cuarentena y bitácora. Cada inmueble explica las tres variables que más suben su puntaje.",
        "subtitulo": "Primero la limpieza: 21 reglas, cuarentena y bitácora. Cada inmueble explica las 3 variables que más suben su puntaje.",
    },
    {
        "id": "publico-1",
        "toma": "publico",
        "criterio": "Privacidad · 10 %",
        "voz": "Privacidad. La ciudadanía ve cifras por barrio y por zona. Si el conteo es menor de cinco, se escribe: menos de cinco.",
        "subtitulo": "La ciudadanía ve cifras por barrio y por zona. Un conteo menor de 5 se escribe «menos de 5».",
    },
    {
        "id": "publico-2",
        "toma": "publico",
        "criterio": "Privacidad · 10 %",
        "voz": "El inmueble, el hogar y el teléfono no salen en la vista pública. Eso queda en la sesión del funcionario.",
        "subtitulo": "El inmueble, el hogar y el teléfono no salen en la vista pública.",
    },
    {
        "id": "campo-1",
        "toma": "campo",
        "criterio": "QVAC · 25 %",
        "voz": "QVAC es el otro veinticinco por ciento. El asistente redacta con Qwen tres en este equipo. Cero envíos a internet.",
        "subtitulo": "QVAC, 25 %. El asistente redacta con Qwen3 en este equipo. Cero envíos a internet.",
    },
    {
        "id": "campo-2",
        "toma": "campo",
        "criterio": "QVAC · 25 % y bonus de visitas",
        "voz": "Si una cifra no está en los datos, no se publica: responde la plantilla ya verificada. En campo, la nota se dicta y se transcribe aquí mismo.",
        "subtitulo": "Si la cifra no está en los datos, responde la plantilla verificada. En campo, la nota se dicta y se transcribe aquí.",
    },
    {
        "id": "alertas-1",
        "toma": "alertas",
        "criterio": "Bonus",
        "voz": "También suman puntos: la alerta de lluvia por umbral de zona, la ficha familiar de la visita y las treinta y nueve construcciones de dos mil veintiséis sin visita vigente.",
        "subtitulo": "También suman: alerta de lluvia, ficha familiar y 39 construcciones de 2026 sin visita vigente.",
    },
    {
        "id": "cierre-1",
        "toma": None,
        "criterio": "Listo para la demo",
        "voz": "Sin licencias de nube. Sirve para el jurado y para una oficina de gestión del riesgo.",
        "subtitulo": "Sin licencias de nube. Para el jurado y para una oficina de gestión del riesgo.",
    },
]


def sintetizar(texto: str, destino: Path) -> None:
    aiff = destino.with_suffix(".aiff")
    subprocess.run(
        ["say", "-v", "Paulina", "-r", "168", "-o", str(aiff), texto],
        check=True,
    )
    subprocess.run(
        ["afconvert", "-f", "WAVE", "-d", "LEI16@48000", "-c", "1", str(aiff), str(destino)],
        check=True,
    )
    aiff.unlink()


def duracion(ruta: Path) -> float:
    with wave.open(str(ruta)) as w:
        return w.getnframes() / w.getframerate()


def musica(segundos: float, destino: Path) -> None:
    """Cama en la menor, hecha en este equipo. Suave, para quedar debajo de la voz."""
    sr = 48000
    n = int(sr * segundos)
    t = np.arange(n) / sr
    acordes = [220.00, 174.61, 261.63, 196.00]  # la, fa, do, sol
    señal = np.zeros(n)
    for i, fundamental in enumerate(acordes):
        compas = (t // 4).astype(int) % 4 == i
        for grado, peso in ((1, 0.35), (1.5, 0.12), (2, 0.18), (3, 0.08)):
            f = fundamental * grado
            señal += compas * peso * np.sin(2 * math.pi * f * t)
    # arpegio corto, una nota por tiempo
    escala = [220.00, 261.63, 293.66, 329.63, 392.00, 440.00]
    for k, momento in enumerate(np.arange(0, segundos, 0.5)):
        f = escala[k % len(escala)]
        local = t - momento
        env = np.exp(-local * 4.5) * (local >= 0) * (local < 0.5)
        señal += 0.22 * env * np.sin(2 * math.pi * f * t)
    # entra y sale sin golpe
    fade = int(sr * 1.2)
    señal[:fade] *= np.linspace(0, 1, fade)
    señal[-fade:] *= np.linspace(1, 0, fade)
    pico = np.max(np.abs(señal)) or 1
    pcm = (señal / pico * 0.35 * 32767).astype(np.int16)
    with wave.open(str(destino), "w") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())


def main() -> None:
    VOZ.mkdir(parents=True, exist_ok=True)
    cues = []
    cursor = 0.4  # un respiro antes de la primera frase
    for cue in CUES:
        wav = VOZ / f"{cue['id']}.wav"
        sintetizar(cue["voz"], wav)
        segundos = duracion(wav)
        cues.append({**cue, "inicio": round(cursor, 3), "duracion": round(segundos, 3)})
        cursor += segundos + PAUSA
    total = cursor + 0.6
    musica(total, RAIZ / "public" / "musica.wav")
    salida = {
        "fps": FPS,
        "duracion": round(total, 3),
        "cuadros": math.ceil(total * FPS),
        "cues": cues,
    }
    (RAIZ / "src" / "tiempos.json").write_text(
        json.dumps(salida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"{len(cues)} frases · {total:.1f} s · {salida['cuadros']} cuadros")


if __name__ == "__main__":
    main()
