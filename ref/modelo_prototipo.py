"""
PROTOTIPO PRELIMINAR - Reto "Territorio Previene" (datos 100 % sinteticos del sample).
Limpieza + modelo de riesgo explicable (0-100) + plan por grupo + meta + sensibilidad + validacion.
Uso:  python modelo_prototipo.py   (requiere pandas y shapely)
Salidas en resultados_preliminares/. Pesos y umbrales son una propuesta para discutir con el mentor.
"""
import json, os
import numpy as np, pandas as pd
from shapely.geometry import shape, Point

BASE = os.path.dirname(os.path.abspath(__file__))
S = next(d for d in (os.path.join(BASE, "sample"), os.path.join(BASE, "..", "data", "raw")) if os.path.isdir(d)); OUT = os.path.join(BASE, "resultados_preliminares")
os.makedirs(OUT, exist_ok=True)
HOY = pd.Timestamp("2026-12-09")

# ----------------------------------------------------------------- 1. CARGA Y LIMPIEZA
inm_raw = pd.read_csv(f"{S}/inmuebles.csv", dtype={"codigo_predial": str})  # str: el predial tiene 17 digitos
hog = pd.read_csv(f"{S}/hogares.csv")
ev = pd.read_csv(f"{S}/eventos_historicos.csv", parse_dates=["fecha"])
geo = json.load(open(f"{S}/zonas_amenaza.geojson", encoding="utf-8"))
log = []  # informe de limpieza: (regla, id, detalle)

dup_ids = inm_raw[inm_raw.duplicated(keep="first")].id_inmueble.tolist()
for i in dup_ids: log.append(("duplicado_exacto_eliminado", i, "fila identica repetida"))
inm = inm_raw.drop_duplicates(keep="first").copy()
assert inm.id_inmueble.is_unique

inv = (inm.latitud < 0) & (inm.longitud > 0)
for i in inm.loc[inv, "id_inmueble"]: log.append(("lat_lon_invertidas_corregidas", i, "se intercambiaron"))
inm.loc[inv, ["latitud", "longitud"]] = inm.loc[inv, ["longitud", "latitud"]].values

canon = {b.casefold(): b for b in inm.barrio if not b.isupper()}
up = inm.barrio.str.isupper()
for i, b in inm.loc[up, ["id_inmueble", "barrio"]].values: log.append(("barrio_normalizado", i, f"{b} -> {canon[b.casefold()]}"))
inm["barrio"] = inm.barrio.map(lambda b: canon.get(b.casefold(), b))

inm["incierto_material"] = inm.material_predominante.isna()
inm["incierto_estado"] = inm.estado_estructural.isna()
for c, f in [("material_predominante", "incierto_material"), ("estado_estructural", "incierto_estado")]:
    for i in inm.loc[inm[f], "id_inmueble"]: log.append((f"vacio_{c}", i, "valor conservador (peor categoria) + marca incierto"))
inm["incierto"] = inm.incierto_material | inm.incierto_estado

v = pd.to_datetime(inm.fecha_ultima_visita)
inm["visita_valida"] = v.notna() & (v.dt.year >= inm.anio_construccion_aprox)
for i in inm.loc[v.notna() & ~inm.visita_valida, "id_inmueble"]:
    log.append(("visita_anterior_a_construccion", i, "la visita no cuenta como vigente"))
inm["construccion_nueva_2026"] = inm.anio_construccion_aprox == 2026
inm["muro"] = inm.tiene_muro_contencion.map({True: True, False: False, "True": True, "False": False})

# geocerca: poligono de su zona y de otras zonas (multi-amenaza)
zonas = [(f["properties"], shape(f["geometry"])) for f in geo["features"] if f["properties"]["elemento"] == "zona"]
def poligonos(r):
    p = Point(r.longitud, r.latitud)
    return [(pr["id_zona"], pr["tipo_amenaza"], pr["nivel_amenaza"]) for pr, g in zonas if g.contains(p)]
inm["_pol"] = inm.apply(poligonos, axis=1)
def nivel_pol(r):
    ls = [n for z, t, n in r._pol if z == r.id_zona]
    return "alta" if "alta" in ls else ("media" if "media" in ls else "fuera")
inm["nivel_poligono"] = inm.apply(nivel_pol, axis=1)
inm["incoherencia_nivel"] = ((inm.nivel_amenaza != "baja") & (inm.nivel_amenaza != inm.nivel_poligono)) | \
                            ((inm.nivel_amenaza == "baja") & (inm.nivel_poligono != "fuera"))
for i, a, b in inm.loc[inm.incoherencia_nivel, ["id_inmueble", "nivel_amenaza", "nivel_poligono"]].values:
    log.append(("nivel_atributo_vs_poligono", i, f"atributo={a} poligono={b}; se usa el atributo y se marca"))

# hogares -> inmueble (agregado; el modelo no usa datos individuales fuera del agregado)
sis = {"A": 1.0, "B": 0.7, "C": 0.4, "D": 0.1, "Sin encuesta": 0.7}
ten = {"Posesión sin título": 1.0, "Arriendo": 0.6, "Familiar/cedida": 0.6, "Propia": 0.2}
hog["_sis"] = hog.grupo_sisben.map(sis); hog["_ten"] = hog.tenencia.map(ten)
ah = hog.groupby("id_inmueble").agg(sis_peor=("_sis", "max"), ten_peor=("_ten", "max"),
                                    hog_notif=("acepta_notificaciones", "sum"), hog_total=("id_hogar", "count"))
inm = inm.merge(ah, on="id_inmueble", how="left")
inm["sis_peor"] = inm.sis_peor.fillna(0.0); inm["ten_peor"] = inm.ten_peor.fillna(0.0)
inm["sin_hogares"] = inm.num_personas == 0

# ----------------------------------------------------------------- 2. MODELO
BANDA = {"alta": 0.70, "media": 0.40, "baja": 0.10}   # piso de la banda; el ancho es 0.30
def posicion(tipo, r):
    """afinamiento DENTRO de la banda (0..1) con la variable continua propia del tipo (evita doble conteo)"""
    if tipo == "inundacion": return float(np.clip(1 - r.distancia_cauce_m / 300.0, 0, 1))
    if tipo == "deslizamiento": return float(np.clip(r.pendiente_terreno_pct / 45.0, 0, 1))
    return float(np.clip(1 - r.distancia_vegetacion_m / 200.0, 0, 1))

def amenaza(r, baja_bandas=0.0):
    """A en [0,1]. baja_bandas = efecto de una obra (1.0 = baja un nivel completo)."""
    a1 = BANDA[r.nivel_amenaza] + 0.30 * posicion(r.tipo_amenaza, r)
    a1 = max(0.0, a1 - 0.30 * baja_bandas * r._obra_aplica)
    otras = [(z, t, n) for z, t, n in r._pol if z != r.id_zona]
    a_sec = max([BANDA[n] + 0.15 for z, t, n in otras], default=0.0)  # 2a amenaza: solo nivel de poligono (centro de banda)
    return 1 - (1 - a1) * (1 - a_sec), a1, a_sec

MAT = {"Bloque/concreto": 0.2, "Mixto": 0.5, "Bahareque": 0.7, "Madera": 0.8, "Materiales recuperados": 1.0}
EST = {"Bueno": 0.0, "Regular": 0.5, "Malo": 1.0}
W_VF = {  # pesos de vulnerabilidad fisica por tipo (suman 1)
    "inundacion":       dict(material=.25, estado=.25, informal=.15, eventos=.15, alcantarillado=.10, un_piso=.10),
    "deslizamiento":    dict(material=.25, estado=.25, informal=.15, eventos=.15, alcantarillado=.05, sin_muro=.15),
    "incendio_forestal":dict(material=.35, estado=.25, informal=.15, eventos=.25),
}
W_VS = dict(personas=.25, menores_5=.15, adultos_mayores=.15, discapacidad=.15, sisben=.20, tenencia=.10)
W_V = dict(fisica=0.55, social=0.45)
NIVELES = [(70, "critico"), (55, "alto"), (40, "medio"), (0, "bajo")]

def vf_vars(r, usar_eventos=True, imput="peor"):
    mat = r.material_predominante if isinstance(r.material_predominante, str) else (None)
    est = r.estado_estructural if isinstance(r.estado_estructural, str) else (None)
    x = dict(material=MAT[mat] if mat else (1.0 if imput == "peor" else MAT["Bloque/concreto"]),
             estado=EST[est] if est else (1.0 if imput == "peor" else EST["Regular"]),
             informal=1.0 if r.tipo_ocupacion == "Informal" else 0.0,
             eventos=min(r.eventos_previos, 4) / 4 if usar_eventos else 0.0,
             alcantarillado=0.0 if r.tiene_alcantarillado else 1.0,
             un_piso=1.0 if r.num_pisos == 1 else 0.0,
             sin_muro=0.0 if r.muro is True else 1.0)
    return x
def vs_vars(r):
    return dict(personas=min(r.num_personas / 8, 1), menores_5=min(r.menores_5 / 2, 1),
                adultos_mayores=min(r.adultos_mayores / 2, 1), discapacidad=min(r.personas_discapacidad, 1),
                sisben=r.sis_peor, tenencia=r.ten_peor)

def puntaje(r, usar_eventos=True, imput="peor", baja_bandas=0.0, vf_override=None, wv=W_V):
    A, a1, a2 = amenaza(r, baja_bandas)
    x = vf_vars(r, usar_eventos, imput)
    if vf_override: x.update(vf_override)
    w = W_VF[r.tipo_amenaza]
    if not usar_eventos:  # renormaliza sin eventos
        w = {k: v / (1 - w["eventos"]) for k, v in w.items() if k != "eventos"}
    VF = sum(w[k] * x[k] for k in w)
    s = vs_vars(r); VS = sum(W_VS[k] * s[k] for k in W_VS)
    V = wv["fisica"] * VF + wv["social"] * VS
    R = 100 * np.sqrt(A * V)   # media geometrica: sin amenaza o sin vulnerabilidad no hay riesgo
    return R, A, VF, VS
def nivel(R):
    for t, n in NIVELES:
        if R >= t: return n

inm["_obra_aplica"] = 0.0
res = inm.apply(lambda r: puntaje(r), axis=1, result_type="expand"); res.columns = ["puntaje", "A", "VF", "VS"]
inm = pd.concat([inm, res], axis=1)
inm["puntaje"] = inm.puntaje.round(1); inm["nivel"] = inm.puntaje.map(nivel)

# explicacion contrafactual: cuantos puntos baja el puntaje si la variable estuviera en su mejor valor
def explicar(r):
    base = r.puntaje; c = {}
    for k in W_VF[r.tipo_amenaza]:
        best = {"material": 0.2, "estado": 0.0}.get(k, 0.0)
        c[k] = base - puntaje(r, vf_override={k: best})[0]
    rr = r.copy()
    for k, col, best in [("personas", "num_personas", 0), ("menores_5", "menores_5", 0), ("adultos_mayores", "adultos_mayores", 0),
                         ("discapacidad", "personas_discapacidad", 0), ("sisben", "sis_peor", 0.1), ("tenencia", "ten_peor", 0.2)]:
        r2 = r.copy(); r2[col] = best; c[k] = base - puntaje(r2)[0]
    r2 = r.copy(); r2["nivel_amenaza"] = "baja"; c["nivel_amenaza_sitio"] = base - puntaje(r2)[0]
    top = sorted(c.items(), key=lambda kv: -kv[1])[:3]
    return "; ".join(f"{k} +{v:.1f}" for k, v in top if v > 0.05)
inm["explicacion_top3"] = inm.apply(explicar, axis=1)

# ----------------------------------------------------------------- 3. REGLAS DE MEDIDA (por inmueble -> grupo)
def medida(r):
    if r.construccion_nueva_2026 and not r.visita_valida:
        return "vigilar_controlar_ocupacion", "R1: construccion 2026 en zona de amenaza sin visita vigente -> visita prioritaria y control"
    if r.nivel in ("critico", "alto"):
        no_mitigable = (
            (r.tipo_amenaza == "deslizamiento" and r.nivel_amenaza == "alta" and r.pendiente_terreno_pct >= 40
             and (r.tipo_ocupacion == "Informal" or r.estado_estructural == "Malo") and r.eventos_previos >= 2) or
            (r.tipo_amenaza == "inundacion" and r.nivel_amenaza == "alta" and r.distancia_cauce_m <= 30 and r.eventos_previos >= 2))
        if r.nivel == "critico" and no_mitigable and r.num_personas > 0:
            return "reubicar", "R2: critico y no mitigable (ladera >=40 % alta con informalidad/estado malo y >=2 eventos, o ronda <=30 m con >=2 eventos)"
        return "mitigar", "R3: critico/alto mitigable -> obra por tipo + mejoramiento si estado malo/regular"
    if not r.visita_valida and r.nivel_amenaza == "alta":
        return "vigilar_controlar_ocupacion", "R4: amenaza alta sin visita vigente -> visita tecnica"
    return "comunicar", "R5: riesgo medio/bajo -> comunicar a familias (plan familiar, alertas por zona)"
mm = inm.apply(medida, axis=1, result_type="expand"); inm["medida"], inm["regla"] = mm[0], mm[1]

# ----------------------------------------------------------------- 4. EFECTO DEL PLAN (meta) + sensibilidad
def post_plan(r, efecto=1.0):
    """Recalcula cambiando VARIABLES DE ENTRADA, no multiplicando el puntaje. efecto=0.5 -> mitad del efecto."""
    if r.medida == "reubicar": return np.nan  # se reporta aparte: personas que salen de la zona
    if r.medida != "mitigar": return r.puntaje
    rr = r.copy(); rr["_obra_aplica"] = 1.0
    est_post = 0.0 if efecto >= 1 else 0.5   # mejoramiento: Malo/Regular -> Bueno (o -> Regular con la mitad del efecto)
    over = {"estado": min(vf_vars(r)["estado"], est_post)}
    if r.tipo_amenaza == "deslizamiento":  # muro + drenaje
        over.update(sin_muro=0.0, alcantarillado=0.0)
        return puntaje(rr, baja_bandas=0.5 * efecto, vf_override=over)[0]
    if r.tipo_amenaza == "inundacion":     # canalizacion/limpieza de cauce
        return puntaje(rr, baja_bandas=1.0 * efecto, vf_override=over)[0]
    return puntaje(rr, baja_bandas=1.0 * efecto, vf_override=over)[0]   # franja cortafuego
crit = inm.nivel == "critico"
sens = []
for ef in (1.0, 0.5):
    post = inm.apply(lambda r: post_plan(r, ef), axis=1)
    niv_post = post.map(lambda x: "reubicado" if pd.isna(x) else nivel(x))
    bajan = crit & (niv_post != "critico")
    vuln = inm.menores_5 + inm.adultos_mayores + inm.personas_discapacidad
    sens.append(dict(efecto=ef, criticos_antes=int(crit.sum()),
                     criticos_que_bajan=int(bajan.sum()), de_ellos_reubicados=int((bajan & (niv_post == "reubicado")).sum()),
                     personas_criticas_antes=int(inm.loc[crit, "num_personas"].sum()),
                     personas_que_salen_de_critico=int(inm.loc[bajan, "num_personas"].sum()),
                     vulnerables_criticos_antes=int(vuln[crit].sum()),
                     vulnerables_que_salen_de_critico=int(vuln[bajan].sum())))
    if ef == 1.0: inm["puntaje_post_plan"] = post.round(1); inm["nivel_post_plan"] = niv_post
# sensibilidad de pesos e imputacion
def niveles_con(**kw):
    return inm.apply(lambda r: nivel(puntaje(r, **kw)[0]), axis=1)
alt = {"pesos_V_70_30": niveles_con(wv=dict(fisica=.7, social=.3)),
       "pesos_V_40_60": niveles_con(wv=dict(fisica=.4, social=.6)),
       "vacios_imputados_moda_no_peor": niveles_con(imput="moda")}
sens_pesos = [dict(escenario=k, inmuebles_que_cambian_nivel=int((v != inm.nivel).sum()),
                   criticos=int((v == "critico").sum())) for k, v in alt.items()]

# ----------------------------------------------------------------- 5. VALIDACION CONTRA EVENTOS (sin eventos en el modelo)
inm["puntaje_sin_eventos"] = inm.apply(lambda r: puntaje(r, usar_eventos=False)[0], axis=1)
def auc(score, y):
    r = score.rank(); n1 = y.sum(); n0 = len(y) - n1
    return float((r[y].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))
y = inm.eventos_previos >= 2
val_inm = dict(auc_puntaje_sin_eventos_vs_eventos_previos_ge2=round(auc(inm.puntaje_sin_eventos, y), 3),
               auc_amenaza_sola=round(auc(inm.A, y), 3), n_positivos=int(y.sum()), n=len(y))
ez = ev.groupby("id_zona").agg(eventos=("id_evento", "count"), viviendas_afectadas=("viviendas_afectadas", "sum"),
                               personas_afectadas=("personas_afectadas", "sum"))
zz = inm.groupby("id_zona").agg(inmuebles=("id_inmueble", "count"), puntaje_medio_sin_eventos=("puntaje_sin_eventos", "mean"),
                                puntaje_medio=("puntaje", "mean"),
                                pct_critico_alto=("nivel", lambda s: 100 * s.isin(["critico", "alto"]).mean()),
                                eventos_previos_medio=("eventos_previos", "mean")).join(ez)
zz["eventos_por_100_inm"] = 100 * zz.eventos / zz.inmuebles
sp = lambda a, b: round(float(a.rank().corr(b.rank())), 3)
for t in ["inundacion", "deslizamiento", "incendio_forestal"]:
    m = inm.tipo_amenaza == t
    val_inm[f"auc_{t}"] = round(auc(inm.loc[m, "puntaje_sin_eventos"], y[m]), 3)
inm["_nivel_sin_ev"] = inm.puntaje_sin_eventos.map(nivel)
calib = inm.groupby("_nivel_sin_ev").agg(inmuebles=("id_inmueble", "count"),
        pct_con_2o_mas_eventos=("eventos_previos", lambda s: round(100 * (s >= 2).mean(), 1)),
        eventos_previos_medio=("eventos_previos", lambda s: round(s.mean(), 2))).reindex(["critico", "alto", "medio", "bajo"])
calib.to_csv(f"{OUT}/validacion_calibracion_por_nivel.csv")
val_inm["calibracion"] = calib.to_dict(orient="index")
evp = ev.assign(per=np.where(ev.fecha.dt.year <= 2020, "a", "b")).groupby(["id_zona", "per"]).size().unstack(fill_value=0)
val_zona_estab = round(float(evp.a.rank().corr(evp.b.rank())), 3)
val_zona = {f"spearman_{a}_vs_{b}": sp(zz[a], zz[b]) for a in ["puntaje_medio_sin_eventos", "pct_critico_alto"]
            for b in ["eventos", "eventos_por_100_inm", "personas_afectadas"]}
val_zona["estabilidad_temporal_eventos_zona_2015_20_vs_2021_26"] = val_zona_estab
val_zona["spearman_eventos_previos_medio_vs_eventos_zona"] = sp(zz.eventos_previos_medio, zz.eventos)
for t in ["ZI", "ZD"]:
    sub = zz[zz.index.str.startswith(t)]
    val_zona[f"spearman_{t}_puntaje_sin_eventos_vs_eventos (n={len(sub)})"] = sp(sub.puntaje_medio_sin_eventos, sub.eventos)

# ----------------------------------------------------------------- 6. PLAN POR GRUPO Y ORDEN
inm["vulnerables"] = inm.menores_5 + inm.adultos_mayores + inm.personas_discapacidad
inm["impacto"] = inm.puntaje / 100 * (inm.num_personas + inm.vulnerables)  # vulnerables cuentan doble
prio_med = {"reubicar": 0, "vigilar_controlar_ocupacion": 0, "mitigar": 0, "comunicar": 1}
g = inm.groupby(["id_zona", "tipo_amenaza", "medida"]).agg(
    inmuebles=("id_inmueble", "count"), personas=("num_personas", "sum"), menores_5=("menores_5", "sum"),
    adultos_mayores=("adultos_mayores", "sum"), discapacidad=("personas_discapacidad", "sum"),
    criticos=("nivel", lambda s: int((s == "critico").sum())), puntaje_medio=("puntaje", "mean"),
    impacto=("impacto", "sum"), sin_visita_vigente=("visita_valida", lambda s: int((~s).sum())),
    hogares_notificables=("hog_notif", "sum"), regla=("regla", "first")).reset_index()
g["_p"] = g.medida.map(prio_med)
g = g.sort_values(["_p", "impacto"], ascending=[True, False]).drop(columns="_p")
g.insert(0, "orden", range(1, len(g) + 1)); g["puntaje_medio"] = g.puntaje_medio.round(1); g["impacto"] = g.impacto.round(1)
inm = inm.sort_values(["puntaje", "impacto"], ascending=False); inm["posicion"] = range(1, len(inm) + 1)

# vista publica: agregado por zona con supresion k<5
pub = inm.groupby(["id_zona", "nivel"]).agg(inmuebles=("id_inmueble", "count"), personas=("num_personas", "sum"),
                                             menores_5=("menores_5", "sum"), adultos_mayores=("adultos_mayores", "sum"),
                                             discapacidad=("personas_discapacidad", "sum")).reset_index()
nsup = 0
for c in ["inmuebles", "personas", "menores_5", "adultos_mayores", "discapacidad"]:
    m = (pub[c] > 0) & (pub[c] < 5); nsup += int(m.sum()); pub[c] = pub[c].astype(object); pub.loc[m, c] = "<5"

# ----------------------------------------------------------------- 7. GUARDAR
cols = ["posicion", "id_inmueble", "id_zona", "tipo_amenaza", "barrio", "localidad", "puntaje", "nivel", "A", "VF", "VS",
        "explicacion_top3", "medida", "regla", "incierto", "construccion_nueva_2026", "visita_valida", "incoherencia_nivel",
        "puntaje_post_plan", "nivel_post_plan", "num_personas", "menores_5", "adultos_mayores", "personas_discapacidad"]
o = inm[cols].copy(); o[["A", "VF", "VS"]] = o[["A", "VF", "VS"]].round(3)
o.to_csv(f"{OUT}/resultados_inmuebles.csv", index=False)
g.to_csv(f"{OUT}/plan_por_grupo.csv", index=False)
zz.round(2).to_csv(f"{OUT}/validacion_por_zona.csv")
pd.DataFrame(sens).to_csv(f"{OUT}/meta_y_sensibilidad_efecto.csv", index=False)
pd.DataFrame(sens_pesos).to_csv(f"{OUT}/sensibilidad_pesos.csv", index=False)
pd.DataFrame(log, columns=["regla", "id", "detalle"]).to_csv(f"{OUT}/informe_limpieza.csv", index=False)
pub.to_csv(f"{OUT}/vista_publica_zona_nivel.csv", index=False)
dist = inm.groupby("nivel").agg(inmuebles=("id_inmueble", "count"), personas=("num_personas", "sum"),
                                menores_5=("menores_5", "sum"), adultos_mayores=("adultos_mayores", "sum"),
                                discapacidad=("personas_discapacidad", "sum")).reindex(["critico", "alto", "medio", "bajo"])
dist.to_csv(f"{OUT}/distribucion_por_nivel.csv")
top_z = inm.groupby("id_zona").agg(puntaje_medio=("puntaje", "mean"), criticos=("nivel", lambda s: int((s == "critico").sum())),
                                   personas_criticas=("num_personas", lambda s: int(s[inm.loc[s.index, "nivel"] == "critico"].sum())),
                                   impacto=("impacto", "sum")).sort_values("impacto", ascending=False).round(1)
top_z.to_csv(f"{OUT}/top_zonas.csv")
resumen = dict(ETIQUETA="PRELIMINAR - datos sinteticos - pesos por validar con mentor",
               limpieza=pd.Series([l[0] for l in log]).value_counts().to_dict(),
               distribucion=dist.to_dict(orient="index"), medidas=inm.medida.value_counts().to_dict(),
               meta=sens, sensibilidad_pesos=sens_pesos, validacion_inmueble=val_inm, validacion_zona=val_zona,
               celdas_suprimidas_k5=nsup, puntaje_describe=inm.puntaje.describe().round(1).to_dict(),
               inciertos=int(inm.incierto.sum()), inciertos_por_nivel=inm[inm.incierto].nivel.value_counts().to_dict(),
               nuevas_2026=dict(total=int(inm.construccion_nueva_2026.sum()),
                                sin_visita=int((inm.construccion_nueva_2026 & inm.fecha_ultima_visita.isna()).sum()),
                                sin_visita_vigente=int((inm.construccion_nueva_2026 & ~inm.visita_valida).sum())))
json.dump(resumen, open(f"{OUT}/resumen.json", "w"), ensure_ascii=False, indent=1, default=str)
print(json.dumps(resumen, ensure_ascii=False, indent=1, default=str))
print(top_z.head(8).to_string()); print(g.head(15).to_string())
