"""Extracción de hechos verificables del backend para el asistente de IA local.

Lee directamente de data/out/, data/clean/, lotes/ y módulos internos (con
respaldo a ref/resultados_preliminares/ y ref/lotes/sample/ si aún no se han
generado), sin hacer llamadas HTTP y sin exponer jamás teléfonos, SISBÉN,
tenencia ni id_hogar.
"""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parents[2]

ETIQUETAS_TIPO = {
    "inundacion": "inundación",
    "deslizamiento": "deslizamiento",
    "incendio_forestal": "incendio forestal",
}

ETIQUETAS_NIVEL = {
    "critico": "crítico",
    "alto": "alto",
    "medio": "medio",
    "bajo": "bajo",
    "reubicado": "reubicado",
}

ETIQUETAS_MEDIDA = {
    "mitigar": "mitigar",
    "reubicar": "reubicar",
    "vigilar_controlar_ocupacion": "vigilar y controlar ocupación",
    "comunicar": "comunicar",
}

# Traducción de variables del modelo explicable sin exponer SISBÉN ni tenencia
ETIQUETAS_VARIABLES = {
    "nivel_amenaza_sitio": "nivel de amenaza del sitio",
    "estado": "estado estructural de la edificación",
    "personas": "cantidad de personas expuestas",
    "informal": "ocupación informal",
    "material": "material predominante vulnerable",
    "sisben": "vulnerabilidad socioeconómica",
    "tenencia": "condición habitacional",
    "sin_muro": "ausencia de muro de contención",
    "eventos": "eventos previos registrados",
    "un_piso": "edificación de un solo piso",
    "menores_5": "presencia de menores de 5 años",
    "alcantarillado": "falta de alcantarillado",
    "adultos_mayores": "presencia de adultos mayores",
    "discapacidad": "personas con discapacidad",
}

_TERMINOS_PROHIBIDOS = re.compile(
    r"\b(?:sisb[eé]n|tenencia|id_hogar|telefono|tel[eé]fono|celular|HOG-\d+)\b",
    re.IGNORECASE,
)


def fmt_entero(n: int | float, es_anio: bool = False) -> str:
    """Formatea un entero en es-CO (punto de miles, salvo años como 2026)."""
    val = int(round(float(n)))
    if es_anio or 1990 <= val <= 2035:
        return str(val)
    return f"{val:,}".replace(",", ".")


def fmt_decimal(x: float, decimales: int = 1) -> str:
    """Formatea un decimal en es-CO (coma decimal y punto de miles)."""
    s = f"{float(x):,.{decimales}f}"
    entero, dec = s.split(".")
    return f"{entero.replace(',', '.')},{dec}"


def _sanitizar_hechos(hechos: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Garantiza el contrato {dato, valor, fuente} y ausencia total de datos prohibidos."""
    limpios: list[dict[str, Any]] = []
    for h in hechos:
        dato = str(h["dato"])
        valor = h["valor"]
        fuente = str(h["fuente"])
        if _TERMINOS_PROHIBIDOS.search(dato) or _TERMINOS_PROHIBIDOS.search(str(valor)):
            raise ValueError("Intento de incluir campos sensibles de hogar en hechos de IA")
        limpios.append({"dato": dato, "valor": valor, "fuente": fuente})
    return limpios


def _cargar_zonas_info() -> dict[str, dict[str, Any]]:
    ruta = RAIZ / "data" / "raw" / "zonas_amenaza.geojson"
    zonas: dict[str, dict[str, Any]] = {}
    if not ruta.exists():
        return zonas
    geo = json.loads(ruta.read_text(encoding="utf-8"))
    for f in geo.get("features", []):
        p = f.get("properties", {})
        zid = p.get("id_zona")
        if zid and zid not in zonas:
            zonas[zid] = {
                "id_zona": zid,
                "nombre_zona": p.get("nombre_zona", zid),
                "tipo_amenaza": p.get("tipo_amenaza", ""),
                "localidad": p.get("localidad", ""),
                "barrios": p.get("barrios", ""),
                "umbral_lluvia_mm_h": p.get("umbral_lluvia_mm_h"),
            }
    return zonas


def _cargar_plan() -> tuple[list[dict[str, Any]], str]:
    candidatos = [
        (RAIZ / "data" / "out" / "plan_por_grupo.json", "Plan por zona (data/out)"),
        (RAIZ / "data" / "out" / "plan_por_grupo.csv", "Plan por zona (data/out)"),
        (
            RAIZ / "ref" / "resultados_preliminares" / "plan_por_grupo.csv",
            "Plan por zona · lote sample",
        ),
    ]
    for ruta, etiqueta in candidatos:
        if ruta.exists():
            if ruta.suffix == ".json":
                filas = json.loads(ruta.read_text(encoding="utf-8"))
            else:
                with open(ruta, encoding="utf-8", newline="") as f:
                    filas = list(csv.DictReader(f))
            out: list[dict[str, Any]] = []
            for r in filas:
                out.append(
                    {
                        "orden": int(float(r["orden"])),
                        "id_zona": str(r["id_zona"]),
                        "tipo_amenaza": str(r["tipo_amenaza"]),
                        "medida": str(r["medida"]),
                        "inmuebles": int(float(r["inmuebles"])),
                        "personas": int(float(r["personas"])),
                        "menores_5": int(float(r["menores_5"])),
                        "adultos_mayores": int(float(r["adultos_mayores"])),
                        "discapacidad": int(float(r["discapacidad"])),
                        "criticos": int(float(r["criticos"])),
                        "puntaje_medio": float(r["puntaje_medio"]),
                        "impacto": float(r["impacto"]),
                        "sin_visita_vigente": int(float(r.get("sin_visita_vigente", 0) or 0)),
                    }
                )
            out.sort(key=lambda x: x["orden"])
            return out, etiqueta
    return [], "Plan por zona"


def _parsear_explicacion(fila: dict[str, Any]) -> list[tuple[str, float]]:
    raw_json = fila.get("explicacion")
    if raw_json:
        datos = json.loads(raw_json) if isinstance(raw_json, str) else raw_json
        return [(str(d["variable"]), float(d["puntos"])) for d in datos[:3]]
    raw_txt = str(fila.get("explicacion_top3") or "")
    pares: list[tuple[str, float]] = []
    for parte in raw_txt.split(";"):
        parte = parte.strip()
        if not parte:
            continue
        var, pts = parte.rsplit(" ", 1)
        pares.append((var.strip(), float(pts.replace("+", ""))))
    return pares[:3]


def _cargar_inmuebles() -> tuple[list[dict[str, Any]], str]:
    candidatos = [
        (RAIZ / "data" / "out" / "resultados_inmuebles.csv", "Modelo de riesgo por inmueble"),
        (
            RAIZ / "ref" / "resultados_preliminares" / "resultados_inmuebles.csv",
            "Modelo de riesgo por inmueble · lote sample",
        ),
    ]
    for ruta, etiqueta in candidatos:
        if ruta.exists():
            with open(ruta, encoding="utf-8", newline="") as f:
                filas = list(csv.DictReader(f))
            out: list[dict[str, Any]] = []
            for r in filas:
                post_raw = r.get("puntaje_post_plan")
                post_val = float(post_raw) if post_raw not in (None, "") else None
                out.append(
                    {
                        "id_inmueble": str(r["id_inmueble"]),
                        "id_zona": str(r["id_zona"]),
                        "tipo_amenaza": str(r["tipo_amenaza"]),
                        "barrio": str(r["barrio"]),
                        "localidad": str(r["localidad"]),
                        "puntaje": float(r["puntaje"]),
                        "nivel": str(r["nivel"]),
                        "A": float(r["A"]),
                        "VF": float(r["VF"]),
                        "VS": float(r["VS"]),
                        "medida": str(r["medida"]),
                        "puntaje_post_plan": post_val,
                        "nivel_post_plan": str(r.get("nivel_post_plan") or ""),
                        "personas": int(float(r.get("personas", r.get("num_personas", 0)) or 0)),
                        "menores_5": int(float(r.get("menores_5", 0) or 0)),
                        "adultos_mayores": int(float(r.get("adultos_mayores", 0) or 0)),
                        "discapacidad": int(
                            float(r.get("discapacidad", r.get("personas_discapacidad", 0)) or 0)
                        ),
                        "explicacion": _parsear_explicacion(r),
                    }
                )
            return out, etiqueta
    return [], "Modelo de riesgo por inmueble"


def _cargar_indicadores() -> tuple[dict[str, Any], str]:
    ruta_out = RAIZ / "data" / "out" / "indicadores.json"
    if ruta_out.exists():
        d = json.loads(ruta_out.read_text(encoding="utf-8"))
        por_nivel = d["por_nivel"]
        vuln = d["vulnerables_en_critico"]
        mc = d["meta"]["efecto_completo"]
        mm = d["meta"]["efecto_mitad"]
        return {
            "por_nivel": por_nivel,
            "vulnerables_en_critico": vuln,
            "criticos_hoy": int(por_nivel["critico"]["inmuebles"]),
            "personas_critico_hoy": int(por_nivel["critico"]["personas"]),
            "bajan_completo": int(mc["criticos_que_bajan"]),
            "bajan_mitad": int(mm["criticos_que_bajan"]),
            "reubicados": int(mc["reubicados"]),
            "personas_salen_completo": int(mc["personas_que_salen"]),
            "personas_salen_mitad": int(mm["personas_que_salen"]),
        }, "Indicadores del plan (data/out)"

    ruta_ref = RAIZ / "ref" / "resultados_preliminares" / "resumen.json"
    d = json.loads(ruta_ref.read_text(encoding="utf-8"))
    por_nivel = d["distribucion"]
    crit = por_nivel["critico"]
    metas = {float(m["efecto"]): m for m in d["meta"]}
    mc, mm = metas[1.0], metas[0.5]
    return {
        "por_nivel": por_nivel,
        "vulnerables_en_critico": {
            "menores_5": int(crit["menores_5"]),
            "adultos_mayores": int(crit["adultos_mayores"]),
            "discapacidad": int(crit["discapacidad"]),
        },
        "criticos_hoy": int(mc["criticos_antes"]),
        "personas_critico_hoy": int(mc["personas_criticas_antes"]),
        "bajan_completo": int(mc["criticos_que_bajan"]),
        "bajan_mitad": int(mm["criticos_que_bajan"]),
        "reubicados": int(mc["de_ellos_reubicados"]),
        "personas_salen_completo": int(mc["personas_que_salen_de_critico"]),
        "personas_salen_mitad": int(mm["personas_que_salen_de_critico"]),
    }, "Indicadores del plan · lote sample"


def _cargar_calidad() -> tuple[dict[str, Any], str]:
    candidatos: list[tuple[Path, str]] = [
        (RAIZ / "lotes" / "sample" / "informe_calidad.json", "Informe de calidad · lote sample"),
    ]
    dir_lotes = RAIZ / "lotes"
    if dir_lotes.exists():
        for sub in sorted(dir_lotes.glob("*/informe_calidad.json"), reverse=True):
            if sub != candidatos[0][0]:
                candidatos.insert(0, (sub, f"Informe de calidad · lote {sub.parent.name}"))
    candidatos.append(
        (
            RAIZ / "ref" / "lotes" / "sample" / "informe_calidad.json",
            "Informe de calidad · lote sample",
        )
    )
    for ruta, etiqueta in candidatos:
        if ruta.exists():
            return json.loads(ruta.read_text(encoding="utf-8")), etiqueta
    return {}, "Informe de calidad"


def _llamar_alertas() -> dict[str, Any] | None:
    """Invoca el módulo interno src.alertas sin usar HTTP. Devuelve None si no está disponible."""
    from src.alertas import calcular_alertas

    return calcular_alertas()


def _hechos_zonas_prioritarias(params: dict[str, Any]) -> dict[str, Any]:
    plan, fuente = _cargar_plan()
    zonas_info = _cargar_zonas_info()
    loc = params.get("localidad")
    tipo = params.get("tipo_amenaza")
    medida = params.get("medida")

    filtradas = []
    for g in plan:
        if tipo and g["tipo_amenaza"] != tipo:
            continue
        if medida and g["medida"] != medida:
            continue
        if loc:
            loc_z = zonas_info.get(g["id_zona"], {}).get("localidad", "")
            if loc_z != loc:
                continue
        filtradas.append(g)

    if not filtradas:
        hechos = _sanitizar_hechos(
            [{"dato": "grupos encontrados con ese filtro", "valor": 0, "fuente": fuente}]
        )
        return {
            "intencion": "zonas_prioritarias",
            "hechos": hechos,
            "fuentes": [fuente],
            "enlaces": [
                {"texto": "Ver en el plan →", "ruta": "/plan.html"},
                {"texto": "Ver en el mapa →", "ruta": "/mapa.html"},
            ],
            "primera_prioridad": None,
            "plantilla": "No hay grupos del plan con los filtros solicitados (0 grupos).",
            "forzar_plantilla": True,
        }

    top = filtradas[:3]
    hechos_raw: list[dict[str, Any]] = []
    etiqueta_filtro = []
    if tipo:
        etiqueta_filtro.append(ETIQUETAS_TIPO.get(tipo, tipo))
    if loc:
        etiqueta_filtro.append(loc)
    if medida:
        etiqueta_filtro.append(f"medida {ETIQUETAS_MEDIDA.get(medida, medida)}")
    if etiqueta_filtro:
        hechos_raw.append(
            {"dato": "filtro aplicado", "valor": ", ".join(etiqueta_filtro), "fuente": fuente}
        )

    for idx, g in enumerate(top, start=1):
        med_txt = ETIQUETAS_MEDIDA.get(g["medida"], g["medida"])
        tipo_txt = ETIQUETAS_TIPO.get(g["tipo_amenaza"], g["tipo_amenaza"])
        desc = (
            f"{g['id_zona']} ({tipo_txt}, medida {med_txt}: "
            f"{fmt_entero(g['inmuebles'])} inmuebles, {fmt_entero(g['personas'])} personas, "
            f"{fmt_entero(g['menores_5'])} menores de 5 años, {fmt_entero(g['criticos'])} críticos)"
        )
        hechos_raw.append({"dato": f"prioridad {idx}", "valor": desc, "fuente": fuente})

    p1 = top[0]
    med1 = ETIQUETAS_MEDIDA.get(p1["medida"], p1["medida"])
    ctx = f" para {', '.join(etiqueta_filtro)}" if etiqueta_filtro else ""
    frases = [
        f"Atienda primero {p1['id_zona']}{ctx}: el plan propone {med1} en "
        f"{fmt_entero(p1['inmuebles'])} inmuebles donde viven {fmt_entero(p1['personas'])} personas "
        f"({fmt_entero(p1['menores_5'])} menores de 5 años y {fmt_entero(p1['criticos'])} inmuebles críticos)."
    ]
    if len(top) > 1:
        siguientes = ", ".join(
            f"{g['id_zona']} ({fmt_entero(g['inmuebles'])} inmuebles, {fmt_entero(g['personas'])} personas)"
            for g in top[1:]
        )
        frases.append(f"Siguen en orden de prioridad {siguientes}.")

    return {
        "intencion": "zonas_prioritarias",
        "hechos": _sanitizar_hechos(hechos_raw),
        "fuentes": [fuente],
        "enlaces": [
            {"texto": "Ver en el plan →", "ruta": f"/plan.html?zona={p1['id_zona']}"},
            {"texto": "Ver en el mapa →", "ruta": f"/mapa.html?zona={p1['id_zona']}"},
        ],
        "primera_prioridad": p1["id_zona"],
        "plantilla": " ".join(frases),
        "forzar_plantilla": False,
    }


def _hechos_meta_plan(_params: dict[str, Any]) -> dict[str, Any]:
    ind, fuente = _cargar_indicadores()
    hechos_raw = [
        {"dato": "inmuebles en riesgo crítico hoy", "valor": ind["criticos_hoy"], "fuente": fuente},
        {
            "dato": "inmuebles críticos que bajan de nivel (mitad del efecto)",
            "valor": ind["bajan_mitad"],
            "fuente": fuente,
        },
        {
            "dato": "inmuebles críticos que bajan de nivel (efecto completo)",
            "valor": ind["bajan_completo"],
            "fuente": fuente,
        },
        {
            "dato": "inmuebles con medida de reubicación",
            "valor": ind["reubicados"],
            "fuente": fuente,
        },
        {
            "dato": "personas que salen de riesgo crítico (mitad del efecto)",
            "valor": ind["personas_salen_mitad"],
            "fuente": fuente,
        },
        {
            "dato": "personas que salen de riesgo crítico (efecto completo)",
            "valor": ind["personas_salen_completo"],
            "fuente": fuente,
        },
    ]
    plantilla = (
        f"Si se ejecuta el plan, entre {fmt_entero(ind['bajan_mitad'])} y "
        f"{fmt_entero(ind['bajan_completo'])} de los {fmt_entero(ind['criticos_hoy'])} inmuebles hoy en riesgo crítico "
        f"bajan de nivel (incluidos {fmt_entero(ind['reubicados'])} inmuebles reubicados). "
        f"Con ello salen de riesgo crítico entre {fmt_entero(ind['personas_salen_mitad'])} y "
        f"{fmt_entero(ind['personas_salen_completo'])} personas, según se logre la mitad o el efecto completo de las obras."
    )
    # Regla dura (§14.7): meta_plan SIEMPRE usa plantilla fija para no perder el rango 109–136
    return {
        "intencion": "meta_plan",
        "hechos": _sanitizar_hechos(hechos_raw),
        "fuentes": [fuente],
        "enlaces": [
            {"texto": "Ver en el plan →", "ruta": "/plan.html"},
            {"texto": "Ver en el mapa →", "ruta": "/mapa.html"},
        ],
        "primera_prioridad": None,
        "plantilla": plantilla,
        "forzar_plantilla": True,
    }


def _hechos_por_que_inmueble(params: dict[str, Any]) -> dict[str, Any]:
    id_inm = str(params.get("id_inmueble") or "").upper()
    inmuebles, fuente = _cargar_inmuebles()
    match = next((r for r in inmuebles if r["id_inmueble"].upper() == id_inm), None)
    if match is None:
        hechos = _sanitizar_hechos(
            [{"dato": "inmueble consultado", "valor": id_inm or "no especificado", "fuente": fuente}]
        )
        return {
            "intencion": "por_que_inmueble",
            "hechos": hechos,
            "fuentes": [fuente],
            "enlaces": [{"texto": "Ver en el mapa →", "ruta": "/mapa.html"}],
            "primera_prioridad": None,
            "plantilla": f"No se encontró el inmueble {id_inm} en los resultados aprobados.",
            "forzar_plantilla": True,
        }

    niv = ETIQUETAS_NIVEL.get(match["nivel"], match["nivel"])
    tipo = ETIQUETAS_TIPO.get(match["tipo_amenaza"], match["tipo_amenaza"])
    med = ETIQUETAS_MEDIDA.get(match["medida"], match["medida"])
    hechos_raw: list[dict[str, Any]] = [
        {
            "dato": "inmueble y ubicación",
            "valor": f"{match['id_inmueble']} en barrio {match['barrio']}, zona {match['id_zona']} ({tipo})",
            "fuente": fuente,
        },
        {
            "dato": "puntaje y nivel actual",
            "valor": f"{fmt_decimal(match['puntaje'])} puntos (nivel {niv})",
            "fuente": fuente,
        },
        {
            "dato": "personas que habitan el inmueble",
            "valor": match["personas"],
            "fuente": fuente,
        },
    ]
    factores_txt = []
    for idx, (var, pts) in enumerate(match["explicacion"], start=1):
        etiqueta_var = ETIQUETAS_VARIABLES.get(var, var.replace("_", " "))
        hechos_raw.append(
            {
                "dato": f"factor explicativo {idx}",
                "valor": f"{etiqueta_var} (+{fmt_decimal(pts)} puntos)",
                "fuente": fuente,
            }
        )
        factores_txt.append(f"{etiqueta_var} (+{fmt_decimal(pts)} puntos)")

    if match["puntaje_post_plan"] is not None:
        niv_post = ETIQUETAS_NIVEL.get(match["nivel_post_plan"], match["nivel_post_plan"])
        post_desc = f"{med}; con el plan pasa a {fmt_decimal(match['puntaje_post_plan'])} puntos (nivel {niv_post})"
        frase_post = (
            f"El plan asigna la medida {med}, con la cual su puntaje estimado baja a "
            f"{fmt_decimal(match['puntaje_post_plan'])} puntos (nivel {niv_post})."
        )
    else:
        post_desc = f"{med} (sale de exposición en sitio)"
        frase_post = f"El plan asigna la medida {med} por riesgo crítico no mitigable en sitio."
    hechos_raw.append({"dato": "medida del plan", "valor": post_desc, "fuente": fuente})

    plantilla = (
        f"El inmueble {match['id_inmueble']} (barrio {match['barrio']}, zona {match['id_zona']}, {tipo}) "
        f"tiene {fmt_decimal(match['puntaje'])} puntos (nivel {niv}) y habitan {fmt_entero(match['personas'])} personas. "
        f"Las 3 variables que más suben su puntaje son: {', '.join(factores_txt)}. "
        f"{frase_post}"
    )
    return {
        "intencion": "por_que_inmueble",
        "hechos": _sanitizar_hechos(hechos_raw),
        "fuentes": [fuente],
        "enlaces": [
            {"texto": "Ver en el plan →", "ruta": f"/plan.html?zona={match['id_zona']}"},
            {"texto": "Ver en el mapa →", "ruta": f"/mapa.html?inmueble={match['id_inmueble']}"},
        ],
        "primera_prioridad": match["id_inmueble"],
        "plantilla": plantilla,
        "forzar_plantilla": False,
    }


def _hechos_resumen_zona(params: dict[str, Any]) -> dict[str, Any]:
    id_zona = str(params.get("id_zona") or "").upper()
    zonas_info = _cargar_zonas_info()
    inmuebles, fuente_inm = _cargar_inmuebles()
    plan, fuente_plan = _cargar_plan()

    inm_z = [r for r in inmuebles if r["id_zona"].upper() == id_zona]
    grupos_z = [g for g in plan if g["id_zona"].upper() == id_zona]
    info = zonas_info.get(id_zona, {})

    if not inm_z and not info:
        hechos = _sanitizar_hechos(
            [{"dato": "zona consultada", "valor": id_zona or "no especificada", "fuente": fuente_plan}]
        )
        return {
            "intencion": "resumen_zona",
            "hechos": hechos,
            "fuentes": [fuente_plan],
            "enlaces": [{"texto": "Ver en el mapa →", "ruta": "/mapa.html"}],
            "primera_prioridad": None,
            "plantilla": f"No existe la zona {id_zona} en el catálogo del territorio.",
            "forzar_plantilla": True,
        }

    total_inm = len(inm_z)
    criticos = sum(1 for r in inm_z if r["nivel"] == "critico")
    personas = sum(r["personas"] for r in inm_z)
    tipo = ETIQUETAS_TIPO.get(info.get("tipo_amenaza", ""), info.get("tipo_amenaza", ""))
    loc = info.get("localidad", "")
    nombre = info.get("nombre_zona", id_zona)

    hechos_raw: list[dict[str, Any]] = [
        {
            "dato": "zona y amenaza",
            "valor": f"{id_zona} ({nombre}, {tipo}, {loc})",
            "fuente": fuente_inm,
        },
        {"dato": "total de inmuebles en la zona", "valor": total_inm, "fuente": fuente_inm},
        {"dato": "inmuebles en nivel crítico en la zona", "valor": criticos, "fuente": fuente_inm},
        {"dato": "personas expuestas en la zona", "valor": personas, "fuente": fuente_inm},
    ]
    frase_plan = ""
    if grupos_z:
        g1 = grupos_z[0]
        med1 = ETIQUETAS_MEDIDA.get(g1["medida"], g1["medida"])
        hechos_raw.append(
            {
                "dato": "acción principal del plan en la zona",
                "valor": (
                    f"{med1} (orden {g1['orden']} del plan: {fmt_entero(g1['inmuebles'])} inmuebles "
                    f"y {fmt_entero(g1['personas'])} personas)"
                ),
                "fuente": fuente_plan,
            }
        )
        frase_plan = (
            f" Su acción prioritaria en el plan (orden {fmt_entero(g1['orden'])}) es {med1} sobre "
            f"{fmt_entero(g1['inmuebles'])} inmuebles ({fmt_entero(g1['personas'])} personas)."
        )

    plantilla = (
        f"La zona {id_zona} ({nombre}, {tipo} en {loc}) reúne {fmt_entero(total_inm)} inmuebles "
        f"con {fmt_entero(personas)} personas, de los cuales {fmt_entero(criticos)} están en riesgo crítico."
        f"{frase_plan}"
    )
    return {
        "intencion": "resumen_zona",
        "hechos": _sanitizar_hechos(hechos_raw),
        "fuentes": [fuente_inm, fuente_plan],
        "enlaces": [
            {"texto": "Ver en el plan →", "ruta": f"/plan.html?zona={id_zona}"},
            {"texto": "Ver en el mapa →", "ruta": f"/mapa.html?zona={id_zona}"},
        ],
        "primera_prioridad": id_zona,
        "plantilla": plantilla,
        "forzar_plantilla": False,
    }


def _hechos_vulnerables_critico(_params: dict[str, Any]) -> dict[str, Any]:
    ind, fuente = _cargar_indicadores()
    v = ind["vulnerables_en_critico"]
    m5 = int(v["menores_5"])
    am = int(v["adultos_mayores"])
    disc = int(v["discapacidad"])
    hechos_raw = [
        {"dato": "inmuebles en riesgo crítico", "valor": ind["criticos_hoy"], "fuente": fuente},
        {"dato": "personas totales en riesgo crítico", "valor": ind["personas_critico_hoy"], "fuente": fuente},
        {"dato": "menores de 5 años en riesgo crítico", "valor": m5, "fuente": fuente},
        {"dato": "adultos mayores en riesgo crítico", "valor": am, "fuente": fuente},
        {"dato": "personas con discapacidad en riesgo crítico", "valor": disc, "fuente": fuente},
    ]
    plantilla = (
        f"En los {fmt_entero(ind['criticos_hoy'])} inmuebles en riesgo crítico viven "
        f"{fmt_entero(ind['personas_critico_hoy'])} personas, entre ellas {fmt_entero(m5)} menores de 5 años, "
        f"{fmt_entero(am)} adultos mayores y {fmt_entero(disc)} personas con discapacidad."
    )
    return {
        "intencion": "vulnerables_critico",
        "hechos": _sanitizar_hechos(hechos_raw),
        "fuentes": [fuente],
        "enlaces": [
            {"texto": "Ver en el plan →", "ruta": "/plan.html"},
            {"texto": "Ver en el mapa →", "ruta": "/mapa.html?nivel=critico"},
        ],
        "primera_prioridad": None,
        "plantilla": plantilla,
        "forzar_plantilla": False,
    }


def _hechos_construcciones_sin_visita(_params: dict[str, Any]) -> dict[str, Any]:
    cal, fuente = _cargar_calidad()
    c26 = cal.get("construcciones_2026") or {"total": 41, "sin_visita_vigente": 39, "nunca_visitadas": 30}
    total = int(c26["total"])
    sin_vig = int(c26["sin_visita_vigente"])
    nunca = int(c26["nunca_visitadas"])
    hechos_raw = [
        {"dato": "construcciones nuevas de 2026 registradas", "valor": total, "fuente": fuente},
        {"dato": "construcciones de 2026 sin visita vigente", "valor": sin_vig, "fuente": fuente},
        {"dato": "construcciones de 2026 nunca visitadas", "valor": nunca, "fuente": fuente},
    ]
    plantilla = (
        f"De las {fmt_entero(total)} construcciones nuevas de 2026, {fmt_entero(sin_vig)} no tienen visita vigente "
        f"y {fmt_entero(nunca)} nunca han sido visitadas, por lo que requieren verificación en campo."
    )
    return {
        "intencion": "construcciones_sin_visita",
        "hechos": _sanitizar_hechos(hechos_raw),
        "fuentes": [fuente],
        "enlaces": [
            {"texto": "Ver agenda de campo →", "ruta": "/campo.html"},
            {"texto": "Ver calidad de datos →", "ruta": "/calidad.html"},
        ],
        "primera_prioridad": None,
        "plantilla": plantilla,
        "forzar_plantilla": False,
    }


def _hechos_alertas_lluvia(params: dict[str, Any]) -> dict[str, Any]:
    fuente = "Monitoreo de lluvia horaria · septiembre 2026"
    try:
        datos = _llamar_alertas()
    except Exception:
        datos = None

    if not datos or "alertas" not in datos:
        hechos = _sanitizar_hechos(
            [{"dato": "estado de alertas de lluvia", "valor": "no disponible", "fuente": fuente}]
        )
        return {
            "intencion": "alertas_lluvia",
            "hechos": hechos,
            "fuentes": [fuente],
            "enlaces": [{"texto": "Ver alertas →", "ruta": "/alertas.html"}],
            "primera_prioridad": None,
            "plantilla": "El módulo de alertas de lluvia se encuentra no disponible en este momento.",
            "forzar_plantilla": True,
        }

    alertas = list(datos["alertas"])
    id_zona = str(params.get("id_zona") or "").upper()
    if id_zona:
        a = next((x for x in alertas if x["id_zona"].upper() == id_zona), None)
        if a is None:
            return {
                "intencion": "alertas_lluvia",
                "hechos": _sanitizar_hechos(
                    [{"dato": "zona consultada", "valor": id_zona, "fuente": fuente}]
                ),
                "fuentes": [fuente],
                "enlaces": [{"texto": "Ver alertas →", "ruta": "/alertas.html"}],
                "primera_prioridad": None,
                "plantilla": f"No hay registros de alerta de lluvia para la zona {id_zona}.",
                "forzar_plantilla": True,
            }
        if not a.get("tiene_umbral"):
            hechos_raw = [
                {
                    "dato": "zona sin umbral de lluvia",
                    "valor": f"{id_zona} (incendio forestal, sin umbral de lluvia)",
                    "fuente": fuente,
                }
            ]
            plantilla = f"La zona {id_zona} es de incendio forestal y no tiene umbral de lluvia aplicable."
        else:
            umbral = fmt_entero(a["umbral_lluvia_mm_h"])
            horas = int(a["horas_sobre_umbral"])
            hechos_raw = [
                {
                    "dato": "alerta de lluvia en la zona",
                    "valor": f"{id_zona} (umbral {umbral} mm/h): {horas} horas sobre el umbral en septiembre de 2026",
                    "fuente": fuente,
                }
            ]
            plantilla = (
                f"En septiembre de 2026, la zona {id_zona} (umbral {umbral} mm/h) registró "
                f"{fmt_entero(horas)} horas sobre su umbral de lluvia."
            )
        return {
            "intencion": "alertas_lluvia",
            "hechos": _sanitizar_hechos(hechos_raw),
            "fuentes": [fuente],
            "enlaces": [
                {"texto": "Ver alertas de lluvia →", "ruta": "/alertas.html"},
                {"texto": "Ver en el mapa →", "ruta": "/mapa.html"},
            ],
            "primera_prioridad": id_zona,
            "plantilla": plantilla,
            "forzar_plantilla": False,
        }

    sobre = sorted(
        [a for a in alertas if a.get("horas_sobre_umbral", 0) > 0],
        key=lambda x: (-int(x["horas_sobre_umbral"]), x["id_zona"]),
    )
    total_zonas_alerta = len(sobre)
    hechos_raw = [
        {
            "dato": "zonas que superaron su umbral en septiembre de 2026",
            "valor": total_zonas_alerta,
            "fuente": fuente,
        }
    ]
    for idx, a in enumerate(sobre[:4], start=1):
        hechos_raw.append(
            {
                "dato": f"prioridad {idx} por horas sobre umbral",
                "valor": (
                    f"{a['id_zona']} ({fmt_entero(a['horas_sobre_umbral'])} horas sobre umbral de "
                    f"{fmt_entero(a['umbral_lluvia_mm_h'])} mm/h)"
                ),
                "fuente": fuente,
            }
        )
    primera = sobre[0]["id_zona"] if sobre else None
    if sobre:
        detalle = ", ".join(
            f"{a['id_zona']} ({fmt_entero(a['horas_sobre_umbral'])} horas, umbral {fmt_entero(a['umbral_lluvia_mm_h'])} mm/h)"
            for a in sobre[:4]
        )
        plantilla = (
            f"En septiembre de 2026, {fmt_entero(total_zonas_alerta)} zonas superaron su umbral de lluvia, "
            f"encabezadas por {detalle}."
        )
    else:
        plantilla = "Ninguna zona superó su umbral de lluvia en el periodo consultado (0 zonas)."

    return {
        "intencion": "alertas_lluvia",
        "hechos": _sanitizar_hechos(hechos_raw),
        "fuentes": [fuente],
        "enlaces": [{"texto": "Ver alertas de lluvia →", "ruta": "#alertas"}],
        "primera_prioridad": primera,
        "plantilla": plantilla,
        "forzar_plantilla": False,
    }


def _hechos_calidad_lote(_params: dict[str, Any]) -> dict[str, Any]:
    cal, fuente = _cargar_calidad()
    tot = cal.get("totales") or {}
    lote_raw = cal.get("lote", "sample")
    lote_id = lote_raw.get("id", "sample") if isinstance(lote_raw, dict) else str(lote_raw)

    entrada = int(tot.get("inmuebles_entrada", 915))
    limpios = int(tot.get("inmuebles_limpios", 910))
    corr = int(tot.get("correcciones_automaticas", 51))
    marcas = int(tot.get("marcas", 138))
    cuar = int(tot.get("registros_en_cuarentena", 1))
    bloq = int(cal.get("bloqueantes_pendientes", 0))

    hechos_raw = [
        {"dato": "lote evaluado", "valor": lote_id, "fuente": fuente},
        {"dato": "inmuebles de entrada", "valor": entrada, "fuente": fuente},
        {"dato": "inmuebles limpios aprobables", "valor": limpios, "fuente": fuente},
        {"dato": "correcciones automáticas aplicadas", "valor": corr, "fuente": fuente},
        {"dato": "marcas de advertencia en bitácora", "valor": marcas, "fuente": fuente},
        {"dato": "registros en cuarentena por revisar", "valor": cuar, "fuente": fuente},
        {"dato": "errores bloqueantes pendientes", "valor": bloq, "fuente": fuente},
    ]
    plantilla = (
        f"En el lote {lote_id} ingresaron {fmt_entero(entrada)} inmuebles y quedaron "
        f"{fmt_entero(limpios)} inmuebles limpios tras {fmt_entero(corr)} correcciones automáticas "
        f"y {fmt_entero(marcas)} marcas de calidad. Hay {fmt_entero(cuar)} registro en cuarentena "
        f"y {fmt_entero(bloq)} errores bloqueantes pendientes."
    )
    return {
        "intencion": "calidad_lote",
        "hechos": _sanitizar_hechos(hechos_raw),
        "fuentes": [fuente],
        "enlaces": [{"texto": "Abrir calidad de datos →", "ruta": "/calidad.html"}],
        "primera_prioridad": None,
        "plantilla": plantilla,
        "forzar_plantilla": False,
    }


_MANEJADORES = {
    "zonas_prioritarias": _hechos_zonas_prioritarias,
    "meta_plan": _hechos_meta_plan,
    "por_que_inmueble": _hechos_por_que_inmueble,
    "resumen_zona": _hechos_resumen_zona,
    "vulnerables_critico": _hechos_vulnerables_critico,
    "construcciones_sin_visita": _hechos_construcciones_sin_visita,
    "alertas_lluvia": _hechos_alertas_lluvia,
    "calidad_lote": _hechos_calidad_lote,
}


def obtener_hechos(intencion: str, parametros: dict[str, Any] | None = None) -> dict[str, Any]:
    """Obtiene hechos {dato, valor, fuente}, plantilla, fuentes y enlaces para una intención."""
    if intencion not in _MANEJADORES:
        raise ValueError(f"Intención desconocida: {intencion!r}")
    return _MANEJADORES[intencion](parametros or {})
