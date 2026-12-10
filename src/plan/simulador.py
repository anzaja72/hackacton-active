"""Simulador de inversión: con un presupuesto, qué grupos del plan caben y cuántas personas saldrían de riesgo crítico.

Reglas del simulador (ninguna cifra inventada):
- El costo unitario sale de `data/raw/costos_referencia.csv`; la cantidad sale de los datos del lote
  (conteos de inmuebles) o la digita la persona después de medir. Si falta, el costo queda
  «pendiente de levantamiento» y el grupo no entra.
- Se recorre el orden técnico del plan; un grupo entra completo o no entra.
- El efecto se calcula con el mismo motor del plan (`detalle_escenario`), sobre los inmuebles de los
  grupos que entran. Cada inmueble y sus personas cuentan una sola vez.
- No toca pesos, umbrales ni el factor de severidad de incendio.

Funciones puras, salvo `cargar_costos` y `cargar_config` (lectura de archivos).
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from src.modelo import risk_model as rm
from src.plan.reglas import REGLAS_TEXTO, detalle_escenario

RAIZ = Path(__file__).resolve().parents[2]
RUTA_CONFIG = RAIZ / "config" / "simulador.yaml"
PENDIENTE = "pendiente de levantamiento"
ESCENARIOS = (("efecto_mitad", 0.5), ("efecto_completo", 1.0))

ORIGEN_CANTIDAD = {
    "inmuebles": "Inmuebles del grupo (datos del lote)",
    "estado_no_bueno": "Inmuebles del grupo con estado regular, malo o sin dato (datos del lote)",
    "sin_visita_vigente": "Inmuebles del grupo sin visita técnica vigente (datos del lote)",
    "levantamiento": "No está en los datos: se mide en terreno",
    "digitada": "Digitada en esta simulación (no viene de los datos)",
}

SUPUESTOS = [
    "Los costos unitarios son los del archivo de costos de referencia. No incluyen diseños, interventoría, predios ni imprevistos.",
    "Un grupo entra completo o no entra: no se simula la ejecución parcial de un grupo.",
    "Se sigue el orden técnico del plan (mayor impacto primero). Si un grupo no cabe en el saldo, queda pendiente y se sigue con el siguiente.",
    "Reubicación: una solución de vivienda por inmueble del grupo.",
    "Mejoramiento estructural: una intervención por inmueble con estado regular, malo o sin dato.",
    "Visita técnica: una visita por inmueble sin visita vigente. La visita verifica y controla; no baja el puntaje.",
    "El efecto es una proyección del mismo motor del plan, en rango: mitad del efecto – efecto completo.",
    "Cada inmueble y sus personas se cuentan una sola vez, aunque reciban más de una intervención. Los subgrupos (menores de 5 años, adultos mayores, personas con discapacidad) pueden solaparse.",
    "Reubicar saca a las personas de la zona; se cuenta aparte y no equivale a riesgo cero.",
]


def cargar_config(ruta: Path = RUTA_CONFIG) -> dict:
    return yaml.safe_load(Path(ruta).read_text(encoding="utf-8"))


def cargar_costos(ruta: Path) -> dict[str, dict]:
    """`{intervencion: {unidad, costo_unitario_cop}}` tal como viene en el archivo de costos de referencia."""
    df = pd.read_csv(ruta)
    return {
        str(f["intervencion"]).strip(): dict(unidad=str(f["unidad"]).strip(), costo_unitario_cop=int(f["costo_referencia_cop"]))
        for f in df.to_dict("records")
    }


def clave_grupo(g: dict) -> str:
    return f"{g['id_zona']}|{g['tipo_amenaza']}|{g['medida']}"


def _cantidad_de_datos(origen: str, grupo: dict, filas_grupo: list[dict]) -> int | None:
    if origen == "inmuebles":
        return int(grupo["inmuebles"])
    if origen == "estado_no_bueno":
        return sum(1 for r in filas_grupo if r["estado_estructural"] != "Bueno")
    if origen == "sin_visita_vigente":
        return int(grupo["sin_visita_vigente"])
    return None  # levantamiento: no está en los datos


def costear_grupo(
    grupo: dict,
    filas_por_id: dict[str, dict],
    costos: dict[str, dict],
    conceptos: list[dict],
    cantidades: dict[str, float] | None = None,
    fuente: str = "",
) -> dict:
    """Renglones de costo de un grupo: medida, unidad, cantidad, costo unitario, subtotal y fuente.

    `cantidades` son las medidas digitadas para este grupo (`{intervencion: cantidad}`); solo se aceptan
    en renglones de levantamiento. Estado del costo: «completo», «pendiente» (falta levantar algo) o
    «sin_costo_referencia» (el archivo no trae un renglón para esa medida).
    """
    cantidades = cantidades or {}
    filas_grupo = [filas_por_id[i] for i in grupo["ids_inmuebles"]]
    lineas = []
    for c in conceptos:
        if c["medida"] != grupo["medida"] or c.get("tipo_amenaza") not in (None, grupo["tipo_amenaza"]):
            continue
        ref = costos[c["intervencion"]]  # si el renglón no existe en el archivo, es un error de configuración
        cantidad = _cantidad_de_datos(c["cantidad"], grupo, filas_grupo)
        origen = c["cantidad"]
        if origen == "levantamiento" and c["intervencion"] in cantidades:
            cantidad, origen = float(cantidades[c["intervencion"]]), "digitada"
        lineas.append(dict(
            intervencion=c["intervencion"],
            unidad=ref["unidad"],
            costo_unitario_cop=ref["costo_unitario_cop"],
            cantidad=cantidad,
            origen_cantidad=ORIGEN_CANTIDAD[origen],
            digitada=origen == "digitada",
            alternativa=c.get("alternativa"),
            subtotal_cop=None if cantidad is None else int(round(cantidad * ref["costo_unitario_cop"])),
            estado="calculado" if cantidad is not None else PENDIENTE,
            fuente=fuente,
        ))

    # Entre alternativas basta una con cantidad: las demás dejan de estar pendientes («no incluida»)
    cubiertas = {l["alternativa"] for l in lineas if l["alternativa"] and l["cantidad"] is not None}
    for l in lineas:
        if l["cantidad"] is None and l["alternativa"] in cubiertas:
            l["estado"] = "no incluida"
    pendientes = [l for l in lineas if l["estado"] == PENDIENTE]
    conocido = sum(l["subtotal_cop"] for l in lineas if l["subtotal_cop"] is not None)
    estado = "sin_costo_referencia" if not lineas else ("pendiente" if pendientes else "completo")
    return dict(
        clave=clave_grupo(grupo),
        **{k: grupo[k] for k in (
            "orden", "id_zona", "tipo_amenaza", "medida", "regla", "justificacion", "inmuebles", "personas",
            "menores_5", "adultos_mayores", "discapacidad", "criticos", "sin_visita_vigente")},
        lineas=lineas,
        estado_costo=estado,
        costo_cop=conocido if estado == "completo" else None,
        costo_conocido_cop=conocido,
        pendientes=[dict(intervencion=l["intervencion"], unidad=l["unidad"], alternativa=l["alternativa"]) for l in pendientes],
    )


def validar_cantidades(cantidades: dict[str, dict[str, float]], grupos: list[dict], conceptos: list[dict]) -> None:
    """Lanza ValueError si una cantidad digitada no corresponde a un renglón de levantamiento o no es un número mayor que cero."""
    por_clave = {clave_grupo(g): g for g in grupos}
    for clave, valores in (cantidades or {}).items():
        g = por_clave.get(clave)
        if g is None:
            raise ValueError(f"El grupo «{clave}» no existe en el plan.")
        validos = {
            c["intervencion"] for c in conceptos
            if c["cantidad"] == "levantamiento" and c["medida"] == g["medida"] and c.get("tipo_amenaza") in (None, g["tipo_amenaza"])
        }
        for intervencion, cantidad in valores.items():
            if intervencion not in validos:
                raise ValueError(f"«{intervencion}» no es una cantidad por levantar en el grupo «{clave}».")
            if not isinstance(cantidad, (int, float)) or isinstance(cantidad, bool) or not math.isfinite(cantidad) or cantidad <= 0:
                raise ValueError(f"La cantidad de «{intervencion}» debe ser un número mayor que cero.")


def _cobertura(ids: set[str], res_por_id: dict[str, dict]) -> dict:
    """Inmuebles y personas cubiertos por lo que entra. `ids` es un conjunto: nadie se cuenta dos veces."""
    campos = ("personas", "menores_5", "adultos_mayores", "discapacidad")
    return dict(inmuebles=len(ids), **{c: sum(int(res_por_id[i][c]) for i in ids) for c in campos})


def _verificaciones(entran: list[dict], grupos: list[dict], ids: set[str], filas_por_id: dict[str, dict], ids_por_clave: dict[str, list[str]]) -> list[str]:
    v = []
    por_levantar: dict[str, list[str]] = {}  # qué hay que medir → zonas (una línea por tipo de obra, no por grupo)
    for g in grupos:
        if g["pendientes"]:
            opciones: dict[str | None, list[str]] = {}
            for p in g["pendientes"]:
                opciones.setdefault(p["alternativa"], []).append(f"«{p['intervencion']}» ({p['unidad']})")
            partes = [" o ".join(lista) if alt else " y ".join(lista) for alt, lista in opciones.items()]
            por_levantar.setdefault(" y ".join(partes), []).append(g["id_zona"])
    for que, zonas in por_levantar.items():
        v.append(f"Levantar en terreno {que} para completar el costo en: {', '.join(zonas)}.")
    digitadas = [f"{g['id_zona']} «{l['intervencion']}»" for g in entran for l in g["lineas"] if l["digitada"]]
    if digitadas:
        v.append("Cantidades digitadas en esta simulación, por confirmar con el levantamiento: " + "; ".join(digitadas) + ".")
    inciertos = sum(1 for i in ids if filas_por_id[i].get("incierto"))
    if inciertos:
        v.append(f"{inciertos} inmuebles de los grupos que entran tienen material o estado sin dato confirmado: verificar en visita antes de contratar.")
    obra = {i for g in entran if g["medida"] in ("mitigar", "reubicar") for i in ids_por_clave[g["clave"]]}
    sin_visita = sum(1 for i in obra if not filas_por_id[i]["visita_vigente"])
    if sin_visita:
        v.append(f"{sin_visita} inmuebles con obra o reubicación no tienen visita técnica vigente: visitarlos antes de ejecutar.")
    reub = {i for g in entran if g["medida"] == "reubicar" for i in ids_por_clave[g["clave"]]}
    if reub:
        hogares = sum(int(float(filas_por_id[i].get("num_hogares") or 0)) for i in reub)
        v.append(f"Reubicación: confirmar los hogares por inmueble ({hogares} hogares en {len(reub)} inmuebles). El costo usa una solución de vivienda por inmueble.")
    return v


def simular(
    grupos: list[dict],
    filas: list[dict],
    res_por_id: dict[str, dict],
    pesos: dict,
    costos: dict[str, dict],
    config: dict,
    presupuesto_cop: int,
    id_zona: str | None = None,
    cantidades: dict[str, dict[str, float]] | None = None,
) -> dict[str, Any]:
    """Escenario de inversión para `presupuesto_cop` (toda la ciudad o una zona)."""
    cantidades = cantidades or {}
    validar_cantidades(cantidades, grupos, config["conceptos"])
    filas_por_id = {r["id_inmueble"]: r for r in filas}
    universo = [g for g in sorted(grupos, key=lambda g: g["orden"]) if id_zona in (None, g["id_zona"])]
    ids_por_clave = {clave_grupo(g): g["ids_inmuebles"] for g in universo}
    costeados = [
        costear_grupo(g, filas_por_id, costos, config["conceptos"], cantidades.get(clave_grupo(g)), fuente=config["fuente_costos"])
        for g in universo
    ]

    saldo = int(presupuesto_cop)
    for g in costeados:
        g["falta_cop"] = None
        if g["estado_costo"] == "sin_costo_referencia":
            g["decision"] = "sin_costo_referencia"
        elif g["estado_costo"] == "pendiente":
            g["decision"] = "pendiente_levantamiento"
        elif g["costo_cop"] <= saldo:
            g["decision"] = "entra"
            saldo -= g["costo_cop"]
        else:
            g["decision"] = "no_cabe"
            g["falta_cop"] = g["costo_cop"] - saldo
        g["saldo_despues_cop"] = saldo

    entran = [g for g in costeados if g["decision"] == "entra"]
    ids = {i for g in entran for i in ids_por_clave[g["clave"]]}
    filas_universo = [r for r in filas if id_zona in (None, r["id_zona"])]
    antes = {niv: 0 for niv in rm.NIVELES_ORDEN}
    for r in filas_universo:
        antes[res_por_id[r["id_inmueble"]]["nivel"]] += 1
    efecto = {
        nombre: detalle_escenario(filas_universo, res_por_id, pesos, efecto=e, ids_intervenidos=ids)
        for nombre, e in ESCENARIOS
    }
    gastado = int(presupuesto_cop) - saldo
    return dict(
        presupuesto_cop=int(presupuesto_cop),
        id_zona=id_zona,
        costo_seleccionado_cop=gastado,
        saldo_cop=saldo,
        costo_total_costeable_cop=sum(g["costo_cop"] for g in costeados if g["estado_costo"] == "completo"),
        resumen={d: sum(1 for g in costeados if g["decision"] == d)
                 for d in ("entra", "no_cabe", "pendiente_levantamiento", "sin_costo_referencia")},
        grupos=costeados,
        cobertura=_cobertura(ids, res_por_id),
        antes=dict(por_nivel=antes),
        efecto=efecto,
        costo_por_persona_que_sale_cop={
            nombre: (round(gastado / d["personas_que_salen"]) if d["personas_que_salen"] else None) for nombre, d in efecto.items()
        },
        reglas=[REGLAS_TEXTO[r] for r in sorted(REGLAS_TEXTO) if any(r in g["regla"] for g in entran)],
        supuestos=SUPUESTOS,
        verificaciones_pendientes=_verificaciones(entran, costeados, ids, filas_por_id, ids_por_clave),
    )
