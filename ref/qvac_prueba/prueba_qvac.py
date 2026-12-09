"""Prueba de QVAC para Territorio Previene: asistente (Qwen3 4B) y sugerencias (EmbeddingGemma).

Uso: .venv/bin/python -I prueba_qvac.py <ruta a data/raw/inmuebles.csv>
Todo corre en este equipo; los modelos se descargan una vez al caché de QVAC (~/.qvac/models).
"""
import asyncio
import csv
import difflib
import json
import re
import sys
import time

import numpy as np

from tetherto.qvac_sdk import Client, completion, load_model
from tetherto.qvac_sdk import methods as _m
from tetherto.qvac_sdk.models import EMBEDDINGGEMMA_300M_Q4_0, QWEN3_4B_INST_Q4_K_M
from tetherto.qvac_sdk.schemas import EmbedRequest

# Hechos tomados de ref/resultados_preliminares/plan_por_grupo.csv y resumen (sample sintético).
PREGUNTAS = [
    (
        "¿Qué zona atiendo primero en inundación?",
        [
            {"dato": "prioridad 1", "valor": "ZI-01", "medida": "mitigar", "inmuebles": 50, "personas": 290, "menores_5": 72},
            {"dato": "prioridad 2", "valor": "ZI-05", "medida": "mitigar", "inmuebles": 46, "personas": 288},
            {"dato": "prioridad 3", "valor": "ZI-04", "medida": "mitigar", "inmuebles": 44, "personas": 241},
        ],
        "ZI-01",
    ),
    (
        "¿Cuántos inmuebles críticos bajan de nivel si se ejecuta el plan?",
        [
            {"dato": "inmuebles críticos hoy", "valor": 153},
            {"dato": "críticos que bajan de nivel, efecto completo", "valor": 136},
            {"dato": "críticos que bajan de nivel, mitad del efecto", "valor": 109},
            {"dato": "personas que salen de crítico, efecto completo", "valor": 849},
            {"dato": "personas que salen de crítico, mitad del efecto", "valor": 641},
        ],
        None,
    ),
    (
        "¿Por qué INM-00473 es crítico?",
        [
            {"dato": "inmueble", "valor": "INM-00473", "barrio": "Las Garzas", "zona": "ZI-07"},
            {"dato": "puntaje", "valor": 88.7, "nivel": "crítico"},
            {"dato": "razón 1", "valor": "está a 12 m del río, en zona de amenaza alta", "puntos": 33},
            {"dato": "razón 2", "valor": "la estructura está en mal estado", "puntos": 8},
            {"dato": "razón 3", "valor": "viven 12 personas", "puntos": 7},
            {"dato": "puntaje con el plan", "valor": 67.3, "nivel": "alto"},
        ],
        None,
    ),
]

INSTRUCCION = (
    "Usted es el asistente de un equipo de prevención del riesgo de una alcaldía. "
    "Responda en español claro, en máximo 3 frases, usando SOLO los datos dados. "
    "No agregue cifras ni zonas que no estén en los datos. Respete el orden de prioridad. /no_think"
)

CODIGO = re.compile(r"\b(?:Z[IDF]|INM|EVT|HOG)-\d+\b")


def numeros(texto):
    """Números de un texto en formato es-CO, sin contar los dígitos de códigos como ZI-01."""
    limpio = CODIGO.sub(" ", texto)
    out = set()
    for n in re.findall(r"\d[\d.]*(?:,\d+)?", limpio):
        n = n.rstrip(".")
        if "," in n:
            n = n.replace(".", "").replace(",", ".")
        elif re.fullmatch(r"\d{1,3}(?:\.\d{3})+", n):
            n = n.replace(".", "")
        out.add(float(n))
    return out


def verificar(respuesta, hechos, primera_zona):
    texto_hechos = json.dumps(hechos, ensure_ascii=False)
    permitidos = numeros(texto_hechos.replace(".", ","))  # 88.7 en JSON -> 88,7 es-CO
    sobrantes = numeros(respuesta) - permitidos
    codigos_r = CODIGO.findall(respuesta)
    codigos_fuera = set(codigos_r) - set(CODIGO.findall(texto_hechos))
    orden_ok = primera_zona is None or (codigos_r[:1] == [primera_zona])
    return {"cifras_inventadas": sorted(sobrantes), "codigos_inventados": sorted(codigos_fuera), "orden_ok": orden_ok,
            "verificada": not sobrantes and not codigos_fuera and orden_ok}


def progreso(nombre):
    ultimo = [-10]

    def cb(p):
        pct = getattr(p, "percentage", None)
        if pct is not None and pct - ultimo[0] >= 10:
            ultimo[0] = pct
            print(f"  descarga {nombre}: {pct:.0f} %", flush=True)

    return cb


def coseno(a, b):
    a = a / np.linalg.norm(a, axis=-1, keepdims=True)
    b = b / np.linalg.norm(b, axis=-1, keepdims=True)
    return a @ b.T


async def embeber(t, model_id, textos):
    r = await _m.embed(t, EmbedRequest.model_validate({"type": "embed", "modelId": model_id, "text": textos}))
    if not r.success:
        raise RuntimeError(r.error)
    return np.asarray(r.embedding, dtype=np.float32)


async def main(ruta_inmuebles):
    with open(ruta_inmuebles, encoding="utf-8") as f:
        filas = list(csv.DictReader(f))
    barrios = sorted({r["barrio"] for r in filas if r["barrio"] != r["barrio"].upper()})
    columnas = list(filas[0].keys())

    async with Client() as client:
        t = client.transport

        print("== Cargando Qwen3 4B (QWEN3_4B_INST_Q4_K_M)", flush=True)
        t0 = time.time()
        llm = await load_model(t, model_src=QWEN3_4B_INST_Q4_K_M, on_progress=progreso("Qwen3 4B"))
        print(f"  listo en {time.time() - t0:.1f} s", flush=True)

        print("\n== Opción 1: asistente")
        for pregunta, hechos, primera in PREGUNTAS:
            historia = [
                {"role": "system", "content": INSTRUCCION},
                {"role": "user", "content": f"Pregunta: {pregunta}\nDatos: {json.dumps(hechos, ensure_ascii=False)}"},
            ]
            t0 = time.time()
            run = completion(t, model_id=llm, history=historia, stream=True)
            texto = await run.text()
            dt = time.time() - t0
            texto = re.sub(r"<think>.*?</think>", "", texto, flags=re.S).strip()
            print(f"\nP: {pregunta}\nR: {texto}\n   {dt:.1f} s · {verificar(texto, hechos, primera)}", flush=True)

        print("\n== Cargando EmbeddingGemma 300M (EMBEDDINGGEMMA_300M_Q4_0)", flush=True)
        t0 = time.time()
        emb = await load_model(t, model_src=EMBEDDINGGEMMA_300M_Q4_0, on_progress=progreso("EmbeddingGemma"))
        print(f"  listo en {time.time() - t0:.1f} s", flush=True)

        print("\n== Opción 2: sugerencias (texto = difflib, ia = embeddings)")
        casos = [
            ("barrio", "Esperansa Alta", barrios),
            ("barrio", "VILLA PARAISO", barrios),
            ("barrio", "Bº Las Palmas", barrios),
            ("barrio", "loma verd", barrios),
            ("columna", "No. personas", columnas),
            ("columna", "material pred.", columnas),
            ("columna", "estado de la estructura", columnas),
            ("columna", "año de construcción", columnas),
            ("columna", "lat", columnas),
        ]
        vec_cat = {}
        for tipo, valor, candidatos in casos:
            key = id(candidatos)
            if key not in vec_cat:
                vec_cat[key] = await embeber(t, emb, [c.replace("_", " ") for c in candidatos])
            v = await embeber(t, emb, [valor])
            sim_ia = coseno(v, vec_cat[key])[0]
            sim_txt = np.array([difflib.SequenceMatcher(None, valor.casefold(), c.replace("_", " ").casefold()).ratio()
                                for c in candidatos])
            top = lambda s: [(candidatos[i], round(float(s[i]), 2)) for i in np.argsort(-s)[:3]]
            comb = np.maximum(sim_ia, sim_txt)
            prom = (sim_ia + sim_txt) / 2
            print(f"\n{tipo}: «{valor}»\n  texto: {top(sim_txt)}\n  ia:    {top(sim_ia)}\n  máximo: {top(comb)}\n  promedio: {top(prom)}", flush=True)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
