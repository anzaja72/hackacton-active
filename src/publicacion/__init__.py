"""Publicación de la vista ciudadana: la app local arma el sitio público y lo sube a Netlify.

El flujo va en un solo sentido: equipo local -> sitio público. El sitio publicado no tiene servidor
ni base de datos, no recibe nada de vuelta y no puede leer el equipo local.

Qué viaja (Ley 1581 de 2012, minimización):
- Las páginas «Mi barrio» y «Terreno 3D» con sus estilos, scripts y fuentes.
- Solo lo que la API local ya entrega SIN sesión (rutas públicas): agregados por zona y barrio con
  supresión k<5, polígonos y cauces, alertas de lluvia por zona y conteos de calidad del lote.
  Se piden sin token a propósito: si una ruta exigiera sesión, la publicación falla.
- Un manifiesto con la fecha, el lote y la huella SHA-256 de cada archivo.

Antes de subir, cada dato se revisa contra los rastros de registros individuales (src/privacidad):
identificadores de inmueble u hogar, coordenadas, puntos, teléfonos, SISBÉN. Si aparece uno, no se publica.
"""
from __future__ import annotations

import hashlib
import io
import json
import shutil
import threading
import time
import zipfile
from datetime import datetime
from pathlib import Path

from src.privacidad import rastros_individuales
from src.rutas import DIR_DATOS

RAIZ = Path(__file__).resolve().parents[2]
DIR_WEB = RAIZ / "web"
DESTINO = RAIZ / "sitio_publico"
DIR_REGISTRO = DIR_DATOS / "publicaciones"
HISTORIAL = DIR_REGISTRO / "historial.jsonl"

# Páginas públicas: «/» abre «Mi barrio».
PAGINAS = ("publico.html", "terreno3d.html")
# Recursos de interfaz que usan esas páginas (rutas relativas a web/).
ACTIVOS = (
    "css/tokens.css", "css/app.css", "css/terreno3d.css",
    "js/comun.js", "js/mapa-base.js", "js/publico.js", "js/terreno3d.js",
    "img/favicon.svg", "img/alcaldia.png", "vendor/tailwind.js",
)
CARPETAS = ("vendor/leaflet", "vendor/fonts", "vendor/three", "datos3d")

# Rutas públicas de la API (sin sesión) -> archivo del sitio. comun.js las lee de /estatico cuando no hay servidor.
DATOS = (
    ("/api/estilos-mapa", "estatico/api/estilos-mapa.json", "colores y símbolos del mapa"),
    ("/api/zonas", "estatico/api/zonas.json", "polígonos de las zonas de amenaza y cauces"),
    ("/api/alertas", "estatico/api/alertas.json", "alertas de lluvia por zona"),
    ("/api/publico/resumen", "estatico/api/publico/resumen.json", "totales por zona y barrio, con «menos de 5»"),
    ("/api/publico/zonas.geojson", "estatico/api/publico/zonas.geojson", "zonas con totales, con «menos de 5»"),
    ("/api/publico/calidad", "estatico/api/publico/calidad.json", "conteos de calidad del lote"),
)
ARCHIVO_PUBLICACION = "estatico/api/publico/publicacion.json"

CABECERAS_HTTP = """/*
  X-Content-Type-Options: nosniff
  X-Frame-Options: DENY
  Referrer-Policy: strict-origin-when-cross-origin
  Permissions-Policy: camera=(), microphone=(), geolocation=()
/estatico/*
  Cache-Control: no-cache
"""
REDIRECCIONES = "/  /publico.html  200\n"

API_NETLIFY = "https://api.netlify.com/api/v1"


class ErrorPublicacion(Exception):
    """La publicación no se hizo; el mensaje dice por qué en lenguaje claro."""


def _leer_env(nombre: str) -> str | None:
    from src.api.auth import _leer_env as leer

    return leer(nombre)


def _sha256(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


def archivos_esperados() -> set[str]:
    """Todos los archivos que puede tener el sitio público (lista cerrada)."""
    esperados = {"index.html", *PAGINAS, *ACTIVOS, ARCHIVO_PUBLICACION, "manifiesto.json", "_headers", "_redirects"}
    esperados |= {destino for _, destino, _ in DATOS}
    for carpeta in CARPETAS:
        esperados |= {p.relative_to(DIR_WEB).as_posix() for p in (DIR_WEB / carpeta).rglob("*") if p.is_file() and p.name != ".DS_Store"}
    return esperados


def revisar_sitio(destino: Path | None = None) -> list[str]:
    """Problemas del sitio armado: archivos fuera de la lista o datos con rastros de registros individuales."""
    destino = Path(destino or DESTINO)
    esperados = archivos_esperados()
    problemas = []
    for ruta in sorted(p for p in destino.rglob("*") if p.is_file()):
        rel = ruta.relative_to(destino).as_posix()
        if rel not in esperados:
            problemas.append(f"{rel}: no está en la lista de archivos públicos")
            continue
        if rel.startswith("estatico/") or rel.endswith(".html"):
            problemas += [f"{rel}: {r}" for r in rastros_individuales(ruta.read_text(encoding="utf-8", errors="ignore"))]
    return problemas


def construir(destino: Path | None = None) -> dict:
    """Arma el sitio público en `destino` y devuelve el manifiesto. Lanza ErrorPublicacion si algo falla."""
    destino = Path(destino or DESTINO)
    from fastapi.testclient import TestClient

    from src.api.app import app

    cliente = TestClient(app)  # sin encabezado de autorización: solo responde lo público
    temporal = destino.with_name(destino.name + ".tmp")
    shutil.rmtree(temporal, ignore_errors=True)
    temporal.mkdir(parents=True)

    for rel in ACTIVOS:
        (temporal / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(DIR_WEB / rel, temporal / rel)
    for rel in PAGINAS:  # marca de sitio publicado: las páginas se pintan siempre en modo ciudadano
        html = (DIR_WEB / rel).read_text(encoding="utf-8")
        if '<html lang="es-CO">' not in html:
            raise ErrorPublicacion(f"web/{rel} no tiene la etiqueta <html lang=\"es-CO\"> esperada.")
        (temporal / rel).write_text(html.replace('<html lang="es-CO">', '<html lang="es-CO" data-sitio="publico">', 1), encoding="utf-8")
    shutil.copy2(temporal / "publico.html", temporal / "index.html")
    for carpeta in CARPETAS:
        shutil.copytree(DIR_WEB / carpeta, temporal / carpeta, ignore=shutil.ignore_patterns(".DS_Store", ".gitkeep"))

    for url, rel, _ in DATOS:
        resp = cliente.get(url)
        if resp.status_code != 200:
            shutil.rmtree(temporal, ignore_errors=True)
            raise ErrorPublicacion(f"{url} respondió {resp.status_code}; la publicación usa solo rutas públicas.")
        (temporal / rel).parent.mkdir(parents=True, exist_ok=True)
        (temporal / rel).write_bytes(resp.content)

    calidad = json.loads((temporal / "estatico/api/publico/calidad.json").read_text(encoding="utf-8"))
    publicacion = {
        "publicado_en": datetime.now().astimezone().isoformat(timespec="seconds"),
        "lote": calidad.get("lote"),
        "lote_estado": calidad.get("estado"),
        "lote_fecha": calidad.get("fecha"),
        "fuente": "Equipo local de Territorio Previene: solo totales por zona y barrio (Ley 1581 de 2012).",
    }
    (temporal / ARCHIVO_PUBLICACION).write_text(json.dumps(publicacion, ensure_ascii=False), encoding="utf-8")
    (temporal / "_headers").write_text(CABECERAS_HTTP, encoding="utf-8")
    (temporal / "_redirects").write_text(REDIRECCIONES, encoding="utf-8")

    problemas = revisar_sitio(temporal)
    if problemas:
        shutil.rmtree(temporal, ignore_errors=True)
        raise ErrorPublicacion("El sitio público no pasó la revisión de privacidad: " + "; ".join(problemas[:5]))

    archivos = {
        p.relative_to(temporal).as_posix(): _sha256(p.read_bytes())
        for p in sorted(temporal.rglob("*")) if p.is_file()
    }
    manifiesto = {
        "version": 1,
        **publicacion,
        "datos": [{"archivo": rel, "origen": url, "contenido": desc} for url, rel, desc in DATOS],
        "archivos": archivos,
        "huella": _sha256(json.dumps(archivos, sort_keys=True).encode()),
    }
    (temporal / "manifiesto.json").write_text(json.dumps(manifiesto, ensure_ascii=False, indent=1), encoding="utf-8")

    shutil.rmtree(destino, ignore_errors=True)
    temporal.rename(destino)
    return manifiesto


def _comprimir(destino: Path) -> bytes:
    memoria = io.BytesIO()
    with zipfile.ZipFile(memoria, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(destino.rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(destino).as_posix())
    return memoria.getvalue()


def _sitio_netlify() -> str | None:
    sitio = _leer_env("NETLIFY_SITE_ID")
    if sitio:
        return sitio
    estado = RAIZ / ".netlify" / "state.json"
    try:
        return json.loads(estado.read_text(encoding="utf-8")).get("siteId") or None
    except (OSError, ValueError):
        return None


def configuracion_netlify() -> dict:
    """Qué falta para subir a Netlify (sin revelar el token)."""
    return {"token": bool(_leer_env("NETLIFY_AUTH_TOKEN")), "sitio": bool(_sitio_netlify())}


def desplegar(destino: Path | None = None, cliente_http=None, espera_s: float = 60) -> dict:
    """Sube el sitio armado a Netlify como despliegue de producción (API de despliegue por ZIP)."""
    destino = Path(destino or DESTINO)
    import httpx

    token = _leer_env("NETLIFY_AUTH_TOKEN")
    sitio = _sitio_netlify()
    if not token or not sitio:
        raise ErrorPublicacion(
            "Falta configurar Netlify: defina NETLIFY_AUTH_TOKEN y NETLIFY_SITE_ID en .env. "
            "El paquete quedó listo en sitio_publico/ y se puede subir a mano."
        )
    if not (destino / "manifiesto.json").exists():
        raise ErrorPublicacion("Primero arme el sitio público.")
    http = cliente_http or httpx.Client(timeout=120)
    cab = {"Authorization": f"Bearer {token}"}
    try:
        r = http.post(f"{API_NETLIFY}/sites/{sitio}/deploys", content=_comprimir(destino),
                      headers={**cab, "Content-Type": "application/zip"})
        if r.status_code >= 400:
            raise ErrorPublicacion(f"Netlify rechazó la publicación ({r.status_code}). Revise el token y el sitio.")
        despliegue = r.json()
        limite = time.monotonic() + espera_s
        while despliegue.get("state") not in ("ready", "error") and time.monotonic() < limite:
            time.sleep(2)
            despliegue = http.get(f"{API_NETLIFY}/deploys/{despliegue['id']}", headers=cab).json()
    except httpx.HTTPError as e:
        raise ErrorPublicacion(f"No hubo conexión con Netlify: {e.__class__.__name__}.") from e
    finally:
        if cliente_http is None:
            http.close()
    if despliegue.get("state") == "error":
        raise ErrorPublicacion("Netlify no pudo procesar el despliegue: " + str(despliegue.get("error_message") or ""))
    return {
        "id": despliegue.get("id"),
        "estado": despliegue.get("state"),
        "url": despliegue.get("ssl_url") or despliegue.get("url"),
    }


def registrar(entrada: dict) -> None:
    """Bitácora local de publicaciones (quién, cuándo, qué lote). Queda solo en este equipo."""
    DIR_REGISTRO.mkdir(parents=True, exist_ok=True)
    with HISTORIAL.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entrada, ensure_ascii=False) + "\n")


def historial(limite: int = 20) -> list[dict]:
    if not HISTORIAL.exists():
        return []
    filas = [json.loads(l) for l in HISTORIAL.read_text(encoding="utf-8").splitlines() if l.strip()]
    return list(reversed(filas))[:limite]


def ultima_publicacion() -> dict | None:
    """Datos públicos de la última publicación (sin quién la hizo)."""
    ruta = DESTINO / ARCHIVO_PUBLICACION
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


_cerrojo = threading.Lock()


def publicar(usuario: str, subir: bool) -> dict:
    """Arma el sitio, lo sube si se pide y deja constancia. Una publicación a la vez."""
    if not _cerrojo.acquire(blocking=False):
        raise ErrorPublicacion("Ya hay una publicación en curso. Espere a que termine.")
    try:
        return _publicar(usuario, subir)
    finally:
        _cerrojo.release()


def _publicar(usuario: str, subir: bool) -> dict:
    manifiesto = construir()
    resultado = {
        "publicado_en": manifiesto["publicado_en"],
        "lote": manifiesto["lote"],
        "lote_estado": manifiesto["lote_estado"],
        "archivos": len(manifiesto["archivos"]),
        "huella": manifiesto["huella"],
        "datos": manifiesto["datos"],
        "subido": False,
        "despliegue": None,
    }
    entrada = {"fecha": manifiesto["publicado_en"], "usuario": usuario, "lote": manifiesto["lote"],
               "huella": manifiesto["huella"], "subido": False}
    try:
        if subir:
            resultado["despliegue"] = desplegar()
            resultado["subido"] = True
            entrada.update(subido=True, url=resultado["despliegue"]["url"], despliegue=resultado["despliegue"]["id"])
    except ErrorPublicacion as e:
        entrada["error"] = str(e)
        raise
    finally:
        registrar(entrada)
    return resultado


__all__ = [
    "DESTINO", "DATOS", "ErrorPublicacion", "archivos_esperados", "configuracion_netlify", "construir",
    "desplegar", "historial", "publicar", "revisar_sitio", "ultima_publicacion",
]
