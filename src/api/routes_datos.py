"""Endpoints principales de datos, riesgo, plan, vista pública, notificaciones y ficha C2."""
from __future__ import annotations

import csv
import html
import json
import re
import unicodedata
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from src.api.auth import requiere_funcionario
from src.modelo import risk_model as rm
from src.modelo.generar import cargar_pesos, ejecutar_modelo, preparar_filas
from src.plan.generar import ejecutar_plan
from src.rutas import DIR_CLEAN, DIR_LOTES, DIR_OUT, DIR_RAW, ruta_zonas
from src.privacidad import (
    agregar_publico,
    enmascarar_telefono,
    hogares_notificables,
    minimizar_publico,
    suprimir,
    suprimir_texto,
)

RAIZ = Path(__file__).resolve().parents[2]
DIR_CAPAS = RAIZ / "data" / "capas"
DIR_LOGS = RAIZ / "logs"
RUTA_ESTILOS = RAIZ / "config" / "estilos_mapa.json"
RUTA_PESOS = RAIZ / "config" / "pesos.yaml"

router = APIRouter()

_CACHE: dict[str, tuple[Any, Any]] = {}

ETIQUETAS_AMENAZA = {
    "inundacion": "Inundación por desbordamiento",
    "deslizamiento": "Deslizamiento (remoción en masa)",
    "incendio_forestal": "Incendio de cobertura vegetal",
}

SIMBOLOS_NIVEL = {
    "critico": ("▲", "CRÍTICO"),
    "alto": ("◆", "ALTO"),
    "medio": ("●", "MEDIO"),
    "bajo": ("○", "BAJO"),
}

RECOMENDACIONES_AMENAZA: dict[str, dict[str, list[str]]] = {
    "inundacion": {
        "antes": [
            "Prepare un maletín con documentos, medicamentos esenciales, linterna y agua potable.",
            "Acuerde con su familia la ruta de salida hacia zonas altas y el punto de encuentro.",
            "Ubique en lugares altos los alimentos, enseres y objetos importantes.",
            "Mantenga limpios los desagües, techos y canales cercanos a su vivienda.",
        ],
        "durante": [
            "Desconecte la energía eléctrica y cierre la llave del gas si empieza a entrar agua.",
            "Evacúe de inmediato hacia partes altas junto con niños, adultos mayores y personas con discapacidad.",
            "No cruce corrientes de agua ni calles inundadas a pie ni en vehículo.",
            "Siga las indicaciones de los organismos de socorro del municipio.",
        ],
        "despues": [
            "Espere autorización oficial antes de regresar a la vivienda.",
            "Revise el estado de paredes, techos e instalaciones eléctricas antes de reconectar servicios.",
            "No consuma agua ni alimentos que hayan tenido contacto con la inundación.",
            "Reporte cualquier daño estructural a la Oficina de Gestión del Riesgo del municipio.",
        ],
    },
    "deslizamiento": {
        "antes": [
            "Vigile si aparecen grietas en muros, pisos o terreno, o si se inclinan árboles y postes.",
            "Evite arrojar aguas servidas, basura o escombros sobre la ladera o el talud.",
            "Mantenga despejadas las cunetas y canales de desagüe de aguas lluvias.",
            "Prepare un maletín de emergencia y acuerde con su familia una ruta de salida lateral segura.",
        ],
        "durante": [
            "Si escucha ruidos en el terreno o crujidos en las paredes, aléjese de inmediato de la ladera.",
            "Evacúe hacia terreno firme fuera de la trayectoria del deslizamiento (remoción en masa), nunca cuesta abajo.",
            "Apoye primero la salida de niños, adultos mayores y personas con movilidad reducida.",
            "Cierre el gas y corte la energía solo si puede hacerlo sin demorar la evacuación.",
        ],
        "despues": [
            "No regrese a la vivienda ni camine sobre tierra removida por riesgo de nuevos desprendimientos.",
            "Manténgase alejado de cables caídos, muros agrietados y tuberías rotas.",
            "Espere la revisión técnica de la Oficina de Gestión del Riesgo antes de ingresar.",
            "Atienda las indicaciones oficiales de albergue temporal o reubicación preventiva.",
        ],
    },
    "incendio_forestal": {
        "antes": [
            "Mantenga limpia una franja alrededor de la vivienda, libre de maleza seca, hojas y residuos.",
            "No realice quemas de basura, pastos ni fogatas cerca de zonas con vegetación.",
            "Identifique al menos dos rutas de salida alejadas de la vegetación densa.",
            "Tenga a mano agua potable, paños limpios para cubrir nariz y boca, y su maletín de emergencia.",
        ],
        "durante": [
            "Dé aviso inmediato al 119 (Bomberos) o al 123 si observa humo o llamas.",
            "Cierre puertas, ventanas y la llave del gas para evitar la entrada de humo o chispas.",
            "Cúbrase nariz y boca con un paño húmedo y evacúe en dirección contraria al viento.",
            "No intente apagar fuegos extensos por su cuenta; priorice la salida segura de toda la familia.",
        ],
        "despues": [
            "No regrese hasta que los organismos de socorro confirmen que el fuego está extinguido.",
            "Revise techos, patios y alrededores para detectar brasas o cenizas calientes.",
            "Ventile la vivienda antes de permanecer dentro y verifique que el agua almacenada esté limpia.",
            "Informe cualquier afectación a la Oficina de Gestión del Riesgo del municipio.",
        ],
    },
}

# Líneas oficiales de la Alcaldía de Barranquilla, según el tipo de amenaza.
# No son datos de hogares: son los canales públicos de emergencia y de reporte.
LINEAS_ATENCION: dict[str, list[dict[str, Any]]] = {
    "inundacion": [
        {
            "cuando": "Si el agua ya entra o hay personas en peligro",
            "nombre": "Línea Única de Emergencias",
            "numeros": ["123"],
            "detalle": "24 horas. Coordina con el CRUE, la Policía y los Bomberos.",
        },
        {
            "cuando": "Si hay lesionados o necesita orientación en salud",
            "nombre": "Salud y urgencias (CRUE)",
            "numeros": ["379 3333"],
            "detalle": "24 horas.",
        },
        {
            "cuando": "Para reportar el riesgo o un daño, sin una emergencia en curso",
            "nombre": "Línea Única de Atención",
            "numeros": ["195", "+57 (605) 401 0205", "+57 (605) 316 1400"],
            "detalle": "La 195 opera 24 horas, todos los días. Los otros dos números sirven desde celular o fuera de la ciudad.",
        },
    ],
    "deslizamiento": [
        {
            "cuando": "Si la ladera se mueve o hay personas en peligro",
            "nombre": "Línea Única de Emergencias",
            "numeros": ["123"],
            "detalle": "24 horas. Coordina con el CRUE, la Policía y los Bomberos.",
        },
        {
            "cuando": "Si hace falta rescate",
            "nombre": "Cuerpo Oficial de Bomberos de Barranquilla",
            "numeros": ["119", "+57 (5) 344 2345", "+57 (5) 344 2421", "+57 (5) 344 6052", "+57 (5) 344 6445"],
            "detalle": "Si la línea 119 tiene una novedad, llame al 123.",
        },
        {
            "cuando": "Si hay lesionados",
            "nombre": "Salud y urgencias (CRUE)",
            "numeros": ["379 3333"],
            "detalle": "24 horas. También puede usar el 123.",
        },
        {
            "cuando": "Para reportar grietas o pedir una revisión, sin emergencia en curso",
            "nombre": "Línea Única de Atención",
            "numeros": ["195", "+57 (605) 401 0205", "+57 (605) 316 1400"],
            "detalle": "La 195 opera 24 horas, todos los días. Los otros dos números sirven desde celular o fuera de la ciudad.",
        },
    ],
    "incendio_forestal": [
        {
            "cuando": "Si ve humo o llamas",
            "nombre": "Cuerpo Oficial de Bomberos de Barranquilla",
            "numeros": ["119", "+57 (5) 344 2345", "+57 (5) 344 2421", "+57 (5) 344 6052", "+57 (5) 344 6445"],
            "detalle": "Si la línea 119 tiene una novedad, llame al 123.",
        },
        {
            "cuando": "Si hay personas en peligro o el humo ya está en la vivienda",
            "nombre": "Línea Única de Emergencias",
            "numeros": ["123"],
            "detalle": "24 horas. Atiende incendios y coordina con Bomberos, Policía y el CRUE.",
        },
        {
            "cuando": "Si hay personas con humo o quemaduras",
            "nombre": "Salud y urgencias (CRUE)",
            "numeros": ["379 3333"],
            "detalle": "24 horas.",
        },
        {
            "cuando": "Para informar la afectación cuando el fuego ya está controlado",
            "nombre": "Línea Única de Atención",
            "numeros": ["195", "+57 (605) 401 0205", "+57 (605) 316 1400"],
            "detalle": "La 195 opera 24 horas, todos los días. Los otros dos números sirven desde celular o fuera de la ciudad.",
        },
    ],
}

CANALES_ALCALDIA = {
    "nombre": "Canales de la Alcaldía, si no es una emergencia en curso",
    "numeros": ["+57 312 219 5227", "+57 310 442 0195"],
    "correo": "atencionalciudadano@barranquilla.gov.co",
    "detalle": "WhatsApp de orientación y trámites. No reemplaza al 123 ni al 119.",
}


def _html_lineas_atencion(tipo: str) -> str:
    """Lista imprimible de a quién llamar, según la amenaza de la vivienda."""
    filas = LINEAS_ATENCION.get(tipo) or LINEAS_ATENCION["inundacion"]

    def _nums(numeros: list[str]) -> str:
        return ", ".join(f"<strong>{html.escape(n)}</strong>" for n in numeros)

    items = "\n".join(
        "<li><span>{cuando}. {nombre}: {nums}. {detalle}</span></li>".format(
            cuando=html.escape(f["cuando"]),
            nombre=html.escape(f["nombre"]),
            nums=_nums(f["numeros"]),
            detalle=html.escape(f["detalle"]),
        )
        for f in filas
    )
    canales = (
        f'<p>Canales de la Alcaldía, si no es una emergencia en curso: WhatsApp '
        f'<strong>{html.escape(CANALES_ALCALDIA["numeros"][0])}</strong> o '
        f'<strong>{html.escape(CANALES_ALCALDIA["numeros"][1])}</strong>, '
        f'correo {html.escape(CANALES_ALCALDIA["correo"])}. {html.escape(CANALES_ALCALDIA["detalle"])}</p>'
    )
    return f"<ul class=\"lista-lineas\">\n{items}\n</ul>\n{canales}"


CAMPOS_CONTEO_GRUPO = (
    "inmuebles",
    "personas",
    "menores_5",
    "adultos_mayores",
    "discapacidad",
    "criticos",
    "sin_visita_vigente",
    "hogares_notificables",
)


class SolicitudNotificacion(BaseModel):
    id_zona: str = Field(..., min_length=1, max_length=40, description="Identificador de la zona (p. ej. ZI-06)")


def _norm(texto: Any) -> str:
    s = unicodedata.normalize("NFD", str(texto or "").strip().lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def _fmt_es(valor: float | int, decimales: int = 1) -> str:
    if isinstance(valor, int) or (isinstance(valor, float) and valor.is_integer() and decimales == 0):
        return f"{int(round(valor)):,}".replace(",", ".")
    entero, frac = f"{float(valor):.{decimales}f}".split(".")
    entero_miles = f"{int(entero):,}".replace(",", ".")
    return f"{entero_miles},{frac}"


def _fmt_num_corto(valor: Any) -> str:
    try:
        f = float(valor)
    except (TypeError, ValueError):
        return "pendiente"
    if f.is_integer():
        return _fmt_es(int(f), 0)
    return _fmt_es(f, 1)


def _bool_csv(valor: Any) -> bool:
    return str(valor).strip().lower() in ("true", "1", "si", "sí")


def _firma_archivos(*rutas: Path) -> tuple[Any, ...]:
    firma = []
    for r in rutas:
        rp = r.resolve()
        mtime = rp.stat().st_mtime_ns if rp.exists() else None
        firma.append((str(rp), mtime))
    return tuple(firma)


def _asegurar_salidas() -> None:
    if not (DIR_OUT / "resultados_inmuebles.csv").exists():
        ejecutar_modelo(dir_clean=DIR_CLEAN, dir_out=DIR_OUT)
    if not (DIR_OUT / "plan_por_grupo.json").exists() or not (DIR_OUT / "indicadores.json").exists():
        ejecutar_plan(dir_clean=DIR_CLEAN, dir_out=DIR_OUT)


def _cargar_json(ruta: Path) -> Any:
    firma = _firma_archivos(ruta)
    clave = f"json::{ruta.resolve()}"
    if clave in _CACHE and _CACHE[clave][0] == firma:
        return _CACHE[clave][1]
    if not ruta.exists():
        raise FileNotFoundError(f"No existe el archivo requerido: {ruta}")
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    _CACHE[clave] = (firma, datos)
    return datos


def _cargar_zonas_raw() -> dict[str, Any]:
    """Zonas del lote activo (data/clean); las del ejemplo en data/raw solo si aún no hay lote limpio."""
    ruta = ruta_zonas(_dir_clean_efectivo())
    return _cargar_json(ruta)


def _cargar_plan_grupos() -> list[dict[str, Any]]:
    _asegurar_salidas()
    ruta_json = DIR_OUT / "plan_por_grupo.json"
    if ruta_json.exists():
        return _cargar_json(ruta_json)
    ruta_csv = DIR_OUT / "plan_por_grupo.csv"
    firma = _firma_archivos(ruta_csv)
    clave = f"plan_csv::{ruta_csv.resolve()}"
    if clave in _CACHE and _CACHE[clave][0] == firma:
        return _CACHE[clave][1]
    grupos = []
    with open(ruta_csv, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            grupos.append(
                {
                    "orden": int(row["orden"]),
                    "id_zona": row["id_zona"],
                    "tipo_amenaza": row["tipo_amenaza"],
                    "medida": row["medida"],
                    "regla": row["regla"],
                    "justificacion": row["justificacion"],
                    "inmuebles": int(row["inmuebles"]),
                    "personas": int(row["personas"]),
                    "menores_5": int(row["menores_5"]),
                    "adultos_mayores": int(row["adultos_mayores"]),
                    "discapacidad": int(row["discapacidad"]),
                    "criticos": int(row["criticos"]),
                    "puntaje_medio": float(row["puntaje_medio"]),
                    "impacto": float(row["impacto"]),
                    "sin_visita_vigente": int(row["sin_visita_vigente"]),
                    "hogares_notificables": int(row["hogares_notificables"]),
                    "ids_inmuebles": json.loads(row["ids_inmuebles"]),
                }
            )
    _CACHE[clave] = (firma, grupos)
    return grupos


def _cargar_inmuebles_enriquecidos() -> tuple[list[dict[str, Any]], dict[str, float], dict[str, dict[str, Any]]]:
    """Lee resultados_inmuebles.csv y los enriquece con plan_por_grupo."""
    _asegurar_salidas()
    ruta_res = DIR_OUT / "resultados_inmuebles.csv"
    ruta_plan = DIR_OUT / "plan_por_grupo.json" if (DIR_OUT / "plan_por_grupo.json").exists() else DIR_OUT / "plan_por_grupo.csv"
    firma = _firma_archivos(ruta_res, ruta_plan)
    clave = f"inmuebles_enriq::{ruta_res.resolve()}"
    if clave in _CACHE and _CACHE[clave][0] == firma:
        return _CACHE[clave][1]

    grupos = _cargar_plan_grupos()
    grupo_por_id: dict[str, dict[str, Any]] = {}
    for g in grupos:
        for iid in g.get("ids_inmuebles", []):
            grupo_por_id[iid] = g

    items: list[dict[str, Any]] = []
    impactos: dict[str, float] = {}
    with open(ruta_res, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            iid = row["id_inmueble"]
            grp = grupo_por_id.get(iid)
            raw_post = row.get("puntaje_post_plan", "")
            post = None if raw_post in ("", "None", "null", None) else round(float(raw_post), 1)
            medida = grp["medida"] if grp else row["medida"]
            regla = row.get("regla") or (grp["regla"] if grp else "")
            nivel_post = row.get("nivel_post_plan") or ("reubicado" if post is None else "")
            personas = int(float(row["personas"]))
            menores_5 = int(float(row["menores_5"]))
            adultos_mayores = int(float(row["adultos_mayores"]))
            discapacidad = int(float(row["discapacidad"]))
            puntaje = round(float(row["puntaje"]), 1)
            if row.get("impacto") not in ("", None):
                imp = float(row["impacto"])
            else:
                imp = round(puntaje / 100.0 * (personas + menores_5 + adultos_mayores + discapacidad), 3)
            impactos[iid] = imp
            items.append(
                {
                    "id_inmueble": iid,
                    "id_zona": row["id_zona"],
                    "tipo_amenaza": row["tipo_amenaza"],
                    "barrio": row["barrio"],
                    "localidad": row["localidad"],
                    "lat": float(row["lat"]),
                    "lon": float(row["lon"]),
                    "puntaje": puntaje,
                    "nivel": row["nivel"],
                    "posicion": int(float(row["posicion"])),
                    "A": round(float(row["A"]), 3),
                    "VF": round(float(row["VF"]), 3),
                    "VS": round(float(row["VS"]), 3),
                    "explicacion": json.loads(row["explicacion"]),
                    "medida": medida,
                    "regla": regla,
                    "banderas": {
                        "incierto": _bool_csv(row.get("incierto")),
                        "construccion_nueva_2026": _bool_csv(row.get("construccion_nueva_2026")),
                        "visita_vigente": _bool_csv(row.get("visita_vigente")),
                        "incoherencia_nivel": _bool_csv(row.get("incoherencia_nivel")),
                        "multiamenaza": _bool_csv(row.get("multiamenaza")),
                    },
                    "puntaje_post_plan": post,
                    "nivel_post_plan": nivel_post,
                    "personas": personas,
                    "menores_5": menores_5,
                    "adultos_mayores": adultos_mayores,
                    "discapacidad": discapacidad,
                }
            )
    items.sort(key=lambda x: x["posicion"])
    resultado = (items, impactos, grupo_por_id)
    _CACHE[clave] = (firma, resultado)
    return resultado


def _dir_clean_efectivo() -> Path:
    if (DIR_CLEAN / "inmuebles.csv").exists():
        return DIR_CLEAN
    return RAIZ / "ref" / "lotes" / "sample" / "limpios"


def _cargar_clean_tablas() -> tuple[dict[str, dict[str, str]], dict[str, list[dict[str, Any]]]]:
    """Carga inmuebles.csv y hogares.csv limpios indexados por id_inmueble (teléfonos siempre enmascarados)."""
    d_clean = _dir_clean_efectivo()
    r_inm = d_clean / "inmuebles.csv"
    r_hog = d_clean / "hogares.csv"
    firma = _firma_archivos(r_inm, r_hog)
    clave = f"clean_tablas::{d_clean.resolve()}"
    if clave in _CACHE and _CACHE[clave][0] == firma:
        return _CACHE[clave][1]

    inmuebles_clean: dict[str, dict[str, str]] = {}
    with open(r_inm, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            row.pop("telefono", None)
            inmuebles_clean[row["id_inmueble"]] = row

    hogares_por_inm: dict[str, list[dict[str, Any]]] = {}
    with open(r_hog, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            tel_bruto = row.get("telefono") or row.get("telefono_enmascarado") or ""
            hogar = {
                "id_hogar": row["id_hogar"],
                "id_inmueble": row["id_inmueble"],
                "num_personas": int(float(row.get("num_personas") or 0)),
                "menores_5": int(float(row.get("menores_5") or 0)),
                "adultos_mayores": int(float(row.get("adultos_mayores") or 0)),
                "personas_discapacidad": int(float(row.get("personas_discapacidad") or 0)),
                "jefe_hogar_sexo": row.get("jefe_hogar_sexo", ""),
                "jefe_hogar_rango_edad": row.get("jefe_hogar_rango_edad", ""),
                "grupo_sisben": row.get("grupo_sisben", ""),
                "tenencia": row.get("tenencia", ""),
                "canal_contacto_preferido": row.get("canal_contacto_preferido", ""),
                "telefono_enmascarado": enmascarar_telefono(tel_bruto),
                "acepta_notificaciones": _bool_csv(row.get("acepta_notificaciones")),
            }
            hogares_por_inm.setdefault(row["id_inmueble"], []).append(hogar)

    resultado = (inmuebles_clean, hogares_por_inm)
    _CACHE[clave] = (firma, resultado)
    return resultado


def _cargar_filas_modelo_por_id() -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """Prepara filas listas para contrafactuales completos de risk_model (cacheadas por mtime)."""
    d_clean = _dir_clean_efectivo()
    r_inm = d_clean / "inmuebles.csv"
    r_hog = d_clean / "hogares.csv"
    r_zonas = ruta_zonas(d_clean)
    firma = _firma_archivos(r_inm, r_hog, r_zonas, RUTA_PESOS)
    clave = f"filas_modelo::{d_clean.resolve()}"
    if clave in _CACHE and _CACHE[clave][0] == firma:
        return _CACHE[clave][1]

    pesos = cargar_pesos(RUTA_PESOS)
    filas = preparar_filas(dir_clean=d_clean, ruta_zonas=r_zonas, pesos=pesos)
    por_id = {r["id_inmueble"]: r for r in filas}
    resultado = (por_id, pesos)
    _CACHE[clave] = (firma, resultado)
    return resultado


def _frase_variable(
    variable: str,
    inm_res: dict[str, Any],
    inm_clean: dict[str, str] | None,
    hogares: list[dict[str, Any]],
    para_ficha_familiar: bool = False,
) -> str:
    """Traduce una variable del modelo a español claro según §6.4."""
    c = inm_clean or {}
    tipo = inm_res["tipo_amenaza"]
    nivel_am = (c.get("nivel_amenaza") or "media").strip().lower()

    if variable == "nivel_amenaza_sitio":
        if tipo == "inundacion":
            d = _fmt_num_corto(c.get("distancia_cauce_m"))
            return f"Está a {d} m del río, en zona de amenaza {nivel_am}"
        if tipo == "deslizamiento":
            p = _fmt_num_corto(c.get("pendiente_terreno_pct"))
            return f"Está en una ladera con pendiente de {p} %, en zona de amenaza {nivel_am}"
        d = _fmt_num_corto(c.get("distancia_vegetacion_m"))
        return f"Está a {d} m de vegetación que puede incendiarse, en zona de amenaza {nivel_am}"

    if variable == "estado":
        est = (c.get("estado_estructural") or "").strip().lower()
        if not est:
            return (
                "La estructura está en estado malo"
                if para_ficha_familiar
                else "La estructura está en estado malo (dato no reportado: se asumió el peor caso)"
            )
        if est == "bueno":
            return "La estructura está en buen estado general"
        return f"La estructura está en estado {est}"

    if variable == "material":
        mat = (c.get("material_predominante") or "").strip().lower()
        if not mat:
            return (
                "La casa es de materiales recuperados"
                if para_ficha_familiar
                else "La casa es de materiales recuperados (dato no reportado: se asumió el peor caso)"
            )
        return f"La casa es de {mat}"

    if variable == "informal":
        if (c.get("tipo_ocupacion") or "").strip().lower() == "informal":
            return "La vivienda se encuentra en un asentamiento no planificado" if para_ficha_familiar else "Es una ocupación informal"
        return "Vivienda en sector consolidado"

    if variable in ("eventos", "eventos_previos"):
        n = int(float(c.get("eventos_previos") or 0))
        if n <= 0:
            return "Sin emergencias previas registradas en la vivienda"
        if n == 1:
            return "Ha tenido 1 emergencia antes"
        return f"Ha tenido {n} emergencias antes"

    if variable in ("alcantarillado", "sin_alcantarillado"):
        tiene = _bool_csv(c.get("tiene_alcantarillado", "True"))
        return "No tiene alcantarillado" if not tiene else "Cuenta con red de alcantarillado"

    if variable == "un_piso":
        pisos = int(float(c.get("num_pisos") or 1))
        if pisos == 1:
            return "Tiene un solo piso (no hay a dónde subir en una inundación)"
        return f"Tiene {pisos} pisos"

    if variable == "sin_muro":
        tiene_muro = _bool_csv(c.get("tiene_muro_contencion", "False"))
        return "No tiene muro de contención" if not tiene_muro else "Cuenta con muro de contención"

    if variable == "personas":
        n = int(inm_res["personas"])
        if n == 1:
            return "Vive 1 persona"
        return f"Viven {n} personas"

    if variable == "menores_5":
        n = int(inm_res["menores_5"])
        if n <= 0:
            return "Sin niños menores de 5 años registrados"
        if n == 1:
            return "Hay 1 niño menor de 5 años"
        return f"Hay {n} niños menores de 5 años"

    if variable == "adultos_mayores":
        n = int(inm_res["adultos_mayores"])
        if n <= 0:
            return "Sin adultos mayores registrados"
        if n == 1:
            return "Hay 1 adulto mayor"
        return f"Hay {n} adultos mayores"

    if variable == "discapacidad":
        n = int(inm_res["discapacidad"])
        if n <= 0:
            return "Sin personas con discapacidad registradas"
        if n == 1:
            return "Hay 1 persona con discapacidad"
        return f"Hay {n} personas con discapacidad"

    if variable == "sisben" and not para_ficha_familiar:
        grupos = sorted({h["grupo_sisben"] for h in hogares if h.get("grupo_sisben")})
        g_txt = "/".join(grupos) if grupos else "pendiente"
        return f"El hogar está en el grupo {g_txt} de SISBÉN"

    if variable == "tenencia" and not para_ficha_familiar:
        return "La familia no tiene título de la vivienda"

    return "Ubicación en zona de amenaza priorizada por el municipio"


def _razones_ficha_familiar(
    inm_res: dict[str, Any],
    inm_clean: dict[str, str] | None,
) -> list[str]:
    """Obtiene las 3 razones en español claro para C2, excluyendo siempre SISBÉN y tenencia (§6.4)."""
    PROHIBIDAS_C2 = {"sisben", "tenencia", "informal"}
    candidatas: list[str] = [
        e["variable"]
        for e in inm_res["explicacion"]
        if e["variable"] not in PROHIBIDAS_C2 and float(e.get("puntos", 0)) > 0
    ]

    if len(candidatas) < 3:
        por_id, pesos = _cargar_filas_modelo_por_id()
        fila_m = por_id.get(inm_res["id_inmueble"])
        if fila_m is not None:
            base = float(inm_res["puntaje"])
            contribs: dict[str, float] = {}
            for k in pesos["W_VF"][fila_m["tipo_amenaza"]]:
                if k in PROHIBIDAS_C2:
                    continue
                mejor = {
                    "material": pesos["MAT"][rm.MEJOR["material"]],
                    "estado": pesos["EST"][rm.MEJOR["estado"]],
                }.get(k, 0.0)
                contribs[k] = base - rm.puntaje(fila_m, pesos, vf_override={k: mejor})[0]
            for k, col, mejor_v in (
                ("personas", "num_personas", 0),
                ("menores_5", "menores_5", 0),
                ("adultos_mayores", "adultos_mayores", 0),
                ("discapacidad", "personas_discapacidad", 0),
            ):
                contribs[k] = base - rm.puntaje({**fila_m, col: mejor_v}, pesos)[0]
            contribs["nivel_amenaza_sitio"] = base - rm.puntaje({**fila_m, "nivel_amenaza": "baja"}, pesos)[0]

            ordenadas = [k for k, v in sorted(contribs.items(), key=lambda kv: -kv[1]) if round(v, 1) > 0]
            for k in ordenadas:
                if k not in candidatas:
                    candidatas.append(k)
                if len(candidatas) >= 3:
                    break

    for respaldo in ("nivel_amenaza_sitio", "personas", "estado", "material"):
        if len(candidatas) >= 3:
            break
        if respaldo not in candidatas:
            candidatas.append(respaldo)

    return [
        _frase_variable(var, inm_res, inm_clean, hogares=[], para_ficha_familiar=True)
        for var in candidatas[:3]
    ]


def _coincide_filtro_multivalor(valor_item: str, filtro: str, quitar_prefijo: str = "") -> bool:
    objetivos = [_norm(x) for x in filtro.split(",") if x.strip()]
    if not objetivos:
        return True
    actual = _norm(valor_item)
    if quitar_prefijo:
        actual_corto = actual.removeprefix(quitar_prefijo).strip()
        objetivos_cortos = [o.removeprefix(quitar_prefijo).strip() for o in objetivos]
        return actual in objetivos or actual_corto in objetivos_cortos
    return actual in objetivos


def _normalizar_tipo_filtro(filtro: str) -> str:
    partes = []
    for p in filtro.split(","):
        n = _norm(p)
        if n == "incendio":
            n = "incendio_forestal"
        partes.append(n)
    return ",".join(partes)


def _filtrar_y_ordenar_inmuebles(
    zona: str | None = None,
    barrio: str | None = None,
    localidad: str | None = None,
    tipo: str | None = None,
    nivel: str | None = None,
    orden: str | None = None,
    solo_vulnerables: bool = False,
    solo_nuevas: bool = False,
    medida: str | None = None,
) -> list[dict[str, Any]]:
    items, impactos, _ = _cargar_inmuebles_enriquecidos()
    res = items

    if zona:
        res = [x for x in res if _coincide_filtro_multivalor(x["id_zona"], zona)]
    if barrio:
        res = [x for x in res if _coincide_filtro_multivalor(x["barrio"], barrio)]
    if localidad:
        res = [x for x in res if _coincide_filtro_multivalor(x["localidad"], localidad, quitar_prefijo="localidad ")]
    if tipo:
        tipo_norm = _normalizar_tipo_filtro(tipo)
        res = [x for x in res if _coincide_filtro_multivalor(x["tipo_amenaza"], tipo_norm)]
    if nivel:
        res = [x for x in res if _coincide_filtro_multivalor(x["nivel"], nivel)]
    if medida:
        res = [x for x in res if _coincide_filtro_multivalor(x["medida"], medida)]
    if solo_vulnerables:
        res = [x for x in res if (x["menores_5"] + x["adultos_mayores"] + x["discapacidad"]) > 0]
    if solo_nuevas:
        res = [x for x in res if x["banderas"]["construccion_nueva_2026"]]

    if orden:
        ord_limpio = _norm(orden)
        if ord_limpio.isdigit():
            num_grupo = int(ord_limpio)
            grupos = _cargar_plan_grupos()
            ids_grupo = {iid for g in grupos if g["orden"] == num_grupo for iid in g.get("ids_inmuebles", [])}
            res = [x for x in res if x["id_inmueble"] in ids_grupo]
        elif ord_limpio in ("puntaje_asc", "posicion_desc", "asc"):
            res = sorted(res, key=lambda x: (x["puntaje"], -x["posicion"]))
        elif ord_limpio in ("personas", "personas_desc"):
            res = sorted(res, key=lambda x: (-x["personas"], x["posicion"]))
        elif ord_limpio in ("vulnerables", "vulnerables_desc"):
            res = sorted(
                res,
                key=lambda x: (-(x["menores_5"] + x["adultos_mayores"] + x["discapacidad"]), x["posicion"]),
            )
        elif ord_limpio in ("impacto", "impacto_desc"):
            res = sorted(res, key=lambda x: (-impactos.get(x["id_inmueble"], 0.0), x["posicion"]))
        elif ord_limpio in ("zona", "id_zona"):
            res = sorted(res, key=lambda x: (x["id_zona"], x["posicion"]))
        elif ord_limpio == "barrio":
            res = sorted(res, key=lambda x: (x["barrio"], x["posicion"]))
        else:
            res = sorted(res, key=lambda x: x["posicion"])

    return res


def _nivel_predominante(conteo_niveles: dict[str, int]) -> str:
    orden_desempate = {"critico": 0, "alto": 1, "medio": 2, "bajo": 3}
    activos = [(niv, cnt) for niv, cnt in conteo_niveles.items() if cnt > 0]
    if not activos:
        return "bajo"
    activos.sort(key=lambda par: (-par[1], orden_desempate.get(par[0], 9)))
    return activos[0][0]


def _info_lote_activo() -> tuple[str, str]:
    ruta_activo = DIR_LOTES / "activo.json"
    if ruta_activo.exists():
        try:
            d = json.loads(ruta_activo.read_text(encoding="utf-8"))
            lid = str(d.get("lote_id", "sample"))
            ver = d.get("version", 1)
            fecha = str(d.get("fecha", datetime.now().strftime("%Y-%m-%d")))[:10]
            return f"{lid} v{ver}", fecha
        except Exception:
            pass
    return "sample v1", datetime.now().strftime("%Y-%m-%d")


@router.get("/api/estilos-mapa", tags=["mapa"], summary="Estilos únicos del mapa Leaflet")
def obtener_estilos_mapa() -> dict[str, Any]:
    """Devuelve la configuración única de colores, formas y modos del mapa."""
    return _cargar_json(RUTA_ESTILOS)


@router.get("/api/zonas", tags=["mapa"], summary="Zonas de amenaza y cauces (GeoJSON)")
def obtener_zonas() -> dict[str, Any]:
    """Devuelve las 35 geometrías originales (28 polígonos de zona y 7 cauces) de data/raw/zonas_amenaza.geojson."""
    return _cargar_zonas_raw()


@router.get("/api/capas", tags=["mapa"], summary="Lista capas externas de contexto")
def listar_capas_externas() -> list[dict[str, Any]]:
    """Lista las capas GeoJSON en data/capas/ junto con sus metadatos .fuente.json ([] si está vacía)."""
    if not DIR_CAPAS.exists():
        return []
    salida: list[dict[str, Any]] = []
    for ruta_geo in sorted(DIR_CAPAS.glob("*.geojson")):
        nombre = ruta_geo.stem
        ruta_fuente = DIR_CAPAS / f"{nombre}.fuente.json"
        meta: dict[str, Any] = {}
        if ruta_fuente.exists():
            try:
                meta = json.loads(ruta_fuente.read_text(encoding="utf-8"))
            except Exception:
                meta = {}
        if "elementos" not in meta:
            try:
                geo = _cargar_json(ruta_geo)
                meta["elementos"] = len(geo.get("features", []))
            except Exception:
                meta["elementos"] = 0
        salida.append(
            {
                "capa": meta.get("capa", nombre),
                "nombre": nombre,
                "capa_original": meta.get("capa_original", nombre),
                "fuente": meta.get("fuente", "Fuente externa"),
                "archivo_original": meta.get("archivo_original", ruta_geo.name),
                "elementos": int(meta.get("elementos", 0)),
                "importado": meta.get("importado", "pendiente"),
                "url": f"/api/capas/{nombre}",
            }
        )
    return salida


@router.get("/api/capas/{nombre}", tags=["mapa"], summary="Sirve una capa externa GeoJSON")
def obtener_capa_externa(nombre: str) -> dict[str, Any]:
    """Sirve el archivo GeoJSON de contexto ubicado en data/capas/{nombre}.geojson."""
    limpio = nombre.removesuffix(".geojson")
    if not limpio or not re.fullmatch(r"[A-Za-z0-9_-]+", limpio):
        raise HTTPException(status_code=400, detail="Nombre de capa inválido")
    ruta = (DIR_CAPAS / f"{limpio}.geojson").resolve()
    if not str(ruta).startswith(str(DIR_CAPAS.resolve())) or not ruta.exists():
        raise HTTPException(status_code=404, detail=f"Capa '{limpio}' no encontrada")
    return _cargar_json(ruta)


@router.get("/api/inmuebles", tags=["riesgo"], summary="Lista priorizada de inmuebles (funcionario)")
def listar_inmuebles(
    zona: str | None = Query(default=None, description="Filtrar por id_zona (p. ej. ZI-01)"),
    barrio: str | None = Query(default=None, description="Filtrar por barrio canónico"),
    localidad: str | None = Query(default=None, description="Filtrar por localidad"),
    tipo: str | None = Query(default=None, description="Filtrar por tipo_amenaza"),
    nivel: str | None = Query(default=None, description="Filtrar por nivel de riesgo"),
    orden: str | None = Query(default=None, description="Criterio de orden o número de grupo del plan"),
    solo_vulnerables: bool = Query(default=False, description="Solo inmuebles con menores_5, mayores o discapacidad"),
    solo_nuevas: bool = Query(default=False, description="Solo construcciones nuevas de 2026"),
    medida: str | None = Query(default=None, description="Filtrar por medida del plan"),
    _rol: str = Depends(requiere_funcionario),
) -> list[dict[str, Any]]:
    """Lista inmuebles con su puntaje explicable y medida del plan (requiere rol funcionario)."""
    return _filtrar_y_ordenar_inmuebles(
        zona=zona,
        barrio=barrio,
        localidad=localidad,
        tipo=tipo,
        nivel=nivel,
        orden=orden,
        solo_vulnerables=solo_vulnerables,
        solo_nuevas=solo_nuevas,
        medida=medida,
    )


@router.get("/api/inmuebles.geojson", tags=["riesgo"], summary="Inmuebles priorizados en GeoJSON RFC 7946 (funcionario)")
def obtener_inmuebles_geojson(
    zona: str | None = Query(default=None),
    barrio: str | None = Query(default=None),
    localidad: str | None = Query(default=None),
    tipo: str | None = Query(default=None),
    nivel: str | None = Query(default=None),
    orden: str | None = Query(default=None),
    solo_vulnerables: bool = Query(default=False),
    solo_nuevas: bool = Query(default=False),
    medida: str | None = Query(default=None),
    _rol: str = Depends(requiere_funcionario),
) -> dict[str, Any]:
    """Devuelve FeatureCollection RFC 7946 con geometrías Point [lon, lat] y propiedades de inmueble_resultado."""
    filtrados = _filtrar_y_ordenar_inmuebles(
        zona=zona,
        barrio=barrio,
        localidad=localidad,
        tipo=tipo,
        nivel=nivel,
        orden=orden,
        solo_vulnerables=solo_vulnerables,
        solo_nuevas=solo_nuevas,
        medida=medida,
    )
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [r["lon"], r["lat"]]},
                "properties": r,
            }
            for r in filtrados
        ],
    }


@router.get("/api/inmuebles/{id_inmueble}", tags=["riesgo"], summary="Detalle y explicación de un inmueble (funcionario)")
def obtener_detalle_inmueble(
    id_inmueble: str,
    _rol: str = Depends(requiere_funcionario),
) -> dict[str, Any]:
    """Devuelve el detalle completo del inmueble, sus 3 razones explicables y hogares con teléfono enmascarado."""
    items, _, grupo_por_id = _cargar_inmuebles_enriquecidos()
    buscado = id_inmueble.strip().upper()
    inm_res = next((x for x in items if x["id_inmueble"].upper() == buscado), None)
    if inm_res is None:
        raise HTTPException(status_code=404, detail=f"Inmueble '{id_inmueble}' no encontrado")

    inmuebles_clean, hogares_por_inm = _cargar_clean_tablas()
    iid = inm_res["id_inmueble"]
    inm_clean = inmuebles_clean.get(iid, {})
    hogares_raw = hogares_por_inm.get(iid, [])

    # Garantiza enmascaramiento estricto y ausencia total de teléfono completo
    hogares_seguros = []
    for h in hogares_raw:
        copia = {k: v for k, v in h.items() if k != "telefono"}
        copia["telefono_enmascarado"] = enmascarar_telefono(h.get("telefono_enmascarado", ""))
        hogares_seguros.append(copia)

    razones = [
        {
            "variable": e["variable"],
            "puntos": e["puntos"],
            "frase": _frase_variable(e["variable"], inm_res, inm_clean, hogares_seguros, para_ficha_familiar=False),
        }
        for e in inm_res["explicacion"]
    ]
    grp = grupo_por_id.get(iid, {})

    atributos = {
        "direccion_aprox": inm_clean.get("direccion_aprox", ""),
        "fuente_amenaza": inm_clean.get("fuente_amenaza", ETIQUETAS_AMENAZA.get(inm_res["tipo_amenaza"], "")),
        "nivel_amenaza": inm_clean.get("nivel_amenaza", ""),
        "distancia_cauce_m": float(inm_clean["distancia_cauce_m"]) if inm_clean.get("distancia_cauce_m") else None,
        "distancia_vegetacion_m": (
            float(inm_clean["distancia_vegetacion_m"]) if inm_clean.get("distancia_vegetacion_m") else None
        ),
        "pendiente_terreno_pct": (
            float(inm_clean["pendiente_terreno_pct"]) if inm_clean.get("pendiente_terreno_pct") else None
        ),
        "uso": inm_clean.get("uso", ""),
        "estrato": inm_clean.get("estrato", ""),
        "tipo_ocupacion": inm_clean.get("tipo_ocupacion", ""),
        "material_predominante": inm_clean.get("material_predominante") or None,
        "estado_estructural": inm_clean.get("estado_estructural") or None,
        "num_pisos": int(float(inm_clean["num_pisos"])) if inm_clean.get("num_pisos") else None,
        "anio_construccion_aprox": (
            int(float(inm_clean["anio_construccion_aprox"])) if inm_clean.get("anio_construccion_aprox") else None
        ),
        "tiene_alcantarillado": _bool_csv(inm_clean.get("tiene_alcantarillado", "False")),
        "tiene_muro_contencion": (
            _bool_csv(inm_clean["tiene_muro_contencion"]) if inm_clean.get("tiene_muro_contencion") != "" else None
        ),
        "eventos_previos": int(float(inm_clean.get("eventos_previos") or 0)),
        "fecha_ultimo_evento": inm_clean.get("fecha_ultimo_evento") or None,
        "fecha_ultima_visita": inm_clean.get("fecha_ultima_visita") or None,
        "num_hogares": len(hogares_seguros),
    }

    return {
        **inm_res,
        "total_inmuebles": len(items),
        "razones": razones,
        "justificacion_plan": grp.get("justificacion", ""),
        "orden_grupo_plan": grp.get("orden"),
        "atributos": atributos,
        "hogares": hogares_seguros,
    }


@router.get("/api/plan", tags=["plan"], summary="Plan de prevención por zona y medida (funcionario)")
def obtener_plan(
    zona: str | None = Query(default=None),
    tipo: str | None = Query(default=None),
    medida: str | None = Query(default=None),
    _rol: str = Depends(requiere_funcionario),
) -> list[dict[str, Any]]:
    """Devuelve los grupos ordenados del plan de prevención (contrato grupo_plan.schema.json)."""
    grupos = _cargar_plan_grupos()
    if zona:
        grupos = [g for g in grupos if _coincide_filtro_multivalor(g["id_zona"], zona)]
    if tipo:
        grupos = [g for g in grupos if _coincide_filtro_multivalor(g["tipo_amenaza"], _normalizar_tipo_filtro(tipo))]
    if medida:
        grupos = [g for g in grupos if _coincide_filtro_multivalor(g["medida"], medida)]
    return grupos


@router.get("/api/plan/resumen", tags=["publico"], summary="Resumen público del plan sin identificadores de inmuebles")
def obtener_plan_resumen() -> dict[str, Any]:
    """Devuelve el resumen público del plan por medida y por grupo, sin ids_inmuebles y con supresión k<5."""
    grupos = _cargar_plan_grupos()
    indicadores = _cargar_json(DIR_OUT / "indicadores.json")

    acum_medida: dict[str, dict[str, int]] = {}
    grupos_publicos: list[dict[str, Any]] = []
    for g in grupos:
        med = g["medida"]
        if med not in acum_medida:
            acum_medida[med] = {"grupos": 0, "inmuebles": 0, "personas": 0, "criticos": 0}
        acum_medida[med]["grupos"] += 1
        acum_medida[med]["inmuebles"] += int(g["inmuebles"])
        acum_medida[med]["personas"] += int(g["personas"])
        acum_medida[med]["criticos"] += int(g["criticos"])

        fila_pub = {k: v for k, v in g.items() if k != "ids_inmuebles"}
        for campo_c in CAMPOS_CONTEO_GRUPO:
            if campo_c in fila_pub:
                fila_pub[campo_c] = suprimir(int(fila_pub[campo_c]))
        grupos_publicos.append(minimizar_publico(fila_pub))

    por_medida_pub = {
        med: {
            "grupos": suprimir(vals["grupos"]),
            "inmuebles": suprimir(vals["inmuebles"]),
            "personas": suprimir(vals["personas"]),
            "criticos": suprimir(vals["criticos"]),
        }
        for med, vals in acum_medida.items()
    }

    meta_raw = indicadores.get("meta", {})
    meta_pub = {
        escenario: {k: suprimir(int(v)) for k, v in datos_esc.items()}
        for escenario, datos_esc in meta_raw.items()
    }

    return {
        "total_grupos": suprimir(len(grupos_publicos)),
        "por_medida": por_medida_pub,
        "meta": meta_pub,
        "grupos": grupos_publicos,
    }


@router.get("/api/indicadores", tags=["plan"], summary="Indicadores, metas y validación del modelo (funcionario)")
def obtener_indicadores(_rol: str = Depends(requiere_funcionario)) -> dict[str, Any]:
    """Devuelve data/out/indicadores.json validado contra contracts/indicadores.schema.json."""
    _asegurar_salidas()
    return _cargar_json(DIR_OUT / "indicadores.json")


def _construir_agregados_publicos() -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Agrega conteos por zona y por barrio aplicando supresión k<5 (sin ids ni coordenadas de inmuebles)."""
    items, _, _ = _cargar_inmuebles_enriquecidos()
    geo_zonas = _cargar_zonas_raw()

    # Usa agregar_publico de src.privacidad como base canónica de conteos suprimidos
    base_pub = agregar_publico(items, campos=("id_zona", "barrio"))
    inm_sup_zona = {r["id_zona"]: r["inmuebles"] for r in base_pub["id_zona"]}
    inm_sup_barrio = {r["barrio"]: r["inmuebles"] for r in base_pub["barrio"]}

    meta_zona: dict[str, dict[str, Any]] = {}
    for feat in geo_zonas.get("features", []):
        pr = feat.get("properties", {})
        if pr.get("elemento") == "zona":
            zid = pr["id_zona"]
            if zid not in meta_zona:
                meta_zona[zid] = {
                    "id_zona": zid,
                    "nombre_zona": pr.get("nombre_zona", zid),
                    "tipo_amenaza": pr.get("tipo_amenaza", ""),
                    "fuente": pr.get("fuente", ""),
                    "localidad": pr.get("localidad", ""),
                    "barrios": pr.get("barrios", ""),
                }
            if pr.get("nivel_amenaza") == "alta":
                meta_zona[zid]["nivel_amenaza_max"] = "alta"
            elif "nivel_amenaza_max" not in meta_zona[zid]:
                meta_zona[zid]["nivel_amenaza_max"] = pr.get("nivel_amenaza", "media")

    niveles = ("critico", "alto", "medio", "bajo")

    # Agregación por zona
    por_z_items: dict[str, list[dict[str, Any]]] = {}
    for x in items:
        por_z_items.setdefault(x["id_zona"], []).append(x)

    zonas_agg: dict[str, dict[str, Any]] = {}
    for zid in sorted(set(meta_zona.keys()) | set(por_z_items.keys())):
        grupo = por_z_items.get(zid, [])
        n_inm = len(grupo)
        n_per = sum(x["personas"] for x in grupo)
        cnt_niv = {niv: sum(1 for x in grupo if x["nivel"] == niv) for niv in niveles}
        mz = meta_zona.get(zid, {})
        zonas_agg[zid] = minimizar_publico(
            {
                "id_zona": zid,
                "nombre_zona": mz.get("nombre_zona", zid),
                "tipo_amenaza": mz.get("tipo_amenaza", grupo[0]["tipo_amenaza"] if grupo else ""),
                "nivel_amenaza": mz.get("nivel_amenaza_max", "media"),
                "localidad": mz.get("localidad", grupo[0]["localidad"] if grupo else ""),
                "barrios": mz.get("barrios", ""),
                "inmuebles": inm_sup_zona.get(zid, suprimir(n_inm)),
                "inmuebles_texto": suprimir_texto(n_inm),
                "personas": suprimir(n_per),
                "personas_texto": suprimir_texto(n_per),
                "nivel_predominante": _nivel_predominante(cnt_niv),
                "por_nivel": {niv: suprimir(cnt_niv[niv]) for niv in niveles},
                "por_nivel_texto": {niv: suprimir_texto(cnt_niv[niv]) for niv in niveles},
            }
        )

    # Agregación por barrio
    por_b_items: dict[str, list[dict[str, Any]]] = {}
    for x in items:
        por_b_items.setdefault(x["barrio"], []).append(x)

    barrios_agg: list[dict[str, Any]] = []
    for nom_b in sorted(por_b_items.keys()):
        grupo = por_b_items[nom_b]
        n_inm = len(grupo)
        n_per = sum(x["personas"] for x in grupo)
        cnt_niv = {niv: sum(1 for x in grupo if x["nivel"] == niv) for niv in niveles}
        zonas_b = sorted({x["id_zona"] for x in grupo})
        tipos_b = sorted({x["tipo_amenaza"] for x in grupo})
        locs = Counter(x["localidad"] for x in grupo)
        localidad_b = locs.most_common(1)[0][0] if locs else ""
        barrios_agg.append(
            minimizar_publico(
                {
                    "barrio": nom_b,
                    "localidad": localidad_b,
                    "zonas": zonas_b,
                    "tipos_amenaza": tipos_b,
                    "etiquetas_amenaza": [ETIQUETAS_AMENAZA.get(t, t) for t in tipos_b],
                    "inmuebles": inm_sup_barrio.get(nom_b, suprimir(n_inm)),
                    "inmuebles_texto": suprimir_texto(n_inm),
                    "personas": suprimir(n_per),
                    "personas_texto": suprimir_texto(n_per),
                    "nivel_predominante": _nivel_predominante(cnt_niv),
                    "por_nivel": {niv: suprimir(cnt_niv[niv]) for niv in niveles},
                    "por_nivel_texto": {niv: suprimir_texto(cnt_niv[niv]) for niv in niveles},
                }
            )
        )

    tot_niv = {niv: suprimir(sum(1 for x in items if x["nivel"] == niv)) for niv in niveles}
    totales = {
        "inmuebles": suprimir(len(items)),
        "personas": suprimir(sum(x["personas"] for x in items)),
        "por_nivel": tot_niv,
    }
    return zonas_agg, barrios_agg, totales


@router.get("/api/publico/resumen", tags=["publico"], summary="Resumen ciudadano por zona y barrio con k-anonimato (k>=5)")
def obtener_resumen_publico(
    barrio: str | None = Query(default=None, description="Filtrar por nombre de barrio"),
    zona: str | None = Query(default=None, description="Filtrar por id_zona"),
) -> dict[str, Any]:
    """Devuelve conteos agregados con supresión k<5, sin ids de inmueble, coordenadas puntuales ni datos de hogares."""
    zonas_agg, barrios_agg, totales = _construir_agregados_publicos()
    lista_zonas = list(zonas_agg.values())
    if zona:
        lista_zonas = [z for z in lista_zonas if _coincide_filtro_multivalor(z["id_zona"], zona)]
    if barrio:
        q = _norm(barrio)
        barrios_agg = [b for b in barrios_agg if q in _norm(b["barrio"])]

    return {
        "k_anonimato": 5,
        "totales": totales,
        "por_zona": lista_zonas,
        "por_barrio": barrios_agg,
        "recomendaciones": RECOMENDACIONES_AMENAZA,
        "lineas_atencion": LINEAS_ATENCION,
        "canales_alcaldia": CANALES_ALCALDIA,
    }


@router.get("/api/publico/zonas.geojson", tags=["publico"], summary="Polígonos de zonas con conteos agregados y supresión k<5")
def obtener_zonas_publicas_geojson() -> dict[str, Any]:
    """Devuelve únicamente los polígonos de amenaza con conteos agregados por zona y celdas 1..4 suprimidas."""
    geo_raw = _cargar_zonas_raw()
    zonas_agg, _, _ = _construir_agregados_publicos()

    features_pub: list[dict[str, Any]] = []
    for feat in geo_raw.get("features", []):
        props = feat.get("properties", {})
        if props.get("elemento") != "zona":
            continue
        zid = props["id_zona"]
        resumen_z = zonas_agg.get(
            zid,
            {
                "inmuebles": 0,
                "inmuebles_texto": "0",
                "personas": 0,
                "personas_texto": "0",
                "nivel_predominante": "bajo",
                "por_nivel": {"critico": 0, "alto": 0, "medio": 0, "bajo": 0},
                "por_nivel_texto": {"critico": "0", "alto": "0", "medio": "0", "bajo": "0"},
            },
        )
        props_limpias = minimizar_publico(
            {
                **props,
                "inmuebles": resumen_z["inmuebles"],
                "inmuebles_texto": resumen_z["inmuebles_texto"],
                "personas": resumen_z["personas"],
                "personas_texto": resumen_z["personas_texto"],
                "nivel_predominante": resumen_z["nivel_predominante"],
                "por_nivel": resumen_z["por_nivel"],
                "por_nivel_texto": resumen_z["por_nivel_texto"],
            }
        )
        features_pub.append(
            {
                "type": "Feature",
                "geometry": feat["geometry"],
                "properties": props_limpias,
            }
        )

    return {
        "type": "FeatureCollection",
        "features": features_pub,
    }


@router.post(
    "/api/notificaciones/simular",
    tags=["alertas-notificaciones"],
    summary="Simula notificación preventiva a hogares con consentimiento en una zona (funcionario)",
)
def simular_notificaciones(
    cuerpo: SolicitudNotificacion,
    _rol: str = Depends(requiere_funcionario),
) -> dict[str, Any]:
    """Filtra hogares de la zona con acepta_notificaciones=True (Ley 1581), registra en logs/notificaciones.log y retorna conteo."""
    id_zona = cuerpo.id_zona.strip().upper()
    geo_raw = _cargar_zonas_raw()
    zonas_validas = {
        f["properties"]["id_zona"].upper(): f["properties"]["id_zona"]
        for f in geo_raw.get("features", [])
        if f.get("properties", {}).get("id_zona")
    }
    if id_zona not in zonas_validas:
        raise HTTPException(status_code=404, detail=f"Zona '{cuerpo.id_zona}' no encontrada")

    zona_canon = zonas_validas[id_zona]
    inmuebles_clean, hogares_por_inm = _cargar_clean_tablas()
    ids_inm_zona = [iid for iid, r in inmuebles_clean.items() if r.get("id_zona", "").upper() == id_zona]

    hogares_zona: list[dict[str, Any]] = []
    for iid in ids_inm_zona:
        hogares_zona.extend(hogares_por_inm.get(iid, []))

    notificables = hogares_notificables(hogares_zona)
    canales = dict(sorted(Counter(h.get("canal_contacto_preferido") or "Otro" for h in notificables).items()))
    ahora = datetime.now().isoformat(timespec="seconds")

    registro_log = {
        "fecha": ahora,
        "id_zona": zona_canon,
        "simulado": True,
        "envio_real": False,
        "inmuebles_zona": len(ids_inm_zona),
        "hogares_zona": len(hogares_zona),
        "hogares_notificables": len(notificables),
        "excluidos_sin_consentimiento": len(hogares_zona) - len(notificables),
        "por_canal": canales,
    }

    DIR_LOGS.mkdir(parents=True, exist_ok=True)
    ruta_log = DIR_LOGS / "notificaciones.log"
    with open(ruta_log, "a", encoding="utf-8") as f:
        f.write(json.dumps(registro_log, ensure_ascii=False) + "\n")

    return registro_log


@router.get(
    "/api/ficha/{id_inmueble}",
    response_class=HTMLResponse,
    tags=["ficha-familiar"],
    summary="Ficha familiar imprimible C2 en una hoja A4 B/N (funcionario)",
)
def obtener_ficha_familiar(
    id_inmueble: str,
    _rol: str = Depends(requiere_funcionario),
) -> HTMLResponse:
    """Genera HTML imprimible A4 B/N (C2) sin nombre, documento, teléfono, SISBÉN ni tenencia."""
    items, _, _ = _cargar_inmuebles_enriquecidos()
    buscado = id_inmueble.strip().upper()
    inm_res = next((x for x in items if x["id_inmueble"].upper() == buscado), None)
    if inm_res is None:
        raise HTTPException(status_code=404, detail=f"Inmueble '{id_inmueble}' no encontrado")

    inmuebles_clean, _ = _cargar_clean_tablas()
    inm_clean = inmuebles_clean.get(inm_res["id_inmueble"], {})

    razones = _razones_ficha_familiar(inm_res, inm_clean)
    tipo = inm_res["tipo_amenaza"]
    etiqueta_am = ETIQUETAS_AMENAZA.get(tipo, tipo)
    simbolo_niv, nombre_niv = SIMBOLOS_NIVEL.get(inm_res["nivel"], ("●", inm_res["nivel"].upper()))
    puntaje_txt = _fmt_es(inm_res["puntaje"], 1)
    guia = RECOMENDACIONES_AMENAZA.get(tipo, RECOMENDACIONES_AMENAZA["inundacion"])
    lineas_html = _html_lineas_atencion(tipo)
    lote_txt, fecha_txt = _info_lote_activo()

    def _li(items_txt: list[str]) -> str:
        return "\n".join(f"<li>{html.escape(t)}</li>" for t in items_txt)

    razones_html = "\n".join(
        f'<li><span class="num">{idx}.</span><span>{html.escape(r)}</span></li>'
        for idx, r in enumerate(razones, start=1)
    )

    barrio_esc = html.escape(inm_res["barrio"])
    localidad_esc = html.escape(inm_res["localidad"])
    zona_esc = html.escape(inm_res["id_zona"])
    am_esc = html.escape(etiqueta_am)
    fecha_esc = html.escape(fecha_txt)
    # Pie sin jerga: el lote de muestra se llama «datos de ejemplo»
    if lote_txt.lower().startswith("sample"):
        pie_datos = f"Datos de ejemplo · generado el {fecha_txt}"
    else:
        pie_datos = f"Datos del lote {lote_txt} · generado el {fecha_txt}"
    pie_datos_esc = html.escape(pie_datos)
    banda_txt = {
        "critico": "Crítico (70 o más)",
        "alto": "Alto (55 a 69,9)",
        "medio": "Medio (40 a 54,9)",
        "bajo": "Bajo (menos de 40)",
    }.get(inm_res["nivel"], nombre_niv.capitalize())
    puntaje_banda_esc = html.escape(f"{puntaje_txt} de 100 · {banda_txt}")

    documento_html = f"""<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1.0"/>
  <title>Ficha de riesgo de su vivienda — {barrio_esc} ({zona_esc})</title>
  <link rel="stylesheet" href="/css/tokens.css"/>
  <style>
    @page {{
      size: A4 portrait;
      margin: 10mm;
    }}
    * {{
      box-sizing: border-box;
    }}
    body {{
      margin: 0;
      padding: 16px;
      background: #F7F8FA;
      color: #111827;
      font-family: "Public Sans", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      font-size: 13.5px;
      line-height: 1.4;
      font-variant-numeric: tabular-nums;
      display: flex;
      justify-content: center;
    }}
    .hoja-a4 {{
      width: 100%;
      max-width: 190mm;
      background: #FFFFFF;
      border: 1.5px solid #111827;
      border-radius: 6px;
      padding: 18px 20px;
      display: flex;
      flex-direction: column;
      gap: 12px;
    }}
    .encabezado {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      border-bottom: 1.5px solid #111827;
      padding-bottom: 6px;
      font-size: 12px;
      font-weight: 600;
      color: #111827;
    }}
    h1 {{
      margin: 0;
      font-size: 22px;
      line-height: 1.2;
      font-weight: 700;
      color: #111827;
    }}
    .ubicacion {{
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 10px;
      border: 1px solid #374151;
      border-radius: 6px;
      padding: 10px 12px;
      background: #F9FAFB;
    }}
    .campo-etiqueta {{
      display: block;
      font-size: 11px;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.03em;
      color: #374151;
    }}
    .campo-valor {{
      display: block;
      font-size: 14px;
      font-weight: 700;
      color: #111827;
      margin-top: 2px;
    }}
    .bloque-nivel {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      border: 2.5px solid #111827;
      border-radius: 6px;
      padding: 10px 14px;
      background: #F3F4F6;
    }}
    .nivel-titulo {{
      font-size: 18px;
      font-weight: 700;
      color: #111827;
    }}
    .nivel-puntaje {{
      font-size: 28px;
      font-weight: 700;
      color: #111827;
      font-variant-numeric: tabular-nums;
    }}
    h2 {{
      margin: 0 0 6px 0;
      font-size: 15px;
      font-weight: 700;
      color: #111827;
    }}
    .lista-razones {{
      list-style: none;
      margin: 0;
      padding: 0;
      border: 1px solid #374151;
      border-radius: 6px;
    }}
    .lista-razones li {{
      display: flex;
      gap: 8px;
      padding: 8px 12px;
      border-bottom: 1px solid #D1D5DB;
      font-size: 13.5px;
    }}
    .lista-razones li:last-child {{
      border-bottom: none;
    }}
    .lista-razones .num {{
      font-weight: 700;
      min-width: 18px;
    }}
    .guia-grid {{
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 10px;
    }}
    .guia-col {{
      border: 1px solid #374151;
      border-radius: 6px;
      padding: 9px 11px;
    }}
    .guia-col h3 {{
      margin: 0 0 6px 0;
      padding-bottom: 4px;
      border-bottom: 1px solid #374151;
      font-size: 14px;
      font-weight: 700;
    }}
    .guia-col ul {{
      margin: 0;
      padding-left: 16px;
      font-size: 12px;
      line-height: 1.35;
    }}
    .guia-col li {{
      margin-bottom: 4px;
    }}
    .emergencia {{
      border: 2px solid #111827;
      border-radius: 6px;
      padding: 9px 12px;
      font-size: 13px;
      font-weight: 600;
      background: #F9FAFB;
    }}
    .emergencia p {{ margin: 0 0 6px; }}
    .lista-lineas {{ margin: 0 0 8px; padding-left: 18px; font-weight: 500; }}
    .lista-lineas li {{ margin-bottom: 4px; }}
    .pie {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      border-top: 1px solid #374151;
      padding-top: 6px;
      font-size: 11.5px;
      color: #374151;
    }}
    .acciones-pantalla {{
      text-align: right;
    }}
    .btn-imprimir {{
      background: #0F4C81;
      color: #FFFFFF;
      border: none;
      border-radius: 4px;
      padding: 6px 12px;
      font-size: 12.5px;
      font-weight: 600;
      cursor: pointer;
    }}
    @media print {{
      body {{
        background: #FFFFFF !important;
        color: #000000 !important;
        padding: 0 !important;
      }}
      .hoja-a4 {{
        max-width: 100% !important;
        border: 1.5px solid #000000 !important;
        border-radius: 0 !important;
        padding: 8mm !important;
        box-shadow: none !important;
        page-break-inside: avoid;
      }}
      .ubicacion, .bloque-nivel, .emergencia {{
        background: #FFFFFF !important;
        border-color: #000000 !important;
      }}
      .acciones-pantalla {{
        display: none !important;
      }}
    }}
  </style>
</head>
<body>
  <main class="hoja-a4">
    <header class="encabezado">
      <span>Oficina de Gestión del Riesgo — Municipio</span>
      <span>Documento informativo familiar</span>
    </header>

    <div style="display:flex; justify-content:space-between; align-items:center; gap:8px;">
      <h1>Ficha de riesgo de su vivienda</h1>
      <div class="acciones-pantalla">
        <button type="button" class="btn-imprimir" onclick="window.print()">Imprimir hoja A4</button>
      </div>
    </div>

    <section class="ubicacion" aria-label="Ubicación y amenaza">
      <div>
        <span class="campo-etiqueta">Barrio</span>
        <span class="campo-valor">{barrio_esc} ({localidad_esc})</span>
      </div>
      <div>
        <span class="campo-etiqueta">Zona de gestión</span>
        <span class="campo-valor">{zona_esc}</span>
      </div>
      <div>
        <span class="campo-etiqueta">Amenaza principal</span>
        <span class="campo-valor">{am_esc}</span>
      </div>
    </section>

    <section class="bloque-nivel" aria-label="Nivel de riesgo">
      <div class="nivel-titulo">{simbolo_niv} Nivel de riesgo: {nombre_niv}</div>
      <div class="nivel-puntaje">{puntaje_banda_esc}</div>
    </section>

    <section aria-label="Razones del nivel de riesgo">
      <h2>Por qué su vivienda tiene este nivel</h2>
      <ul class="lista-razones">
        {razones_html}
      </ul>
    </section>

    <section aria-label="Qué hacer antes, durante y después">
      <h2>Qué hacer ante {am_esc.lower()}</h2>
      <div class="guia-grid">
        <div class="guia-col">
          <h3>Antes</h3>
          <ul>
            {_li(guia["antes"])}
          </ul>
        </div>
        <div class="guia-col">
          <h3>Durante</h3>
          <ul>
            {_li(guia["durante"])}
          </ul>
        </div>
        <div class="guia-col">
          <h3>Después</h3>
          <ul>
            {_li(guia["despues"])}
          </ul>
        </div>
      </div>
    </section>

    <section class="emergencia" aria-label="A quién llamar en Barranquilla">
      <p>A quién llamar en Barranquilla, según esta amenaza</p>
      {lineas_html}
      <p>Punto de encuentro acordado: ____________________________________ (indicado en la visita).</p>
      <p>Fuente: líneas oficiales de la Alcaldía de Barranquilla.</p>
    </section>

    <footer class="pie">
      <span>{pie_datos_esc}</span>
      <span>Datos sintéticos de demostración · Uso preventivo comunitario · sin datos personales</span>
    </footer>
  </main>
</body>
</html>"""
    return HTMLResponse(content=documento_html)
