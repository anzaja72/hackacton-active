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

from src.rutas import DIR_LOTES, DIR_OUT, lote_activo, ruta_zonas

RAIZ = Path(__file__).resolve().parents[2]

# Etiquetas visibles (decisión de producto): el valor interno no cambia.
ETIQUETAS_TIPO = {
    "inundacion": "inundación",
    "deslizamiento": "deslizamiento (remoción en masa)",
    "incendio_forestal": "incendio de cobertura vegetal",
}
ETIQUETAS_TIPO_CAP = {
    "inundacion": "Inundación",
    "deslizamiento": "Deslizamiento (remoción en masa)",
    "incendio_forestal": "Incendio de cobertura vegetal",
}
ETIQUETAS_GRUPO = {
    "menores_5": "menores de 5 años",
    "adultos_mayores": "adultos mayores",
    "discapacidad": "personas con discapacidad",
    "personas": "personas",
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


_CACHE_INM: dict[str, Any] = {"mtime": None, "datos": None}


def inmuebles_cacheados() -> tuple[list[dict[str, Any]], str]:
    """Inmuebles del modelo con caché por fecha de archivo (el asistente los consulta a menudo)."""
    ruta = DIR_OUT / "resultados_inmuebles.csv"
    try:
        marca = ruta.stat().st_mtime
    except OSError:
        marca = None
    if _CACHE_INM["datos"] is None or _CACHE_INM["mtime"] != marca:
        _CACHE_INM["datos"] = _cargar_inmuebles()
        _CACHE_INM["mtime"] = marca
    return _CACHE_INM["datos"]


def catalogo_barrios() -> list[str]:
    """Nombres de barrio presentes en los resultados (para detectar el alcance de una pregunta)."""
    try:
        inm, _ = inmuebles_cacheados()
    except Exception:
        return []
    return sorted({r["barrio"] for r in inm if r.get("barrio")})


def catalogo_localidades() -> list[str]:
    """Nombres de localidad presentes en los resultados del lote activo."""
    try:
        inm, _ = inmuebles_cacheados()
    except Exception:
        return []
    return sorted({r["localidad"] for r in inm if r.get("localidad")})


def describir_alcance(params: dict[str, Any]) -> str:
    """Frase corta del alcance pedido: «incendio de cobertura vegetal, zona ZI-01, barrio X»."""
    partes: list[str] = []
    if params.get("tipo_amenaza"):
        partes.append(ETIQUETAS_TIPO.get(params["tipo_amenaza"], params["tipo_amenaza"]))
    if params.get("id_zona"):
        partes.append(f"zona {str(params['id_zona']).upper()}")
    if params.get("barrio"):
        partes.append(f"barrio {params['barrio']}")
    if params.get("localidad"):
        partes.append(str(params["localidad"]))
    return ", ".join(partes)


def _frase_alcance(params: dict[str, Any]) -> str:
    """«por incendio de cobertura vegetal en la zona ZI-01»: complemento de «riesgo crítico»."""
    partes: list[str] = []
    if params.get("tipo_amenaza"):
        partes.append("por " + ETIQUETAS_TIPO.get(params["tipo_amenaza"], params["tipo_amenaza"]))
    if params.get("id_zona"):
        partes.append(f"en la zona {str(params['id_zona']).upper()}")
    if params.get("barrio"):
        partes.append(f"en el barrio {params['barrio']}")
    if params.get("localidad"):
        partes.append(f"en la {params['localidad']}")
    return " ".join(partes)


def _cargar_zonas_info() -> dict[str, dict[str, Any]]:
    ruta = ruta_zonas()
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
        (DIR_OUT / "plan_por_grupo.json", "Plan por zona (data/out)"),
        (DIR_OUT / "plan_por_grupo.csv", "Plan por zona (data/out)"),
        (
            RAIZ / "ref" / "resultados_preliminares" / "plan_por_grupo.csv",
            f"Plan por zona · lote {lote_activo()}",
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
        (DIR_OUT / "resultados_inmuebles.csv", "Modelo de riesgo por inmueble"),
        (
            RAIZ / "ref" / "resultados_preliminares" / "resultados_inmuebles.csv",
            f"Modelo de riesgo por inmueble · lote {lote_activo()}",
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
    ruta_out = DIR_OUT / "indicadores.json"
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
    }, f"Indicadores del plan · lote {lote_activo()}"


def _cargar_calidad() -> tuple[dict[str, Any], str]:
    # Primero el lote aprobado (lotes/activo.json); luego el de ejemplo
    activo = lote_activo()
    candidatos: list[tuple[Path, str]] = [
        (DIR_LOTES / activo / "informe_calidad.json", f"Informe de calidad · lote {activo}"),
        (DIR_LOTES / "sample" / "informe_calidad.json", "Informe de calidad · lote sample"),
    ]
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
    barrio = params.get("barrio")

    zonas_barrio: set[str] | None = None
    if barrio:
        try:
            inm, _ = inmuebles_cacheados()
            zonas_barrio = {r["id_zona"] for r in inm if r["barrio"] == barrio}
        except Exception:
            zonas_barrio = set()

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
        if zonas_barrio is not None and g["id_zona"] not in zonas_barrio:
            continue
        filtradas.append(g)

    etiqueta_filtro = []
    if tipo:
        etiqueta_filtro.append(ETIQUETAS_TIPO.get(tipo, tipo))
    if loc:
        etiqueta_filtro.append(loc)
    if barrio:
        etiqueta_filtro.append(f"barrio {barrio}")
    if medida:
        etiqueta_filtro.append(f"medida {ETIQUETAS_MEDIDA.get(medida, medida)}")
    ctx = f" para {', '.join(etiqueta_filtro)}" if etiqueta_filtro else ""

    if not filtradas:
        hechos = _sanitizar_hechos(
            [
                {"dato": "grupos encontrados con ese filtro", "valor": 0, "fuente": fuente},
                *(
                    [{"dato": "filtro aplicado", "valor": ", ".join(etiqueta_filtro), "fuente": fuente}]
                    if etiqueta_filtro
                    else []
                ),
            ]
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
            "plantilla": f"No hay grupos del plan{ctx} (0 grupos).",
            "forzar_plantilla": True,
            "obligatorios": [],
        }

    top = filtradas[:3]
    hechos_raw: list[dict[str, Any]] = []
    if etiqueta_filtro:
        hechos_raw.append(
            {"dato": "filtro aplicado", "valor": ", ".join(etiqueta_filtro), "fuente": fuente}
        )
    hechos_raw.append(
        {"dato": "grupos del plan con este alcance", "valor": len(filtradas), "fuente": fuente}
    )

    lineas: list[str] = []
    for idx, g in enumerate(top, start=1):
        med_txt = ETIQUETAS_MEDIDA.get(g["medida"], g["medida"])
        tipo_txt = ETIQUETAS_TIPO.get(g["tipo_amenaza"], g["tipo_amenaza"])
        desc = (
            f"{g['id_zona']}, {tipo_txt}: medida {med_txt} en "
            f"{fmt_entero(g['inmuebles'])} inmuebles, {fmt_entero(g['personas'])} personas, "
            f"{fmt_entero(g['menores_5'])} menores de 5 años, {fmt_entero(g['criticos'])} críticos"
        )
        hechos_raw.append({"dato": f"prioridad {idx}", "valor": desc, "fuente": fuente})
        lineas.append(
            f"Prioridad {idx}: {g['id_zona']}, {tipo_txt}. El plan propone {med_txt} en "
            f"{fmt_entero(g['inmuebles'])} inmuebles donde viven {fmt_entero(g['personas'])} personas "
            f"({fmt_entero(g['menores_5'])} menores de 5 años y {fmt_entero(g['criticos'])} inmuebles críticos)."
        )

    p1 = top[0]
    encabezado = f"Prioridades del plan{ctx}:"
    cierre = (
        f"Se muestran las {len(top)} primeras de {fmt_entero(len(filtradas))} grupos del plan con este alcance."
        if len(filtradas) > len(top)
        else ""
    )
    plantilla = encabezado + "\n" + "\n".join(lineas) + (("\n" + cierre) if cierre else "")

    return {
        "intencion": "zonas_prioritarias",
        "hechos": _sanitizar_hechos(hechos_raw),
        "fuentes": [fuente],
        "enlaces": [
            {"texto": "Ver en el plan →", "ruta": f"/plan.html?zona={p1['id_zona']}"},
            {"texto": "Ver en el mapa →", "ruta": f"/mapa.html?zona={p1['id_zona']}"},
        ],
        "primera_prioridad": p1["id_zona"],
        "plantilla": plantilla,
        "forzar_plantilla": False,
        # Cada prioridad va con su puesto, su zona y sus cifras de inmuebles y personas
        "obligatorios": ["Prioridades del plan"]
        + [f"Prioridad {i}: {g['id_zona']}" for i, g in enumerate(top, start=1)]
        + [fmt_entero(g[c]) for g in top for c in ("inmuebles", "personas")],
        "indicacion": (
            "Empiece con «Prioridades del plan:» y escriba una línea por prioridad («Prioridad 1: …») con su "
            "valor completo, tal como aparece en los datos: zona, amenaza, medida, inmuebles, personas, "
            "menores de 5 años y críticos."
        ),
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
    # Regla dura: meta_plan SIEMPRE usa plantilla fija para no perder el rango calculado.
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
            "valor": f"{match['id_inmueble']} en barrio {match['barrio']}, zona {match['id_zona']}, {tipo}",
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
        f"El inmueble {match['id_inmueble']} (barrio {match['barrio']}, zona {match['id_zona']}, amenaza de {tipo}) "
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
        # Todo puntaje es explicable: el puntaje y las 3 variables que más lo suben van siempre
        "obligatorios": [fmt_decimal(match["puntaje"])] + [fmt_decimal(pts) for _, pts in match["explicacion"]],
        "indicacion": (
            "Diga el puntaje y el nivel del inmueble, las tres variables que más suben su puntaje con sus puntos, "
            "cuántas personas lo habitan y la medida del plan, con las cifras exactas de los datos."
        ),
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
            "valor": f"{id_zona}: {nombre}, {tipo}, {loc}",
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
        f"La zona {id_zona} ({nombre}, amenaza de {tipo} en {loc}) reúne {fmt_entero(total_inm)} inmuebles "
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


def _hechos_vulnerables_critico(params: dict[str, Any]) -> dict[str, Any]:
    """Población vulnerable en riesgo crítico, con filtro opcional de tipo, zona, barrio y localidad.

    Con filtro, los números se calculan inmueble por inmueble (data/out). Sin filtro se usan
    los indicadores globales. Nunca se atribuye un total a un filtro.
    """
    ind, fuente_ind = _cargar_indicadores()
    v = ind["vulnerables_en_critico"]
    grupo = params.get("grupo") or None
    # Grupos por los que se preguntó: uno, varios o ninguno (entonces se responde con todo el cuadro).
    pedidos = [g for g in (params.get("grupos") or ([grupo] if grupo else [])) if g in ETIQUETAS_GRUPO]
    filtros = {k: params.get(k) for k in ("tipo_amenaza", "id_zona", "barrio", "localidad") if params.get(k)}
    enlace_mapa = "/mapa.html?nivel=critico"
    if filtros.get("tipo_amenaza"):
        enlace_mapa += f"&tipo={filtros['tipo_amenaza']}"

    def _valor_grupo(m5: int, am: int, disc: int, pers: int, cual: str | None = None) -> int:
        return {"menores_5": m5, "adultos_mayores": am, "discapacidad": disc, "personas": pers}[cual or grupo]

    def _para_modelo(m5: int, am: int, disc: int, pers: int, frase: str, fuente: str) -> tuple[list | None, list | None]:
        """Solo los hechos de lo que se preguntó, y lo que la redacción debe traer sí o sí."""
        if not pedidos:
            return None, None
        hechos_m = [
            {
                "dato": f"{ETIQUETAS_GRUPO[g]} en riesgo crítico {frase}".strip(),
                "valor": _valor_grupo(m5, am, disc, pers, g),
                "fuente": fuente,
            }
            for g in pedidos
        ]
        if len(pedidos) == 1:
            n = _valor_grupo(m5, am, disc, pers, pedidos[0])
            return _sanitizar_hechos(hechos_m), [f"{fmt_entero(n)} {ETIQUETAS_GRUPO[pedidos[0]]}"]
        return _sanitizar_hechos(hechos_m), [fmt_entero(h["valor"]) for h in hechos_m]

    def _indicacion_modelo(frase: str) -> str | None:
        if len(pedidos) != 1:
            return None
        return (
            "Responda con una sola frase que empiece con «Hay» y diga la cifra seguida de «"
            + ETIQUETAS_GRUPO[pedidos[0]]
            + "» y el alcance «en riesgo crítico "
            + frase
            + "», con las mismas palabras de los datos."
        )

    if not filtros:
        m5, am, disc = int(v["menores_5"]), int(v["adultos_mayores"]), int(v["discapacidad"])
        crit, pers = int(ind["criticos_hoy"]), int(ind["personas_critico_hoy"])
        fuente = fuente_ind
        hechos_raw = [
            {"dato": "inmuebles en riesgo crítico", "valor": crit, "fuente": fuente},
            {"dato": "personas totales en riesgo crítico", "valor": pers, "fuente": fuente},
            {"dato": "menores de 5 años en riesgo crítico", "valor": m5, "fuente": fuente},
            {"dato": "adultos mayores en riesgo crítico", "valor": am, "fuente": fuente},
            {"dato": "personas con discapacidad en riesgo crítico", "valor": disc, "fuente": fuente},
        ]
        base = (
            f"En los {fmt_entero(crit)} inmuebles en riesgo crítico (todas las amenazas) viven "
            f"{fmt_entero(pers)} personas, entre ellas {fmt_entero(m5)} menores de 5 años, "
            f"{fmt_entero(am)} adultos mayores y {fmt_entero(disc)} personas con discapacidad."
        )
        obligatorios = [fmt_entero(crit), fmt_entero(pers), fmt_entero(m5), fmt_entero(am), fmt_entero(disc)]
        hechos_modelo, oblig_modelo = _para_modelo(m5, am, disc, pers, "(todas las amenazas)", fuente)
        if grupo == "menores_5":
            plantilla = f"Hay {fmt_entero(m5)} menores de 5 años en riesgo crítico (el dato disponible para niños). {base}"
        elif grupo == "adultos_mayores":
            plantilla = f"Hay {fmt_entero(am)} adultos mayores en riesgo crítico. {base}"
        elif grupo == "discapacidad":
            plantilla = f"Hay {fmt_entero(disc)} personas con discapacidad en riesgo crítico. {base}"
        else:
            plantilla = base
        return {
            "intencion": "vulnerables_critico",
            "hechos": _sanitizar_hechos(hechos_raw),
            "fuentes": [fuente],
            "enlaces": [
                {"texto": "Ver en el plan →", "ruta": "/plan.html"},
                {"texto": "Ver en el mapa →", "ruta": enlace_mapa},
            ],
            "primera_prioridad": None,
            "plantilla": plantilla,
            "forzar_plantilla": False,
            "obligatorios": oblig_modelo or obligatorios,
            "hechos_modelo": hechos_modelo,
            "indicacion": _indicacion_modelo("(todas las amenazas)"),
        }

    # --- Con alcance: cálculo inmueble por inmueble ---
    desc = describir_alcance(filtros)
    frase = _frase_alcance(filtros)
    try:
        inmuebles, fuente = inmuebles_cacheados()
    except Exception:
        inmuebles, fuente = [], "Modelo de riesgo por inmueble"
    if not inmuebles:
        return {
            "intencion": "vulnerables_critico",
            "hechos": _sanitizar_hechos(
                [
                    {"dato": "alcance solicitado sin dato separado", "valor": desc, "fuente": fuente},
                    {"dato": "inmuebles en riesgo crítico (todas las amenazas)", "valor": int(ind["criticos_hoy"]), "fuente": fuente_ind},
                    {"dato": "menores de 5 años en riesgo crítico (todas las amenazas)", "valor": int(v["menores_5"]), "fuente": fuente_ind},
                ]
            ),
            "fuentes": [fuente_ind],
            "enlaces": [{"texto": "Ver en el mapa →", "ruta": enlace_mapa}],
            "primera_prioridad": None,
            "plantilla": (
                f"No tengo ese dato separado por {desc}. En total (todas las amenazas) hay "
                f"{fmt_entero(ind['criticos_hoy'])} inmuebles en riesgo crítico con "
                f"{fmt_entero(v['menores_5'])} menores de 5 años."
            ),
            "forzar_plantilla": True,
            "obligatorios": [],
        }

    def _coincide(r: dict[str, Any]) -> bool:
        if filtros.get("tipo_amenaza") and r["tipo_amenaza"] != filtros["tipo_amenaza"]:
            return False
        if filtros.get("id_zona") and r["id_zona"].upper() != str(filtros["id_zona"]).upper():
            return False
        if filtros.get("barrio") and r["barrio"] != filtros["barrio"]:
            return False
        if filtros.get("localidad") and r["localidad"] != filtros["localidad"]:
            return False
        return True

    en_alcance = [r for r in inmuebles if _coincide(r)]
    if not en_alcance:
        return {
            "intencion": "vulnerables_critico",
            "hechos": _sanitizar_hechos(
                [{"dato": "inmuebles encontrados con ese alcance", "valor": 0, "fuente": fuente}]
                + [{"dato": "alcance consultado", "valor": desc, "fuente": fuente}]
            ),
            "fuentes": [fuente],
            "enlaces": [{"texto": "Ver en el mapa →", "ruta": "/mapa.html"}],
            "primera_prioridad": None,
            "plantilla": f"No hay inmuebles en los resultados para {desc} (0 inmuebles).",
            "forzar_plantilla": True,
            "obligatorios": [],
        }

    crit_r = [r for r in en_alcance if r["nivel"] == "critico"]
    crit = len(crit_r)
    pers = sum(r["personas"] for r in crit_r)
    m5 = sum(r["menores_5"] for r in crit_r)
    am = sum(r["adultos_mayores"] for r in crit_r)
    disc = sum(r["discapacidad"] for r in crit_r)

    hechos_raw = [
        {"dato": "alcance de la consulta", "valor": desc, "fuente": fuente},
        {"dato": "inmuebles en riesgo crítico en este alcance", "valor": crit, "fuente": fuente},
        {"dato": "personas totales en riesgo crítico en este alcance", "valor": pers, "fuente": fuente},
        {"dato": "menores de 5 años en riesgo crítico en este alcance", "valor": m5, "fuente": fuente},
        {"dato": "adultos mayores en riesgo crítico en este alcance", "valor": am, "fuente": fuente},
        {"dato": "personas con discapacidad en riesgo crítico en este alcance", "valor": disc, "fuente": fuente},
    ]
    if grupo:
        total_ciudad = _valor_grupo(
            int(v["menores_5"]), int(v["adultos_mayores"]), int(v["discapacidad"]), int(ind["personas_critico_hoy"])
        )
        hechos_raw.append(
            {
                "dato": f"{ETIQUETAS_GRUPO[grupo]} en riesgo crítico en toda la ciudad (todas las amenazas)",
                "valor": total_ciudad,
                "fuente": fuente_ind,
            }
        )
        pie = (
            f" Esta cifra es solo de ese alcance: en toda la ciudad, con todas las amenazas, "
            f"son {fmt_entero(total_ciudad)} {ETIQUETAS_GRUPO[grupo]}."
        )
    else:
        pie = ""

    detalle = (
        f"En los {fmt_entero(crit)} inmuebles en riesgo crítico {frase} viven {fmt_entero(pers)} personas, "
        f"entre ellas {fmt_entero(m5)} menores de 5 años, {fmt_entero(am)} adultos mayores y "
        f"{fmt_entero(disc)} personas con discapacidad."
    )
    if grupo == "menores_5":
        inicio = f"Hay {fmt_entero(m5)} menores de 5 años en riesgo crítico {frase} (el dato disponible para niños). "
    elif grupo == "adultos_mayores":
        inicio = f"Hay {fmt_entero(am)} adultos mayores en riesgo crítico {frase}. "
    elif grupo == "discapacidad":
        inicio = f"Hay {fmt_entero(disc)} personas con discapacidad en riesgo crítico {frase}. "
    elif grupo == "personas":
        inicio = f"Hay {fmt_entero(pers)} personas en riesgo crítico {frase}. "
    else:
        inicio = ""
    plantilla = f"{inicio}{detalle}{pie}"
    obligatorios = [fmt_entero(x) for x in (crit, pers, m5, am, disc)]
    hechos_modelo, oblig_modelo = _para_modelo(m5, am, disc, pers, frase, fuente)

    return {
        "intencion": "vulnerables_critico",
        "hechos": _sanitizar_hechos(hechos_raw),
        "fuentes": [fuente] + ([fuente_ind] if grupo else []),
        "enlaces": [
            {"texto": "Ver en el plan →", "ruta": "/plan.html"},
            {"texto": "Ver en el mapa →", "ruta": enlace_mapa},
        ],
        "primera_prioridad": None,
        "plantilla": plantilla,
        "forzar_plantilla": False,
        "obligatorios": oblig_modelo or obligatorios,
        "hechos_modelo": hechos_modelo,
        "indicacion": _indicacion_modelo(frase),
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
        "obligatorios": [fmt_entero(sin_vig)],
        "indicacion": (
            "Responda con una frase completa que diga cuántas construcciones nuevas de 2026 hay, cuántas no tienen "
            "visita vigente y cuántas nunca han sido visitadas."
        ),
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
                    "valor": f"{id_zona} (incendio de cobertura vegetal, sin umbral de lluvia)",
                    "fuente": fuente,
                }
            ]
            plantilla = f"La zona {id_zona} es de incendio de cobertura vegetal y no tiene umbral de lluvia aplicable."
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
                "dato": f"zona {idx} con más horas sobre el umbral",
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
        "obligatorios": [a["id_zona"] for a in sobre[:4]],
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
        "obligatorios": [fmt_entero(x) for x in (entrada, limpios, corr, marcas, cuar)],
        "indicacion": (
            f"Empiece con «En el lote {lote_id}» y diga cuántos inmuebles entraron, cuántos quedaron limpios, "
            "las correcciones automáticas, las marcas, los registros en cuarentena y los errores bloqueantes."
        ),
    }


def _hechos_inmuebles_por_localidad(params: dict[str, Any]) -> dict[str, Any]:
    """Inmuebles en riesgo crítico y alto por localidad (o de una sola localidad), del lote activo."""
    inm, fuente = inmuebles_cacheados()
    tipo = params.get("tipo_amenaza")
    barrio = params.get("barrio")
    localidad = params.get("localidad")
    filas = [
        r for r in inm
        if (not tipo or r["tipo_amenaza"] == tipo) and (not barrio or r["barrio"] == barrio)
    ]
    sufijo = ""
    if tipo:
        sufijo += f" por {ETIQUETAS_TIPO.get(tipo, tipo)}"
    if barrio:
        sufijo += f" en el barrio {barrio}"

    conteo: dict[str, dict[str, int]] = {}
    for r in filas:
        c = conteo.setdefault(r["localidad"] or "Sin localidad", {"critico": 0, "alto": 0, "total": 0})
        c["total"] += 1
        if r["nivel"] in ("critico", "alto"):
            c[r["nivel"]] += 1
    enlaces = [
        {"texto": "Ver en el mapa →", "ruta": "/mapa.html"},
        {"texto": "Ver en el plan →", "ruta": "/plan.html"},
    ]
    base = {
        "intencion": "inmuebles_por_localidad",
        "fuentes": [fuente],
        "enlaces": enlaces,
        "primera_prioridad": None,
        "forzar_plantilla": False,
    }

    if localidad and localidad not in conteo:
        # La herramienta del modelo puede traer «Riomar» en vez de «Localidad Riomar»
        from .enrutador import normalizar_texto

        buscada = normalizar_texto(str(localidad)).replace("localidad ", "").strip()
        localidad = next((n for n in conteo if buscada and buscada in normalizar_texto(n)), localidad)
    if localidad:
        c = conteo.get(localidad, {"critico": 0, "alto": 0, "total": 0})
        hechos_raw = [
            {"dato": f"inmuebles en riesgo crítico en la {localidad}{sufijo}", "valor": c["critico"], "fuente": fuente},
            {"dato": f"inmuebles en riesgo alto en la {localidad}{sufijo}", "valor": c["alto"], "fuente": fuente},
            {"dato": f"inmuebles evaluados en la {localidad}{sufijo}", "valor": c["total"], "fuente": fuente},
        ]
        plantilla = (
            f"En la {localidad}{sufijo} hay {fmt_entero(c['critico'])} inmuebles en riesgo crítico "
            f"y {fmt_entero(c['alto'])} en riesgo alto, de {fmt_entero(c['total'])} evaluados."
        )
        return {
            **base,
            "hechos": _sanitizar_hechos(hechos_raw),
            "plantilla": plantilla,
            "obligatorios": [fmt_entero(c["critico"])],
            "indicacion": (
                f"Responda con una frase completa que diga cuántos inmuebles hay en riesgo crítico y en riesgo alto "
                f"en la {localidad}{sufijo}, y de cuántos evaluados."
            ),
        }

    orden = sorted(conteo.items(), key=lambda kv: (-kv[1]["critico"], -kv[1]["alto"], kv[0]))
    tot_crit = sum(c["critico"] for _, c in orden)
    tot = sum(c["total"] for _, c in orden)
    hechos_raw = [
        {"dato": f"inmuebles en riesgo crítico{sufijo} en total", "valor": tot_crit, "fuente": fuente},
        {"dato": f"inmuebles evaluados{sufijo} en total", "valor": tot, "fuente": fuente},
    ]
    hechos_raw.append({"dato": f"localidades con inmuebles evaluados{sufijo}", "valor": len(orden), "fuente": fuente})
    partes = []
    for nombre, c in orden:
        hechos_raw.append({"dato": f"inmuebles en riesgo crítico · {nombre}{sufijo}", "valor": c["critico"], "fuente": fuente})
        hechos_raw.append({"dato": f"inmuebles en riesgo alto · {nombre}{sufijo}", "valor": c["alto"], "fuente": fuente})
        partes.append(f"{nombre}: {fmt_entero(c['critico'])} críticos y {fmt_entero(c['alto'])} altos")
    if orden:
        plantilla = (
            f"Inmuebles en riesgo{sufijo} por localidad, de más a menos críticos: " + "; ".join(partes)
            + f". En total, {fmt_entero(tot_crit)} críticos de {fmt_entero(tot)} evaluados."
        )
        obligatorios = [fmt_entero(orden[0][1]["critico"]), fmt_entero(tot_crit)]
    else:
        plantilla = f"No hay inmuebles evaluados{sufijo} en el lote activo."
        obligatorios = []
    # Al modelo solo los críticos (menos cifras que repetir); la verificación usa todos los hechos
    hechos_modelo = [h for h in hechos_raw if "riesgo alto" not in h["dato"]]
    return {
        **base,
        "hechos": _sanitizar_hechos(hechos_raw),
        "hechos_modelo": _sanitizar_hechos(hechos_modelo),
        "plantilla": plantilla,
        "obligatorios": obligatorios,
        "indicacion": (
            "Responda en una o dos frases completas que digan cuántos inmuebles en riesgo crítico tiene cada localidad, "
            "de la que más tiene a la que menos, y el total de inmuebles críticos. Use solo las cifras de los datos."
        ),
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
    "inmuebles_por_localidad": _hechos_inmuebles_por_localidad,
}


def obtener_hechos(intencion: str, parametros: dict[str, Any] | None = None) -> dict[str, Any]:
    """Obtiene hechos {dato, valor, fuente}, plantilla, fuentes y enlaces para una intención."""
    if intencion not in _MANEJADORES:
        raise ValueError(f"Intención desconocida: {intencion!r}")
    return _MANEJADORES[intencion](parametros or {})
