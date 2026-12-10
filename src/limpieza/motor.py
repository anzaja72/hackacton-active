"""Motor de limpieza y calidad de datos guiado por config/reglas_calidad.yaml.

No contiene reglas, umbrales ni alias fijos en el código: todo se lee del YAML en cada ejecución.
Guarda originales intactos con hash SHA-256, separa limpios/ y cuarentena/, escribe bitácora e informes
validados contra contracts/informe_calidad.schema.json y contracts/bitacora.schema.json.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import re
import shutil
import unicodedata
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from jsonschema import Draft202012Validator
from shapely.geometry import Point, shape

from src.rutas import DIR_CLEAN, DIR_LOTES, DIR_OUT, DIR_RAW  # noqa: F401  (las reexportan otros módulos)

RAIZ = Path(__file__).resolve().parents[2]
RUTA_REGLAS = RAIZ / "config" / "reglas_calidad.yaml"
RUTA_IA_CFG = RAIZ / "config" / "ia_local.yaml"
RUTA_SCHEMA_INFORME = RAIZ / "contracts" / "informe_calidad.schema.json"
RUTA_SCHEMA_BITACORA = RAIZ / "contracts" / "bitacora.schema.json"
RUTA_ZONAS_DEFAULT = DIR_RAW / "zonas_amenaza.geojson"

COLS_BITACORA = [
    "lote", "archivo", "registro", "campo", "valor_anterior", "valor_nuevo",
    "regla", "accion", "destino", "usuario", "fecha",
]
COLS_NUM_INM = [
    "latitud", "longitud", "num_personas", "menores_5", "adultos_mayores",
    "personas_discapacidad", "num_hogares", "eventos_previos",
    "anio_construccion_aprox", "num_pisos", "estrato", "pendiente_terreno_pct",
]
COLS_INT_INM = [
    "num_personas", "menores_5", "adultos_mayores", "personas_discapacidad",
    "num_hogares", "eventos_previos", "anio_construccion_aprox", "num_pisos", "estrato",
]
COLS_CONOCIDAS = {
    "inmuebles": [
        "id_inmueble", "codigo_predial", "direccion_aprox", "barrio", "localidad",
        "latitud", "longitud", "id_zona", "tipo_amenaza", "fuente_amenaza", "nivel_amenaza",
        "distancia_cauce_m", "distancia_vegetacion_m", "pendiente_terreno_pct", "uso",
        "estrato", "tipo_ocupacion", "material_predominante", "num_pisos",
        "anio_construccion_aprox", "estado_estructural", "area_construida_m2",
        "tiene_alcantarillado", "tiene_muro_contencion", "eventos_previos",
        "fecha_ultimo_evento", "num_hogares", "num_personas", "menores_5",
        "adultos_mayores", "personas_discapacidad", "avaluo_catastral_cop", "fecha_ultima_visita",
    ],
    "hogares": [
        "id_hogar", "id_inmueble", "num_personas", "menores_5", "adultos_mayores",
        "personas_discapacidad", "jefe_hogar_sexo", "jefe_hogar_rango_edad", "grupo_sisben",
        "tenencia", "canal_contacto_preferido", "telefono_enmascarado", "acepta_notificaciones",
    ],
    "eventos": [
        "id_evento", "fecha", "tipo_evento", "id_zona", "barrio", "latitud", "longitud",
        "lluvia_mm_24h", "viviendas_afectadas", "viviendas_destruidas",
        "personas_afectadas", "personas_heridas", "atendido_por",
    ],
    "lluvia": ["id_estacion", "fecha_hora", "lluvia_mm"],
}


def cargar_reglas(ruta: Path | str | dict | None = None) -> dict:
    """Carga la configuración de reglas desde YAML (o recibe un dict ya cargado)."""
    if isinstance(ruta, dict):
        return ruta
    p = Path(ruta) if ruta else RUTA_REGLAS
    return yaml.safe_load(p.read_text(encoding="utf-8"))


def sin_tildes(s: object) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", str(s)) if unicodedata.category(c) != "Mn")


def clave(s: object) -> str:
    return re.sub(r"\s+", " ", sin_tildes(s).casefold().strip())


def poligonos(geo: dict) -> list[tuple[dict, object]]:
    return [
        (f["properties"], shape(f["geometry"]))
        for f in geo.get("features", [])
        if f.get("properties", {}).get("elemento") == "zona"
    ]


def catalogo_barrios(geo: dict, cfg: dict) -> list[str]:
    cat_cfg = cfg["parametros"].get("catalogo_barrios", "auto")
    if cat_cfg != "auto" and Path(str(cat_cfg)).exists():
        df_cat = pd.read_csv(cat_cfg, dtype=str)
        col = "barrio" if "barrio" in df_cat.columns else df_cat.columns[0]
        return sorted({str(x).strip() for x in df_cat[col].dropna() if str(x).strip()})
    return sorted({
        b.strip()
        for f in geo.get("features", [])
        for b in str(f.get("properties", {}).get("barrios", "")).split(",")
        if b.strip()
    })


def _sugerir_solo_texto(valor: str, candidatos: list[str], k: int = 3) -> list[dict]:
    kv = clave(valor)
    pares = []
    for c in candidatos:
        punt = difflib.SequenceMatcher(None, kv, clave(c)).ratio()
        pares.append({"candidato": str(c), "puntaje": round(float(punt), 3), "fuente": "texto"})
    pares.sort(key=lambda x: (-x["puntaje"], x["candidato"]))
    return pares[:k]


def sugerir_valores(valor: str, candidatos: list[str], k: int = 3) -> list[dict]:
    """Obtiene hasta k sugerencias usando src.ia_local.sugerencias si está activa, o similitud de texto."""
    if not valor or not candidatos:
        return []
    usar_ia = True
    if RUTA_IA_CFG.exists():
        try:
            ia_cfg = yaml.safe_load(RUTA_IA_CFG.read_text(encoding="utf-8")) or {}
            if ia_cfg.get("activo") is False:
                usar_ia = False
        except Exception:
            usar_ia = False
    if usar_ia:
        try:
            from src.ia_local.sugerencias import sugerir  # importación opcional sin bloquear
            bruto = sugerir(str(valor), list(candidatos), k=k)
            salida = []
            for item in bruto[:k]:
                if isinstance(item, dict):
                    salida.append({
                        "candidato": str(item["candidato"]),
                        "puntaje": round(float(item["puntaje"]), 3),
                        "fuente": str(item.get("fuente", "ia_local")),
                    })
                elif len(item) >= 3:
                    salida.append({"candidato": str(item[0]), "puntaje": round(float(item[1]), 3), "fuente": str(item[2])})
                elif len(item) == 2:
                    salida.append({"candidato": str(item[0]), "puntaje": round(float(item[1]), 3), "fuente": "ia_local"})
            if salida:
                return salida
        except Exception:
            pass
    return _sugerir_solo_texto(str(valor), list(candidatos), k=k)


def _leer_tabla(ruta: Path) -> pd.DataFrame:
    """Lee CSV o XLSX con todas las columnas como texto para preservar códigos de 17 dígitos."""
    suf = ruta.suffix.lower()
    if suf in (".xlsx", ".xls"):
        df = pd.read_excel(ruta, dtype=str, keep_default_na=False, na_values=[""])
    else:
        df = pd.read_csv(ruta, dtype=str, keep_default_na=False, na_values=[""])
    return df


def _sha256_archivo(ruta: Path) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest()


def _huella_lote(huellas_archivos: dict[str, str]) -> str:
    h = hashlib.sha256()
    for nombre in sorted(huellas_archivos):
        h.update(f"{nombre}:{huellas_archivos[nombre]}\n".encode("utf-8"))
    return h.hexdigest()


def verificar_originales(dir_lote: Path | str) -> bool:
    """Verifica que todos los archivos en originales/ conserven intacto su hash SHA-256."""
    orig = Path(dir_lote) / "originales"
    ruta_sha = orig / "sha256.json"
    if not ruta_sha.exists():
        return False
    esperados = json.loads(ruta_sha.read_text(encoding="utf-8"))
    if not esperados:
        return False
    for nombre, digest in esperados.items():
        p = orig / nombre
        if not p.exists() or _sha256_archivo(p) != digest:
            return False
    return True


def _localizar_entrada(dir_in: Path, nombres_base: list[str]) -> Path | None:
    for base in nombres_base:
        for ext in (".csv", ".xlsx"):
            p = dir_in / f"{base}{ext}"
            if p.exists():
                return p
    return None


def _formatear_enteros(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    out = df.copy()
    for c in cols:
        if c in out.columns and pd.api.types.is_numeric_dtype(out[c]):
            s = out[c].dropna()
            if len(s) == 0 or ((s % 1) == 0).all():
                out[c] = out[c].astype("Int64")
    return out


def _validar_informe(inf: dict) -> None:
    if RUTA_SCHEMA_INFORME.exists():
        schema = json.loads(RUTA_SCHEMA_INFORME.read_text(encoding="utf-8"))
        Draft202012Validator(schema).validate(inf)


def _validar_bitacora(filas: list[dict]) -> None:
    if RUTA_SCHEMA_BITACORA.exists():
        schema = json.loads(RUTA_SCHEMA_BITACORA.read_text(encoding="utf-8"))
        validador = Draft202012Validator(schema)
        for fila in filas:
            validador.validate(fila)


def _detalle_legible(ev: dict) -> str:
    campo = ev.get("campo") or ""
    ant = "" if ev.get("valor_anterior") is None else str(ev.get("valor_anterior"))
    nvo = "" if ev.get("valor_nuevo") is None else str(ev.get("valor_nuevo"))
    if campo and ant and nvo:
        return f"{campo}: {ant} -> {nvo}"
    if campo and ant:
        return f"{campo}: {ant}"
    return ant or campo or ev.get("regla", "")


def _escribir_salidas_informe(
    dir_out: Path,
    lote_id: str,
    huella: str,
    archivos_lista: list[str],
    fecha_iso: str,
    cfg: dict,
    filas_bitacora: list[dict],
    detalle_cuarentena: list[dict],
    totales_base: dict,
    c2026: dict,
    estado_forzado: str | None = None,
    aprobado_por: str | None = None,
) -> dict:
    reg_map = {r["id"]: r for r in cfg["reglas"]}
    _validar_bitacora(filas_bitacora)
    df_bit = pd.DataFrame(filas_bitacora, columns=COLS_BITACORA)
    df_bit.to_csv(dir_out / "bitacora_cambios.csv", index=False)

    por_regla = {}
    for r in cfg["reglas"]:
        rid = r["id"]
        sub = df_bit[df_bit["regla"] == rid] if len(df_bit) else df_bit
        por_regla[rid] = {
            "nombre": r["nombre"],
            "severidad": r["severidad"],
            "accion": r["accion"],
            "registros": int(len(sub)),
            "corregidos": int((sub["destino"] == "bitacora").sum()) if len(sub) else 0,
            "marcados": int((sub["destino"] == "marca").sum()) if len(sub) else 0,
            "en_cuarentena": int((sub["destino"] == "cuarentena").sum()) if len(sub) else 0,
        }

    bloq_pend = sum(
        1 for item in detalle_cuarentena
        if item["estado"] == "pendiente" and reg_map[item["regla"]]["severidad"] == "bloquea"
    )
    if estado_forzado:
        estado = estado_forzado
    else:
        estado = "bloqueado" if bloq_pend > 0 else "pendiente_de_aprobacion"

    cuarentena_schema = [
        {
            "archivo": str(it["archivo"]),
            "registro": str(it["registro"]),
            "regla": str(it["regla"]),
            "detalle": str(it["detalle"]),
            "estado": str(it["estado"]),
        }
        for it in detalle_cuarentena
    ]

    totales = {
        "inmuebles_entrada": int(totales_base["inmuebles_entrada"]),
        "inmuebles_limpios": int(totales_base["inmuebles_limpios"]),
        "inmuebles_cuarentena": int(totales_base["inmuebles_cuarentena"]),
        "hogares_limpios": int(totales_base["hogares_limpios"]),
        "eventos_limpios": int(totales_base["eventos_limpios"]),
        "correcciones_automaticas": int((df_bit["destino"] == "bitacora").sum()) if len(df_bit) else 0,
        "marcas": int((df_bit["destino"] == "marca").sum()) if len(df_bit) else 0,
        "registros_en_cuarentena": int(sum(1 for it in detalle_cuarentena if it["estado"] == "pendiente")),
    }

    inf = {
        "lote": {
            "id": str(lote_id),
            "huella": str(huella),
            "archivos": list(archivos_lista),
            "fecha": str(fecha_iso),
            "estado": estado,
            "aprobado_por": aprobado_por,
        },
        "totales": totales,
        "por_regla": por_regla,
        "construcciones_2026": {
            "total": int(c2026["total"]),
            "nunca_visitadas": int(c2026["nunca_visitadas"]),
            "sin_visita_vigente": int(c2026["sin_visita_vigente"]),
        },
        "bloqueantes_pendientes": int(bloq_pend),
        "cuarentena": cuarentena_schema,
    }
    _validar_informe(inf)

    (dir_out / "informe_calidad.json").write_text(
        json.dumps(inf, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    filas_csv = [{"regla": rid, **vals} for rid, vals in por_regla.items()]
    pd.DataFrame(filas_csv).to_csv(dir_out / "informe_calidad.csv", index=False)

    dir_cuar = dir_out / "cuarentena"
    dir_cuar.mkdir(parents=True, exist_ok=True)
    (dir_cuar / "detalle_cuarentena.json").write_text(
        json.dumps(detalle_cuarentena, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    cols_rev = ["id_item", "regla", "severidad", "archivo", "registro", "campo",
                "valor_anterior", "valor_nuevo", "detalle", "estado"]
    df_rev = pd.DataFrame(
        [{k: it.get(k, "") for k in cols_rev} for it in detalle_cuarentena],
        columns=cols_rev,
    )
    df_rev.to_csv(dir_cuar / "lista_revision.csv", index=False)

    # Informe público: solo conteos agregados por regla y totales, sin IDs ni datos de hogares.
    pub = {
        "lote": str(lote_id),
        "estado": estado,
        "fecha": str(fecha_iso),
        "totales": dict(totales),
        "por_regla": {
            rid: {"nombre": v["nombre"], "severidad": v["severidad"], "registros": v["registros"]}
            for rid, v in por_regla.items()
        },
    }
    (dir_out / "informe_calidad_publico.json").write_text(
        json.dumps(pub, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return inf


def procesar_lote(
    dir_in: Path | str,
    lote_id: str = "sample",
    dir_out: Path | str | None = None,
    ruta_reglas: Path | str | dict | None = None,
    ruta_zonas: Path | str | None = None,
    preservar_originales: bool = False,
) -> dict:
    """Ejecuta todas las reglas de calidad del YAML sobre un directorio de entrada y escribe el lote."""
    cfg = cargar_reglas(ruta_reglas)
    P = cfg["parametros"]
    REG = {r["id"]: r for r in cfg["reglas"]}

    dir_in = Path(dir_in)
    dir_out = Path(dir_out) if dir_out else (DIR_LOTES / lote_id)
    dir_out.mkdir(parents=True, exist_ok=True)
    orig = dir_out / "originales"
    orig.mkdir(parents=True, exist_ok=True)

    r_inm = _localizar_entrada(dir_in, ["inmuebles"])
    r_hog = _localizar_entrada(dir_in, ["hogares"]) or _localizar_entrada(DIR_RAW, ["hogares"])
    r_ev = _localizar_entrada(dir_in, ["eventos", "eventos_historicos"]) or _localizar_entrada(DIR_RAW, ["eventos_historicos", "eventos"])
    r_lluvia = _localizar_entrada(dir_in, ["lluvia"])
    r_geo = (
        Path(ruta_zonas) if ruta_zonas
        else (dir_in / "zonas_amenaza.geojson" if (dir_in / "zonas_amenaza.geojson").exists()
              else (dir_in / "zonas.geojson" if (dir_in / "zonas.geojson").exists() else RUTA_ZONAS_DEFAULT))
    )

    if r_inm is None or r_hog is None or r_ev is None:
        raise FileNotFoundError(f"Faltan archivos base en {dir_in}")

    # Copiar originales sin modificar un solo byte y registrar SHA-256
    archivos_origen = [p for p in [r_inm, r_hog, r_ev, r_lluvia] if p is not None and p.parent.resolve() == dir_in.resolve()]
    if (dir_in / "zonas_amenaza.geojson").exists():
        archivos_origen.append(dir_in / "zonas_amenaza.geojson")
    elif (dir_in / "zonas.geojson").exists():
        archivos_origen.append(dir_in / "zonas.geojson")

    ruta_sha = orig / "sha256.json"
    if preservar_originales and ruta_sha.exists():
        huellas = json.loads(ruta_sha.read_text(encoding="utf-8"))
    else:
        huellas = {}
        for src in archivos_origen:
            dst = orig / src.name
            if src.resolve() != dst.resolve():
                shutil.copy2(src, dst)
            huellas[src.name] = _sha256_archivo(dst)
        ruta_sha.write_text(json.dumps(huellas, ensure_ascii=False, indent=2), encoding="utf-8")

    archivos_lista = sorted(huellas.keys())
    huella = _huella_lote(huellas)
    fecha_iso = datetime.now().isoformat(timespec="seconds")

    filas_bitacora: list[dict] = []
    detalle_cuarentena: list[dict] = []

    def add_ev(regla: str, archivo: str, registro: object, campo: str = "",
               antes: object = "", nuevo: object = "", destino: str = "marca",
               sugerencias: list[dict] | None = None) -> None:
        s_ant = "" if pd.isna(antes) else str(antes)
        s_nvo = "" if pd.isna(nuevo) else str(nuevo)
        ev = {
            "lote": str(lote_id),
            "archivo": str(archivo),
            "registro": str(registro),
            "campo": str(campo),
            "valor_anterior": s_ant,
            "valor_nuevo": s_nvo,
            "regla": regla,
            "accion": REG[regla]["accion"],
            "destino": destino,
            "usuario": "sistema",
            "fecha": fecha_iso,
        }
        filas_bitacora.append(ev)
        if destino == "cuarentena":
            detalle_cuarentena.append({
                "id_item": len(detalle_cuarentena),
                "archivo": str(archivo),
                "registro": str(registro),
                "campo": str(campo),
                "valor_anterior": s_ant,
                "valor_nuevo": s_nvo,
                "regla": regla,
                "severidad": REG[regla]["severidad"],
                "detalle": _detalle_legible(ev),
                "estado": "pendiente",
                "sugerencias": sugerencias or [],
            })

    def cargar_tabla(ruta: Path, tipo: str) -> tuple[pd.DataFrame, list[str]]:
        df = _leer_tabla(ruta)
        alias_cfg = cfg.get("alias_columnas", {}).get(tipo, {})
        al = {clave(k): v for k, v in alias_cfg.items()}
        ren = {c: al[clave(c)] for c in df.columns if clave(c) in al and al[clave(c)] not in df.columns}
        for a, b in ren.items():
            add_ev("Q01", tipo, "(columna)", a, a, b, "marca")
        df = df.rename(columns=ren)
        oblig = cfg["esquema"][tipo]["obligatorias"]
        faltan = [c for c in oblig if c not in df.columns]
        conocidas = set(COLS_CONOCIDAS.get(tipo, [])) | set(oblig)
        extras = [c for c in df.columns if c not in conocidas]
        for c in faltan:
            sugs = sugerir_valores(c, extras, k=3) if extras else []
            add_ev("Q01", tipo, "(archivo)", c, "falta", "", "cuarentena", sugerencias=sugs)
        return df, faltan

    inm, f1 = cargar_tabla(r_inm, "inmuebles")
    hog, f2 = cargar_tabla(r_hog, "hogares")
    ev_df, f3 = cargar_tabla(r_ev, "eventos")
    f4: list[str] = []
    lluvia_df = None
    if r_lluvia is not None:
        lluvia_df, f4 = cargar_tabla(r_lluvia, "lluvia")

    dir_limpios = dir_out / "limpios"
    dir_cuar = dir_out / "cuarentena"
    dir_limpios.mkdir(parents=True, exist_ok=True)
    dir_cuar.mkdir(parents=True, exist_ok=True)

    # Si faltan columnas obligatorias (Q01 bloqueante), escribir lote bloqueado válido
    if f1 or f2 or f3 or f4:
        pd.DataFrame(columns=inm.columns).to_csv(dir_limpios / "inmuebles.csv", index=False)
        pd.DataFrame(columns=hog.columns).to_csv(dir_limpios / "hogares.csv", index=False)
        pd.DataFrame(columns=ev_df.columns).to_csv(dir_limpios / "eventos.csv", index=False)
        inm.to_csv(dir_cuar / "inmuebles.csv", index=False)
        hog.to_csv(dir_cuar / "hogares.csv", index=False)
        ev_df.to_csv(dir_cuar / "eventos.csv", index=False)
        return _escribir_salidas_informe(
            dir_out=dir_out,
            lote_id=lote_id,
            huella=huella,
            archivos_lista=archivos_lista,
            fecha_iso=fecha_iso,
            cfg=cfg,
            filas_bitacora=filas_bitacora,
            detalle_cuarentena=detalle_cuarentena,
            totales_base={
                "inmuebles_entrada": len(inm),
                "inmuebles_limpios": 0,
                "inmuebles_cuarentena": len(inm),
                "hogares_limpios": 0,
                "eventos_limpios": 0,
            },
            c2026={"total": 0, "nunca_visitadas": 0, "sin_visita_vigente": 0},
        )

    geo = json.loads(r_geo.read_text(encoding="utf-8"))
    zonas = poligonos(geo)
    ids_zona = {pr["id_zona"] for pr, _ in zonas}
    catalogo = catalogo_barrios(geo, cfg)
    ckeys = {clave(b): b for b in catalogo}
    sinonimos = {clave(k): v for k, v in (P.get("barrio_sinonimos") or {}).items()}

    cuar: dict[tuple[str, str], list[str]] = {}

    def q(archivo: str, rid: str, regla: str) -> None:
        cuar.setdefault((archivo, str(rid)), []).append(regla)

    # --- Q02 tipos / enumeraciones / rangos (inmuebles)
    for c in COLS_NUM_INM:
        if c in inm.columns:
            malos = inm[c].notna() & pd.to_numeric(inm[c], errors="coerce").isna()
            for ix in inm.index[malos]:
                rid = inm.at[ix, "id_inmueble"]
                add_ev("Q02", "inmuebles", rid, c, inm.at[ix, c], "", "cuarentena")
                q("inmuebles", rid, "Q02")
    for c in COLS_NUM_INM:
        if c in inm.columns:
            inm[c] = pd.to_numeric(inm[c], errors="coerce")

    for c, vals in (cfg["esquema"]["inmuebles"].get("enumeraciones") or {}).items():
        if c not in inm.columns:
            continue
        km = {clave(v): v for v in vals}
        for ix, v in inm[c].items():
            if pd.isna(v) or v in vals:
                continue
            rid = inm.at[ix, "id_inmueble"]
            if clave(v) in km:
                add_ev("Q02", "inmuebles", rid, c, v, km[clave(v)], "bitacora")
                inm.at[ix, c] = km[clave(v)]
            else:
                sugs = sugerir_valores(str(v), list(vals), k=3)
                add_ev("Q02", "inmuebles", rid, c, v, "", "cuarentena", sugerencias=sugs)
                q("inmuebles", rid, "Q02")

    for c, (lo, hi) in (cfg["esquema"]["inmuebles"].get("rangos") or {}).items():
        if c in inm.columns:
            for ix in inm.index[(inm[c] < lo) | (inm[c] > hi)]:
                rid = inm.at[ix, "id_inmueble"]
                add_ev("Q02", "inmuebles", rid, c, inm.at[ix, c], "", "cuarentena")
                q("inmuebles", rid, "Q02")

    # --- Q10 duplicados exactos / Q11 casi duplicados (mismo id)
    dup = inm.duplicated(keep="first")
    for rid in inm.loc[dup, "id_inmueble"]:
        add_ev("Q10", "inmuebles", rid, "*", "fila repetida", "eliminada (queda 1)", "bitacora")
    inm = inm[~dup].copy()

    for rid in inm.loc[inm["id_inmueble"].duplicated(keep=False), "id_inmueble"].unique():
        add_ev("Q11", "inmuebles", rid, "id_inmueble", "mismo id, contenido distinto", "", "cuarentena")
        q("inmuebles", rid, "Q11")

    # --- Q20 / Q21 coordenadas
    bb = P["bbox"]

    def dentro(la: float, lo: float) -> bool:
        return bb["lat_min"] <= la <= bb["lat_max"] and bb["lon_min"] <= lo <= bb["lon_max"]

    for ix, r in inm.iterrows():
        if pd.isna(r.latitud) or pd.isna(r.longitud):
            continue
        if not dentro(r.latitud, r.longitud):
            if dentro(r.longitud, r.latitud):
                add_ev("Q20", "inmuebles", r.id_inmueble, "latitud/longitud",
                       f"{r.latitud}/{r.longitud}", f"{r.longitud}/{r.latitud}", "bitacora")
                inm.at[ix, "latitud"], inm.at[ix, "longitud"] = r.longitud, r.latitud
            else:
                add_ev("Q21", "inmuebles", r.id_inmueble, "latitud/longitud",
                       f"{r.latitud}/{r.longitud}", "", "cuarentena")
                q("inmuebles", r.id_inmueble, "Q21")

    # --- Q11 casi duplicados por distancia en metros
    xy = np.c_[inm.latitud.to_numpy(dtype=float) * 111000.0,
               inm.longitud.to_numpy(dtype=float) * 111000.0 * np.cos(np.radians(10.96))]
    idv = inm.id_inmueble.to_numpy()
    fuera_q21 = {i for (a, i), rs in cuar.items() if a == "inmuebles" and "Q21" in rs}
    ok = ~np.isnan(xy).any(axis=1) & ~np.isin(idv, list(fuera_q21))
    dist_max = float(P["distancia_casi_duplicado_m"])
    for a in range(len(xy)):
        if not ok[a]:
            continue
        d = np.sqrt(((xy[a + 1:] - xy[a]) ** 2).sum(axis=1))
        for b in np.where((d < dist_max) & ok[a + 1:])[0] + a + 1:
            if idv[a] != idv[b]:
                add_ev("Q11", "inmuebles", f"{idv[a]}~{idv[b]}", "ubicacion",
                       f"a menos de {P['distancia_casi_duplicado_m']} m", "", "cuarentena")
                q("inmuebles", idv[a], "Q11")

    # --- Q30 / Q31 barrios contra catálogo canónico
    umbral_barrio = float(P["barrio_umbral_similitud"])
    for ix, b in inm["barrio"].items():
        if pd.isna(b):
            continue
        k = clave(b)
        nuevo = sinonimos.get(k) or ckeys.get(k)
        if not nuevo:
            m = difflib.get_close_matches(k, list(ckeys), n=1, cutoff=umbral_barrio)
            nuevo = ckeys[m[0]] if m else None
        rid = inm.at[ix, "id_inmueble"]
        if nuevo is None:
            sugs = sugerir_valores(str(b), catalogo, k=3)
            add_ev("Q31", "inmuebles", rid, "barrio", b, "", "cuarentena", sugerencias=sugs)
            q("inmuebles", rid, "Q31")
        elif nuevo != b:
            add_ev("Q30", "inmuebles", rid, "barrio", b, nuevo, "bitacora")
            inm.at[ix, "barrio"] = nuevo

    # --- Q80 códigos como texto (predial de 17 dígitos)
    if "codigo_predial" in inm.columns:
        largo_pred = int(P["predial_largo"])
        for ix, v in inm["codigo_predial"].items():
            if pd.isna(v):
                continue
            vs = str(v).strip()
            rid = inm.at[ix, "id_inmueble"]
            if re.fullmatch(r"\d+\.0+", vs):
                limpio_v = vs.split(".")[0]
                inm.at[ix, "codigo_predial"] = limpio_v
                add_ev("Q80", "inmuebles", rid, "codigo_predial", vs, limpio_v, "bitacora")
            elif vs != (sin_sep := re.sub(r"[\s\-]", "", vs)) and re.fullmatch(rf"\d{{{largo_pred}}}", sin_sep):
                # «9999901009 2562105» o «99999-01009-2562105»: el código quedó partido con espacios o guiones
                inm.at[ix, "codigo_predial"] = sin_sep
                add_ev("Q80", "inmuebles", rid, "codigo_predial", vs, sin_sep, "bitacora")
            elif not re.fullmatch(rf"\d{{{largo_pred}}}", vs):
                add_ev("Q80", "inmuebles", rid, "codigo_predial", vs, "", "marca")

    # --- Q40 / Q41 vacíos -> imputación conservadora + incierto=True
    inm["incierto"] = False
    for rid_regla, col in [("Q40", "material_predominante"), ("Q41", "estado_estructural")]:
        if col in inm.columns:
            val_imp = P["imputacion_conservadora"][col]
            for ix in inm.index[inm[col].isna()]:
                inm.at[ix, col] = val_imp
                inm.at[ix, "incierto"] = True
                add_ev(rid_regla, "inmuebles", inm.at[ix, "id_inmueble"], col, "", val_imp, "bitacora")

    # --- Q72 zona inexistente, Q60 nivel vs polígono, Q61 inmueble en dos zonas
    vis = pd.to_datetime(inm["fecha_ultima_visita"], errors="coerce") if "fecha_ultima_visita" in inm.columns else pd.Series(pd.NaT, index=inm.index)
    inm["_vis"] = vis
    inm["visita_vigente"] = vis.notna() & (vis.dt.year >= inm["anio_construccion_aprox"])

    for ix, r in inm.iterrows():
        if r.id_zona not in ids_zona:
            add_ev("Q72", "inmuebles", r.id_inmueble, "id_zona", r.id_zona, "", "cuarentena")
            q("inmuebles", r.id_inmueble, "Q72")
            continue
        if pd.isna(r.latitud) or pd.isna(r.longitud):
            continue
        p = Point(r.longitud, r.latitud)
        en = [(pr["id_zona"], pr["nivel_amenaza"]) for pr, g in zonas if g.contains(p)]
        prop = [n for z, n in en if z == r.id_zona]
        npol = "alta" if "alta" in prop else ("media" if "media" in prop else "fuera")
        if (r.nivel_amenaza != "baja" and r.nivel_amenaza != npol) or (r.nivel_amenaza == "baja" and npol != "fuera"):
            add_ev("Q60", "inmuebles", r.id_inmueble, "nivel_amenaza", r.nivel_amenaza, f"poligono={npol}", "marca")
        otras = sorted({z for z, _ in en if z != r.id_zona})
        if otras:
            add_ev("Q61", "inmuebles", r.id_inmueble, "id_zona", r.id_zona, "tambien " + ",".join(otras), "marca")

    # --- Q50 visita antes de construcción y Q52 construcción nueva sin visita vigente
    anio_act = int(P["anio_actual"])
    for ix, r in inm.iterrows():
        if pd.notna(r._vis) and pd.notna(r.anio_construccion_aprox) and r._vis.year < r.anio_construccion_aprox:
            add_ev("Q50", "inmuebles", r.id_inmueble, "fecha_ultima_visita", str(r.fecha_ultima_visita), "no vigente", "marca")
        if pd.notna(r.anio_construccion_aprox) and r.anio_construccion_aprox == anio_act and not r.visita_vigente:
            add_ev("Q52", "inmuebles", r.id_inmueble, "anio_construccion_aprox", int(r.anio_construccion_aprox), "visita prioritaria", "marca")

    # --- hogares: Q02 rangos, Q70 hogar sin inmueble, Q71 inmueble sin hogares, Q81 cuadre
    cols_num_hog = ["num_personas", "menores_5", "adultos_mayores", "personas_discapacidad"]
    for c in cols_num_hog:
        if c in hog.columns:
            malos_h = hog[c].notna() & pd.to_numeric(hog[c], errors="coerce").isna()
            for ix in hog.index[malos_h]:
                hid = hog.at[ix, "id_hogar"]
                add_ev("Q02", "hogares", hid, c, hog.at[ix, c], "", "cuarentena")
                q("hogares", hid, "Q02")
            hog[c] = pd.to_numeric(hog[c], errors="coerce")
    for c, (lo, hi) in (cfg["esquema"]["hogares"].get("rangos") or {}).items():
        if c in hog.columns:
            for ix in hog.index[(hog[c] < lo) | (hog[c] > hi)]:
                hid = hog.at[ix, "id_hogar"]
                add_ev("Q02", "hogares", hid, c, hog.at[ix, c], "", "cuarentena")
                q("hogares", hid, "Q02")

    ids_inm = set(inm["id_inmueble"])
    for ix in hog.index[~hog["id_inmueble"].isin(ids_inm)]:
        hid = hog.at[ix, "id_hogar"]
        add_ev("Q70", "hogares", hid, "id_inmueble", hog.at[ix, "id_inmueble"], "", "cuarentena")
        q("hogares", hid, "Q70")

    hog_validos = hog[hog["id_inmueble"].isin(ids_inm)]
    ag = hog_validos.groupby("id_inmueble").agg(
        nh=("id_hogar", "count"),
        np_=("num_personas", "sum"),
        m5=("menores_5", "sum"),
        am=("adultos_mayores", "sum"),
        dc=("personas_discapacidad", "sum"),
    )
    j = inm.set_index("id_inmueble").join(ag).fillna({"nh": 0, "np_": 0, "m5": 0, "am": 0, "dc": 0})
    tol = float(P["tolerancia_cuadre_personas"])
    for i, r in j.iterrows():
        if r.nh == 0:
            uso_v = r.get("uso", "")
            ocup_v = r.get("tipo_ocupacion", "")
            add_ev("Q71", "inmuebles", i, "uso", uso_v, f"sin hogares ({ocup_v})", "marca")
        if ("inmuebles", i) in cuar:
            continue
        pares = [
            ("num_hogares", "nh"), ("num_personas", "np_"), ("menores_5", "m5"),
            ("adultos_mayores", "am"), ("personas_discapacidad", "dc"),
        ]
        dif = [c for c, k in pares if c in j.columns and pd.notna(r[c]) and abs(r[c] - r[k]) > tol]
        if dif:
            add_ev("Q81", "inmuebles", i, ",".join(dif), "inmueble≠suma hogares", "", "cuarentena")
            q("inmuebles", i, "Q81")

    # --- eventos: Q72 zona inexistente, Q51 evento futuro, Q73 fuera de su zona
    ev_df["_f"] = pd.to_datetime(ev_df["fecha"], errors="coerce")
    for c in ["latitud", "longitud"]:
        if c in ev_df.columns:
            ev_df[c] = pd.to_numeric(ev_df[c], errors="coerce")
    hoy = pd.Timestamp.today().normalize() if P["hoy"] == "auto" else pd.Timestamp(P["hoy"])
    for ix, r in ev_df.iterrows():
        if r.id_zona not in ids_zona:
            add_ev("Q72", "eventos", r.id_evento, "id_zona", r.id_zona, "", "cuarentena")
            q("eventos", r.id_evento, "Q72")
            continue
        if pd.notna(r._f) and r._f > hoy:
            add_ev("Q51", "eventos", r.id_evento, "fecha", r.fecha, "futuro", "cuarentena")
            q("eventos", r.id_evento, "Q51")
        if "latitud" in ev_df.columns and "longitud" in ev_df.columns and pd.notna(r.latitud) and pd.notna(r.longitud):
            pt = Point(r.longitud, r.latitud)
            if not any(g.contains(pt) for pr, g in zonas if pr["id_zona"] == r.id_zona):
                add_ev("Q73", "eventos", r.id_evento, "latitud/longitud", f"{r.latitud}/{r.longitud}", "fuera de su zona", "marca")

    # --- lluvia opcional (Q02 rangos)
    malas_lluvia: set = set()
    if lluvia_df is not None:
        if "lluvia_mm" in lluvia_df.columns:
            malos_l = lluvia_df["lluvia_mm"].notna() & pd.to_numeric(lluvia_df["lluvia_mm"], errors="coerce").isna()
            malas_lluvia |= set(lluvia_df.index[malos_l])
            for ix in lluvia_df.index[malos_l]:
                lid = f"{lluvia_df.at[ix, 'id_estacion']}@{lluvia_df.at[ix, 'fecha_hora']}"
                add_ev("Q02", "lluvia", lid, "lluvia_mm", lluvia_df.at[ix, "lluvia_mm"], "", "cuarentena")
            lluvia_df["lluvia_mm"] = pd.to_numeric(lluvia_df["lluvia_mm"], errors="coerce")
            for c, (lo, hi) in (cfg["esquema"].get("lluvia", {}).get("rangos") or {}).items():
                for ix in lluvia_df.index[(lluvia_df[c] < lo) | (lluvia_df[c] > hi)]:
                    malas_lluvia.add(ix)
                    lid = f"{lluvia_df.at[ix, 'id_estacion']}@{lluvia_df.at[ix, 'fecha_hora']}"
                    add_ev("Q02", "lluvia", lid, c, lluvia_df.at[ix, c], "", "cuarentena")

    # --- separar limpios vs cuarentena
    c2026 = {
        "total": int((inm["anio_construccion_aprox"] == anio_act).sum()),
        "nunca_visitadas": int(((inm["anio_construccion_aprox"] == anio_act) & (inm["fecha_ultima_visita"].isna() if "fecha_ultima_visita" in inm.columns else True)).sum()),
        "sin_visita_vigente": int(((inm["anio_construccion_aprox"] == anio_act) & (~inm["visita_vigente"])).sum()),
    }

    qi = {i for (a, i) in cuar if a == "inmuebles"}
    qh = {i for (a, i) in cuar if a == "hogares"}
    qe = {i for (a, i) in cuar if a == "eventos"}

    inm_sin_aux = _formatear_enteros(inm.drop(columns=["_vis"]), COLS_INT_INM)
    hog_fmt = _formatear_enteros(hog, cols_num_hog)
    ev_sin_aux = ev_df.drop(columns=["_f"])

    inm_l = inm_sin_aux[~inm_sin_aux["id_inmueble"].isin(qi)]
    inm_q = inm_sin_aux[inm_sin_aux["id_inmueble"].isin(qi)]
    hog_l = hog_fmt[~hog_fmt["id_hogar"].isin(qh)]
    hog_q = hog_fmt[hog_fmt["id_hogar"].isin(qh)]
    ev_l = ev_sin_aux[~ev_sin_aux["id_evento"].isin(qe)]
    ev_q = ev_sin_aux[ev_sin_aux["id_evento"].isin(qe)]

    inm_l.to_csv(dir_limpios / "inmuebles.csv", index=False)
    # Lluvia horaria (opcional): la limpia queda con el lote y la usan las alertas al aprobarlo
    if lluvia_df is not None and {"id_estacion", "fecha_hora", "lluvia_mm"} <= set(lluvia_df.columns):
        malas = lluvia_df.index.isin(list(malas_lluvia)) | lluvia_df["lluvia_mm"].isna()
        lluvia_df[~malas].to_csv(dir_limpios / "lluvia.csv", index=False)
        lluvia_df[malas].to_csv(dir_cuar / "lluvia.csv", index=False)
    hog_l.to_csv(dir_limpios / "hogares.csv", index=False)
    ev_l.to_csv(dir_limpios / "eventos.csv", index=False)
    inm_q.to_csv(dir_cuar / "inmuebles.csv", index=False)
    hog_q.to_csv(dir_cuar / "hogares.csv", index=False)
    ev_q.to_csv(dir_cuar / "eventos.csv", index=False)

    totales_base = {
        "inmuebles_entrada": int(len(inm) + dup.sum()),
        "inmuebles_limpios": int(len(inm_l)),
        "inmuebles_cuarentena": int(len(inm_q)),
        "hogares_limpios": int(len(hog_l)),
        "eventos_limpios": int(len(ev_l)),
    }

    return _escribir_salidas_informe(
        dir_out=dir_out,
        lote_id=lote_id,
        huella=huella,
        archivos_lista=archivos_lista,
        fecha_iso=fecha_iso,
        cfg=cfg,
        filas_bitacora=filas_bitacora,
        detalle_cuarentena=detalle_cuarentena,
        totales_base=totales_base,
        c2026=c2026,
    )


def publicar_limpios(dir_lote: Path | str, dir_clean: Path | str | None = None, ruta_zonas: Path | str | None = None) -> None:
    """Copia limpios/ del lote hacia data/clean/ (incluyendo eventos_historicos.csv y zonas_amenaza.geojson)."""
    dir_lote = Path(dir_lote)
    dir_clean = Path(dir_clean) if dir_clean else DIR_CLEAN
    dir_clean.mkdir(parents=True, exist_ok=True)
    limpios = dir_lote / "limpios"
    for f in ("inmuebles.csv", "hogares.csv", "eventos.csv"):
        shutil.copy2(limpios / f, dir_clean / f)
    shutil.copy2(limpios / "eventos.csv", dir_clean / "eventos_historicos.csv")
    # Lluvia del lote si la trae; si no, se quita la de un lote anterior y las alertas usan la de la red (data/raw)
    if (limpios / "lluvia.csv").exists():
        shutil.copy2(limpios / "lluvia.csv", dir_clean / "lluvia.csv")
    else:
        (dir_clean / "lluvia.csv").unlink(missing_ok=True)
    orig_geo = dir_lote / "originales" / "zonas_amenaza.geojson"
    fuente_geo = Path(ruta_zonas) if ruta_zonas else (orig_geo if orig_geo.exists() else RUTA_ZONAS_DEFAULT)
    if fuente_geo.exists():
        shutil.copy2(fuente_geo, dir_clean / "zonas_amenaza.geojson")


def obtener_informe(lote_id: str = "sample", dir_lotes: Path | str | None = None) -> dict:
    base = Path(dir_lotes) if dir_lotes else DIR_LOTES
    ruta = base / lote_id / "informe_calidad.json"
    if not ruta.exists():
        raise FileNotFoundError(f"No existe el lote '{lote_id}'")
    return json.loads(ruta.read_text(encoding="utf-8"))


def obtener_cuarentena(lote_id: str = "sample", dir_lotes: Path | str | None = None) -> list[dict]:
    base = Path(dir_lotes) if dir_lotes else DIR_LOTES
    ruta = base / lote_id / "cuarentena" / "detalle_cuarentena.json"
    if not ruta.exists():
        raise FileNotFoundError(f"No existe cuarentena para el lote '{lote_id}'")
    return json.loads(ruta.read_text(encoding="utf-8"))


def obtener_bitacora(lote_id: str = "sample", dir_lotes: Path | str | None = None) -> list[dict]:
    base = Path(dir_lotes) if dir_lotes else DIR_LOTES
    ruta = base / lote_id / "bitacora_cambios.csv"
    if not ruta.exists():
        raise FileNotFoundError(f"No existe bitácora para el lote '{lote_id}'")
    df = pd.read_csv(ruta, dtype=str, keep_default_na=False)
    return df.to_dict(orient="records")


def obtener_informe_publico(dir_lotes: Path | str | None = None) -> dict:
    """Devuelve el informe público (solo conteos, sin IDs ni hogares) del lote activo o sample."""
    base = Path(dir_lotes) if dir_lotes else DIR_LOTES
    lote_id = "sample"
    ruta_act = base / "activo.json"
    if ruta_act.exists():
        try:
            lote_id = json.loads(ruta_act.read_text(encoding="utf-8")).get("lote_id", "sample")
        except Exception:
            lote_id = "sample"
    ruta_pub = base / lote_id / "informe_calidad_publico.json"
    if not ruta_pub.exists() and (base / "sample" / "informe_calidad_publico.json").exists():
        ruta_pub = base / "sample" / "informe_calidad_publico.json"
    if not ruta_pub.exists():
        raise FileNotFoundError("Aún no hay ningún lote procesado")
    return json.loads(ruta_pub.read_text(encoding="utf-8"))


def listar_lotes(dir_lotes: Path | str | None = None) -> list[dict]:
    base = Path(dir_lotes) if dir_lotes else DIR_LOTES
    if not base.exists():
        return []
    res = []
    for sub in sorted(base.iterdir()):
        if sub.is_dir() and (sub / "informe_calidad.json").exists():
            inf = json.loads((sub / "informe_calidad.json").read_text(encoding="utf-8"))
            res.append({
                "id": inf["lote"]["id"],
                "estado": inf["lote"]["estado"],
                "fecha": inf["lote"]["fecha"],
                "huella": inf["lote"]["huella"],
                "bloqueantes_pendientes": inf["bloqueantes_pendientes"],
                "totales": inf["totales"],
            })
    return res


def resolver_cuarentena(
    lote_id: str,
    registro: str,
    accion: str,
    valor: str | None = None,
    usuario: str = "funcionario",
    regla: str | None = None,
    campo: str | None = None,
    puntaje_sugerencia: float | None = None,
    dir_lotes: Path | str | None = None,
    ruta_reglas: Path | str | dict | None = None,
) -> dict:
    """Aplica decisión del funcionario sobre un registro en cuarentena: aprobar, corregir o excluir."""
    accion_norm = clave(accion).replace(" ", "_")
    if accion_norm in ("aprobar_tal_cual", "aprobar"):
        nuevo_estado = "aprobado"
    elif accion_norm in ("corregir", "aplicar", "aplicar_sugerencia"):
        nuevo_estado = "corregido"
    elif accion_norm == "excluir":
        nuevo_estado = "excluido"
    else:
        raise ValueError(f"Acción inválida: {accion}")

    if nuevo_estado == "corregido" and (valor is None or str(valor).strip() == ""):
        raise ValueError("Para corregir un registro debe indicar el nuevo valor")

    base = Path(dir_lotes) if dir_lotes else DIR_LOTES
    dir_lote = base / lote_id
    inf = obtener_informe(lote_id, dir_lotes=base)
    detalle = obtener_cuarentena(lote_id, dir_lotes=base)
    cfg = cargar_reglas(ruta_reglas)
    reg_map = {r["id"]: r for r in cfg["reglas"]}

    # Buscar ítems coincidentes con el registro (y opcionalmente regla/campo)
    candidatos = [
        it for it in detalle
        if (it["registro"] == registro or it["registro"].split("~")[0] == registro)
        and (regla is None or it["regla"] == regla)
        and (campo is None or it["campo"] == campo)
    ]
    if not candidatos:
        raise KeyError(f"Registro '{registro}' no encontrado en cuarentena del lote '{lote_id}'")

    pendientes = [it for it in candidatos if it["estado"] == "pendiente"]
    objetivo = pendientes[0] if pendientes else candidatos[0]

    # Q01 de columna faltante no puede aprobarse tal cual sin mapear la columna
    if objetivo["regla"] == "Q01" and objetivo["registro"] == "(archivo)":
        if nuevo_estado != "corregido":
            raise ValueError("Una columna obligatoria faltante (Q01) no puede aprobarse ni excluirse; mapéela o corrija el archivo")
        # Si el usuario mapea la columna existente -> columna obligatoria faltante, renombramos en copia de trabajo y reprocesamos
        dir_trab = dir_lote / "_trabajo"
        if dir_trab.exists():
            shutil.rmtree(dir_trab)
        shutil.copytree(dir_lote / "originales", dir_trab)
        if (dir_trab / "sha256.json").exists():
            (dir_trab / "sha256.json").unlink()
        r_arch = _localizar_entrada(dir_trab, [objetivo["archivo"]])
        if r_arch is not None:
            df_t = _leer_tabla(r_arch)
            if str(valor) in df_t.columns:
                df_t = df_t.rename(columns={str(valor): objetivo["campo"]})
                df_t.to_csv(dir_trab / f"{objetivo['archivo']}.csv", index=False)
                if r_arch.suffix.lower() != ".csv":
                    r_arch.unlink()
        nuevo_inf = procesar_lote(dir_trab, lote_id=lote_id, dir_out=dir_lote, ruta_reglas=cfg, preservar_originales=True)
        shutil.rmtree(dir_trab, ignore_errors=True)
        # Registrar también en bitácora la sugerencia/corrección del usuario
        df_b = pd.read_csv(dir_lote / "bitacora_cambios.csv", dtype=str, keep_default_na=False)
        nota_acc = (
            f"sugerencia IA local ({puntaje_sugerencia})"
            if (accion_norm in ("aplicar", "aplicar_sugerencia") or puntaje_sugerencia is not None)
            else "corregir_cuarentena"
        )
        nueva_fila = {
            "lote": lote_id, "archivo": objetivo["archivo"], "registro": "(archivo)",
            "campo": objetivo["campo"], "valor_anterior": str(valor), "valor_nuevo": objetivo["campo"],
            "regla": "Q01", "accion": nota_acc, "destino": "bitacora",
            "usuario": usuario, "fecha": datetime.now().isoformat(timespec="seconds"),
        }
        df_b = pd.concat([df_b, pd.DataFrame([nueva_fila])], ignore_index=True)
        df_b.to_csv(dir_lote / "bitacora_cambios.csv", index=False)
        return obtener_informe(lote_id, dir_lotes=base)

    # No permitir "aprobar tal cual" una regla bloqueante sin corregirla o excluirla
    if nuevo_estado == "aprobado" and reg_map[objetivo["regla"]]["severidad"] == "bloquea":
        raise ValueError(f"La regla {objetivo['regla']} es bloqueante: debe corregir el dato o excluir el registro")

    objetivo["estado"] = nuevo_estado
    if nuevo_estado == "corregido":
        objetivo["valor_nuevo"] = str(valor)

    archivo_t = objetivo["archivo"]
    col_id = {"inmuebles": "id_inmueble", "hogares": "id_hogar", "eventos": "id_evento"}.get(archivo_t, "id_inmueble")
    id_real = objetivo["registro"].split("~")[0]

    ruta_l = dir_lote / "limpios" / f"{archivo_t}.csv"
    ruta_q = dir_lote / "cuarentena" / f"{archivo_t}.csv"
    df_l = pd.read_csv(ruta_l, dtype=str, keep_default_na=False) if ruta_l.exists() else pd.DataFrame()
    df_q = pd.read_csv(ruta_q, dtype=str, keep_default_na=False) if ruta_q.exists() else pd.DataFrame()

    if nuevo_estado == "corregido" and objetivo["campo"] and "," not in objetivo["campo"]:
        for df_target in (df_q, df_l):
            if len(df_target) and col_id in df_target.columns and objetivo["campo"] in df_target.columns:
                df_target.loc[df_target[col_id] == id_real, objetivo["campo"]] = str(valor)

    # Verificar si quedan otros ítems pendientes o excluidos para este mismo (archivo, id_real)
    otros = [
        it for it in detalle
        if it["archivo"] == archivo_t and it["registro"].split("~")[0] == id_real
    ]
    hay_pend_o_excl = any(it["estado"] in ("pendiente", "excluido") for it in otros)

    if not hay_pend_o_excl and len(df_q) and col_id in df_q.columns:
        mover = df_q[df_q[col_id] == id_real]
        if len(mover):
            df_l = pd.concat([df_l, mover], ignore_index=True)
            df_q = df_q[df_q[col_id] != id_real]
    elif any(it["estado"] == "excluido" for it in otros) and len(df_l) and col_id in df_l.columns:
        mover = df_l[df_l[col_id] == id_real]
        if len(mover):
            df_q = pd.concat([df_q, mover], ignore_index=True)
            df_l = df_l[df_l[col_id] != id_real]

    df_l.to_csv(ruta_l, index=False)
    df_q.to_csv(ruta_q, index=False)

    # Registrar decisión del usuario en bitácora
    fecha_dec = datetime.now().isoformat(timespec="seconds")
    if nuevo_estado == "corregido" and (accion_norm in ("aplicar", "aplicar_sugerencia") or puntaje_sugerencia is not None):
        punt_txt = f" ({puntaje_sugerencia:.2f})" if isinstance(puntaje_sugerencia, (int, float)) else ""
        acc_bit = f"sugerencia IA local{punt_txt}"
        dest_bit = "bitacora"
    elif nuevo_estado == "corregido":
        acc_bit = "corregir_cuarentena"
        dest_bit = "bitacora"
    elif nuevo_estado == "aprobado":
        acc_bit = "aprobar_cuarentena"
        dest_bit = "bitacora"
    else:
        acc_bit = "excluir_cuarentena"
        dest_bit = "cuarentena"

    filas_bit = obtener_bitacora(lote_id, dir_lotes=base)
    filas_bit.append({
        "lote": str(lote_id),
        "archivo": archivo_t,
        "registro": str(objetivo["registro"]),
        "campo": str(objetivo["campo"]),
        "valor_anterior": str(objetivo["valor_anterior"]),
        "valor_nuevo": str(valor) if nuevo_estado == "corregido" else str(nuevo_estado),
        "regla": str(objetivo["regla"]),
        "accion": acc_bit,
        "destino": dest_bit,
        "usuario": str(usuario),
        "fecha": fecha_dec,
    })

    df_inm_l = pd.read_csv(dir_lote / "limpios" / "inmuebles.csv", dtype=str)
    df_inm_q = pd.read_csv(dir_lote / "cuarentena" / "inmuebles.csv", dtype=str)
    df_hog_l = pd.read_csv(dir_lote / "limpios" / "hogares.csv", dtype=str)
    df_ev_l = pd.read_csv(dir_lote / "limpios" / "eventos.csv", dtype=str)

    totales_base = {
        "inmuebles_entrada": inf["totales"]["inmuebles_entrada"],
        "inmuebles_limpios": len(df_inm_l),
        "inmuebles_cuarentena": len(df_inm_q),
        "hogares_limpios": len(df_hog_l),
        "eventos_limpios": len(df_ev_l),
    }

    return _escribir_salidas_informe(
        dir_out=dir_lote,
        lote_id=lote_id,
        huella=inf["lote"]["huella"],
        archivos_lista=inf["lote"]["archivos"],
        fecha_iso=inf["lote"]["fecha"],
        cfg=cfg,
        filas_bitacora=filas_bit,
        detalle_cuarentena=detalle,
        totales_base=totales_base,
        c2026=inf["construcciones_2026"],
    )


def _leer_snapshot_resultados(dir_out: Path) -> dict:
    ruta = dir_out / "resultados_inmuebles.csv"
    if not ruta.exists():
        return {"existe": False, "criticos": 0, "personas_critico": 0, "total": 0, "niveles": {}}
    df = pd.read_csv(ruta, dtype=str, keep_default_na=False)
    col_pers = "personas" if "personas" in df.columns else ("num_personas" if "num_personas" in df.columns else None)
    crit = df[df["nivel"] == "critico"] if "nivel" in df.columns else pd.DataFrame()
    pers_c = int(pd.to_numeric(crit[col_pers], errors="coerce").fillna(0).sum()) if (len(crit) and col_pers) else 0
    niveles = dict(zip(df["id_inmueble"], df["nivel"])) if ("id_inmueble" in df.columns and "nivel" in df.columns) else {}
    return {
        "existe": True,
        "criticos": int(len(crit)),
        "personas_critico": pers_c,
        "total": int(len(df)),
        "niveles": niveles,
    }


def aprobar_lote(
    lote_id: str,
    usuario: str = "funcionario",
    dir_lotes: Path | str | None = None,
    dir_clean: Path | str | None = None,
    dir_out: Path | str | None = None,
    recalcular: bool = True,
) -> dict:
    """Aprueba un lote si bloqueantes_pendientes == 0, publica en data/clean, recalcula modelo/plan y versiona."""
    base = Path(dir_lotes) if dir_lotes else DIR_LOTES
    dir_clean_p = Path(dir_clean) if dir_clean else DIR_CLEAN
    dir_out_p = Path(dir_out) if dir_out else DIR_OUT
    dir_lote = base / lote_id

    inf = obtener_informe(lote_id, dir_lotes=base)
    if inf["bloqueantes_pendientes"] > 0:
        raise ValueError(
            f"No se puede aprobar el lote '{lote_id}': tiene {inf['bloqueantes_pendientes']} regla(s) bloqueante(s) pendiente(s)"
        )

    antes = _leer_snapshot_resultados(dir_out_p)
    publicar_limpios(dir_lote, dir_clean=dir_clean_p)

    recalculado_modelo = False
    recalculado_plan = False
    if recalcular:
        try:
            from src.modelo.generar import ejecutar_modelo
            ejecutar_modelo(dir_clean=dir_clean_p, dir_out=dir_out_p)
            recalculado_modelo = True
        except Exception:
            recalculado_modelo = False
        try:
            from src.plan.generar import ejecutar_plan
            ejecutar_plan(dir_clean=dir_clean_p, dir_out=dir_out_p)
            recalculado_plan = True
        except Exception:
            recalculado_plan = False

    despues = _leer_snapshot_resultados(dir_out_p)

    # Actualizar estado del informe y validar schema
    fecha_aprob = datetime.now().isoformat(timespec="seconds")
    inf["lote"]["estado"] = "aprobado"
    inf["lote"]["aprobado_por"] = str(usuario)
    inf["lote"]["fecha"] = fecha_aprob
    _validar_informe(inf)
    (dir_lote / "informe_calidad.json").write_text(
        json.dumps(inf, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    ruta_pub = dir_lote / "informe_calidad_publico.json"
    if ruta_pub.exists():
        pub = json.loads(ruta_pub.read_text(encoding="utf-8"))
        pub["estado"] = "aprobado"
        pub["fecha"] = fecha_aprob
        ruta_pub.write_text(json.dumps(pub, ensure_ascii=False, indent=2), encoding="utf-8")

    # Versionado del lote aprobado
    ruta_ver = base / "versiones.json"
    historial = json.loads(ruta_ver.read_text(encoding="utf-8")) if ruta_ver.exists() else []
    version_ant = historial[-1]["version"] if historial else 0
    version_nva = version_ant + 1
    registro_version = {
        "version": version_nva,
        "lote_id": lote_id,
        "huella": inf["lote"]["huella"],
        "fecha": fecha_aprob,
        "aprobado_por": str(usuario),
        "inmuebles_limpios": inf["totales"]["inmuebles_limpios"],
    }
    historial.append(registro_version)
    ruta_ver.write_text(json.dumps(historial, ensure_ascii=False, indent=2), encoding="utf-8")
    (base / "activo.json").write_text(
        json.dumps(registro_version, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    cambios_nivel = []
    if antes["existe"] and despues["existe"]:
        todos_ids = sorted(set(antes["niveles"]) | set(despues["niveles"]))
        for iid in todos_ids:
            na = antes["niveles"].get(iid, "no_estaba")
            nd = despues["niveles"].get(iid, "excluido")
            if na != nd:
                cambios_nivel.append({"id_inmueble": iid, "antes": na, "despues": nd})

    que_cambio = {
        "version_anterior": version_ant if version_ant > 0 else None,
        "version_nueva": version_nva,
        "inmuebles_antes": antes["total"] if antes["existe"] else inf["totales"]["inmuebles_limpios"],
        "inmuebles_despues": despues["total"] if despues["existe"] else inf["totales"]["inmuebles_limpios"],
        "criticos_antes": antes["criticos"] if antes["existe"] else despues["criticos"],
        "criticos_despues": despues["criticos"],
        "personas_critico_antes": antes["personas_critico"] if antes["existe"] else despues["personas_critico"],
        "personas_critico_despues": despues["personas_critico"],
        "cambiaron_nivel": len(cambios_nivel),
        "detalle_cambios_nivel": cambios_nivel[:50],
        "recalculado_modelo": recalculado_modelo,
        "recalculado_plan": recalculado_plan,
    }

    return {
        "lote": inf["lote"],
        "version": registro_version,
        "totales": inf["totales"],
        "que_cambio": que_cambio,
    }
