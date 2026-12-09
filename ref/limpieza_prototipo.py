"""PROTOTIPO PRELIMINAR del componente de limpieza (datos sinteticos del sample).
Lee config/reglas_calidad.yaml (reglas, severidades, umbrales y alias NO estan en el codigo), valida y limpia un lote
de inmuebles/hogares/eventos y escribe: originales intactos, limpios, cuarentena, bitacora e informe de calidad.
Uso:  python limpieza_prototipo.py sample          -> lote del sample (cifras de la auditoria)
      python limpieza_prototipo.py sucio           -> genera un archivo sucio sintetico, lo procesa y verifica los deltas
Requiere pandas, shapely, pyyaml."""
import difflib, hashlib, json, os, re, shutil, sys, unicodedata
import numpy as np, pandas as pd, yaml
from shapely.geometry import shape, Point

B = os.path.dirname(os.path.abspath(__file__))
SAMPLE = next(d for d in (f"{B}/sample", f"{B}/../data/raw") if os.path.isdir(d))   # carpeta del sample (en el paquete: data/raw)
CFG = yaml.safe_load(open(f"{B}/config/reglas_calidad.yaml", encoding="utf-8"))
P = CFG["parametros"]; REG = {r["id"]: r for r in CFG["reglas"]}

def sin_tildes(s): return "".join(c for c in unicodedata.normalize("NFD", str(s)) if unicodedata.category(c) != "Mn")
def clave(s): return re.sub(r"\s+", " ", sin_tildes(s).casefold().strip())

class Lote:
    def __init__(self, nombre): self.nombre = nombre; self.ev = []   # evidencias
    def add(self, regla, archivo, registro, campo="", antes="", nuevo="", destino="marca"):
        self.ev.append(dict(regla=regla, archivo=archivo, registro=registro, campo=campo, valor_anterior=antes,
                            valor_nuevo=nuevo, accion=REG[regla]["accion"], severidad=REG[regla]["severidad"], destino=destino))

def cargar(ruta, archivo, L):
    """lee CSV (o XLSX) con codigos como texto y aplica alias de columnas (Q01)."""
    df = pd.read_csv(ruta, dtype=str, keep_default_na=False, na_values=[""]) if ruta.endswith(".csv") else pd.read_excel(ruta, dtype=str)
    al = {clave(k): v for k, v in CFG["alias_columnas"][archivo].items()}
    ren = {c: al[clave(c)] for c in df.columns if clave(c) in al and al[clave(c)] not in df.columns}
    for a, b in ren.items(): L.add("Q01", archivo, "(columna)", a, a, b, "marca")
    df = df.rename(columns=ren)
    faltan = [c for c in CFG["esquema"][archivo]["obligatorias"] if c not in df.columns]
    for c in faltan: L.add("Q01", archivo, "(archivo)", c, "falta", "", "cuarentena")
    return df, faltan

def num(df, cols):
    for c in cols:
        if c in df.columns: df[c] = pd.to_numeric(df[c], errors="coerce")

def poligonos(geo):
    return [(f["properties"], shape(f["geometry"])) for f in geo["features"] if f["properties"]["elemento"] == "zona"]

def procesar(dir_in, nombre, geo, dir_out):
    L = Lote(nombre); os.makedirs(dir_out, exist_ok=True); orig = f"{dir_out}/originales"; os.makedirs(orig, exist_ok=True)
    for f in ["inmuebles", "hogares", "eventos"]: shutil.copy(f"{dir_in}/{f}.csv", f"{orig}/{f}.csv")   # originales sin cambios
    inm, f1 = cargar(f"{dir_in}/inmuebles.csv", "inmuebles", L); hog, f2 = cargar(f"{dir_in}/hogares.csv", "hogares", L)
    ev, f3 = cargar(f"{dir_in}/eventos.csv", "eventos", L)
    if f1 or f2 or f3: return L, None, None, None, True      # Q01 bloquea
    zonas = poligonos(geo); ids_zona = {p["id_zona"] for p, _ in zonas}
    catalogo = sorted({b.strip() for f in geo["features"] for b in str(f["properties"].get("barrios", "")).split(",") if b.strip()})
    ckeys = {clave(b): b for b in catalogo}
    ncols = ["latitud", "longitud", "num_personas", "menores_5", "adultos_mayores", "personas_discapacidad", "num_hogares",
             "eventos_previos", "anio_construccion_aprox", "num_pisos", "estrato", "pendiente_terreno_pct"]
    # --- Q02 tipos / enumeraciones / rangos (inmuebles)
    cuar = {}                                                    # (archivo, id) -> [reglas]
    def q(archivo, rid, regla): cuar.setdefault((archivo, rid), []).append(regla)
    for c in ncols:
        if c in inm.columns:
            malos = inm[c].notna() & pd.to_numeric(inm[c], errors="coerce").isna()
            for i in inm.loc[malos, "id_inmueble"]: L.add("Q02", "inmuebles", i, c, inm.loc[inm.id_inmueble == i, c].iloc[0], "", "cuarentena"); q("inmuebles", i, "Q02")
    num(inm, ncols)
    for c, vals in CFG["esquema"]["inmuebles"]["enumeraciones"].items():
        if c not in inm.columns: continue
        km = {clave(v): v for v in vals}
        for ix, v in inm[c].items():
            if pd.isna(v) or v in vals: continue
            if clave(v) in km: L.add("Q02", "inmuebles", inm.at[ix, "id_inmueble"], c, v, km[clave(v)], "bitacora"); inm.at[ix, c] = km[clave(v)]
            else: L.add("Q02", "inmuebles", inm.at[ix, "id_inmueble"], c, v, "", "cuarentena"); q("inmuebles", inm.at[ix, "id_inmueble"], "Q02")
    for c, (lo, hi) in CFG["esquema"]["inmuebles"]["rangos"].items():
        if c in inm.columns:
            for ix in inm.index[(inm[c] < lo) | (inm[c] > hi)]:
                L.add("Q02", "inmuebles", inm.at[ix, "id_inmueble"], c, inm.at[ix, c], "", "cuarentena"); q("inmuebles", inm.at[ix, "id_inmueble"], "Q02")
    # --- Q10 duplicados exactos / Q11 casi duplicados
    dup = inm.duplicated(keep="first")
    for i in inm.loc[dup, "id_inmueble"]: L.add("Q10", "inmuebles", i, "*", "fila repetida", "eliminada (queda 1)", "bitacora")
    inm = inm[~dup].copy()
    for i in inm.loc[inm.id_inmueble.duplicated(keep=False), "id_inmueble"].unique():
        L.add("Q11", "inmuebles", i, "id_inmueble", "mismo id, contenido distinto", "", "cuarentena"); q("inmuebles", i, "Q11")
    # --- Q20/Q21 coordenadas
    bb = P["bbox"]; dentro = lambda la, lo: bb["lat_min"] <= la <= bb["lat_max"] and bb["lon_min"] <= lo <= bb["lon_max"]
    for ix, r in inm.iterrows():
        if pd.isna(r.latitud) or pd.isna(r.longitud): continue
        if not dentro(r.latitud, r.longitud):
            if dentro(r.longitud, r.latitud):
                L.add("Q20", "inmuebles", r.id_inmueble, "latitud/longitud", f"{r.latitud}/{r.longitud}", f"{r.longitud}/{r.latitud}", "bitacora")
                inm.at[ix, "latitud"], inm.at[ix, "longitud"] = r.longitud, r.latitud
            else: L.add("Q21", "inmuebles", r.id_inmueble, "latitud/longitud", f"{r.latitud}/{r.longitud}", "", "cuarentena"); q("inmuebles", r.id_inmueble, "Q21")
    pos = [i for i in inm.index]; xy = np.c_[inm.latitud * 111000, inm.longitud * 111000 * np.cos(np.radians(10.96))]
    idv = inm.id_inmueble.values; ok = ~np.isnan(xy).any(1) & ~np.isin(idv, [i for (a, i), rs in cuar.items() if a == 'inmuebles' and 'Q21' in rs])   # fuera del area ya va a cuarentena por Q21
    for a in range(len(xy)):
        if not ok[a]: continue
        d = np.sqrt(((xy[a + 1:] - xy[a]) ** 2).sum(1))
        for b in np.where((d < P["distancia_casi_duplicado_m"]) & ok[a + 1:])[0] + a + 1:
            if idv[a] != idv[b]: L.add("Q11", "inmuebles", f"{idv[a]}~{idv[b]}", "ubicacion", "a menos de %s m" % P["distancia_casi_duplicado_m"], "", "cuarentena"); q("inmuebles", idv[a], "Q11")
    # --- Q30/Q31 barrios
    for ix, b in inm.barrio.items():
        if pd.isna(b): continue
        k = clave(b); nuevo = P["barrio_sinonimos"].get(k) or ckeys.get(k)
        if not nuevo:
            m = difflib.get_close_matches(k, list(ckeys), n=1, cutoff=P["barrio_umbral_similitud"]); nuevo = ckeys[m[0]] if m else None
        if nuevo is None: L.add("Q31", "inmuebles", inm.at[ix, "id_inmueble"], "barrio", b, "", "cuarentena"); q("inmuebles", inm.at[ix, "id_inmueble"], "Q31")
        elif nuevo != b: L.add("Q30", "inmuebles", inm.at[ix, "id_inmueble"], "barrio", b, nuevo, "bitacora"); inm.at[ix, "barrio"] = nuevo
    # --- Q80 codigos como texto
    for ix, v in inm.codigo_predial.items():
        if pd.isna(v): continue
        if re.fullmatch(r"\d+\.0", v): inm.at[ix, "codigo_predial"] = v[:-2]; L.add("Q80", "inmuebles", inm.at[ix, "id_inmueble"], "codigo_predial", v, v[:-2], "bitacora")
        elif not re.fullmatch(r"\d{%d}" % P["predial_largo"], v): L.add("Q80", "inmuebles", inm.at[ix, "id_inmueble"], "codigo_predial", v, "", "marca")
    # --- Q40/Q41 vacios -> imputacion conservadora + incierto
    inm["incierto"] = False
    for rid, c in [("Q40", "material_predominante"), ("Q41", "estado_estructural")]:
        for ix in inm.index[inm[c].isna()]:
            inm.at[ix, c] = P["imputacion_conservadora"][c]; inm.at[ix, "incierto"] = True
            L.add(rid, "inmuebles", inm.at[ix, "id_inmueble"], c, "", P["imputacion_conservadora"][c], "bitacora")
    # --- Q72 zona inexistente, Q60/Q61 poligonos
    inm["_vis"] = pd.to_datetime(inm.fecha_ultima_visita, errors="coerce")
    inm["visita_vigente"] = inm._vis.notna() & (inm._vis.dt.year >= inm.anio_construccion_aprox)
    for ix, r in inm.iterrows():
        if r.id_zona not in ids_zona: L.add("Q72", "inmuebles", r.id_inmueble, "id_zona", r.id_zona, "", "cuarentena"); q("inmuebles", r.id_inmueble, "Q72"); continue
        if pd.isna(r.latitud): continue
        p = Point(r.longitud, r.latitud); en = [(pr["id_zona"], pr["nivel_amenaza"]) for pr, g in zonas if g.contains(p)]
        prop = [n for z, n in en if z == r.id_zona]; npol = "alta" if "alta" in prop else "media" if "media" in prop else "fuera"
        if (r.nivel_amenaza != "baja" and r.nivel_amenaza != npol) or (r.nivel_amenaza == "baja" and npol != "fuera"):
            L.add("Q60", "inmuebles", r.id_inmueble, "nivel_amenaza", r.nivel_amenaza, f"poligono={npol}", "marca")
        otras = sorted({z for z, n in en if z != r.id_zona})
        if otras: L.add("Q61", "inmuebles", r.id_inmueble, "id_zona", r.id_zona, "tambien " + ",".join(otras), "marca")
    # --- Q50/Q52 fechas y construcciones nuevas
    for ix, r in inm.iterrows():
        if pd.notna(r._vis) and r._vis.year < r.anio_construccion_aprox: L.add("Q50", "inmuebles", r.id_inmueble, "fecha_ultima_visita", str(r.fecha_ultima_visita), "no vigente", "marca")
        if r.anio_construccion_aprox == P["anio_actual"] and not r.visita_vigente: L.add("Q52", "inmuebles", r.id_inmueble, "anio_construccion_aprox", int(r.anio_construccion_aprox), "visita prioritaria", "marca")
    # --- hogares: Q70, Q71, Q81
    num(hog, ["num_personas", "menores_5", "adultos_mayores", "personas_discapacidad"])
    ids_inm = set(inm.id_inmueble)
    for i in hog.loc[~hog.id_inmueble.isin(ids_inm), "id_hogar"]: L.add("Q70", "hogares", i, "id_inmueble", hog.loc[hog.id_hogar == i, "id_inmueble"].iloc[0], "", "cuarentena"); q("hogares", i, "Q70")
    ag = hog[hog.id_inmueble.isin(ids_inm)].groupby("id_inmueble").agg(nh=("id_hogar", "count"), np_=("num_personas", "sum"), m5=("menores_5", "sum"), am=("adultos_mayores", "sum"), dc=("personas_discapacidad", "sum"))
    j = inm.set_index("id_inmueble").join(ag).fillna({"nh": 0, "np_": 0, "m5": 0, "am": 0, "dc": 0})
    for i, r in j.iterrows():
        if r.nh == 0: L.add("Q71", "inmuebles", i, "uso", r.uso, f"sin hogares ({r.tipo_ocupacion})", "marca")
        if ("inmuebles", i) in cuar: continue
        dif = [c for c, k in [("num_hogares", "nh"), ("num_personas", "np_"), ("menores_5", "m5"), ("adultos_mayores", "am"), ("personas_discapacidad", "dc")] if abs(r[c] - r[k]) > P["tolerancia_cuadre_personas"]]
        if dif: L.add("Q81", "inmuebles", i, ",".join(dif), "inmueble≠suma hogares", "", "cuarentena"); q("inmuebles", i, "Q81")
    # --- eventos: Q72, Q51, Q73
    ev["_f"] = pd.to_datetime(ev.fecha, errors="coerce"); num(ev, ["latitud", "longitud"]); hoy = pd.Timestamp.today().normalize() if P["hoy"] == "auto" else pd.Timestamp(P["hoy"])
    for ix, r in ev.iterrows():
        if r.id_zona not in ids_zona: L.add("Q72", "eventos", r.id_evento, "id_zona", r.id_zona, "", "cuarentena"); q("eventos", r.id_evento, "Q72"); continue
        if pd.notna(r._f) and r._f > hoy: L.add("Q51", "eventos", r.id_evento, "fecha", r.fecha, "futuro", "cuarentena"); q("eventos", r.id_evento, "Q51")
        if pd.notna(r.latitud) and not any(g.contains(Point(r.longitud, r.latitud)) for pr, g in zonas if pr["id_zona"] == r.id_zona): L.add("Q73", "eventos", r.id_evento, "latitud/longitud", f"{r.latitud}/{r.longitud}", "fuera de su zona", "marca")
    # --- salida: limpios vs cuarentena
    qi = {i for (a, i) in cuar if a == "inmuebles"}; qh = {i for (a, i) in cuar if a == "hogares"}; qe = {i for (a, i) in cuar if a == "eventos"}
    inm_l = inm[~inm.id_inmueble.isin(qi)].drop(columns=["_vis"]); inm_q = inm[inm.id_inmueble.isin(qi)].drop(columns=["_vis"])
    hog_l = hog[~hog.id_hogar.isin(qh)]; ev_l = ev[~ev.id_evento.isin(qe)].drop(columns=["_f"])
    os.makedirs(f"{dir_out}/limpios", exist_ok=True); os.makedirs(f"{dir_out}/cuarentena", exist_ok=True)
    inm_l.to_csv(f"{dir_out}/limpios/inmuebles.csv", index=False); hog_l.to_csv(f"{dir_out}/limpios/hogares.csv", index=False); ev_l.to_csv(f"{dir_out}/limpios/eventos.csv", index=False)
    inm_q.to_csv(f"{dir_out}/cuarentena/inmuebles.csv", index=False)
    bit = pd.DataFrame(L.ev); bit.to_csv(f"{dir_out}/bitacora_cambios.csv", index=False)
    bit[bit.destino == "cuarentena"].assign(estado="pendiente").to_csv(f"{dir_out}/cuarentena/lista_revision.csv", index=False)
    res = {r["id"]: dict(nombre=r["nombre"], severidad=r["severidad"], accion=r["accion"], registros=int((bit.regla == r["id"]).sum()) if len(bit) else 0) for r in CFG["reglas"]}
    inf = dict(lote=nombre, huella=hashlib.sha256(open(f"{dir_in}/inmuebles.csv", "rb").read()).hexdigest()[:12], estado="pendiente_de_aprobacion",
               totales=dict(inmuebles_entrada=int(len(inm) + dup.sum()), inmuebles_limpios=len(inm_l), inmuebles_cuarentena=len(inm_q), hogares_limpios=len(hog_l), eventos_limpios=len(ev_l),
                            correcciones_automaticas=int((bit.destino == "bitacora").sum()), marcas=int((bit.destino == "marca").sum()), registros_en_cuarentena=int((bit.destino == "cuarentena").sum())),
               construcciones_2026=dict(total=int((inm.anio_construccion_aprox == P["anio_actual"]).sum()), nunca_visitadas=int(((inm.anio_construccion_aprox == P["anio_actual"]) & inm.fecha_ultima_visita.isna()).sum()),
                                        sin_visita_vigente=int(((inm.anio_construccion_aprox == P["anio_actual"]) & ~inm.visita_vigente).sum())),
               por_regla=res)
    json.dump(inf, open(f"{dir_out}/informe_calidad.json", "w"), ensure_ascii=False, indent=1)
    pub = dict(lote=nombre, por_regla={k: dict(nombre=v["nombre"], registros=v["registros"]) for k, v in res.items()}, totales={k: v for k, v in inf["totales"].items()})
    json.dump(pub, open(f"{dir_out}/informe_calidad_publico.json", "w"), ensure_ascii=False, indent=1)
    return L, inf, bit, (inm_l, hog_l, ev_l), False

def contar(bit): return bit.groupby("regla").size().to_dict()

def sample_dir():
    d = f"{B}/lotes/_entrada_sample"; os.makedirs(d, exist_ok=True)
    for a, b in [("inmuebles", "inmuebles"), ("hogares", "hogares"), ("eventos_historicos", "eventos")]: shutil.copy(f"{SAMPLE}/{a}.csv", f"{d}/{b}.csv")
    return d

def sucio(base_dir):
    """archivo sucio nuevo: copia del sample con errores inyectados de forma deterministica. Devuelve (dir, inyecciones)."""
    rng = np.random.default_rng(7); d = f"{B}/lotes/_entrada_sucio"; os.makedirs(d, exist_ok=True)
    inm = pd.read_csv(f"{base_dir}/inmuebles.csv", dtype=str, keep_default_na=False, na_values=[""]); hog = pd.read_csv(f"{base_dir}/hogares.csv", dtype=str)
    ev = pd.read_csv(f"{base_dir}/eventos.csv", dtype=str)
    base_dup = inm.duplicated(keep=False); pool = inm.index[~base_dup & (inm.barrio.str.islower() | True)]
    usados = set()
    def pick(n, mask=None):
        r = [int(i) for i in rng.choice([i for i in pool if i not in usados and (mask is None or mask[i])], n, replace=False)]
        usados.update(r); return r
    inj = {}
    comerc = inm.num_hogares.astype(int) > 0
    dups = pick(3); inj["Q10"] = 3; inm = pd.concat([inm, inm.loc[dups]], ignore_index=True)
    r = pick(1)[0]; c = inm.loc[[r]].copy(); c["num_personas"] = str(int(c.num_personas.iloc[0]) + 1); inm = pd.concat([inm, c], ignore_index=True); inj["Q11"] = 1
    sw = pick(4); inm.loc[sw, ["latitud", "longitud"]] = inm.loc[sw, ["longitud", "latitud"]].values; inj["Q20"] = 4
    fo = pick(2); inm.loc[fo, "latitud"] = "4.6097"; inm.loc[fo, "longitud"] = "-74.0817"; inj["Q21"] = 2
    b = pick(5); vals = ["  san isidro ", "SAN ISIDRÓ", "Sn Isidro", "Villa Del Sol", "Barrio Xyz"]
    for i, v in zip(b, vals): inm.loc[i, "barrio"] = v
    inj["Q30"] = 4; inj["Q31"] = 1
    m = pick(3, inm.material_predominante.notna()); inm.loc[m, "material_predominante"] = np.nan; inj["Q40"] = 3
    e = pick(2, inm.estado_estructural.notna()); inm.loc[e, "estado_estructural"] = np.nan; inj["Q41"] = 2
    s = pick(2, inm.estado_estructural.notna()); inm.loc[s[0], "estado_estructural"] = "malo "; inm.loc[s[1], "estado_estructural"] = "Pesimo"; inj["Q02"] = 3
    rg = pick(1)[0]; inm.loc[rg, "num_personas"] = "-3"
    z = pick(1)[0]; inm.loc[z, "id_zona"] = "ZX-99"; inj["Q72"] = 2
    vv = pick(1, inm.fecha_ultima_visita.isna() & (inm.anio_construccion_aprox.astype(int) > 1995))[0]; inm.loc[vv, "fecha_ultima_visita"] = "1990-01-01"; inj["Q50"] = 1
    cu = pick(2, comerc); inm.loc[cu, "num_personas"] = (inm.loc[cu, "num_personas"].astype(int) + 1).astype(str); inj["Q81"] = 2
    inm = inm.rename(columns={"latitud": "lat", "longitud": "lon", "material_predominante": "material", "id_zona": "zona"})
    hog = pd.concat([hog, hog.head(2).assign(id_hogar=["HOG-90001", "HOG-90002"], id_inmueble="INM-99999")], ignore_index=True); inj["Q70"] = 2
    ev.loc[3, "fecha"] = "2027-05-01"; inj["Q51"] = 1; ev.loc[5, "id_zona"] = "ZX-99"
    inj["Q01"] = 4
    inm.to_csv(f"{d}/inmuebles.csv", index=False); hog.to_csv(f"{d}/hogares.csv", index=False); ev.to_csv(f"{d}/eventos.csv", index=False)
    return d, inj, dict(range_row=inm.loc[rg, "id_inmueble"], zona_row=inm.loc[z, "id_inmueble"])

if __name__ == "__main__":
    modo = sys.argv[1] if len(sys.argv) > 1 else "sample"
    geo = json.load(open(f"{SAMPLE}/zonas_amenaza.geojson", encoding="utf-8"))
    d0 = sample_dir(); L0, inf0, bit0, _, bl = procesar(d0, "sample", geo, f"{B}/lotes/sample")
    c0 = contar(bit0)
    if modo == "sample":
        print(json.dumps(inf0, ensure_ascii=False, indent=1)); sys.exit()
    d1, inj, extra = sucio(d0); L1, inf1, bit1, _, bl1 = procesar(d1, "sucio", geo, f"{B}/lotes/sucio")
    c1 = contar(bit1); ok = True
    # Q11/Q72/Q02 del dirty cuentan por registro; Q81 de inmuebles tocados por Q02/Q72 se omite por diseno
    for r, n in sorted(inj.items()):
        got = c1.get(r, 0) - c0.get(r, 0) if r != "Q01" else c1.get(r, 0)
        flag = "OK " if got == n else "FALLA"; ok &= got == n
        print(f"{flag} {r} {REG[r]['nombre']}: inyectados {n}, detectados {got}")
    print("TODO DETECTADO" if ok else "HAY FALLAS")
    print(json.dumps(inf1["totales"], ensure_ascii=False))
