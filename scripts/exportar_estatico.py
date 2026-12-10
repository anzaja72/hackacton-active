"""Exporta el paquete ciudadano a web/estatico para la publicación sin servidor (Netlify).

El paquete se arma a partir de una LISTA EXPLÍCITA de recursos permitidos: agregados por barrio o zona,
polígonos, alertas y recursos de la interfaz. Nada por inmueble ni por hogar: los puntos de inmuebles,
sus fichas y los datos de hogares se sirven solo desde la API local autenticada.

Usa el mismo servidor local (datos sintéticos ya calculados). No inventa cifras.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from src.api import auth
from src.api.app import app
from src.privacidad import suprimir

RAIZ = Path(__file__).resolve().parents[1]
DESTINO = RAIZ / "web" / "estatico"
CLIENTE = TestClient(app)


def cabeceras() -> dict:
    """Token de servicio solo para esta exportación (no hay token por defecto en la API)."""
    token = auth._token_esperado()
    if not token:
        token = secrets.token_urlsafe(16)
        os.environ["FUNCIONARIO_TOKEN"] = token
    return {"Authorization": "Bearer " + token}


# --- Lista de recursos permitidos (Ley 1581 de 2012) ---------------------------------------------
# La versión estática se publica sin control de acceso real: cualquiera puede leer estos archivos.
# Solo se escribe lo que coincide con esta lista (ruta relativa a web/estatico → qué contiene).
RECURSOS_PERMITIDOS: tuple[tuple[str, str], ...] = (
    (r"api/estilos-mapa\.json", "recurso de interfaz: colores y símbolos del mapa"),
    (r"api/zonas\.json", "polígonos de las zonas de amenaza y cauces"),
    (r"api/publico/zonas\.geojson", "polígonos de zonas con agregados suprimidos (k<5)"),
    (r"api/publico/resumen\.json", "agregados por zona y por barrio (k<5), recomendaciones y líneas de atención"),
    (r"api/publico/calidad\.json", "conteos de calidad del lote por regla"),
    (r"api/alertas\.json", "alertas de lluvia por zona"),
    (r"api/plan/resumen\.json", "plan por zona y medida, sin identificadores de inmuebles (k<5)"),
    (r"api/plan\.json", "grupos del plan por zona, sin identificadores de inmuebles (k<5)"),
    (r"api/plan/escenarios\.json", "efecto del plan por escenario para toda la ciudad (k<5)"),
    (r"api/indicadores\.json", "indicadores de toda la ciudad por nivel, meta y validación del modelo"),
    (r"api/lotes\.json", "lista de lotes con sus totales"),
    (r"api/lotes/[A-Za-z0-9_-]+/calidad\.json", "informe de calidad del lote: conteos por regla"),
    (r"api/notificaciones/simular\.json", "simulación de avisos por zona: conteos por canal"),
    (r"api/ia/estado\.json", "estado del asistente en la versión sin servidor"),
    (r"api/ia/respuestas\.json", "respuestas precalculadas del asistente sobre agregados"),
    (r"api/3d/terreno\.json", "metadatos del relieve (sin datos de personas)"),
)
_PERMITIDOS = tuple(re.compile(patron) for patron, _ in RECURSOS_PERMITIDOS)

# Rastros de un registro por inmueble o por hogar. Si aparecen, el paquete no se publica.
PATRONES_PROHIBIDOS: tuple[tuple[str, str], ...] = (
    (r"INM-\d", "identificador de inmueble"),
    (r"HOG-\d", "identificador de hogar"),
    (r"\"(id_inmueble|ids_inmuebles|id_hogar|hogares|hogares_resumen|direccion|direccion_aprox)\"\s*:", "campo por inmueble u hogar"),
    (r"\"(lat|lon|latitud|longitud)\"\s*:", "coordenada de un inmueble"),
    (r"\"type\"\s*:\s*\"(Multi)?Point\"", "geometría de punto"),
    (r"grupo_sisben|\"sisben\"|tenencia|telefono|jefe_hogar|canal_contacto|acepta_notificaciones", "dato del hogar"),
)
_PROHIBIDOS = tuple((re.compile(patron), nombre) for patron, nombre in PATRONES_PROHIBIDOS)


def permitido(relativa: str) -> bool:
    """True si la ruta (relativa a web/estatico, con «/») está en la lista de recursos permitidos."""
    return any(p.fullmatch(relativa) for p in _PERMITIDOS)


def hallazgos_privacidad(relativa: str, texto: str) -> list[str]:
    """Problemas de un archivo del paquete: fuera de la lista o con rastros de registros individuales."""
    problemas = [] if permitido(relativa) else [f"{relativa}: no está en la lista de recursos permitidos"]
    for patron, nombre in _PROHIBIDOS:
        m = patron.search(texto)
        if m:
            problemas.append(f"{relativa}: {nombre} ({m.group(0)[:40]})")
    return problemas


def revisar_paquete(destino: Path = DESTINO) -> list[str]:
    """Revisa TODO el paquete generado (JSON, GeoJSON y cualquier otro archivo)."""
    problemas: list[str] = []
    for ruta in sorted(destino.rglob("*")):
        if ruta.is_file():
            relativa = ruta.relative_to(destino).as_posix()
            problemas += hallazgos_privacidad(relativa, ruta.read_text(encoding="utf-8", errors="ignore"))
    return problemas


def _ruta(url: str, sufijo: str) -> Path:
    rel = url.split("?", 1)[0].lstrip("/")
    return DESTINO / f"{rel}{sufijo}"


def _escribir(url: str, sufijo: str, texto: str) -> None:
    ruta = _ruta(url, sufijo)
    relativa = ruta.relative_to(DESTINO).as_posix()
    problemas = hallazgos_privacidad(relativa, texto)
    if problemas:
        raise SystemExit("El paquete ciudadano no puede incluir este recurso:\n  " + "\n  ".join(problemas))
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(texto, encoding="utf-8")


def guardar_json(url: str, datos) -> None:
    _escribir(url, ".json", json.dumps(datos, ensure_ascii=False))


def guardar_texto(url: str, texto: str, sufijo: str) -> None:
    _escribir(url, sufijo, texto)


CAMPOS_PERSONAS = ("personas_que_salen", "menores_5", "adultos_mayores", "discapacidad")


def suprimir_escenarios(escenarios: dict) -> dict:
    """Conteos de personas menores que 5 se publican como «<5» (misma regla de los agregados públicos)."""
    return {
        clave: {k: (suprimir(int(v)) if k in CAMPOS_PERSONAS else v) for k, v in esc.items()}
        for clave, esc in escenarios.items()
    }


CAMPOS_SIMULACION = ("inmuebles_zona", "hogares_zona", "hogares_notificables", "excluidos_sin_consentimiento")


def suprimir_simulacion(sim: dict) -> dict:
    """Simulación de avisos por zona: los conteos de hogares menores que 5 se publican como «<5»."""
    out = dict(sim)
    for campo in CAMPOS_SIMULACION:
        if campo in out:
            out[campo] = suprimir(int(out[campo]))
    out["por_canal"] = {canal: suprimir(int(n)) for canal, n in (sim.get("por_canal") or {}).items()}
    return out


def pedir(url: str, publico: bool = False):
    resp = CLIENTE.get(url, headers={} if publico else cabeceras())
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
# Solo preguntas sobre agregados: las que piden el detalle de un inmueble se responden en el equipo local.
EJEMPLOS_IA = (
    "¿Cuáles son las zonas prioritarias?",
    "¿Cuánto baja el riesgo con el plan?",
)


def preguntas_ia() -> list[dict]:
    """Preguntas de ejemplo e intenciones frecuentes que se precalculan para la versión sin servidor."""
    from src.ia_local.hechos import _cargar_zonas_info

    lista: list[dict] = [
        {"pregunta": EJEMPLOS_IA[0], "principal": True},
        {"pregunta": EJEMPLOS_IA[1], "principal": True},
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
        for carpeta in sorted((d for d in DESTINO.rglob("*") if d.is_dir()), reverse=True):
            if not any(carpeta.iterdir()):
                carpeta.rmdir()

    # 1. Rutas públicas de la API: ya salen agregadas y con supresión k<5
    for url in (
        "/api/estilos-mapa",
        "/api/zonas",
        "/api/alertas",
        "/api/publico/resumen",
        "/api/publico/calidad",
        "/api/plan/resumen",
    ):
        guardar_json(url, pedir(url, publico=True).json())
    guardar_texto("/api/publico/zonas.geojson", pedir("/api/publico/zonas.geojson", publico=True).text, "")

    # 2. Agregados que la demostración publicada muestra en las pantallas de funcionario.
    #    El plan va como en el resumen público: sin ids de inmuebles y con conteos suprimidos.
    guardar_json("/api/plan", pedir("/api/plan/resumen", publico=True).json()["grupos"])
    guardar_json("/api/plan/escenarios", suprimir_escenarios(pedir("/api/plan/escenarios").json()))
    guardar_json("/api/indicadores", pedir("/api/indicadores").json())

    lotes = pedir("/api/lotes").json()
    guardar_json("/api/lotes", lotes)
    ids_lote = [l.get("id") for l in lotes.get("lotes", []) if l.get("id")]
    if "sample" not in ids_lote:
        ids_lote.append("sample")
    for lote in ids_lote:  # solo el informe de conteos; cuarentena, bitácora e informe por registro no se publican
        guardar_json(f"/api/lotes/{lote}/calidad", pedir(f"/api/lotes/{lote}/calidad").json())

    # En la versión sin servidor no corre ningún modelo: se informa con honestidad (respuestas precalculadas).
    estado_ia = dict(pedir("/api/ia/estado").json())
    estado_ia.update(
        {"activo": False, "modo": "plantilla", "modelos_cargados": [], "velocidad_ultima_s": None, "llamadas_externas_ia": 0}
    )
    guardar_json("/api/ia/estado", estado_ia)

    simuladas = {}
    for alerta in pedir("/api/alertas", publico=True).json().get("alertas", []):
        if not alerta.get("tiene_umbral"):
            continue
        zona = alerta["id_zona"]
        resp = CLIENTE.post(
            "/api/notificaciones/simular",
            headers={**cabeceras(), "Content-Type": "application/json"},
            json={"id_zona": zona},
        )
        if resp.status_code != 200:
            raise SystemExit(f"simular {zona} respondió {resp.status_code}: {resp.text[:240]}")
        simuladas[zona] = suprimir_simulacion(resp.json())
    guardar_json("/api/notificaciones/simular", simuladas)

    hay_3d = exportar_3d()
    n_ia = exportar_ia()

    problemas = revisar_paquete()
    if problemas:
        raise SystemExit("El paquete ciudadano no pasó la revisión de privacidad:\n  " + "\n  ".join(problemas[:20]))
    n_archivos = sum(1 for r in DESTINO.rglob("*") if r.is_file())
    print(
        f"Listo: {n_archivos} recursos permitidos, {len(simuladas)} simulaciones, {n_ia} respuestas de IA"
        f"{' y terreno 3D' if hay_3d else ' (sin terreno 3D)'} en {DESTINO}. Sin registros por inmueble."
    )


if __name__ == "__main__":
    main()
