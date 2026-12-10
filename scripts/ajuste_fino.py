"""Experimento de ajuste fino (LoRA) del asistente con QVAC, todo en este equipo.

    make ajuste-datos      data/ajuste/train.jsonl y eval.jsonl desde el lote sintético (no usa ningún modelo)
    make ajuste-entrenar   adaptador LoRA de Qwen3 1.7B Q4_0 en modelos/ajuste/trained-lora-adapter.gguf
    make ajuste-comparar   mismas preguntas con 4B actual, 1.7B base y 1.7B con LoRA -> data/ajuste/comparacion.json

El adaptador solo cambia la redacción. Cada respuesta se califica con el verificador de producción y, si falla
dos veces o se pasa del límite de tiempo, cuenta como respaldo (en producción saldría la plantilla verificada).
La comparación automática es condición necesaria, no suficiente: ver docs/ajuste_fino.md.
"""
from __future__ import annotations

import argparse
import asyncio
import collections
import json
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from src.ia_local import ajuste as A  # noqa: E402
from src.ia_local.motor import cargar_config, detectar_chip, limpiar_salida_llm  # noqa: E402

DIR_DATOS = RAIZ / "data" / "ajuste"
DIR_MODELO = RAIZ / "modelos" / "ajuste"
ADAPTADOR = DIR_MODELO / "trained-lora-adapter.gguf"
MODELO_BASE = "QWEN3_1_7B_INST_Q4"

# El entrenador descarta en silencio toda conversación más larga que el contexto; por eso se cuenta antes.
# Cada conversación se rellena hasta el contexto: en este Mac son cerca de 7,5 s por cada 128 tokens.
CONTEXTO_ENTRENAMIENTO = 640
MARGEN_TOKENS = 16  # marcas de turno del asistente y fin de texto
CUPO_ENTRENAMIENTO = 96
CUPO_EVALUACION = 60
TOPE_TOKENS_ADAPTADOR = 512  # el mismo de config/ia_local.yaml: corta una generación que no termina
ENTRENAMIENTO = {
    "numberOfEpochs": 1,
    "learningRate": 2e-4,
    "contextLength": CONTEXTO_ENTRENAMIENTO,
    "assistantLossOnly": True,  # solo se aprende la respuesta; la instrucción y los datos no cuentan en la pérdida
    "loraRank": 8,
    "loraAlpha": 16,
    "loraSeed": 2026,
    "validation": {"type": "none"},
}


def _leer(ruta: Path) -> list[dict]:
    return [json.loads(linea) for linea in ruta.read_text(encoding="utf-8").splitlines() if linea.strip()]


def _escribir(ruta: Path, filas: list[dict]) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text("".join(json.dumps(f, ensure_ascii=False) + "\n" for f in filas), encoding="utf-8")


def _mezcla(casos: list[dict]) -> dict[str, int]:
    return dict(sorted(collections.Counter(f"{c['perfil']} · {c['tipo']}" for c in casos).items()))


# ---------------------------------------------------------------------------------------------------
# datos
# ---------------------------------------------------------------------------------------------------

def generar_datos() -> None:
    casos, descartados = A.construir_casos()
    train, evalu = A.repartir(casos, CUPO_ENTRENAMIENTO, CUPO_EVALUACION)
    _escribir(DIR_DATOS / "train.jsonl", train)
    _escribir(DIR_DATOS / "eval.jsonl", evalu)
    resumen = {
        "casos_generados": len(casos),
        "disponibles": dict(collections.Counter(c["particion"] for c in casos)),
        "descartados_por_enrutador_o_verificador": descartados,
        "zonas_reservadas_para_evaluacion": list(A.ZONAS_RESERVADAS),
        "lote_reservado_para_evaluacion": A.LOTE_EVALUACION[0],
        "train": {"casos": len(train), "mezcla": _mezcla(train)},
        "eval": {"casos": len(evalu), "mezcla": _mezcla(evalu)},
    }
    (DIR_DATOS / "resumen.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Casos generados: {len(casos)} · descartados: {len(descartados)}")
    for nombre, parte in (("train", train), ("eval", evalu)):
        print(f"{nombre}.jsonl: {len(parte)} casos")
        for k, n in _mezcla(parte).items():
            print(f"   {n:3d}  {k}")
    print(f"Escrito en {DIR_DATOS.relative_to(RAIZ)}/")


# ---------------------------------------------------------------------------------------------------
# QVAC
# ---------------------------------------------------------------------------------------------------

async def _cargar(transporte, simbolo: str, config: dict) -> str:
    from tetherto.qvac_sdk import load_model
    from tetherto.qvac_sdk import models as M

    return await load_model(transporte, model_src=getattr(M, simbolo), model_config=config)


async def _tokens(transporte, modelo_id: str, conversacion: list[dict]) -> int:
    """Tokens reales de una conversación de entrenamiento, contados por el propio modelo."""
    from tetherto.qvac_sdk import completion

    junto = [conversacion[0], {"role": "user", "content": conversacion[1]["content"] + "\n" + conversacion[2]["content"]}]
    run = completion(transporte, model_id=modelo_id, history=junto, stream=True, generation_params={"predict": 1})
    await run.text()
    return int((await run.final).stats.prompt_tokens) + MARGEN_TOKENS


async def entrenar() -> None:
    from tetherto.qvac_sdk import Client
    from tetherto.qvac_sdk._streams import finetune_run

    ruta_train = DIR_DATOS / "train.jsonl"
    train = _leer(ruta_train)
    DIR_MODELO.mkdir(parents=True, exist_ok=True)
    async with Client() as cliente:
        t = cliente.transport
        modelo_id = await _cargar(t, MODELO_BASE, {"ctx_size": 2048})
        tokens = [await _tokens(t, modelo_id, c["messages"]) for c in train]
        largas = [c["id"] for c, n in zip(train, tokens) if n > CONTEXTO_ENTRENAMIENTO]
        print(f"Ejemplos: {len(train)} · tokens por ejemplo: mínimo {min(tokens)}, máximo {max(tokens)} · contexto de entrenamiento: {CONTEXTO_ENTRENAMIENTO}")
        if largas:
            raise SystemExit(f"{len(largas)} ejemplos no caben en el contexto y el entrenador los descartaría: {largas[:5]}")

        opciones = {
            **ENTRENAMIENTO,
            "trainDatasetDir": str(ruta_train),
            "outputParametersDir": str(DIR_MODELO),
            "checkpointSaveDir": str(DIR_MODELO / "puntos"),  # sin esto QVAC los deja en el directorio de trabajo
        }
        t0 = time.time()  # reloj de pared: perf_counter no cuenta los ratos en que el equipo reposa
        corrida = finetune_run(t, modelId=modelo_id, operation="start", withProgress=True, options=opciones)

        async def progreso() -> None:
            visto = -1
            async for p in corrida.progress_stream:
                if p.global_steps != visto and p.global_steps % 20 == 0:
                    visto = p.global_steps
                    print(f"   paso {p.global_steps} · {p.elapsed_ms / 60000:.1f} min · pérdida {p.loss:.3f}", flush=True)

        tarea = asyncio.create_task(progreso())
        try:
            final = await corrida.result
        finally:
            tarea.cancel()
            await asyncio.gather(tarea, return_exceptions=True)
        minutos = (time.time() - t0) / 60
        estado = getattr(final.status, "value", str(final.status))
        estadisticas = final.stats.model_dump() if final.stats is not None else {}
    informe = {
        "modelo_base": MODELO_BASE,
        "equipo": detectar_chip(),
        "ejemplos": len(train),
        "tokens_por_ejemplo": {"minimo": min(tokens), "maximo": max(tokens)},
        "opciones": ENTRENAMIENTO,
        "estado": estado,
        "minutos": round(minutos, 1),
        "estadisticas": estadisticas,
        "adaptador": str(ADAPTADOR.relative_to(RAIZ)),
        "adaptador_mb": round(ADAPTADOR.stat().st_size / 1e6, 1) if ADAPTADOR.exists() else None,
    }
    (DIR_MODELO / "entrenamiento.json").write_text(json.dumps(informe, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Entrenamiento {estado} en {minutos:.1f} min · adaptador: {informe['adaptador']} ({informe['adaptador_mb']} MB)")


async def _redactar(transporte, modelo_id: str, historia: list[dict], restante: float, max_tokens: int | None = None) -> str | None:
    """Texto del modelo o None si se agota el tiempo (se pide a QVAC detener la generación)."""
    from tetherto.qvac_sdk import cancel, completion

    extra = {"generation_params": {"predict": max_tokens}} if max_tokens else {}
    run = completion(transporte, model_id=modelo_id, history=historia, stream=True, **extra)
    try:
        return limpiar_salida_llm(await asyncio.wait_for(run.text(), timeout=restante))
    except asyncio.TimeoutError:
        try:
            await asyncio.wait_for(cancel(transporte, request_id=getattr(run, "request_id", None)), timeout=2)
        except Exception:  # noqa: BLE001
            pass
        return None


async def _evaluar_caso(transporte, modelo_id: str, caso: dict, breve: bool, limite_s: float, max_tokens: int | None) -> dict:
    """Igual que en producción: hasta dos intentos dentro del límite total; si ninguno pasa, respaldo."""
    t0 = time.perf_counter()
    intentos: list[dict] = []
    for n in range(2):
        restante = limite_s - (time.perf_counter() - t0)
        if restante < 1:
            break
        texto = await _redactar(transporte, modelo_id, A.mensajes(caso, reintento=n > 0, breve=breve), restante, max_tokens)
        if texto is None:
            intentos.append({"texto": None, "acierto": False, "respeta_rol": True, "fuera_de_tiempo": True})
            break
        nota = A.calificar(caso, texto)
        intentos.append({"texto": texto, **nota})
        if nota["acierto"]:
            break
    return {
        "id": caso["id"],
        "perfil": caso["perfil"],
        "tipo": caso["tipo"],
        "intencion": caso["intencion"],
        "acierto_primer_intento": intentos[0]["acierto"],
        "respeta_rol": intentos[0]["respeta_rol"],
        "respaldo": not intentos[-1]["acierto"],
        "fuera_de_tiempo": bool(intentos[-1].get("fuera_de_tiempo")),
        "intentos": len(intentos),
        "latencia_s": round(time.perf_counter() - t0, 2),
        "primer_texto": intentos[0]["texto"],
    }


def _linea(nombre: str, r: dict) -> str:
    def pct(a: int, b: int) -> str:
        return f"{a}/{b} ({100 * a / b:.0f} %)" if b else "sin casos"

    return (
        f"{nombre:32s} acierto {pct(r['aciertos_primer_intento'], r['casos'])} · rol {pct(r['respeta_rol'], r['casos'])} "
        f"(ciudadanía {pct(r['respeta_rol_ciudadania'], r['casos_ciudadania'])}) · respaldo {pct(r['respaldos'], r['casos'])} · "
        f"latencia media {r['latencia_media_s']} s, p90 {r['latencia_p90_s']} s, máx. {r['latencia_max_s']} s"
    )


async def comparar(limite_casos: int | None, adaptador: Path) -> None:
    from tetherto.qvac_sdk import Client, unload_model

    cfg = cargar_config()
    limite_s = float(cfg["tiempo_maximo_s"])
    casos = _leer(DIR_DATOS / "eval.jsonl")[: limite_casos or None]
    # (nombre, modelo, configuración de carga, formato breve, tope de tokens): cada una como correría en producción
    configuraciones = [
        ("4B actual", str(cfg["modelo_texto"]), {"tools": True, "ctx_size": 4096}, False, None),
        ("1.7B base", MODELO_BASE, {"ctx_size": 4096}, False, None),
        ("1.7B base, formato breve", MODELO_BASE, {"ctx_size": 4096}, True, None),
    ]
    if adaptador.exists():
        configuraciones.append(("1.7B con LoRA", MODELO_BASE, {"ctx_size": 4096, "lora": str(adaptador)}, True, TOPE_TOKENS_ADAPTADOR))
    else:
        print(f"No hay adaptador en {adaptador}: se comparan solo los modelos base.")

    salida = {"equipo": detectar_chip(), "casos": len(casos), "limite_total_s": limite_s, "mezcla": _mezcla(casos), "configuraciones": {}}
    async with Client() as cliente:
        t = cliente.transport
        for nombre, simbolo, config, breve, max_tokens in configuraciones:
            modelo_id = await _cargar(t, simbolo, config)
            await _redactar(t, modelo_id, A.mensajes(casos[0], breve=breve), 60)  # calentamiento, no se mide
            filas = []
            for i, caso in enumerate(casos, 1):
                filas.append(await _evaluar_caso(t, modelo_id, caso, breve, limite_s, max_tokens))
                if i % 10 == 0:
                    print(f"   {nombre}: {i}/{len(casos)}", flush=True)
            await unload_model(t, model_id=modelo_id)
            resumen = A.resumir(filas)
            salida["configuraciones"][nombre] = {"modelo": simbolo, "formato": "breve" if breve else "producción", "resumen": resumen, "casos": filas}
            print(_linea(nombre, resumen), flush=True)

    if "1.7B con LoRA" in salida["configuraciones"]:
        adoptar, motivos = A.decidir(
            salida["configuraciones"]["4B actual"]["resumen"], salida["configuraciones"]["1.7B con LoRA"]["resumen"]
        )
        salida["comparacion_automatica"] = {"adaptador_supera_al_4b": adoptar, "motivos": motivos}
        if adoptar:
            print("El adaptador supera la comparación automática frente al 4B actual: " + "; ".join(motivos) + ".")
            print("Eso no basta para activarlo: el verificador comprueba cifras, códigos, orden, alcance y estilo, no que")
            print("la frase sea cierta ni que se entienda. Lea las respuestas (campo primer_texto) antes de decidir.")
        else:
            print("El adaptador no supera la comparación automática frente al 4B actual: " + "; ".join(motivos) + ".")
    ruta = DIR_DATOS / ("comparacion.json" if not limite_casos else "comparacion_prueba.json")
    ruta.write_text(json.dumps(salida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Detalle por caso en {ruta.relative_to(RAIZ)}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("paso", choices=("datos", "entrenar", "comparar"))
    p.add_argument("--casos", type=int, default=None, help="comparar solo los primeros N casos (prueba rápida)")
    p.add_argument("--adaptador", type=Path, default=ADAPTADOR)
    args = p.parse_args()
    if args.paso == "datos":
        generar_datos()
    elif args.paso == "entrenar":
        asyncio.run(entrenar())
    else:
        asyncio.run(comparar(args.casos, args.adaptador))


if __name__ == "__main__":
    main()
