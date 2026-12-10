"""Evalúa las preguntas de referencia con el modelo real de QVAC (make evaluar-ia).

Por cada caso comprueba: intención, esquema respuesta_ia, verificación estricta de cifras, códigos y
orden, hechos esperados, textos que la respuesta final debe traer (`respuesta_contiene`) y no debe traer
(`respuesta_no_contiene`), el modo esperado y el tiempo total de la solicitud.

Aprobación: al menos el 80 % del conjunto (redondeado hacia arriba) pasa con el modo esperado y dentro
del límite. El informe separa respuestas de QVAC, plantillas previstas y respaldos por fallo.
"""
from __future__ import annotations

import json
import math
import sys
import time
from pathlib import Path

import jsonschema
import yaml

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from src.ia_local.motor import (  # noqa: E402
    cargar_config,
    configurar_ia,
    detectar_chip,
    obtener_motor,
    qvac_instalado,
    redaccion_ajustada,
    restaurar_motor,
)
from src.ia_local.verificador import (  # noqa: E402
    ORIGEN_DELEGADO,
    ORIGEN_PLANTILLA_PREVISTA,
    ORIGEN_PLANTILLA_RESPALDO,
    ORIGEN_QVAC,
    responder_con_origen,
    verificar,
)

PROPORCION_MINIMA = 0.8
ETIQUETAS_ORIGEN = {
    ORIGEN_QVAC: "QVAC en este equipo",
    ORIGEN_DELEGADO: "servidor delegado",
    ORIGEN_PLANTILLA_PREVISTA: "plantilla prevista",
    ORIGEN_PLANTILLA_RESPALDO: "plantilla de respaldo",
}


def modelo_que_redacta(cfg: dict) -> str:
    ajuste = redaccion_ajustada(cfg)
    return f"{ajuste['modelo']} con adaptador LoRA ({ajuste['adaptador'].name})" if ajuste else str(cfg["modelo_texto"])


def minimo_aprobados(total: int) -> int:
    """80 % del conjunto, redondeado hacia arriba (13 casos -> 11)."""
    return math.ceil(PROPORCION_MINIMA * total)


def evaluar_caso(caso: dict, res: dict, origen: dict, dt: float, limite_s: float) -> dict:
    """Comprobaciones de un caso sobre la respuesta final. Función pura (sin modelo)."""
    modo_esp = caso.get("modo_esperado") or "ia_local"
    ver_indep = verificar(res["respuesta"], res["hechos"], caso.get("primera_prioridad"))
    hechos_blob = json.dumps(res["hechos"], ensure_ascii=False)
    faltan_hechos = [str(t) for t in caso.get("hechos_esperados", []) if str(t) not in hechos_blob]
    faltan_texto = [t for t in caso.get("respuesta_contiene", []) if t not in res["respuesta"]]
    sobran_texto = [t for t in caso.get("respuesta_no_contiene", []) if t in res["respuesta"]]
    fallos: list[str] = []
    if res["intencion"] != caso["intencion"]:
        fallos.append(f"intención {res['intencion']} (se esperaba {caso['intencion']})")
    if not (res["verificada"] and ver_indep["verificada"]):
        fallos.append(f"verificación: { {k: v for k, v in ver_indep.items() if v not in (True, [])} }")
    if res["modo"] != modo_esp:
        motivo = origen.get("motivo_respaldo")
        fallos.append(f"modo {res['modo']} (se esperaba {modo_esp})" + (f", respaldo por {motivo}" if motivo else ""))
    if faltan_hechos:
        fallos.append(f"faltan hechos: {faltan_hechos}")
    if faltan_texto:
        fallos.append(f"la respuesta no contiene: {faltan_texto}")
    if sobran_texto:
        fallos.append(f"la respuesta contiene lo que no debía: {sobran_texto}")
    if dt > limite_s:
        fallos.append(f"tardó {dt:.2f} s (límite {limite_s:.0f} s)")
    return {"exito": not fallos, "fallos": fallos}


def main() -> int:
    restaurar_motor()
    configurar_ia(None)
    cfg = cargar_config()
    limite_s = float(cfg.get("tiempo_maximo_s", 20))

    if not qvac_instalado():
        print("ERROR: tetherto-qvac-sdk no está instalado en este intérprete.", file=sys.stderr)
        return 1

    ruta_preguntas = RAIZ / "tests" / "fixtures" / "preguntas_ia.yaml"
    ruta_schema = RAIZ / "contracts" / "respuesta_ia.schema.json"
    casos = yaml.safe_load(ruta_preguntas.read_text(encoding="utf-8"))["preguntas"]
    schema = json.loads(ruta_schema.read_text(encoding="utf-8"))

    print(
        f"== Evaluación IA local QVAC · Chip: {detectar_chip()} · Redacta: {modelo_que_redacta(cfg)}",
        flush=True,
    )
    t_carga0 = time.perf_counter()
    obtener_motor().precargar(incluir_texto=True, incluir_embeddings=False)
    print(f"== Modelo cargado desde caché en {time.perf_counter() - t_carga0:.2f} s\n", flush=True)

    aprobados = 0
    tiempos: list[float] = []
    por_origen: dict[str, list[str]] = {o: [] for o in ETIQUETAS_ORIGEN}
    motivos: dict[str, list[str]] = {}

    for caso in casos:
        qid = caso["id"]
        t0 = time.perf_counter()
        res, origen = responder_con_origen(caso["pregunta"])
        dt = time.perf_counter() - t0
        tiempos.append(dt)
        jsonschema.validate(instance=res, schema=schema)

        por_origen[origen["origen"]].append(qid)
        if origen.get("motivo_respaldo"):
            motivos.setdefault(origen["motivo_respaldo"], []).append(qid)

        resultado = evaluar_caso(caso, res, origen, dt, limite_s)
        aprobados += int(resultado["exito"])
        print(
            f"[{qid}] {'OK' if resultado['exito'] else 'FALLO'} · {dt:.2f} s · origen={ETIQUETAS_ORIGEN[origen['origen']]}"
            f" · intentos={origen['intentos']} · intencion={res['intencion']}\n"
            f"  P: {caso['pregunta']}\n"
            f"  R: {res['respuesta']}",
            flush=True,
        )
        for f in resultado["fallos"]:
            print(f"  ✗ {f}", flush=True)
        print(flush=True)

    total = len(casos)
    minimo = minimo_aprobados(total)
    t_total = sum(tiempos)
    print(f"== Resumen: {aprobados}/{total} casos aprobados (mínimo {minimo}, el 80 % del conjunto)")
    print(f"   Respuestas de QVAC en este equipo: {len(por_origen[ORIGEN_QVAC])} · {' '.join(por_origen[ORIGEN_QVAC])}")
    if por_origen[ORIGEN_DELEGADO]:
        print(f"   Respuestas del servidor delegado: {len(por_origen[ORIGEN_DELEGADO])} · {' '.join(por_origen[ORIGEN_DELEGADO])}")
    print(
        f"   Plantillas previstas (sin modelo por diseño): {len(por_origen[ORIGEN_PLANTILLA_PREVISTA])}"
        f" · {' '.join(por_origen[ORIGEN_PLANTILLA_PREVISTA])}"
    )
    respaldos = por_origen[ORIGEN_PLANTILLA_RESPALDO]
    detalle = "; ".join(f"{m}: {' '.join(ids)}" for m, ids in sorted(motivos.items()))
    print(f"   Respaldos por fallo: {len(respaldos)}" + (f" · {detalle}" if detalle else ""))
    print(
        f"   Tiempo total {t_total:.2f} s · promedio {t_total / max(1, total):.2f} s por pregunta"
        f" · máximo {max(tiempos) if tiempos else 0.0:.2f} s (límite {limite_s:.0f} s por solicitud)",
        flush=True,
    )
    return 0 if aprobados >= minimo else 1


if __name__ == "__main__":
    raise SystemExit(main())
