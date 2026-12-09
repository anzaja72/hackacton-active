"""Enrutador determinista por reglas (sin IA) hacia las 8 intenciones del asistente.

Intenciones soportadas:
1. zonas_prioritarias (filtros opcionales: localidad, tipo_amenaza, medida)
2. meta_plan (efecto completo y mitad)
3. por_que_inmueble (id_inmueble INM-#####)
4. resumen_zona (id_zona Z[IDF]-##)
5. vulnerables_critico
6. construcciones_sin_visita
7. alertas_lluvia (filtro opcional: id_zona)
8. calidad_lote
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any

INTENCIONES = (
    "zonas_prioritarias",
    "meta_plan",
    "por_que_inmueble",
    "resumen_zona",
    "vulnerables_critico",
    "construcciones_sin_visita",
    "alertas_lluvia",
    "calidad_lote",
)

EJEMPLOS_GUIA = (
    "¿Qué zona atiendo primero en inundación?",
    "¿Cuántos inmuebles críticos bajan de nivel si se ejecuta el plan?",
    "¿Por qué INM-00473 es crítico?",
)

MENSAJE_GUIA = (
    "Todavía no sé responder eso. Pruebe con: "
    + " · ".join(f"«{e}»" for e in EJEMPLOS_GUIA)
    + "."
)

_RE_INMUEBLE = re.compile(r"\bINM-\d{3,5}\b", re.IGNORECASE)
_RE_ZONA = re.compile(r"\bZ[IDF]-\d{2}\b", re.IGNORECASE)

_LOCALIDADES = {
    "suroccidente": "Localidad Suroccidente",
    "suroriente": "Localidad Suroriente",
    "norte": "Localidad Norte",
    "centro": "Localidad Centro",
    "occidente": "Localidad Occidente",
}


def normalizar_texto(texto: str) -> str:
    """Pasa a minúsculas y quita tildes para comparación por reglas."""
    nfkd = unicodedata.normalize("NFKD", texto or "")
    sin_tildes = "".join(c for c in nfkd if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", sin_tildes.casefold()).strip()


def _detectar_localidad(t: str) -> str | None:
    # Evaluar primero nombres compuestos ('suroccidente', 'suroriente') antes que 'occidente'
    for clave in ("suroccidente", "suroriente", "norte", "centro", "occidente"):
        if re.search(rf"\b{clave}\b", t):
            return _LOCALIDADES[clave]
    return None


def _detectar_tipo_amenaza(t: str) -> str | None:
    if any(p in t for p in ("inundaci", "desbordamiento", "cauce", "arroyo", "ribera")):
        return "inundacion"
    if re.search(r"\brio\b", t):
        return "inundacion"
    if any(p in t for p in ("deslizamiento", "ladera", "remocion", "talud")):
        return "deslizamiento"
    if any(p in t for p in ("incendio", "forestal", "quema", "cortafuego")):
        return "incendio_forestal"
    return None


def _detectar_medida(t: str) -> str | None:
    if "mitig" in t:
        return "mitigar"
    if "reubic" in t:
        return "reubicar"
    if "vigil" in t or "controlar ocupacion" in t:
        return "vigilar_controlar_ocupacion"
    if "comunic" in t:
        return "comunicar"
    return None


def _tiene_alguno(t: str, terminos: tuple[str, ...]) -> bool:
    return any(re.search(rf"\b{re.escape(term)}", t) is not None for term in terminos)


def enrutar(pregunta: str) -> tuple[str | None, dict[str, Any]]:
    """Clasifica una pregunta en una de las 8 intenciones sin usar IA.

    Devuelve (intencion, parametros). Si ninguna regla coincide, devuelve (None, {}).
    """
    if not pregunta or not pregunta.strip():
        return None, {}

    t = normalizar_texto(pregunta)

    # 1. Explicación de un inmueble específico (INM-#####)
    m_inm = _RE_INMUEBLE.search(pregunta)
    if m_inm:
        id_raw = m_inm.group(0).upper()
        pref, num = id_raw.split("-", 1)
        return "por_que_inmueble", {"id_inmueble": f"{pref}-{int(num):05d}"}

    m_zona = _RE_ZONA.search(pregunta)
    id_zona = m_zona.group(0).upper() if m_zona else None

    # 2. Alertas de lluvia (incluso si menciona una zona específica como ZI-06)
    claves_lluvia = (
        "lluvia",
        "lluvias",
        "precipitaci",
        "umbral",
        "mm/h",
        "estacion",
        "estaciones",
        "horas sobre",
        "alerta de lluvia",
        "alertas de lluvia",
        "septiembre",
    )
    if _tiene_alguno(t, claves_lluvia) or (
        ("alerta" in t or "alertas" in t) and not _tiene_alguno(t, ("calidad", "cuarentena"))
    ):
        params: dict[str, Any] = {}
        if id_zona:
            params["id_zona"] = id_zona
        return "alertas_lluvia", params

    # 3. Resumen de una zona específica (Z[IDF]-##)
    if id_zona:
        return "resumen_zona", {"id_zona": id_zona}

    # 4. Calidad de datos del lote
    claves_calidad = (
        "calidad",
        "cuarentena",
        "duplicad",
        "bitacora",
        "limpieza",
        "lote",
        "correcciones automaticas",
        "coordenadas invertidas",
        "bloqueante",
        "datos sucios",
        "errores de datos",
        "registros limpios",
        "inmuebles limpios",
    )
    if _tiene_alguno(t, claves_calidad):
        return "calidad_lote", {}

    # 5. Construcciones nuevas 2026 sin visita vigente
    claves_visita = (
        "construccion",
        "sin visita",
        "nunca visitad",
        "visita vigente",
        "visitas pendientes",
        "pendientes de visita",
        "sin visitar",
        "nuevas de 2026",
        "construidas en 2026",
    )
    if _tiene_alguno(t, claves_visita) or ("2026" in t and "visita" in t):
        return "construcciones_sin_visita", {}

    # 6. Meta e impacto global del plan (rango efecto mitad – completo)
    claves_meta = (
        "meta",
        "bajan de nivel",
        "baja el riesgo",
        "cuanto baja",
        "salen de critico",
        "salen de riesgo critico",
        "si se ejecuta el plan",
        "si ejecuto el plan",
        "ejecutar el plan",
        "efecto completo",
        "mitad del efecto",
        "efecto del plan",
        "impacto del plan",
    )
    if _tiene_alguno(t, claves_meta):
        efecto = "rango"
        if "mitad" in t and "completo" not in t:
            efecto = "mitad"
        elif "completo" in t and "mitad" not in t:
            efecto = "completo"
        return "meta_plan", {"efecto": efecto}

    # 7. Población vulnerable en riesgo crítico
    claves_vulnerables = (
        "vulnerable",
        "menores de 5",
        "menores",
        "ninos",
        "adultos mayores",
        "tercera edad",
        "discapacidad",
        "personas con discapacidad",
        "poblacion en riesgo critico",
        "personas en riesgo critico",
        "personas en critico",
    )
    if _tiene_alguno(t, claves_vulnerables):
        return "vulnerables_critico", {}

    # 8. Zonas prioritarias (con filtros opcionales)
    localidad = _detectar_localidad(t)
    tipo_amenaza = _detectar_tipo_amenaza(t)
    medida = _detectar_medida(t)
    claves_prioridad = (
        "primero",
        "prioridad",
        "prioritari",
        "atiendo",
        "atender",
        "intervenir",
        "empezar",
        "comenzar",
        "que zona",
        "cuales zonas",
        "que hago",
        "donde actuar",
        "orden de atencion",
        "principales zonas",
        "top zonas",
    )
    if _tiene_alguno(t, claves_prioridad) or (
        ("zona" in t or "zonas" in t) and any((localidad, tipo_amenaza, medida))
    ):
        filtros: dict[str, Any] = {}
        if localidad:
            filtros["localidad"] = localidad
        if tipo_amenaza:
            filtros["tipo_amenaza"] = tipo_amenaza
        if medida:
            filtros["medida"] = medida
        return "zonas_prioritarias", filtros

    return None, {}
