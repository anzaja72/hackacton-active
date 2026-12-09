"""PRELIMINAR - Analisis de la amenaza de incendio de cobertura vegetal (datos sinteticos del sample).
1) descomposicion del puntaje por tipo; 2) eventos historicos: frecuencia, severidad, temporada, tendencia;
3) variables disponibles; 4) ajuste propuesto = factor de severidad por amenaza derivado de los eventos.
Salida: resultados_preliminares/incendio_*.csv"""
import json, os
import numpy as np, pandas as pd
from shapely.geometry import shape, Point

B = os.path.dirname(os.path.abspath(__file__)); S = next(d for d in (f"{B}/sample", f"{B}/../data/raw") if os.path.isdir(d)); OUT = f"{B}/resultados_preliminares"
BANDA = {"alta": 0.70, "media": 0.40, "baja": 0.10}
MAT = {"Bloque/concreto": 0.2, "Mixto": 0.5, "Bahareque": 0.7, "Madera": 0.8, "Materiales recuperados": 1.0}
EST = {"Bueno": 0.0, "Regular": 0.5, "Malo": 1.0}
SIS = {"A": 1.0, "B": 0.7, "C": 0.4, "D": 0.1, "Sin encuesta": 0.7}
TEN = {"Posesión sin título": 1.0, "Arriendo": 0.6, "Familiar/cedida": 0.6, "Propia": 0.2}
W_VF = {"inundacion": dict(material=.25, estado=.25, informal=.15, eventos=.15, alcantarillado=.10, un_piso=.10),
        "deslizamiento": dict(material=.25, estado=.25, informal=.15, eventos=.15, alcantarillado=.05, sin_muro=.15),
        "incendio_forestal": dict(material=.35, estado=.25, informal=.15, eventos=.25)}
W_VS = dict(personas=.25, menores_5=.15, adultos_mayores=.15, discapacidad=.15, sisben=.20, tenencia=.10)

inm = pd.read_csv(f"{S}/inmuebles.csv", dtype={"codigo_predial": str}).drop_duplicates()
hog = pd.read_csv(f"{S}/hogares.csv")
ev = pd.read_csv(f"{S}/eventos_historicos.csv", parse_dates=["fecha"])
geo = json.load(open(f"{S}/zonas_amenaza.geojson", encoding="utf-8"))
inv = (inm.latitud < 0) & (inm.longitud > 0)
inm.loc[inv, ["latitud", "longitud"]] = inm.loc[inv, ["longitud", "latitud"]].values
zonas = [(f["properties"], shape(f["geometry"])) for f in geo["features"] if f["properties"]["elemento"] == "zona"]
inm["_pol"] = [(lambda p, z0: [(pr["id_zona"], pr["nivel_amenaza"]) for pr, g in zonas if pr["id_zona"] != z0 and g.contains(p)])(Point(a, b), z)
               for a, b, z in zip(inm.longitud, inm.latitud, inm.id_zona)]
ah = hog.assign(s=hog.grupo_sisben.map(SIS), t=hog.tenencia.map(TEN)).groupby("id_inmueble").agg(sis=("s", "max"), ten=("t", "max"))
inm = inm.merge(ah, on="id_inmueble", how="left").fillna({"sis": 0.0, "ten": 0.0})
muro = inm.tiene_muro_contencion.astype(str).eq("True")

def pos(r):
    if r.tipo_amenaza == "inundacion": return float(np.clip(1 - r.distancia_cauce_m / 300, 0, 1))
    if r.tipo_amenaza == "deslizamiento": return float(np.clip(r.pendiente_terreno_pct / 45, 0, 1))
    return float(np.clip(1 - r.distancia_vegetacion_m / 200, 0, 1))

def componentes(r, sev):
    a1 = BANDA[r.nivel_amenaza] + 0.30 * pos(r)
    a2 = max([BANDA[n] + 0.15 for z, n in r._pol], default=0.0)
    A = 1 - (1 - a1) * (1 - a2)
    A_aj = 1 - (1 - A) * (1 - sev.get(r.tipo_amenaza, 0.0))   # severidad como amenaza secundaria: mueve A hacia 1
    x = dict(material=MAT[r.material_predominante] if isinstance(r.material_predominante, str) else 1.0,
             estado=EST[r.estado_estructural] if isinstance(r.estado_estructural, str) else 1.0,
             informal=float(r.tipo_ocupacion == "Informal"), eventos=min(r.eventos_previos, 4) / 4,
             alcantarillado=float(not r.tiene_alcantarillado), un_piso=float(r.num_pisos == 1),
             sin_muro=float(not muro[r.name]))
    w = W_VF[r.tipo_amenaza]; VF = sum(w[k] * x[k] for k in w)
    s = dict(personas=min(r.num_personas / 8, 1), menores_5=min(r.menores_5 / 2, 1), adultos_mayores=min(r.adultos_mayores / 2, 1),
             discapacidad=min(r.personas_discapacidad, 1), sisben=r.sis, tenencia=r.ten)
    VS = sum(W_VS[k] * s[k] for k in W_VS)
    V = 0.55 * VF + 0.45 * VS
    return pd.Series(dict(A=A, A_aj=A_aj, VF=VF, VS=VS, V=V, R=100 * np.sqrt(A * V), R_aj=100 * np.sqrt(A_aj * V)))

# ---------- 2) EVENTOS ----------
ev["tipo_zona"] = ev.id_zona.str[:2].map({"ZI": "inundacion", "ZD": "deslizamiento", "ZF": "incendio_forestal"})
n_inm = inm.groupby("tipo_amenaza").agg(inmuebles=("id_inmueble", "count"), personas=("num_personas", "sum"))
e = ev.groupby("tipo_zona").agg(eventos=("id_evento", "count"), viviendas_afectadas=("viviendas_afectadas", "sum"),
                                viviendas_destruidas=("viviendas_destruidas", "sum"), personas_afectadas=("personas_afectadas", "sum"),
                                personas_heridas=("personas_heridas", "sum"),
                                viviendas_af_por_evento=("viviendas_afectadas", "mean"), personas_af_por_evento=("personas_afectadas", "mean"),
                                personas_af_mediana=("personas_afectadas", "median"), personas_af_max=("personas_afectadas", "max")).join(n_inm)
e["eventos_por_100_inm"] = 100 * e.eventos / e.inmuebles
e["viviendas_af_por_100_inm"] = 100 * e.viviendas_afectadas / e.inmuebles
e["viviendas_destruidas_por_100_inm"] = 100 * e.viviendas_destruidas / e.inmuebles
e["personas_af_por_100_personas"] = 100 * e.personas_afectadas / e.personas
e["seca_dic_mar_pct"] = 100 * ev.assign(s=ev.fecha.dt.month.isin([12, 1, 2, 3])).groupby("tipo_zona").s.mean()
e["top3_eventos_share_personas_pct"] = [100 * ev[ev.tipo_zona == t].personas_afectadas.nlargest(3).sum() / ev[ev.tipo_zona == t].personas_afectadas.sum() for t in e.index]
e.round(2).to_csv(f"{OUT}/incendio_eventos_por_tipo.csv")
pd.crosstab(ev.fecha.dt.month, ev.tipo_zona).to_csv(f"{OUT}/incendio_eventos_por_mes.csv")
pd.crosstab(ev.fecha.dt.year, ev.tipo_zona).to_csv(f"{OUT}/incendio_eventos_por_anio.csv")

# severidad: viviendas destruidas por 100 inmuebles, normalizada al tipo mas severo
sev_full = e.viviendas_destruidas_por_100_inm
sev = (sev_full / sev_full.max() * 1.0)     # escala 0..1
sev_media = sev_full / sev_full.max() * 0.5  # variante prudente (mitad)
# sin el evento futuro EVT-0133
sev_sin = ev[ev.id_evento != "EVT-0133"].groupby("tipo_zona").viviendas_destruidas.sum() * 100 / n_inm.inmuebles
sev_sin = sev_sin / sev_sin.max()
escenarios = {"base": {}, "severidad_datos": sev.to_dict(), "severidad_media": sev_media.to_dict(), "severidad_sin_EVT0133": sev_sin.to_dict()}

niv = lambda R: "critico" if R >= 70 else "alto" if R >= 55 else "medio" if R >= 40 else "bajo"
res = []
tablas = {}
for k, s in escenarios.items():
    c = inm.apply(lambda r: componentes(r, s), axis=1)
    t = inm[["id_inmueble", "id_zona", "tipo_amenaza", "num_personas", "menores_5", "adultos_mayores", "personas_discapacidad"]].join(c[["A_aj", "V", "R_aj"]])
    t = t.rename(columns={"A_aj": "A", "R_aj": "puntaje"}); t["nivel"] = t.puntaje.map(niv)
    tablas[k] = t
    for tp, g in t.groupby("tipo_amenaza"):
        res.append(dict(escenario=k, tipo_amenaza=tp, severidad=round(s.get(tp, 0), 3), A_media=round(g.A.mean(), 3), V_media=round(g.V.mean(), 3),
                        puntaje_medio=round(g.puntaje.mean(), 1), criticos=int((g.nivel == "critico").sum()), altos=int((g.nivel == "alto").sum()),
                        personas_criticas=int(g.num_personas[g.nivel == "critico"].sum()),
                        vulnerables_criticos=int((g.menores_5 + g.adultos_mayores + g.personas_discapacidad)[g.nivel == "critico"].sum())))
    res.append(dict(escenario=k, tipo_amenaza="TOTAL", criticos=int((t.nivel == "critico").sum())))
esc = pd.DataFrame(res); esc.to_csv(f"{OUT}/incendio_escenarios.csv", index=False)
tops = {}
for k, t in tablas.items():
    tz = t.groupby("id_zona").apply(lambda g: (g.puntaje / 100 * (g.num_personas + g.menores_5 + g.adultos_mayores + g.personas_discapacidad)).sum()).round(1).sort_values(ascending=False)
    tops[k] = list(zip(tz.index, tz.values))
pd.DataFrame({k: [f"{z} ({v})" for z, v in x] for k, x in tops.items()}).to_csv(f"{OUT}/incendio_top_zonas_por_escenario.csv", index_label="posicion_menos_1")

# ---------- 1) DESCOMPOSICION ----------
b = tablas["base"]
desc = b.join(inm[["nivel_amenaza", "distancia_vegetacion_m", "distancia_cauce_m", "pendiente_terreno_pct", "material_predominante",
                   "estado_estructural", "tipo_ocupacion", "eventos_previos"]]).groupby("tipo_amenaza").agg(
    A=("A", "mean"), V=("V", "mean"), puntaje=("puntaje", "mean"))
c0 = inm.apply(lambda r: componentes(r, {}), axis=1)
desc["VF"] = c0.groupby(inm.tipo_amenaza).VF.mean(); desc["VS"] = c0.groupby(inm.tipo_amenaza).VS.mean()
desc.round(3).to_csv(f"{OUT}/incendio_descomposicion.csv")
print(desc.round(3).to_string()); print(e.round(2).T.to_string()); print(esc.to_string())
for k, x in tops.items(): print(k, [z for z, v in x[:6]])
print("sev", sev.round(3).to_dict(), "sev_media", sev_media.round(3).to_dict(), "sin0133", sev_sin.round(3).to_dict())
