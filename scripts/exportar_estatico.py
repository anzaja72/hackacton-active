"""Exporta las respuestas de la API a web/estatico para la publicación en Netlify.

Usa el mismo servidor local (datos sintéticos ya calculados). No inventa cifras.
"""
from __future__ import annotations

import json
import os
import secrets
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from src.api import auth
from src.api.app import app

RAIZ = Path(__file__).resolve().parents[1]
DESTINO = RAIZ / "web" / "estatico"
CLIENTE = TestClient(app)
# Token de servicio solo para esta exportación (no hay token por defecto en la API)
_TOKEN_EXPORTACION = auth._token_esperado() or secrets.token_urlsafe(16)
os.environ["FUNCIONARIO_TOKEN"] = _TOKEN_EXPORTACION
CABECERAS = {"Authorization": "Bearer " + _TOKEN_EXPORTACION}


def _ruta(url: str, sufijo: str) -> Path:
    rel = url.split("?", 1)[0].lstrip("/")
    return DESTINO / f"{rel}{sufijo}"


def guardar_json(url: str, datos) -> None:
    ruta = _ruta(url, ".json")
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")


def guardar_texto(url: str, texto: str, sufijo: str) -> None:
    ruta = _ruta(url, sufijo)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(texto, encoding="utf-8")


# --- Minimización (Ley 1581 de 2012) -------------------------------------------------------------
# La versión estática se publica sin control de acceso real: cualquiera puede leer estos archivos.
# Por eso NO se exporta nada por hogar (SISBÉN, tenencia, teléfono, jefe de hogar, canal de contacto,
# ids de hogar). Solo quedan los totales agregados que la interfaz necesita.
NOTA_HOGARES_ESTATICO = "En la versión pública de demostración no se muestran datos por hogar."
VARIABLES_SOCIALES_SENSIBLES = {"sisben", "tenencia"}
VARIABLE_GENERICA = "vulnerabilidad_social"
FRASE_GENERICA = "Condición socioeconómica prioritaria"


def _generalizar_explicacion(items):
    """Quita sisben/tenencia del desglose: se funden en una sola variable genérica (puntos sumados)."""
    if not isinstance(items, list):
        return items
    salida, acumulado = [], None
    for e in items:
        if e.get("variable") in VARIABLES_SOCIALES_SENSIBLES:
            if acumulado is None:
                acumulado = {**e, "variable": VARIABLE_GENERICA}
                if "frase" in e:
                    acumulado["frase"] = FRASE_GENERICA
                salida.append(acumulado)
            else:
                acumulado["puntos"] = round(float(acumulado.get("puntos", 0)) + float(e.get("puntos", 0)), 1)
        else:
            salida.append(dict(e))
    return salida


def minimizar_inmueble(inm: dict) -> dict:
    """Devuelve el inmueble sin filas por hogar: solo totales agregados."""
    out = dict(inm)
    hogares = out.pop("hogares", None)
    for clave in ("explicacion", "razones"):
        if clave in out:
            out[clave] = _generalizar_explicacion(out[clave])
    if hogares is not None:
        out["hogares_resumen"] = {
            "num_hogares": len(hogares),
            "personas": sum(int(h.get("num_personas") or 0) for h in hogares),
            "menores_5": sum(int(h.get("menores_5") or 0) for h in hogares),
            "adultos_mayores": sum(int(h.get("adultos_mayores") or 0) for h in hogares),
            "personas_discapacidad": sum(int(h.get("personas_discapacidad") or 0) for h in hogares),
            "nota": NOTA_HOGARES_ESTATICO,
        }
    return out


def minimizar_geojson(texto: str) -> str:
    datos = json.loads(texto)
    for f in datos.get("features", []):
        props = f.get("properties") or {}
        for clave in ("explicacion", "razones"):
            if clave in props:
                props[clave] = _generalizar_explicacion(props[clave])
        props.pop("hogares", None)
    return json.dumps(datos, ensure_ascii=False, separators=(",", ":"))


def pedir(url: str, publico: bool = False):
    resp = CLIENTE.get(url, headers={} if publico else CABECERAS)
    if resp.status_code != 200:
        raise SystemExit(f"{url} respondió {resp.status_code}: {resp.text[:240]}")
    return resp


TIPOS_IA = (
    (None, ""),
    ("inundacion", " por inundación"),
    ("deslizamiento", " por deslizamiento (remoción en masa)"),
    ("incendio_forestal", " por incendio de cobertura vegetal"),
)
GRUPOS_IA = (
    ("menores_5", "¿Cuántos niños (menores de 5 años) hay en riesgo crítico{ambito}?"),
    ("adultos_mayores", "¿Cuántos adultos mayores hay en riesgo crítico{ambito}?"),
    ("discapacidad", "¿Cuántas personas con discapacidad hay en riesgo crítico{ambito}?"),
    ("personas", "¿Cuántas personas hay en riesgo crítico{ambito}?"),
)
EJEMPLOS_IA = (
    "¿Cuáles son las zonas prioritarias?",
    "¿Cuánto baja el riesgo con el plan?",
    "¿Por qué INM-00473 es crítico?",
)


def preguntas_ia() -> list[dict]:
    """Preguntas de ejemplo e intenciones frecuentes que se precalculan para la versión sin servidor."""
    from src.ia_local.hechos import _cargar_zonas_info

    lista: list[dict] = [
        {"pregunta": EJEMPLOS_IA[0], "principal": True},
        {"pregunta": EJEMPLOS_IA[1], "principal": True},
        {"pregunta": EJEMPLOS_IA[2], "principal": True},
        {"pregunta": "¿Cuáles son las zonas prioritarias en inundación?", "tipo": "inundacion", "principal": True},
        {"pregunta": "¿Cuáles son las zonas prioritarias en deslizamiento (remoción en masa)?", "tipo": "deslizamiento"},
        {"pregunta": "¿Cuáles son las zonas prioritarias en incendio de cobertura vegetal?", "tipo": "incendio_forestal"},
        {"pregunta": "¿Cuántos inmuebles críticos bajan de nivel si se ejecuta el plan?"},
        {"pregunta": "¿Qué zonas superaron el umbral de lluvia en septiembre de 2026?"},
        {"pregunta": "¿Cuántas construcciones nuevas de 2026 no tienen visita vigente?"},
        {"pregunta": "¿Cuál es el estado de calidad y limpieza del lote de datos?"},
        {"pregunta": "¿Cuántos menores de 5 años, adultos mayores y personas con discapacidad están en riesgo crítico?", "principal": True},
    ]
    for tipo, ambito in TIPOS_IA:
        for grupo, plantilla in GRUPOS_IA:
            lista.append({"pregunta": plantilla.format(ambito=ambito), "tipo": tipo, "grupo": grupo})
    for zona in sorted(_cargar_zonas_info()):
        lista.append({"pregunta": f"¿Cuál es el resumen de riesgo y plan de la zona {zona}?", "zona": zona})
    return lista


def exportar_ia() -> int:
    """Escribe web/estatico/api/ia/respuestas.json con respuestas precalculadas y verificadas.

    Se calculan SIN el modelo de IA (plantillas deterministas) para que sean reproducibles; solo toca
    ese archivo dentro de web/estatico.
    """
    from src.ia_local import configurar_ia, responder_pregunta

    configurar_ia({"activo": False})
    try:
        entradas = []
        for i, item in enumerate(preguntas_ia(), start=1):
            res = responder_pregunta(item["pregunta"])
            if res["intencion"] == "fuera_de_alcance":
                raise SystemExit(f"La pregunta de ejemplo no se reconoce: {item['pregunta']}")
            res["advertencia"] = (
                "Versión de demostración sin servidor: respuesta precalculada con los mismos datos y verificada."
            )
            entradas.append(
                {
                    "id": f"IA{i:02d}",
                    "pregunta": item["pregunta"],
                    "intencion": res["intencion"],
                    "tipo": item.get("tipo"),
                    "grupo": item.get("grupo"),
                    "zona": item.get("zona"),
                    "principal": bool(item.get("principal")),
                    "respuesta": res,
                }
            )
    finally:
        configurar_ia(None)
    guardar_json("/api/ia/respuestas", {"version": 1, "preguntas": entradas})
    return len(entradas)


def exportar_3d() -> bool:
    """Copia el contrato /api/3d/terreno (metadatos del relieve, sin datos de personas) a api/3d/terreno.json."""
    resp = CLIENTE.get("/api/3d/terreno")
    if resp.status_code != 200:
        print(f"AVISO: /api/3d/terreno respondió {resp.status_code}; la vista 3D estática quedará sin terreno. "
              "Genere el relieve con scripts/preparar_dem.py y vuelva a exportar.", file=sys.stderr)
        return False
    guardar_json("/api/3d/terreno", resp.json())
    return True


def main() -> None:
    if "--solo-ia" in sys.argv:
        print(f"Listo: {exportar_ia()} respuestas de IA en {DESTINO / 'api' / 'ia' / 'respuestas.json'}")
        return
    if DESTINO.exists():
        for viejo in DESTINO.rglob("*"):
            if viejo.is_file():
                viejo.unlink()

    publicas = [
        "/api/estilos-mapa",
        "/api/zonas",
        "/api/alertas",
        "/api/publico/resumen",
        "/api/publico/calidad",
        "/api/plan/resumen",
    ]
    for url in publicas:
        guardar_json(url, pedir(url, publico=True).json())

    geo_publico = pedir("/api/publico/zonas.geojson", publico=True)
    guardar_texto("/api/publico/zonas.geojson", geo_publico.text, "")

    privadas = ["/api/indicadores", "/api/plan", "/api/inmuebles", "/api/lotes", "/api/ia/estado"]
    cuerpos = {}
    for url in privadas:
        cuerpos[url] = pedir(url).json()
        if url == "/api/inmuebles":
            cuerpos[url] = [minimizar_inmueble(i) for i in cuerpos[url]]
        guardar_json(url, cuerpos[url])
    # En la versión sin servidor no corre ningún modelo: se informa con honestidad (respuestas precalculadas).
    estado_ia = dict(cuerpos["/api/ia/estado"])
    estado_ia.update(
        {"activo": False, "modo": "plantilla", "modelos_cargados": [], "velocidad_ultima_s": None, "llamadas_externas_ia": 0}
    )
    guardar_json("/api/ia/estado", estado_ia)

    geo = pedir("/api/inmuebles.geojson")
    guardar_texto("/api/inmuebles.geojson", minimizar_geojson(geo.text), "")

    lotes = [l.get("id") for l in cuerpos["/api/lotes"].get("lotes", []) if l.get("id")]
    if "sample" not in lotes:
        lotes.append("sample")
    for lote in lotes:
        base = f"/api/lotes/{lote}"
        for cola in ("/calidad", "/cuarentena", "/bitacora", "/informe"):
            guardar_json(base + cola, pedir(base + cola).json())
        csv = pedir(base + "/informe?formato=csv")
        guardar_texto(base + "/informe", csv.text, ".csv")

    ids = [i["id_inmueble"] for i in cuerpos["/api/inmuebles"]]
    for iid in ids:
        guardar_json(f"/api/inmuebles/{iid}", minimizar_inmueble(pedir(f"/api/inmuebles/{iid}").json()))
        ficha = pedir(f"/api/ficha/{iid}")
        guardar_texto(f"/api/ficha/{iid}", ficha.text, ".html")

    simuladas = {}
    for alerta in pedir("/api/alertas", publico=True).json().get("alertas", []):
        if not alerta.get("tiene_umbral"):
            continue
        zona = alerta["id_zona"]
        resp = CLIENTE.post(
            "/api/notificaciones/simular",
            headers={**CABECERAS, "Content-Type": "application/json"},
            json={"id_zona": zona},
        )
        if resp.status_code != 200:
            raise SystemExit(f"simular {zona} respondió {resp.status_code}: {resp.text[:240]}")
        simuladas[zona] = resp.json()
    guardar_json("/api/notificaciones/simular", simuladas)

    hay_3d = exportar_3d()
    n_ia = exportar_ia()
    print(
        f"Listo: {len(ids)} inmuebles, {len(simuladas)} simulaciones, {n_ia} respuestas de IA"
        f"{' y terreno 3D' if hay_3d else ' (sin terreno 3D)'} en {DESTINO}"
    )


if __name__ == "__main__":
    main()
