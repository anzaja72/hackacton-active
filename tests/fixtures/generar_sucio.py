"""Generador determinista de lotes sucios sintéticos para probar las 15 reglas y bloqueantes.

Uso por código:
    dir_sucio, inyecciones, meta = generar_sucio(dir_salida, semilla=42)
Uso por CLI:
    .venv-qvac/bin/python tests/fixtures/generar_sucio.py /tmp/lote_sucio --semilla 42
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from shapely.geometry import Point, shape

RAIZ = Path(__file__).resolve().parents[2]
DIR_RAW = RAIZ / "data" / "raw"


def _filas_limpias_pool(inm: pd.DataFrame, geo: dict) -> list[int]:
    """Selecciona índices de inmuebles sin anomalías previas en el sample para garantizar deltas exactos con cualquier semilla."""
    zonas = [
        (f["properties"], shape(f["geometry"]))
        for f in geo["features"]
        if f["properties"].get("elemento") == "zona"
    ]
    dup = inm.duplicated(keep=False)
    catalogo = {
        b.strip()
        for f in geo["features"]
        for b in str(f["properties"].get("barrios", "")).split(",")
        if b.strip()
    }
    candidatos = []
    for ix, r in inm.iterrows():
        if dup.loc[ix]:
            continue
        try:
            la, lo = float(r["latitud"]), float(r["longitud"])
            anio = int(r["anio_construccion_aprox"])
            nh = int(r["num_hogares"])
        except Exception:
            continue
        if not (10.90 <= la <= 11.07 and -74.88 <= lo <= -74.75):
            continue
        if r["barrio"] not in catalogo:
            continue
        if pd.isna(r["material_predominante"]) or pd.isna(r["estado_estructural"]):
            continue
        if anio >= 2026 or nh <= 0:
            continue
        if pd.notna(r["fecha_ultima_visita"]):
            vis = pd.to_datetime(r["fecha_ultima_visita"], errors="coerce")
            if pd.isna(vis) or vis.year < anio:
                continue
        pt = Point(lo, la)
        en = [(pr["id_zona"], pr["nivel_amenaza"]) for pr, g in zonas if g.contains(pt)]
        otras = {z for z, _ in en if z != r["id_zona"]}
        prop = [n for z, n in en if z == r["id_zona"]]
        npol = "alta" if "alta" in prop else ("media" if "media" in prop else "fuera")
        incoh = (r["nivel_amenaza"] != "baja" and r["nivel_amenaza"] != npol) or (
            r["nivel_amenaza"] == "baja" and npol != "fuera"
        )
        if otras or incoh:
            continue
        candidatos.append(int(ix))
    return candidatos


def _eventos_limpios_pool(ev: pd.DataFrame, geo: dict) -> list[int]:
    zonas = [
        (f["properties"], shape(f["geometry"]))
        for f in geo["features"]
        if f["properties"].get("elemento") == "zona"
    ]
    fechas = pd.to_datetime(ev["fecha"], errors="coerce")
    candidatos = []
    for ix, r in ev.iterrows():
        if pd.isna(fechas.loc[ix]) or fechas.loc[ix] > pd.Timestamp("2026-12-01"):
            continue
        try:
            pt = Point(float(r["longitud"]), float(r["latitud"]))
        except Exception:
            continue
        if any(g.contains(pt) for pr, g in zonas if pr["id_zona"] == r["id_zona"]):
            candidatos.append(int(ix))
    return candidatos


def generar_sucio(
    dir_salida: Path | str | None = None,
    semilla: int = 42,
    dir_base: Path | str = DIR_RAW,
    faltar_columna_obligatoria: bool = False,
) -> tuple[Path, dict[str, int], dict]:
    """Genera un lote sucio sintético determinista cubriendo las 15 reglas probadas + bloqueantes."""
    rng = np.random.default_rng(semilla)
    dir_base = Path(dir_base)
    destino = Path(dir_salida) if dir_salida else (RAIZ / "lotes" / f"_sucio_seed_{semilla}")
    destino.mkdir(parents=True, exist_ok=True)

    inm = pd.read_csv(dir_base / "inmuebles.csv", dtype=str, keep_default_na=False, na_values=[""])
    hog = pd.read_csv(dir_base / "hogares.csv", dtype=str, keep_default_na=False, na_values=[""])
    r_ev = dir_base / "eventos.csv" if (dir_base / "eventos.csv").exists() else (dir_base / "eventos_historicos.csv")
    ev = pd.read_csv(r_ev, dtype=str, keep_default_na=False, na_values=[""])
    geo = json.loads((dir_base / "zonas_amenaza.geojson").read_text(encoding="utf-8"))

    pool = _filas_limpias_pool(inm, geo)
    usados: set[int] = set()

    def elegir(n: int, filtro=None) -> list[int]:
        disp = [i for i in pool if i not in usados and (filtro is None or filtro(inm.loc[i]))]
        sel = [int(i) for i in rng.choice(disp, n, replace=False)]
        usados.update(sel)
        return sel

    inyecciones: dict[str, int] = {}

    # Q10: 3 duplicados exactos
    dups = elegir(3)
    inyecciones["Q10"] = 3
    inm = pd.concat([inm, inm.loc[dups]], ignore_index=True)

    # Q11: 1 mismo id_inmueble con contenido distinto
    r_q11 = elegir(1)[0]
    copia_q11 = inm.loc[[r_q11]].copy()
    copia_q11["num_personas"] = str(int(copia_q11["num_personas"].iloc[0]) + 1)
    inm = pd.concat([inm, copia_q11], ignore_index=True)
    inyecciones["Q11"] = 1

    # Q20: 4 coordenadas lat/lon invertidas
    sw = elegir(4)
    inm.loc[sw, ["latitud", "longitud"]] = inm.loc[sw, ["longitud", "latitud"]].values
    inyecciones["Q20"] = 4

    # Q21: 2 coordenadas fuera del área del municipio (bloqueante)
    fo = elegir(2)
    inm.loc[fo, "latitud"] = "4.6097"
    inm.loc[fo, "longitud"] = "-74.0817"
    inyecciones["Q21"] = 2

    # Q30 (4 normalizables) y Q31 (1 desconocido con sugerencia de IA local)
    b_idx = elegir(5)
    barrios_sucios = ["  san isidro ", "SAN ISIDRÓ", "Sn Isidro", "Villa Del Sol", "Esperansa Alta Xyz"]
    for idx_fila, val_b in zip(b_idx, barrios_sucios):
        inm.loc[idx_fila, "barrio"] = val_b
    inyecciones["Q30"] = 4
    inyecciones["Q31"] = 1

    # Q40 (3 vacíos de material) y Q41 (2 vacíos de estado)
    m_idx = elegir(3)
    inm.loc[m_idx, "material_predominante"] = np.nan
    inyecciones["Q40"] = 3

    e_idx = elegir(2)
    inm.loc[e_idx, "estado_estructural"] = np.nan
    inyecciones["Q41"] = 2

    # Q02: 1 enumeración normalizable ("malo "), 1 enumeración inválida ("Pesimo"), 1 rango inválido ("-3")
    s_idx = elegir(2)
    inm.loc[s_idx[0], "estado_estructural"] = "malo "
    inm.loc[s_idx[1], "estado_estructural"] = "Pesimo"
    rg_idx = elegir(1)[0]
    inm.loc[rg_idx, "num_personas"] = "-3"
    inyecciones["Q02"] = 3

    # Q72: 2 zonas inexistentes (1 en inmuebles + 1 en eventos; bloqueante)
    z_idx = elegir(1)[0]
    inm.loc[z_idx, "id_zona"] = "ZX-99"
    inyecciones["Q72"] = 2

    # Q50: 1 visita anterior al año de construcción
    vv_idx = elegir(1, filtro=lambda r: pd.isna(r["fecha_ultima_visita"]) and int(r["anio_construccion_aprox"]) > 1995)[0]
    inm.loc[vv_idx, "fecha_ultima_visita"] = "1990-01-01"
    inyecciones["Q50"] = 1

    # Q81: 2 descuadres entre inmueble y suma de sus hogares
    cu_idx = elegir(2)
    inm.loc[cu_idx, "num_personas"] = (inm.loc[cu_idx, "num_personas"].astype(int) + 2).astype(str)
    inyecciones["Q81"] = 2

    # Q01: 4 columnas renombradas con alias conocidos (o +1 columna obligatoria renombrada sin alias si se pide)
    renombres = {"latitud": "lat", "longitud": "lon", "material_predominante": "material", "id_zona": "zona"}
    if faltar_columna_obligatoria:
        renombres["num_personas"] = "No. personas"
        inyecciones["Q01"] = 5
    else:
        inyecciones["Q01"] = 4
    inm = inm.rename(columns=renombres)

    # Q70: 2 hogares huérfanos cuyo inmueble no existe (bloqueante)
    hog_extra = hog.head(2).copy()
    hog_extra["id_hogar"] = ["HOG-90001", "HOG-90002"]
    hog_extra["id_inmueble"] = "INM-99999"
    hog = pd.concat([hog, hog_extra], ignore_index=True)
    inyecciones["Q70"] = 2

    # Q51 (1 evento futuro) y segunda mitad de Q72 (1 evento con zona inexistente) sobre eventos limpios
    pool_ev = _eventos_limpios_pool(ev, geo)
    ev_sel = [int(i) for i in rng.choice(pool_ev, 2, replace=False)]
    ev.loc[ev_sel[0], "fecha"] = "2027-05-01"
    inyecciones["Q51"] = 1
    ev.loc[ev_sel[1], "id_zona"] = "ZX-99"

    inm.to_csv(destino / "inmuebles.csv", index=False)
    hog.to_csv(destino / "hogares.csv", index=False)
    ev.to_csv(destino / "eventos.csv", index=False)

    meta = {
        "semilla": semilla,
        "dir_salida": str(destino),
        "id_rango_q02": str(inm.loc[rg_idx, "id_inmueble"]),
        "id_enum_q02": str(inm.loc[s_idx[1], "id_inmueble"]),
        "id_barrio_q31": str(inm.loc[b_idx[4], "id_inmueble"]),
        "id_zona_q72": str(inm.loc[z_idx, "id_inmueble"]),
    }
    return destino, inyecciones, meta


generar_lote_sucio = generar_sucio


def main() -> None:
    parser = argparse.ArgumentParser(description="Genera un lote sucio determinista para pruebas de limpieza.")
    parser.add_argument("dir_salida", nargs="?", default=None, help="Carpeta donde escribir los CSV sucios")
    parser.add_argument("--semilla", type=int, default=42, help="Semilla aleatoria determinista")
    parser.add_argument("--faltar-columna", action="store_true", help="Renombra num_personas fuera de alias para bloquear por Q01")
    args = parser.parse_args()
    ruta, inj, meta = generar_sucio(
        dir_salida=args.dir_salida,
        semilla=args.semilla,
        faltar_columna_obligatoria=args.faltar_columna,
    )
    print(json.dumps({"dir_salida": str(ruta), "inyecciones": inj, "meta": meta}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
