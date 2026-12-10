"""Verificador determinista de cifras, códigos y orden de prioridad, y flujo completo P7.

Garantiza que ninguna respuesta de IA muestre números o códigos fuera de sus hechos,
ni altere el primer elemento prioritario. Reintenta 1 vez; si falla, responde con
plantilla fija verificada. Nunca guarda el texto de la pregunta en registros.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import time
from pathlib import Path
from typing import Any

from .enrutador import MENSAJE_GUIA, detectar_alcance, enrutar, normalizar_texto
from .hechos import catalogo_barrios, catalogo_localidades, describir_alcance, obtener_hechos
from .motor import (
    ErrorMotorIA,
    cargar_config,
    modo_redaccion_actual,
    orquestar,
    redactar,
)

RAIZ = Path(__file__).resolve().parents[2]
RUTA_LOG = RAIZ / "logs" / "ia_local.log"

CODIGO_ENTIDAD = re.compile(r"\b(?:Z[IDF]|INM|EVT|HOG|EST)-\d+\b")
CODIGO_ZONA = re.compile(r"\bZ[IDF]-\d+\b")
_CODIGOS_EXCLUIR_NUM = re.compile(r"\b(?:(?:Z[IDF]|INM|EVT|HOG|EST)-\d+|Q\d{2}|R[1-5])\b")


def numeros(texto: str) -> set[float]:
    """Extrae números en formato es-CO o decimal, excluyendo códigos como ZI-01 o INM-00473."""
    limpio = _CODIGOS_EXCLUIR_NUM.sub(" ", texto or "")
    out: set[float] = set()
    for n in re.findall(r"\d[\d.]*(?:,\d+)?", limpio):
        n = n.rstrip(".")
        if not n:
            continue
        if "," in n:
            normal = n.replace(".", "").replace(",", ".")
        elif re.fullmatch(r"\d{1,3}(?:\.\d{3})+", n):
            normal = n.replace(".", "")
        else:
            normal = n
        try:
            out.add(round(float(normal), 4))
        except ValueError:
            continue
    return out


def formatear_es_co(texto: str) -> str:
    """Convierte decimales con punto (88.7 -> 88,7) y miles (1220 -> 1.220) respetando códigos y años."""
    if not texto:
        return ""
    protegidos: list[str] = []

    def _guardar(m: re.Match[str]) -> str:
        protegidos.append(m.group(0))
        return f"@@COD_{len(protegidos) - 1}@@"

    tmp = _CODIGOS_EXCLUIR_NUM.sub(_guardar, texto)

    # Decimales con punto (1 o 2 dígitos tras el punto, no grupos de 3 de miles)
    tmp = re.sub(r"\b(\d+)\.(\d{1,2})\b(?!\.\d)", r"\1,\2", tmp)

    # Enteros >= 1000 sin puntos (excluyendo años 1990-2035 y partes decimales tras coma)
    def _miles(m: re.Match[str]) -> str:
        s = m.group(0)
        val = int(s)
        if 1990 <= val <= 2035:
            return s
        return f"{val:,}".replace(",", ".")

    tmp = re.sub(r"(?<![,\.\d])\b\d{4,9}\b(?![,\.\d])", _miles, tmp)

    for idx, original in enumerate(protegidos):
        tmp = tmp.replace(f"@@COD_{idx}@@", original)
    return tmp


def _numeros_permitidos(hechos: list[dict[str, Any]]) -> set[float]:
    permitidos: set[float] = set()
    for h in hechos:
        permitidos.update(numeros(str(h.get("dato", ""))))
        val = h.get("valor")
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            permitidos.add(round(float(val), 4))
        elif isinstance(val, str):
            permitidos.update(numeros(val))
    return permitidos


def _codigos_permitidos(hechos: list[dict[str, Any]]) -> set[str]:
    cods: set[str] = set()
    for h in hechos:
        cods.update(CODIGO_ENTIDAD.findall(str(h.get("dato", ""))))
        cods.update(CODIGO_ENTIDAD.findall(str(h.get("valor", ""))))
    return cods


_LOCALIDADES_NOMBRE = (
    "Localidad Suroccidente",
    "Localidad Suroriente",
    "Localidad Norte",
    "Localidad Centro",
    "Localidad Occidente",
)

# Intenciones en las que el tipo de amenaza, la zona, el barrio o la localidad de la pregunta
# cambian la cifra. En las demás (p. ej. alertas de lluvia) el filtro no aplica al dato.
INTENCIONES_CON_ALCANCE = {
    "zonas_prioritarias", "vulnerables_critico", "meta_plan", "construcciones_sin_visita", "inmuebles_por_localidad",
}

_PRIMERA_PERSONA = re.compile(
    r"\b(?:atiendo|atenderé|recomiendo|sugiero|puedo|tengo|encontré|\byo\b|mi análisis)\b", re.IGNORECASE
)


def _tipos_en_texto(texto: str) -> set[str]:
    t = normalizar_texto(texto)
    tipos: set[str] = set()
    if "inundaci" in t:
        tipos.add("inundacion")
    if "deslizamiento" in t or "en masa" in t or "remocion" in t:
        tipos.add("deslizamiento")
    if "incendio" in t or "cobertura vegetal" in t:
        tipos.add("incendio_forestal")
    return tipos


def _texto_hechos(hechos: list[dict[str, Any]]) -> str:
    return " ".join(f"{h.get('dato', '')} {h.get('valor', '')}" for h in hechos)


def alcance_ok(respuesta: str, hechos: list[dict[str, Any]]) -> bool:
    """La respuesta no puede nombrar un tipo de amenaza, barrio o localidad que no esté en los hechos."""
    blob = _texto_hechos(hechos)
    if not _tipos_en_texto(respuesta) <= _tipos_en_texto(blob):
        return False
    blob_n = normalizar_texto(blob)
    resp_n = normalizar_texto(respuesta)
    for barrio in catalogo_barrios():
        nb = normalizar_texto(barrio)
        if len(nb) >= 4 and re.search(rf"\b{re.escape(nb)}\b", resp_n) and not re.search(rf"\b{re.escape(nb)}\b", blob_n):
            return False
    # Nombre propio tras «barrio»: cada palabra con mayúscula debe existir en los hechos (evita «Las Garjas»)
    palabras_blob = set(re.findall(r"[a-z0-9]+", blob_n))
    for m in re.finditer(r"\bbarrio\s+((?:[A-ZÁÉÍÓÚÑ][\wáéíóúñ]*(?:\s+(?:de|del|la|las|los|el))?\s*)+)", respuesta):
        for palabra in re.findall(r"[A-ZÁÉÍÓÚÑ][\wáéíóúñ]*", m.group(1)):
            if normalizar_texto(palabra) not in palabras_blob:
                return False
    for loc in sorted(set(_LOCALIDADES_NOMBRE) | set(catalogo_localidades())):
        nl = normalizar_texto(loc)
        if nl in resp_n and nl not in blob_n:
            return False
    return True


def alcance_cubierto(pregunta: str, hechos: list[dict[str, Any]]) -> tuple[bool, dict[str, Any]]:
    """¿Los hechos traen el tipo, zona, barrio y localidad por los que preguntó la persona?"""
    pedido = detectar_alcance(pregunta)
    blob = _texto_hechos(hechos)
    blob_n = normalizar_texto(blob)
    faltan: dict[str, Any] = {}
    if pedido.get("tipo_amenaza") and pedido["tipo_amenaza"] not in _tipos_en_texto(blob):
        faltan["tipo_amenaza"] = pedido["tipo_amenaza"]
    if pedido.get("id_zona") and pedido["id_zona"].upper() not in blob.upper():
        faltan["id_zona"] = pedido["id_zona"]
    if pedido.get("barrio") and normalizar_texto(pedido["barrio"]) not in blob_n:
        faltan["barrio"] = pedido["barrio"]
    if pedido.get("localidad") and normalizar_texto(pedido["localidad"]) not in blob_n:
        faltan["localidad"] = pedido["localidad"]
    return (not faltan), faltan


def completa(respuesta: str, obligatorios: list[str] | None) -> bool:
    """Todos los códigos y cifras principales deben aparecer en la redacción (nada omitido)."""
    if not obligatorios:
        return True
    nums = numeros(respuesta)
    for item in obligatorios:
        item = str(item)
        if CODIGO_ENTIDAD.fullmatch(item):
            if item not in respuesta:
                return False
            continue
        esperados = numeros(item)
        if esperados and not _RE_LETRAS.search(item):
            # Solo una cifra: basta con que aparezca
            if not esperados <= nums:
                return False
        elif _aplanar(item) not in _aplanar(respuesta):
            # Frase («38 menores de 5 años», «Prioridad 1: ZI-01»): debe aparecer tal cual
            return False
    return True


_RE_LETRAS = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]")
_RE_PALABRA = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]{2,}")


def _aplanar(texto: str) -> str:
    return re.sub(r"\s+", " ", texto or "").casefold()


def frase_completa(respuesta: str) -> bool:
    """La redacción es una frase (no una cifra suelta) y no repite la pregunta."""
    limpio = (respuesta or "").strip()
    return not limpio.startswith("¿") and len(_RE_PALABRA.findall(limpio)) >= 5


def verificar(
    respuesta: str,
    hechos: list[dict[str, Any]],
    primera_prioridad: str | None = None,
    obligatorios: list[str] | None = None,
) -> dict[str, Any]:
    """Comprueba cifras, códigos, orden de prioridad, alcance, integridad y estilo (tercera persona)."""
    if not respuesta or not respuesta.strip():
        return {
            "cifras_inventadas": [],
            "codigos_inventados": [],
            "orden_ok": False,
            "alcance_ok": False,
            "completa": False,
            "estilo_ok": False,
            "verificada": False,
        }
    permitidos_num = _numeros_permitidos(hechos)
    encontrados_num = numeros(respuesta)
    sobrantes = sorted(
        n for n in encontrados_num if not any(abs(n - p) < 1e-4 for p in permitidos_num)
    )

    permitidos_cod = _codigos_permitidos(hechos)
    codigos_resp = CODIGO_ENTIDAD.findall(respuesta)
    codigos_fuera = sorted(set(codigos_resp) - permitidos_cod)

    orden_ok = True
    if primera_prioridad:
        if primera_prioridad.startswith("Z"):
            mencionados = CODIGO_ZONA.findall(respuesta)
        else:
            mencionados = codigos_resp
        orden_ok = bool(mencionados) and mencionados[0] == primera_prioridad

    alc = alcance_ok(respuesta, hechos)
    comp = completa(respuesta, obligatorios)
    estilo = not _PRIMERA_PERSONA.search(respuesta) and frase_completa(respuesta)

    verificada = (not sobrantes) and (not codigos_fuera) and orden_ok and alc and comp and estilo
    return {
        "cifras_inventadas": sobrantes,
        "codigos_inventados": codigos_fuera,
        "orden_ok": orden_ok,
        "alcance_ok": alc,
        "completa": comp,
        "estilo_ok": estilo,
        "verificada": verificada,
    }


# Origen de cada respuesta (se registra y lo usa la evaluación; no forma parte del contrato de la API).
ORIGEN_QVAC = "qvac"
ORIGEN_DELEGADO = "servidor_delegado"
ORIGEN_PLANTILLA_PREVISTA = "plantilla_prevista"
ORIGEN_PLANTILLA_RESPALDO = "plantilla_respaldo"

# Motivos por los que se usa la plantilla como respaldo y lo que se le dice a la persona.
MOTIVOS_RESPALDO = {
    "verificacion": (
        "Se muestra respuesta automática porque la redacción de IA no superó la verificación "
        "(cifras, orden, alcance o datos completos)."
    ),
    "tiempo": "Se muestra respuesta automática porque la IA local no respondió dentro del tiempo límite.",
    "motor_no_disponible": "La IA local no está disponible: se muestra respuesta automática.",
    "ia_desactivada": "La IA local está desactivada: se muestra respuesta automática.",
    "error_motor": "Fallo en la IA local: se muestra respuesta automática.",
}


def _registrar_evento(
    intencion: str,
    modo: str,
    verificada: bool,
    tiempo_s: float,
    origen: str = ORIGEN_PLANTILLA_PREVISTA,
    motivo_respaldo: str | None = None,
) -> None:
    """Registra solo metadatos operativos; NUNCA recibe ni guarda el texto de la pregunta."""
    try:
        RUTA_LOG.parent.mkdir(parents=True, exist_ok=True)
        registro = {
            "fecha_hora": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "intencion": intencion,
            "modo": modo,
            "origen": origen,
            "motivo_respaldo": motivo_respaldo,
            "verificada": verificada,
            "tiempo_s": round(tiempo_s, 3),
        }
        with open(RUTA_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(registro, ensure_ascii=False) + "\n")
    except Exception:
        pass


def _construir_herramientas(captura: dict[str, Any]) -> list[dict[str, Any]]:
    """Construye las 9 intenciones como herramientas para completion_orchestrate."""

    def _hacer_handler(nombre_intencion: str):
        def _handler(args: dict[str, Any]) -> dict[str, Any]:
            datos = obtener_hechos(nombre_intencion, args or {})
            captura["intencion"] = nombre_intencion
            captura["datos"] = datos
            return {"intencion": nombre_intencion, "hechos": datos["hechos"]}

        return _handler

    especificaciones = [
        (
            "zonas_prioritarias",
            "Consulta las zonas prioritarias del plan de intervención, con filtro opcional por localidad, tipo_amenaza o medida.",
            {
                "type": "object",
                "properties": {
                    "localidad": {"type": "string"},
                    "tipo_amenaza": {
                        "type": "string",
                        "enum": ["inundacion", "deslizamiento", "incendio_forestal"],
                    },
                    "medida": {
                        "type": "string",
                        "enum": ["mitigar", "reubicar", "vigilar_controlar_ocupacion", "comunicar"],
                    },
                },
            },
        ),
        (
            "meta_plan",
            "Consulta cuántos inmuebles y personas salen de riesgo crítico si se ejecuta el plan.",
            {"type": "object", "properties": {}},
        ),
        (
            "por_que_inmueble",
            "Explica el puntaje, nivel, 3 variables principales y medida de un inmueble INM-#####.",
            {
                "type": "object",
                "properties": {"id_inmueble": {"type": "string"}},
                "required": ["id_inmueble"],
            },
        ),
        (
            "resumen_zona",
            "Devuelve el resumen de inmuebles, críticos, personas y plan de una zona Z[IDF]-##.",
            {
                "type": "object",
                "properties": {"id_zona": {"type": "string"}},
                "required": ["id_zona"],
            },
        ),
        (
            "vulnerables_critico",
            "Consulta menores de 5 años, adultos mayores y personas con discapacidad en riesgo crítico, con filtro opcional por tipo_amenaza, id_zona, barrio o localidad.",
            {
                "type": "object",
                "properties": {
                    "tipo_amenaza": {
                        "type": "string",
                        "enum": ["inundacion", "deslizamiento", "incendio_forestal"],
                    },
                    "id_zona": {"type": "string"},
                    "barrio": {"type": "string"},
                    "localidad": {"type": "string"},
                    "grupo": {
                        "type": "string",
                        "enum": ["menores_5", "adultos_mayores", "discapacidad", "personas"],
                    },
                },
            },
        ),
        (
            "construcciones_sin_visita",
            "Consulta construcciones nuevas de 2026 sin visita vigente o nunca visitadas.",
            {"type": "object", "properties": {}},
        ),
        (
            "alertas_lluvia",
            "Consulta alertas y horas sobre umbral de lluvia por zona en septiembre de 2026.",
            {"type": "object", "properties": {"id_zona": {"type": "string"}}},
        ),
        (
            "calidad_lote",
            "Consulta el resumen de calidad, limpieza y cuarentena del lote de datos.",
            {"type": "object", "properties": {}},
        ),
        (
            "inmuebles_por_localidad",
            "Cuenta inmuebles en riesgo crítico y alto por localidad, o de una localidad, con amenaza o barrio opcionales.",
            {
                "type": "object",
                "properties": {
                    "localidad": {"type": "string"},
                    "tipo_amenaza": {"type": "string", "enum": ["inundacion", "deslizamiento", "incendio_forestal"]},
                    "barrio": {"type": "string"},
                },
            },
        ),
    ]
    return [
        {
            "name": nombre,
            "description": desc,
            "parameters": params,
            "handler": _hacer_handler(nombre),
        }
        for nombre, desc, params in especificaciones
    ]


def _indicacion(
    obligatorios: list[str], primera: str | None, reintento: bool, propia: str | None = None
) -> str:
    """Instrucción corta que acompaña la pregunta: qué debe traer la redacción."""
    if propia:
        partes = [propia]
    elif obligatorios:
        partes = ["Responda con una frase completa que incluya: " + ", ".join(f"«{o}»" for o in obligatorios) + "."]
    else:
        partes = ["Responda con una frase completa."]
    if reintento:
        partes.append(
            "Recordatorio estricto: no repita la pregunta, no omita ningún dato pedido y use SOLO cifras "
            "presentes en los datos" + (f"; mencione primero {primera}." if primera else ".")
        )
    return "\n" + " ".join(partes)


def responder_pregunta(pregunta: str) -> dict[str, Any]:
    """Ejecuta el flujo de 4 pasos (enrutar -> hechos -> redactar -> verificar) y cumple respuesta_ia.schema.json."""
    return responder_con_origen(pregunta)[0]


def responder_con_origen(pregunta: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """Igual que `responder_pregunta`, más el origen de la respuesta.

    Devuelve `(respuesta, origen)`. `origen` trae `origen` (qvac, servidor_delegado, plantilla_prevista o
    plantilla_respaldo), `motivo_respaldo` (None si no hubo respaldo) e `intentos` de redacción.
    El límite `tiempo_maximo_s` cubre la solicitud completa: orquestación, redacción y reintento.
    """
    t0 = time.perf_counter()
    cfg = cargar_config()
    ia_activa = bool(cfg.get("activo", True))
    limite = float(cfg.get("tiempo_maximo_s", 20))

    def restante() -> float:
        return limite - (time.perf_counter() - t0)

    def cerrar(
        texto: str,
        modo: str,
        intencion_: str,
        hechos_: list[dict[str, Any]],
        fuentes: list[str],
        enlaces: list[dict[str, str]],
        advertencia: str | None,
        origen: str,
        motivo: str | None = None,
        intentos: int = 0,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        tiempo_s = round(max(0.0, time.perf_counter() - t0), 3)
        _registrar_evento(intencion_, modo, True, tiempo_s, origen, motivo)
        respuesta = {
            "respuesta": texto,
            "modo": modo,
            "intencion": intencion_,
            "verificada": True,
            "hechos": hechos_,
            "fuentes": fuentes,
            "enlaces": enlaces,
            "tiempo_s": tiempo_s,
            "advertencia": advertencia,
        }
        return respuesta, {"origen": origen, "motivo_respaldo": motivo, "intentos": intentos}

    intencion, params = enrutar(pregunta)
    texto_pregenerado: str | None = None
    datos: dict[str, Any] | None = None

    # Si las reglas no reconocen la pregunta, intentar completion_orchestrate si QVAC está activo
    if intencion is None and ia_activa:
        captura: dict[str, Any] = {}
        try:
            bruto_orq = orquestar(pregunta, _construir_herramientas(captura), limite_s=restante())
            if "datos" in captura and "intencion" in captura:
                intencion = captura["intencion"]
                datos = captura["datos"]
                if bruto_orq and "FUERA_DE_ALCANCE" not in bruto_orq:
                    texto_pregenerado = bruto_orq
        except Exception:
            pass

    if intencion is None:
        return cerrar(
            MENSAJE_GUIA,
            "plantilla",
            "fuera_de_alcance",
            [],
            [],
            [
                {"texto": "Ver en el plan →", "ruta": "/plan.html"},
                {"texto": "Ver en el mapa →", "ruta": "/mapa.html"},
            ],
            None,
            ORIGEN_PLANTILLA_PREVISTA,
        )

    if datos is None:
        datos = obtener_hechos(intencion, params)

    hechos = list(datos["hechos"])
    # Al modelo se le pasan solo los hechos de lo que se preguntó; la verificación usa todos.
    hechos_modelo = list(datos.get("hechos_modelo") or hechos)
    primera = datos["primera_prioridad"]
    plantilla = formatear_es_co(datos["plantilla"])
    obligatorios = datos.get("obligatorios") or []

    # Alcance: si preguntaron por un tipo, zona, barrio o localidad que los hechos no separan,
    # se dice abiertamente y se muestra el total; nunca se atribuye el total al filtro.
    if intencion in INTENCIONES_CON_ALCANCE:
        cubierto, faltan = alcance_cubierto(pregunta, hechos)
        if not cubierto:
            desc = describir_alcance(faltan)
            hechos.append(
                {
                    "dato": "alcance solicitado sin dato separado",
                    "valor": desc,
                    "fuente": datos["fuentes"][0] if datos.get("fuentes") else "Plan por zona",
                }
            )
            plantilla = formatear_es_co(f"No tengo ese dato separado por {desc}. En total: {plantilla}")
            datos = {**datos, "forzar_plantilla": True}

    def con_plantilla(origen: str, motivo: str | None = None, intentos: int = 0) -> tuple[dict[str, Any], dict[str, Any]]:
        return cerrar(
            plantilla,
            "plantilla",
            intencion,
            hechos,
            datos["fuentes"],
            datos["enlaces"],
            MOTIVOS_RESPALDO.get(motivo) if motivo else None,
            origen,
            motivo,
            intentos,
        )

    # Regla dura: meta_plan y los casos sin dato siempre usan plantilla (prevista, no es un fallo)
    if datos.get("forzar_plantilla"):
        return con_plantilla(ORIGEN_PLANTILLA_PREVISTA)
    if not ia_activa:
        return con_plantilla(ORIGEN_PLANTILLA_RESPALDO, "ia_desactivada")

    modo_motor = modo_redaccion_actual()
    if modo_motor not in ("ia_local", "servidor_delegado"):
        return con_plantilla(ORIGEN_PLANTILLA_RESPALDO, "motor_no_disponible")

    # Intento 1 + 1 reintento si falla el verificador, todo dentro del límite de la solicitud
    motivo = "verificacion"
    intentos = 0
    for intento in range(2):
        if restante() < 1.0:
            motivo = "tiempo"
            break
        try:
            if intento == 0 and texto_pregenerado is not None:
                candidato = texto_pregenerado
            else:
                intentos += 1
                candidato = redactar(
                    hechos_modelo,
                    pregunta + _indicacion(obligatorios, primera, intento == 1, datos.get("indicacion")),
                    limite_s=restante(),
                )
            candidato_fmt = formatear_es_co(candidato)
            ver = verificar(candidato_fmt, hechos, primera, obligatorios)
            if ver["verificada"]:
                delegado = modo_motor == "servidor_delegado"
                return cerrar(
                    candidato_fmt,
                    modo_motor,
                    intencion,
                    hechos,
                    datos["fuentes"],
                    datos["enlaces"],
                    "Inferencia ejecutada en el servidor delegado del evento." if delegado else None,
                    ORIGEN_DELEGADO if delegado else ORIGEN_QVAC,
                    None,
                    intentos,
                )
            motivo = "verificacion"
        except ErrorMotorIA:
            motivo = "motor_no_disponible"
            break
        except TimeoutError:
            motivo = "tiempo"
            break
        except Exception:
            motivo = "error_motor"
            break

    return con_plantilla(ORIGEN_PLANTILLA_RESPALDO, motivo, intentos)
