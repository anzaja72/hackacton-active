"""Modelo de riesgo explicable (0-100) de Territorio Previene. Funciones puras, sin I/O.

R = 100·√(A·V);  V = W_V.fisica·VF + W_V.social·VS.
Los pesos, bandas y tablas llegan en el dict `pesos` (config/pesos.yaml); nada está fijo aquí.
Un inmueble es un dict `r` (ver CAMPOS en generar.py).
El factor de severidad (pesos['SEVERIDAD']) solo ajusta el incendio de cobertura vegetal:
A' = 1 - (1 - A) * (1 - factor). Decisión de Ángel, 2026-12-09.
"""
import math

NIVELES_ORDEN = ["critico", "alto", "medio", "bajo"]
MEJOR = {"material": "Bloque/concreto", "estado": "Bueno"}  # valor «ideal» del contrafactual


def _clip(x):
    return max(0.0, min(1.0, x))


def posicion(r, pesos):
    """Afinamiento DENTRO de la banda (0..1) con la variable continua propia del tipo de amenaza."""
    n = pesos["NORMALIZACION"]
    if r["tipo_amenaza"] == "inundacion":
        return _clip(1 - r["distancia_cauce_m"] / n["distancia_cauce_m"])
    if r["tipo_amenaza"] == "deslizamiento":
        return _clip(r["pendiente_terreno_pct"] / n["pendiente_pct"])
    return _clip(1 - r["distancia_vegetacion_m"] / n["distancia_vegetacion_m"])


def amenaza(r, pesos, baja_bandas=0.0, obra_aplica=0.0):
    """A en [0,1] → (A, a_principal, a_secundaria). baja_bandas = efecto de una obra (1.0 = un nivel completo)."""
    ancho = pesos["ANCHO_BANDA"]
    banda = pesos["BANDA"]
    a1 = banda[r["nivel_amenaza"]] + ancho * posicion(r, pesos)
    a1 = max(0.0, a1 - ancho * baja_bandas * obra_aplica)
    # 2.ª amenaza: solo el nivel del polígono de otras zonas (centro de banda)
    a_sec = max([banda[n] + ancho / 2 for n in r["otras_amenazas"]], default=0.0)
    A = 1 - (1 - a1) * (1 - a_sec)
    sev = (pesos.get("SEVERIDAD") or {}).get(r["tipo_amenaza"]) or 0
    if sev:
        A = 1 - (1 - A) * (1 - float(sev))
        # La obra (cortafuego) ya bajó a1. Con factor 1 esa baja se anula; se vuelve a restar.
        if baja_bandas and obra_aplica:
            A = max(0.0, A - ancho * baja_bandas * obra_aplica)
    return A, a1, a_sec


def vf_vars(r, pesos, usar_eventos=True, imput="peor"):
    """Variables de vulnerabilidad física en [0,1]. Vacíos: peor categoría (o la 'moda' para sensibilidad)."""
    mat, est = r["material_predominante"], r["estado_estructural"]
    mat_t, est_t = pesos["MAT"], pesos["EST"]
    n = pesos["NORMALIZACION"]
    return dict(
        material=mat_t[mat] if mat else (max(mat_t.values()) if imput == "peor" else mat_t[MEJOR["material"]]),
        estado=est_t[est] if est else (max(est_t.values()) if imput == "peor" else est_t["Regular"]),
        informal=1.0 if r["tipo_ocupacion"] == "Informal" else 0.0,
        eventos=min(r["eventos_previos"], n["eventos_max"]) / n["eventos_max"] if usar_eventos else 0.0,
        alcantarillado=0.0 if r["tiene_alcantarillado"] else 1.0,
        un_piso=1.0 if r["num_pisos"] == 1 else 0.0,
        sin_muro=0.0 if r["muro"] is True else 1.0)


def vs_vars(r, pesos):
    """Variables de vulnerabilidad social en [0,1] (agregado por inmueble)."""
    n = pesos["NORMALIZACION"]
    return dict(
        personas=min(r["num_personas"] / n["personas_max"], 1),
        menores_5=min(r["menores_5"] / n["menores_5_max"], 1),
        adultos_mayores=min(r["adultos_mayores"] / n["adultos_mayores_max"], 1),
        discapacidad=min(r["personas_discapacidad"] / n["discapacidad_max"], 1),
        sisben=r["sis_peor"], tenencia=r["ten_peor"])


def puntaje(r, pesos, usar_eventos=True, imput="peor", baja_bandas=0.0, obra_aplica=0.0, vf_override=None, wv=None):
    """→ (R, A, VF, VS). R sin redondear, en [0,100]."""
    A, _, _ = amenaza(r, pesos, baja_bandas, obra_aplica)
    x = vf_vars(r, pesos, usar_eventos, imput)
    if vf_override:
        x.update(vf_override)
    w = pesos["W_VF"][r["tipo_amenaza"]]
    if not usar_eventos:  # renormaliza sin eventos
        w = {k: v / (1 - w["eventos"]) for k, v in w.items() if k != "eventos"}
    VF = sum(w[k] * x[k] for k in w)
    s = vs_vars(r, pesos)
    VS = sum(pesos["W_VS"][k] * s[k] for k in pesos["W_VS"])
    wv = wv or pesos["W_V"]
    V = wv["fisica"] * VF + wv["social"] * VS
    return 100 * math.sqrt(A * V), A, VF, VS  # media geométrica: sin amenaza o sin vulnerabilidad no hay riesgo


def nivel(R, pesos):
    for t in pesos["NIVELES"]:
        if R >= t["minimo"]:
            return t["nivel"]


def explicar(r, pesos, base):
    """Contrafactual: cuántos puntos baja R si la variable estuviera en su mejor valor. Top-3 [{variable, puntos}]."""
    c = {}
    for k in pesos["W_VF"][r["tipo_amenaza"]]:
        mejor = {"material": pesos["MAT"][MEJOR["material"]], "estado": pesos["EST"][MEJOR["estado"]]}.get(k, 0.0)
        c[k] = base - puntaje(r, pesos, vf_override={k: mejor})[0]
    mejores = [("personas", "num_personas", 0), ("menores_5", "menores_5", 0), ("adultos_mayores", "adultos_mayores", 0),
               ("discapacidad", "personas_discapacidad", 0), ("sisben", "sis_peor", min(pesos["SISBEN"].values())),
               ("tenencia", "ten_peor", min(pesos["TENENCIA"].values()))]
    for k, col, mejor in mejores:
        c[k] = base - puntaje({**r, col: mejor}, pesos)[0]
    c["nivel_amenaza_sitio"] = base - puntaje({**r, "nivel_amenaza": "baja"}, pesos)[0]
    top = sorted(c.items(), key=lambda kv: -kv[1])[:3]
    return [dict(variable=k, puntos=round(v, 1)) for k, v in top]


def medida(r, niv):
    """Regla de medida por inmueble (R1-R5 de ref/modelo_prototipo.py) → (medida, regla)."""
    if r["construccion_nueva_2026"] and not r["visita_vigente"]:
        return "vigilar_controlar_ocupacion", "R1: construccion 2026 en zona de amenaza sin visita vigente -> visita prioritaria y control"
    if niv in ("critico", "alto"):
        no_mitigable = (
            (r["tipo_amenaza"] == "deslizamiento" and r["nivel_amenaza"] == "alta" and r["pendiente_terreno_pct"] >= 40
             and (r["tipo_ocupacion"] == "Informal" or r["estado_estructural"] == "Malo") and r["eventos_previos"] >= 2) or
            (r["tipo_amenaza"] == "inundacion" and r["nivel_amenaza"] == "alta" and r["distancia_cauce_m"] <= 30
             and r["eventos_previos"] >= 2))
        if niv == "critico" and no_mitigable and r["num_personas"] > 0:
            return "reubicar", "R2: critico y no mitigable (ladera >=40 % alta con informalidad/estado malo y >=2 eventos, o ronda <=30 m con >=2 eventos)"
        return "mitigar", "R3: critico/alto mitigable -> obra por tipo + mejoramiento si estado malo/regular"
    if not r["visita_vigente"] and r["nivel_amenaza"] == "alta":
        return "vigilar_controlar_ocupacion", "R4: amenaza alta sin visita vigente -> visita tecnica"
    return "comunicar", "R5: riesgo medio/bajo -> comunicar a familias (plan familiar, alertas por zona)"


def puntaje_post_plan(r, pesos, med, base, efecto=1.0):
    """R tras el plan, recalculando VARIABLES de entrada (no multiplicando). None si se reubica.
    efecto=0.5 → mitad del efecto. Mejoramiento: estado → Bueno (o Regular con la mitad)."""
    if med == "reubicar":
        return None
    if med != "mitigar":
        return base
    est_post = pesos["EST"]["Bueno"] if efecto >= 1 else pesos["EST"]["Regular"]
    over = {"estado": min(vf_vars(r, pesos)["estado"], est_post)}
    if r["tipo_amenaza"] == "deslizamiento":  # muro + drenaje: A baja media banda
        over.update(sin_muro=0.0, alcantarillado=0.0)
        bajas = 0.5 * efecto
    else:  # inundación (cauce) e incendio (cortafuego): A baja una banda
        bajas = 1.0 * efecto
    return puntaje(r, pesos, baja_bandas=bajas, obra_aplica=1.0, vf_override=over)[0]


def calcular(r, pesos):
    """Resultado completo de UN inmueble (sin posición, que depende del conjunto) → dict."""
    R, A, VF, VS = puntaje(r, pesos)
    p = round(R, 1)
    niv = nivel(p, pesos)
    med, regla = medida(r, niv)
    post = puntaje_post_plan(r, pesos, med, p)
    post = None if post is None else round(post, 1)
    personas = r["num_personas"]
    vuln = r["menores_5"] + r["adultos_mayores"] + r["personas_discapacidad"]
    return dict(
        id_inmueble=r["id_inmueble"], id_zona=r["id_zona"], tipo_amenaza=r["tipo_amenaza"], barrio=r["barrio"],
        localidad=r["localidad"], lat=r["latitud"], lon=r["longitud"], puntaje=p, nivel=niv,
        A=round(A, 3), VF=round(VF, 3), VS=round(VS, 3), explicacion=explicar(r, pesos, p),
        medida=med, regla=regla,
        banderas=dict(incierto=bool(r["incierto"]), construccion_nueva_2026=bool(r["construccion_nueva_2026"]),
                      visita_vigente=bool(r["visita_vigente"]), incoherencia_nivel=bool(r["incoherencia_nivel"]),
                      multiamenaza=bool(r["otras_amenazas"])),
        puntaje_post_plan=post, nivel_post_plan="reubicado" if post is None else nivel(post, pesos),
        personas=int(personas), menores_5=int(r["menores_5"]), adultos_mayores=int(r["adultos_mayores"]),
        discapacidad=int(r["personas_discapacidad"]),
        impacto=round(p / 100 * (personas + vuln), 3))  # los vulnerables cuentan doble


def calcular_todos(filas, pesos):
    """Calcula y ordena por puntaje e impacto descendentes; asigna `posicion` (1 = más prioritario)."""
    res = sorted((calcular(r, pesos) for r in filas), key=lambda x: (-x["puntaje"], -x["impacto"]))
    for i, x in enumerate(res, 1):
        x["posicion"] = i
    return res
