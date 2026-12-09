"""Evalúa las 10 preguntas de referencia con el modelo real de QVAC (make evaluar-ia).

Comprueba enrutamiento, esquema respuesta_ia, verificación estricta de cifras/códigos/orden
y tiempos de respuesta en el equipo local. Meta de aceptación: >= 8/10 verificadas y <= 20 s.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import jsonschema
import yaml

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from src.ia_local.motor import (
    cargar_config,
    configurar_ia,
    detectar_chip,
    obtener_motor,
    qvac_instalado,
    restaurar_motor,
)
from src.ia_local.verificador import responder_pregunta, verificar


def main() -> int:
    restaurar_motor()
    configurar_ia(None)
    cfg = cargar_config()

    if not qvac_instalado():
        print("ERROR: tetherto-qvac-sdk no está instalado en este intérprete.", file=sys.stderr)
        return 1

    ruta_preguntas = RAIZ / "tests" / "fixtures" / "preguntas_ia.yaml"
    ruta_schema = RAIZ / "contracts" / "respuesta_ia.schema.json"
    casos = yaml.safe_load(ruta_preguntas.read_text(encoding="utf-8"))["preguntas"]
    schema = json.loads(ruta_schema.read_text(encoding="utf-8"))

    print(
        f"== Evaluación IA local QVAC · Chip: {detectar_chip()} · Modelo: {cfg['modelo_texto']}",
        flush=True,
    )
    t_carga0 = time.perf_counter()
    obtener_motor().precargar(incluir_texto=True, incluir_embeddings=False)
    t_carga = time.perf_counter() - t_carga0
    print(f"== Modelo cargado desde caché en {t_carga:.2f} s\n", flush=True)

    verificadas_ok = 0
    redactadas_qvac = 0
    tiempos: list[float] = []

    for caso in casos:
        qid = caso["id"]
        pregunta = caso["pregunta"]
        intencion_esp = caso["intencion"]
        modo_esp = caso.get("modo_esperado")
        primera_esp = caso.get("primera_prioridad")

        t0 = time.perf_counter()
        res = responder_pregunta(pregunta)
        dt = time.perf_counter() - t0
        tiempos.append(dt)

        jsonschema.validate(instance=res, schema=schema)
        ver_indep = verificar(res["respuesta"], res["hechos"], primera_esp)

        intencion_ok = res["intencion"] == intencion_esp
        modo_ok = (res["modo"] == modo_esp) if modo_esp else (res["modo"] == "ia_local")
        hechos_blob = json.dumps(res["hechos"], ensure_ascii=False)
        esperados_ok = all(str(tok) in hechos_blob for tok in caso.get("hechos_esperados", []))

        exito = bool(
            res["verificada"]
            and ver_indep["verificada"]
            and intencion_ok
            and modo_ok
            and esperados_ok
            and dt <= float(cfg.get("tiempo_maximo_s", 20))
        )
        if exito:
            verificadas_ok += 1
        if res["modo"] == "ia_local":
            redactadas_qvac += 1

        marca = "OK" if exito else "FALLO"
        print(
            f"[{qid}] {marca} · {dt:.2f} s · modo={res['modo']} · intencion={res['intencion']}\n"
            f"  P: {pregunta}\n"
            f"  R: {res['respuesta']}\n",
            flush=True,
        )
        if not exito:
            print(
                f"  Detalle fallo: ver={ver_indep} intencion_ok={intencion_ok} "
                f"modo_ok={modo_ok} esperados_ok={esperados_ok}",
                flush=True,
            )

    total = len(casos)
    t_total = sum(tiempos)
    t_prom = t_total / max(1, total)
    t_max = max(tiempos) if tiempos else 0.0
    print(
        f"== Resumen: {verificadas_ok}/{total} verificadas "
        f"({redactadas_qvac} con Qwen3 4B + 1 plantilla fija de rango meta) · "
        f"total {t_total:.2f} s · promedio {t_prom:.2f} s/preg · máx {t_max:.2f} s",
        flush=True,
    )
    return 0 if verificadas_ok >= 8 else 1


if __name__ == "__main__":
    raise SystemExit(main())
