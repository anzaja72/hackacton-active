"""Reglas de medida R1-R5, agrupación zona × tipo_amenaza × medida y cálculo de metas del plan.

Funciones puras sin I/O. Reutiliza `src.modelo.risk_model` para el recálculo de puntajes
cambiando variables de entrada (efecto completo y mitad del efecto).
"""
from collections import Counter

import pandas as pd

from src.modelo import risk_model as rm

REGLAS_TEXTO = {
    "R1": "R1: construcción 2026 en zona de amenaza sin visita vigente -> visita prioritaria y control",
    "R2": ("R2: crítico y no mitigable (ladera >= 40 % alta con informalidad o estado malo y >= 2 eventos, "
           "o ronda <= 30 m con >= 2 eventos)"),
    "R3": "R3: crítico o alto mitigable -> obra por tipo + mejoramiento si estado malo o regular",
    "R4": "R4: amenaza alta sin visita vigente -> visita técnica",
    "R5": "R5: riesgo medio o bajo -> comunicar a familias (plan familiar y alertas por zona)",
}

JUSTIFICACION_MITIGAR = {
    "inundacion": (
        "Obra de limpieza o canalización del cauce y mejoramiento estructural en viviendas con estado regular o malo."
    ),
    "deslizamiento": (
        "Muro de contención con obras de drenaje en ladera y mejoramiento estructural en viviendas con estado regular o malo."
    ),
    "incendio_forestal": (
        "Franja cortafuego frente a la cobertura vegetal y mejoramiento estructural en viviendas con estado regular o malo."
    ),
}


def no_mitigable(r: dict) -> bool:
    """Condición física de no mitigabilidad (R2), sin evaluar nivel ni presencia de personas."""
    ladera = (
        r["tipo_amenaza"] == "deslizamiento"
        and r["nivel_amenaza"] == "alta"
        and r["pendiente_terreno_pct"] >= 40
        and (r["tipo_ocupacion"] == "Informal" or r["estado_estructural"] == "Malo")
        and r["eventos_previos"] >= 2
    )
    ronda = (
        r["tipo_amenaza"] == "inundacion"
        and r["nivel_amenaza"] == "alta"
        and r["distancia_cauce_m"] <= 30
        and r["eventos_previos"] >= 2
    )
    return bool(ladera or ronda)


def regla_de(r: dict, niv: str) -> str:
    """Identificador de regla (R1..R5) aplicable a un inmueble con su `nivel` calculado."""
    if r["construccion_nueva_2026"] and not r["visita_vigente"]:
        return "R1"
    if niv in ("critico", "alto"):
        if niv == "critico" and no_mitigable(r) and r["num_personas"] > 0:
            return "R2"
        return "R3"
    if not r["visita_vigente"] and r["nivel_amenaza"] == "alta":
        return "R4"
    return "R5"


def asignar_medida(r: dict, niv: str) -> tuple[str, str, str]:
    """Devuelve `(medida, regla_id, regla_texto)` consistente con `src.modelo.risk_model.medida`."""
    rid = regla_de(r, niv)
    med, _ = rm.medida(r, niv)
    return med, rid, REGLAS_TEXTO[rid]


def regla_grupo(conteo_reglas: Counter) -> str:
    """Texto técnico de regla para un grupo `zona × tipo_amenaza × medida`."""
    claves = sorted(conteo_reglas)
    if len(claves) == 1:
        return REGLAS_TEXTO[claves[0]]
    n_r1 = conteo_reglas.get("R1", 0)
    n_r4 = conteo_reglas.get("R4", 0)
    return (
        f"R1 + R4: construcción 2026 sin visita vigente ({n_r1}) y amenaza alta sin visita vigente ({n_r4}) "
        "-> visita técnica prioritaria y control"
    )


def justificacion_grupo(tipo_amenaza: str, medida: str, conteo_reglas: Counter) -> str:
    """Explicación en una frase clara en español (sin códigos ni nombres de variables)."""
    if medida == "mitigar":
        return JUSTIFICACION_MITIGAR[tipo_amenaza]
    if medida == "reubicar":
        return "Riesgo crítico no mitigable con obras en viviendas habitadas: reubicación prioritaria de las familias."
    if medida == "vigilar_controlar_ocupacion":
        claves = set(conteo_reglas)
        if claves == {"R1"}:
            return "Construcciones recientes de 2026 en zona de amenaza sin visita técnica vigente: visita prioritaria y control de ocupación."
        if claves == {"R4"}:
            return "Viviendas en amenaza alta sin visita técnica vigente: visita de verificación en terreno y control de ocupación."
        return "Construcciones de 2026 y viviendas en amenaza alta sin visita técnica vigente: visita prioritaria y control de ocupación."
    return "Riesgo medio o bajo: comunicación preventiva a las familias, plan familiar de emergencia y alertas por zona."


def efecto_post_plan(r: dict, pesos: dict, medida: str, puntaje_base: float, efecto: float = 1.0) -> tuple[float | None, str]:
    """Recalcula puntaje y nivel tras aplicar la medida cambiando variables de entrada (`efecto` 1.0 o 0.5)."""
    post = rm.puntaje_post_plan(r, pesos, medida, puntaje_base, efecto=efecto)
    if post is None:
        return None, "reubicado"
    p_red = round(post, 1)
    return p_red, rm.nivel(p_red, pesos)


def detalle_escenario(
    filas: list[dict],
    resultados_por_id: dict[str, dict],
    pesos: dict,
    efecto: float = 1.0,
    ids_intervenidos: set[str] | None = None,
) -> dict:
    """Efecto del plan para un nivel de `efecto` (1.0 o 0.5), con el mismo recálculo de puntajes.

    `ids_intervenidos` limita la intervención a esos inmuebles (None = todo el plan); el resto conserva
    su nivel. Cada inmueble cuenta una sola vez aunque llegue repetido. Devuelve los críticos que bajan,
    los reubicados, las personas que salen de riesgo crítico con su desglose de población vulnerable
    (los subgrupos pueden solaparse) y la distribución de inmuebles por nivel después del plan.
    """
    despues = {niv: 0 for niv in rm.NIVELES_ORDEN}
    despues["reubicado"] = 0
    sale = dict(
        criticos_que_bajan=0, reubicados=0, personas_que_salen=0,
        menores_5=0, adultos_mayores=0, discapacidad=0,
    )
    vistos: set[str] = set()
    for r in filas:
        iid = r["id_inmueble"]
        if iid in vistos:
            continue
        vistos.add(iid)
        res = resultados_por_id[iid]
        if ids_intervenidos is None or iid in ids_intervenidos:
            _, niv_post = efecto_post_plan(r, pesos, res["medida"], res["puntaje"], efecto=efecto)
        else:
            niv_post = res["nivel"]
        despues[niv_post] += 1
        if res["nivel"] == "critico" and niv_post != "critico":
            sale["criticos_que_bajan"] += 1
            sale["personas_que_salen"] += int(res["personas"])
            sale["menores_5"] += int(res["menores_5"])
            sale["adultos_mayores"] += int(res["adultos_mayores"])
            sale["discapacidad"] += int(res["discapacidad"])
            if niv_post == "reubicado":
                sale["reubicados"] += 1
    return dict(**sale, por_nivel_despues=despues)


def calcular_meta(filas: list[dict], resultados_por_id: dict[str, dict], pesos: dict, efecto: float = 1.0) -> dict:
    """Calcula `{criticos_que_bajan, reubicados, personas_que_salen}` para un nivel de `efecto` (1.0 o 0.5)."""
    d = detalle_escenario(filas, resultados_por_id, pesos, efecto=efecto)
    return {k: d[k] for k in ("criticos_que_bajan", "reubicados", "personas_que_salen")}


def agrupar_plan(filas: list[dict], resultados: list[dict]) -> list[dict]:
    """Agrupa inmuebles por `zona × tipo_amenaza × medida` y ordena por impacto descendente con `comunicar` al final."""
    if not filas:
        return []
    res_por_id = {res["id_inmueble"]: res for res in resultados}
    registros = []
    for r in filas:
        res = res_por_id[r["id_inmueble"]]
        med, rid, _ = asignar_medida(r, res["nivel"])
        registros.append({
            **res,
            "medida": med,
            "regla_id": rid,
            "visita_vigente": bool(r["visita_vigente"]),
            "hog_notif": int(r["hog_notif"]),
        })
    df = pd.DataFrame(registros)
    g = df.groupby(["id_zona", "tipo_amenaza", "medida"]).agg(
        inmuebles=("id_inmueble", "count"),
        personas=("personas", "sum"),
        menores_5=("menores_5", "sum"),
        adultos_mayores=("adultos_mayores", "sum"),
        discapacidad=("discapacidad", "sum"),
        criticos=("nivel", lambda s: int((s == "critico").sum())),
        puntaje_medio=("puntaje", "mean"),
        impacto=("impacto", "sum"),
        sin_visita_vigente=("visita_vigente", lambda s: int((~s).sum())),
        hogares_notificables=("hog_notif", "sum"),
    ).reset_index()

    por_clave = {
        clave: sub for clave, sub in df.groupby(["id_zona", "tipo_amenaza", "medida"])
    }
    g["_p"] = (g["medida"] == "comunicar").astype(int)
    g = g.sort_values(["_p", "impacto"], ascending=[True, False], kind="stable").drop(columns="_p").reset_index(drop=True)
    g["puntaje_medio"] = g["puntaje_medio"].round(1)
    g["impacto"] = g["impacto"].round(1)

    salida = []
    for orden, fila in enumerate(g.to_dict("records"), 1):
        clave = (fila["id_zona"], fila["tipo_amenaza"], fila["medida"])
        sub = por_clave[clave]
        conteo_reglas = Counter(sub["regla_id"])
        ids_ordenados = sub.sort_values("posicion")["id_inmueble"].tolist()
        salida.append(dict(
            orden=orden,
            id_zona=fila["id_zona"],
            tipo_amenaza=fila["tipo_amenaza"],
            medida=fila["medida"],
            regla=regla_grupo(conteo_reglas),
            justificacion=justificacion_grupo(fila["tipo_amenaza"], fila["medida"], conteo_reglas),
            inmuebles=int(fila["inmuebles"]),
            personas=int(fila["personas"]),
            menores_5=int(fila["menores_5"]),
            adultos_mayores=int(fila["adultos_mayores"]),
            discapacidad=int(fila["discapacidad"]),
            criticos=int(fila["criticos"]),
            puntaje_medio=float(fila["puntaje_medio"]),
            impacto=float(fila["impacto"]),
            sin_visita_vigente=int(fila["sin_visita_vigente"]),
            hogares_notificables=int(fila["hogares_notificables"]),
            ids_inmuebles=ids_ordenados,
        ))
    return salida


def resumen_por_nivel(resultados: list[dict]) -> tuple[dict, dict]:
    """Construye `(por_nivel, vulnerables_en_critico)` según `contracts/indicadores.schema.json`."""
    por_nivel = {
        niv: dict(inmuebles=0, personas=0, menores_5=0, adultos_mayores=0, discapacidad=0)
        for niv in rm.NIVELES_ORDEN
    }
    for res in resultados:
        celda = por_nivel[res["nivel"]]
        celda["inmuebles"] += 1
        celda["personas"] += int(res["personas"])
        celda["menores_5"] += int(res["menores_5"])
        celda["adultos_mayores"] += int(res["adultos_mayores"])
        celda["discapacidad"] += int(res["discapacidad"])
    crit = por_nivel["critico"]
    vuln_crit = dict(
        menores_5=crit["menores_5"],
        adultos_mayores=crit["adultos_mayores"],
        discapacidad=crit["discapacidad"],
    )
    return por_nivel, vuln_crit
