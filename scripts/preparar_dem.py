#!/usr/bin/env python3
"""Genera el terreno de la vista 3D (PNG Terrarium, sombreado y terreno.json).

Solo biblioteca estándar. El modo sintetico inventa un relieve suave y lo marca
es_terreno_real=false. No recalcula el riesgo.
"""
from __future__ import annotations

import argparse
import json
import math
import struct
import urllib.request
import zlib
from io import BytesIO
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
ZONAS_DEFECTO = RAIZ / "data" / "raw" / "zonas_amenaza.geojson"
SALIDA_DEFECTO = RAIZ / "data" / "3d"

AVISO = (
    "Terreno real de referencia · datos de riesgo sintéticos. "
    "El relieve no se usa para calcular el puntaje."
)
COPERNICUS = (
    "https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_{celda}_DEM/"
    "Copernicus_DSM_COG_10_{celda}_DEM.tif"
)
CELDAS = ("N10_00_W075_00", "N11_00_W075_00")
SENTINEL = (
    "https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2021_3857/"
    "default/GoogleMapsCompatible/{z}/{y}/{x}.jpg"
)
ATRIB_DEM = (
    "Relieve: Copernicus DEM GLO-30 (DSM, ≈ 30 m). "
    "© Unión Europea, programa Copernicus."
)
ATRIB_FOTO = (
    "Imagen: Sentinel-2 cloudless 2021, EOX (CC BY 4.0), "
    "datos Copernicus Sentinel modificados."
)


def _png(ruta: Path, filas: list[bytes]) -> None:
    alto = len(filas)
    ancho = len(filas[0]) // 3

    def chunk(etiqueta: bytes, datos: bytes) -> bytes:
        return struct.pack(">I", len(datos)) + etiqueta + datos + struct.pack(">I", zlib.crc32(etiqueta + datos) & 0xFFFFFFFF)

    crudo = b"".join(b"\x00" + fila for fila in filas)
    ihdr = struct.pack(">IIBBBBB", ancho, alto, 8, 2, 0, 0, 0)
    ruta.write_bytes(
        b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(crudo, 9)) + chunk(b"IEND", b"")
    )


def _bbox_zonas(ruta: Path) -> tuple[float, float, float, float]:
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    xs: list[float] = []
    ys: list[float] = []

    def caminar(c):
        if isinstance(c, list) and c and isinstance(c[0], (int, float)):
            xs.append(float(c[0]))
            ys.append(float(c[1]))
        elif isinstance(c, list):
            for parte in c:
                caminar(parte)

    for f in datos["features"]:
        caminar(f["geometry"]["coordinates"])
    margen = 0.01
    return min(xs) - margen, min(ys) - margen, max(xs) + margen, max(ys) + margen


def _relieve(ancho: int, alto: int) -> list[list[float]]:
    """Colinas al suroccidente y franja baja al oriente. No es un DEM medido."""
    grilla = []
    for y in range(alto):
        fila = []
        v = y / (alto - 1)
        for x in range(ancho):
            u = x / (ancho - 1)
            colina = 70 * math.exp(-((u - 0.22) ** 2) / 0.02 - ((v - 0.72) ** 2) / 0.03)
            colina += 40 * math.exp(-((u - 0.35) ** 2) / 0.015 - ((v - 0.55) ** 2) / 0.02)
            rio = 4 * (1 - u) ** 1.4
            fila.append(round(2 + colina + rio, 2))
        grilla.append(fila)
    return grilla


def _terrarium(metros: float) -> tuple[int, int, int]:
    valor = metros + 32768
    entero = int(valor)
    frac = valor - entero
    return entero // 256, entero % 256, int(round(frac * 256)) % 256


def _bajar(url: str, destino: Path) -> None:
    if destino.is_file() and destino.stat().st_size > 0:
        return
    destino.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "TerritorioPreviene/1.0"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        destino.write_bytes(resp.read())


def _grilla_copernicus(bbox: tuple[float, float, float, float], crudo: Path) -> list[list[float]]:
    import numpy as np
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.transform import from_bounds
    from rasterio.warp import reproject

    oeste, sur, este, norte = bbox
    lat = (sur + norte) / 2
    ancho = max(2, round((este - oeste) * 111_320 * math.cos(math.radians(lat)) / 30))
    alto = max(2, round((norte - sur) * 110_540 / 30))
    combinado = np.full((alto, ancho), np.nan, dtype="float32")
    destino_tf = from_bounds(oeste, sur, este, norte, ancho, alto)
    for celda in CELDAS:
        ruta = crudo / f"{celda}.tif"
        _bajar(COPERNICUS.format(celda=celda), ruta)
        capa = np.full((alto, ancho), np.nan, dtype="float32")
        with rasterio.open(ruta) as src:
            reproject(
                source=rasterio.band(src, 1),
                destination=capa,
                src_transform=src.transform,
                src_crs=src.crs,
                dst_transform=destino_tf,
                dst_crs="EPSG:4326",
                resampling=Resampling.bilinear,
                src_nodata=src.nodata,
                dst_nodata=np.nan,
            )
        huecos = np.isnan(combinado)
        combinado[huecos] = capa[huecos]
    if np.isnan(combinado).all():
        raise SystemExit("Copernicus no devolvió alturas para esta zona.")
    if np.isnan(combinado).any():
        combinado[np.isnan(combinado)] = float(np.nanmedian(combinado))
    return [[round(float(v), 2) for v in fila] for fila in combinado]


def _tile_frac(lon: float, lat: float, z: int) -> tuple[float, float]:
    n = 2 ** z
    x = (lon + 180) / 360 * n
    lat_r = math.radians(lat)
    y = (1 - math.log(math.tan(lat_r) + 1 / math.cos(lat_r)) / math.pi) / 2 * n
    return x, y


def _sentinel(bbox: tuple[float, float, float, float], salida: Path, z: int = 14) -> None:
    """Imagen satelital alineada al bbox, en lon/lat. Copernicus Sentinel, sin login."""
    import numpy as np
    from PIL import Image

    oeste, sur, este, norte = bbox
    x0, y_n = _tile_frac(oeste, norte, z)
    x1, y_s = _tile_frac(este, sur, z)
    tx0, tx1 = math.floor(x0), math.floor(x1)
    ty0, ty1 = math.floor(y_n), math.floor(y_s)
    mosaico = Image.new("RGB", ((tx1 - tx0 + 1) * 256, (ty1 - ty0 + 1) * 256))
    for tx in range(tx0, tx1 + 1):
        for ty in range(ty0, ty1 + 1):
            url = SENTINEL.format(z=z, y=ty, x=tx)
            req = urllib.request.Request(url, headers={"User-Agent": "TerritorioPreviene/1.0"})
            with urllib.request.urlopen(req, timeout=60) as resp:
                tile = Image.open(BytesIO(resp.read())).convert("RGB")
            mosaico.paste(tile, ((tx - tx0) * 256, (ty - ty0) * 256))
    pixels = np.asarray(mosaico)
    lat_media = (sur + norte) / 2
    ancho_m = (este - oeste) * 111_320 * math.cos(math.radians(lat_media))
    alto_m = (norte - sur) * 110_540
    lado = 1600
    if ancho_m >= alto_m:
        ancho, alto = lado, max(2, round(lado * alto_m / ancho_m))
    else:
        alto, ancho = lado, max(2, round(lado * ancho_m / alto_m))
    lats = np.linspace(norte, sur, alto)
    lons = np.linspace(oeste, este, ancho)
    n = 256 * (2 ** z)
    ys = np.clip(((1 - np.log(np.tan(np.radians(lats)) + 1 / np.cos(np.radians(lats))) / np.pi) / 2 * n - ty0 * 256).astype(int), 0, pixels.shape[0] - 1)
    xs = np.clip(((lons + 180) / 360 * n - tx0 * 256).astype(int), 0, pixels.shape[1] - 1)
    foto = pixels[ys][:, xs]
    salida.mkdir(parents=True, exist_ok=True)
    Image.fromarray(foto, "RGB").save(salida / "orto.jpg", quality=72, optimize=True)
    movil = Image.fromarray(foto, "RGB")
    movil.thumbnail((1024, 1024))
    movil.save(salida / "orto_movil.jpg", quality=70, optimize=True)


def _sombrear(grilla: list[list[float]], metros_x: float, metros_y: float) -> list[bytes]:
    alto = len(grilla)
    ancho = len(grilla[0])
    azimut = math.radians(315)
    altitud = math.radians(42)
    filas = []
    for y in range(alto):
        px = bytearray()
        for x in range(ancho):
            izq = grilla[y][max(0, x - 1)]
            der = grilla[y][min(ancho - 1, x + 1)]
            arr = grilla[max(0, y - 1)][x]
            aba = grilla[min(alto - 1, y + 1)][x]
            dx = (der - izq) / (2 * metros_x)
            dy = (aba - arr) / (2 * metros_y)
            pendiente = math.atan(math.hypot(dx, dy))
            aspecto = math.atan2(dy, -dx)
            luz = math.cos(altitud) * math.cos(pendiente) + math.sin(altitud) * math.sin(pendiente) * math.cos(azimut - aspecto)
            luz = max(0.22, min(1.0, 0.30 + 0.70 * max(0.0, luz)))
            tono = int(210 * luz)
            px += bytes((tono, int(tono * 0.98), int(tono * 0.90)))
        filas.append(bytes(px))
    return filas


def _escribir(salida: Path, grilla: list[list[float]], bbox, real: bool, extra: dict) -> dict:
    oeste, sur, este, norte = bbox
    alto = len(grilla)
    ancho = len(grilla[0])
    plano = [h for fila in grilla for h in fila]
    zmin, zmax = min(plano), max(plano)
    metros_x = (este - oeste) * 111_320 * math.cos(math.radians((sur + norte) / 2)) / ancho
    metros_y = (norte - sur) * 110_540 / alto
    terrarium = []
    for fila in grilla:
        crudo = bytearray()
        for h in fila:
            crudo += bytes(_terrarium(h))
        terrarium.append(bytes(crudo))
    salida.mkdir(parents=True, exist_ok=True)
    _png(salida / "terreno_terrarium.png", terrarium)
    _png(salida / "hillshade.png", _sombrear(grilla, metros_x, metros_y))
    meta = {
        "bbox_lonlat": [round(oeste, 6), round(sur, 6), round(este, 6), round(norte, 6)],
        "ancho_px": ancho,
        "alto_px": alto,
        "z_min_m": zmin,
        "z_max_m": zmax,
        "metros_por_pixel_x": round(metros_x, 3),
        "metros_por_pixel_y": round(metros_y, 3),
        "aviso": AVISO,
        "textura_orto": extra.get("textura_orto"),
        "textura_orto_movil": extra.get("textura_orto_movil"),
        "atribucion_orto": extra.get("atribucion_orto"),
    }
    meta.update({k: extra[k] for k in ("fuente", "tipo_modelo", "es_terreno_real", "atribucion")})
    if not real:
        meta["es_terreno_real"] = False
    (salida / "terreno.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta


def generar(zonas: Path, salida: Path, fuente: str) -> dict:
    if fuente == "archivo":
        raise SystemExit("Para el MDT del IGAC hace falta el GeoTIFF descargado con sesión en Colombia en Mapas.")
    bbox = _bbox_zonas(zonas)
    if fuente == "sintetico":
        grilla = _relieve(180, 220)
        return _escribir(salida, grilla, bbox, False, {
            "fuente": "Relieve sintético de demostración (no es un modelo de elevación medido)",
            "tipo_modelo": "sintético",
            "es_terreno_real": False,
            "atribucion": "Relieve generado para la demostración.",
            "textura_orto": None,
            "textura_orto_movil": None,
            "atribucion_orto": None,
        })
    grilla = _grilla_copernicus(bbox, salida / "crudo")
    try:
        _sentinel(bbox, salida)
        foto = {"textura_orto": "orto.jpg", "textura_orto_movil": "orto_movil.jpg", "atribucion_orto": ATRIB_FOTO}
    except Exception as exc:
        print(f"sin imagen satelital: {exc}")
        foto = {"textura_orto": None, "textura_orto_movil": None, "atribucion_orto": None}
    return _escribir(salida, grilla, bbox, True, {
        "fuente": "Copernicus DEM GLO-30",
        "tipo_modelo": "DSM",
        "es_terreno_real": True,
        "atribucion": ATRIB_DEM,
        **foto,
    })


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--fuente", default="sintetico", choices=["sintetico", "copernicus", "archivo"])
    p.add_argument("--zonas", default=str(ZONAS_DEFECTO))
    p.add_argument("--salida", default=str(SALIDA_DEFECTO))
    args = p.parse_args()
    meta = generar(Path(args.zonas), Path(args.salida), args.fuente)
    print(f"terreno {meta['ancho_px']}x{meta['alto_px']}  z {meta['z_min_m']}..{meta['z_max_m']}  real={meta['es_terreno_real']}")


if __name__ == "__main__":
    main()
