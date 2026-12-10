"""Enrutador determinista por reglas (sin IA) hacia las 9 intenciones del asistente.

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
    "inmuebles_por_localidad",
)

EJEMPLOS_GUIA = (
    "¿Cuáles son las zonas prioritarias en inundación?",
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


def _claves_localidad(nombre: str) -> list[str]:
    """«Localidad Norte-Centro Histórico» -> ["norte centro historico", "norte"] (lo que alguien escribiría)."""
    base = re.sub(r"^localidad\s+", "", normalizar_texto(nombre))
    claves = [re.sub(r"[-_/]+", " ", base).strip()]
    if "-" in base:
        claves.append(base.split("-")[0].strip())
    return [c for c in claves if c]


def _detectar_localidad(t: str) -> str | None:
    """Localidad nombrada en la pregunta, según las localidades del lote activo (o las del ejemplo)."""
    try:
        from .hechos import catalogo_localidades

        nombres = catalogo_localidades()
    except Exception:
        nombres = []
    if not nombres:
        nombres = list(_LOCALIDADES.values())
    # Primero las claves más largas: «suroccidente» antes que «occidente», «norte centro historico» antes que «norte»
    candidatos = sorted(((c, n) for n in nombres for c in _claves_localidad(n)), key=lambda x: -len(x[0]))
    for clave, nombre in candidatos:
        if re.search(rf"\b{re.escape(clave)}\b", t):
            return nombre
    return None


def _detectar_tipo_amenaza(t: str) -> str | None:
    if any(p in t for p in ("inundaci", "desbordamiento", "cauce", "arroyo", "ribera")):
        return "inundacion"
    if re.search(r"\brio\b", t):
        return "inundacion"
    if any(p in t for p in ("deslizamiento", "movimiento en masa", "ladera", "remocion", "talud")):
        return "deslizamiento"
    if any(p in t for p in ("incendio", "forestal", "cobertura vegetal", "quema", "cortafuego")):
        return "incendio_forestal"
    return None


def _detectar_barrio(t: str) -> tuple[str | None, str]:
    """Busca un barrio del catálogo en la pregunta normalizada. Devuelve (barrio, texto sin el barrio)."""
    try:
        from .hechos import catalogo_barrios

        barrios = catalogo_barrios()
    except Exception:
        return None, t
    mejor: str | None = None
    for b in barrios:
        nb = normalizar_texto(b)
        if len(nb) >= 4 and re.search(rf"\b{re.escape(nb)}\b", t):
            if mejor is None or len(nb) > len(normalizar_texto(mejor)):
                mejor = b
    if mejor is None:
        return None, t
    return mejor, re.sub(rf"\b{re.escape(normalizar_texto(mejor))}\b", " ", t)


def _detectar_grupos(t: str) -> list[str]:
    """Grupos vulnerables que nombra la pregunta, en orden fijo (puede ser más de uno)."""
    grupos: list[str] = []
    if _tiene_alguno(t, ("nino", "nina", "ninez", "menores", "infante", "bebe", "primera infancia")):
        grupos.append("menores_5")
    if _tiene_alguno(t, ("adultos mayores", "adulto mayor", "tercera edad", "abuelo", "ancian")):
        grupos.append("adultos_mayores")
    if _tiene_alguno(t, ("discapacidad", "discapacitad")):
        grupos.append("discapacidad")
    return grupos


def _detectar_grupo(t: str) -> str | None:
    """Grupo poblacional único por el que se pregunta (None si pide todos o nombra varios)."""
    grupos = _detectar_grupos(t)
    if len(grupos) == 1:
        return grupos[0]
    if grupos:
        return None
    if re.search(r"\bpersonas\b|\bhabitantes\b|\bgente\b|\bfamilias\b", t):
        return "personas"
    return None


def _parametros_vulnerables(pregunta: str, t: str) -> dict[str, Any]:
    """Alcance y grupo(s) de una pregunta sobre población vulnerable."""
    params: dict[str, Any] = {**detectar_alcance(pregunta), "grupo": _detectar_grupo(t)}
    grupos = _detectar_grupos(t)
    if len(grupos) > 1:
        params["grupos"] = grupos
    return params


def detectar_alcance(pregunta: str) -> dict[str, Any]:
    """Filtros que menciona la pregunta: tipo_amenaza, id_zona, barrio y localidad (solo los presentes)."""
    t = normalizar_texto(pregunta)
    alcance: dict[str, Any] = {}
    tipo = _detectar_tipo_amenaza(t)
    if tipo:
        alcance["tipo_amenaza"] = tipo
    m_zona = _RE_ZONA.search(pregunta or "")
    if m_zona:
        alcance["id_zona"] = m_zona.group(0).upper()
    barrio, t_sin_barrio = _detectar_barrio(t)
    if barrio:
        alcance["barrio"] = barrio
    loc = _detectar_localidad(t_sin_barrio)
    if loc:
        alcance["localidad"] = loc
    return alcance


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


CLAVES_VULNERABLES = (
    "vulnerable",
    "menores de 5",
    "menores",
    "ninos",
    "ninas",
    "ninez",
    "infante",
    "bebes",
    "adultos mayores",
    "adulto mayor",
    "tercera edad",
    "abuelos",
    "discapacidad",
    "personas con discapacidad",
    "poblacion en riesgo critico",
    "personas en riesgo critico",
    "personas en critico",
)


def _tiene_alguno(t: str, terminos: tuple[str, ...]) -> bool:
    return any(re.search(rf"\b{re.escape(term)}", t) is not None for term in terminos)


def enrutar(pregunta: str) -> tuple[str | None, dict[str, Any]]:
    """Clasifica una pregunta en una de las 9 intenciones sin usar IA.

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

    # 2b. Población vulnerable de una zona específica (antes que el resumen general de zona)
    if id_zona and _tiene_alguno(t, CLAVES_VULNERABLES):
        return "vulnerables_critico", _parametros_vulnerables(pregunta, t)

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

    # 6b. Inmuebles por localidad («inmuebles por localidad en riesgo», «¿cuántos inmuebles críticos hay en Riomar?»)
    habla_de_inmuebles = _tiene_alguno(t, ("inmueble", "vivienda", "casa", "predio", "construcciones"))
    pide_prioridad = _tiene_alguno(
        t, ("primero", "prioridad", "prioritari", "atiendo", "atender", "intervenir", "empezar", "orden de atencion")
    )
    _, t_sin_barrio_loc = _detectar_barrio(t)
    por_localidad = _tiene_alguno(t, ("localidad", "localidades"))
    localidad_nombrada = _detectar_localidad(t_sin_barrio_loc)
    if (
        not pide_prioridad
        and not _tiene_alguno(t, CLAVES_VULNERABLES)
        and (habla_de_inmuebles or (por_localidad and _tiene_alguno(t, ("riesgo", "critico", "cuantos", "cuantas"))))
        and (por_localidad or localidad_nombrada)
    ):
        params_loc = {k: v for k, v in detectar_alcance(pregunta).items() if k in ("localidad", "tipo_amenaza", "barrio")}
        return "inmuebles_por_localidad", params_loc

    # 7. Población vulnerable en riesgo crítico
    if _tiene_alguno(t, CLAVES_VULNERABLES) or (
        "critico" in t and re.search(r"\b(personas|habitantes|gente|familias)\b", t)
    ):
        return "vulnerables_critico", _parametros_vulnerables(pregunta, t)

    # 8. Zonas prioritarias (con filtros opcionales)
    barrio, t_sin_barrio = _detectar_barrio(t)
    localidad = _detectar_localidad(t_sin_barrio)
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
        ("zona" in t or "zonas" in t) and any((localidad, tipo_amenaza, medida, barrio))
    ):
        filtros: dict[str, Any] = {}
        if localidad:
            filtros["localidad"] = localidad
        if tipo_amenaza:
            filtros["tipo_amenaza"] = tipo_amenaza
        if medida:
            filtros["medida"] = medida
        if barrio:
            filtros["barrio"] = barrio
        return "zonas_prioritarias", filtros

    return None, {}
