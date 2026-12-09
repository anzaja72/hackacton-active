"""Validación del modelo de riesgo contra eventos históricos (sin `eventos_previos` en el puntaje).

Calcula:
1. AUC del puntaje recalculado sin `eventos_previos` frente a `eventos_previos >= 2`.
2. Tabla de calibración por nivel (del puntaje sin eventos).
3. Correlaciones de Spearman por zona frente a `eventos_historicos.csv` / `eventos.csv`.
Se reportan tal cual salgan, aunque la señal sea débil. Funciones puras sin I/O.
"""
import numpy as np
import pandas as pd

NIVELES = ["critico", "alto", "medio", "bajo"]


def auc(score: pd.Series, y: pd.Series) -> float | None:
    """AUC por rangos (Mann-Whitney U). Devuelve `None` si solo hay una clase."""
    yb = y.astype(bool)
    n1 = int(yb.sum())
    n0 = int((~yb).sum())
    if n1 == 0 or n0 == 0:
        return None
    r = score.rank()
    val = float((r[yb].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))
    return None if np.isnan(val) else round(val, 3)


def spearman(a: pd.Series, b: pd.Series) -> float | None:
    """Correlación de rangos de Spearman. Devuelve `None` si hay < 3 observaciones o varianza nula."""
    if len(a) < 3 or a.nunique() < 2 or b.nunique() < 2:
        return None
    val = float(a.rank().corr(b.rank()))
    return None if np.isnan(val) else round(val, 3)


def auc_por_amenaza(inm: pd.DataFrame) -> dict:
    """Desglose de AUC global, amenaza sola y por tipo de amenaza."""
    y = inm["eventos_previos"] >= 2
    out = {
        "auc_puntaje_sin_eventos_vs_eventos_previos_ge2": auc(inm["puntaje_sin_eventos"], y),
        "auc_amenaza_sola": auc(inm["A"], y),
        "n_positivos": int(y.sum()),
        "n": int(len(y)),
    }
    for t in ("inundacion", "deslizamiento", "incendio_forestal"):
        m = inm["tipo_amenaza"] == t
        if m.any():
            out[f"auc_{t}"] = auc(inm.loc[m, "puntaje_sin_eventos"], y[m])
    return out


def calibracion_por_nivel(inm: pd.DataFrame, nivel_de) -> dict:
    """Porcentaje con `>= 2` eventos previos y media de eventos por nivel (sin `eventos_previos`)."""
    niv = inm["puntaje_sin_eventos"].map(nivel_de)
    calib = {}
    for n in NIVELES:
        s = inm.loc[niv == n, "eventos_previos"]
        calib[n] = {
            "inmuebles": int(len(s)),
            "pct_con_2o_mas_eventos": round(100 * float((s >= 2).mean()), 1) if len(s) else None,
            "eventos_previos_medio": round(float(s.mean()), 2) if len(s) else None,
        }
    return calib


def spearman_por_zona(inm: pd.DataFrame, eventos: pd.DataFrame, nivel_de) -> dict:
    """Correlaciones de Spearman por zona entre el puntaje/proporción crítico-alto y los eventos históricos."""
    ev = eventos.copy()
    agg_ev = {"eventos": ("id_zona", "count")}
    if "personas_afectadas" in ev.columns:
        ev["personas_afectadas"] = pd.to_numeric(ev["personas_afectadas"], errors="coerce").fillna(0)
        agg_ev["personas_afectadas"] = ("personas_afectadas", "sum")
    ez = ev.groupby("id_zona").agg(**agg_ev)

    niv = inm["puntaje"].map(nivel_de)
    zz = (
        inm.assign(_ca=niv.isin(["critico", "alto"]))
        .groupby("id_zona")
        .agg(
            inmuebles=("id_inmueble", "count"),
            puntaje_medio_sin_eventos=("puntaje_sin_eventos", "mean"),
            pct_critico_alto=("_ca", lambda s: 100 * float(s.mean())),
            eventos_previos_medio=("eventos_previos", "mean"),
        )
        .join(ez)
        .fillna(0)
    )
    zz["eventos_por_100_inm"] = 100 * zz["eventos"] / zz["inmuebles"]

    metricas_b = ["eventos", "eventos_por_100_inm"]
    if "personas_afectadas" in zz.columns:
        metricas_b.append("personas_afectadas")

    sp: dict[str, float | int | None] = {"n_zonas": int(len(zz))}
    for a in ("puntaje_medio_sin_eventos", "pct_critico_alto"):
        for b in metricas_b:
            sp[f"spearman_{a}_vs_{b}"] = spearman(zz[a], zz[b])

    sp["spearman_eventos_previos_medio_vs_eventos_zona"] = spearman(zz["eventos_previos_medio"], zz["eventos"])

    if "fecha" in ev.columns:
        fechas = pd.to_datetime(ev["fecha"], errors="coerce")
        validas = ev.loc[fechas.notna()].assign(_per=np.where(fechas[fechas.notna()].dt.year <= 2020, "a", "b"))
        if len(validas):
            evp = validas.groupby(["id_zona", "_per"]).size().unstack(fill_value=0).reindex(zz.index, fill_value=0)
            if "a" in evp.columns and "b" in evp.columns:
                sp["estabilidad_temporal_eventos_zona_2015_20_vs_2021_26"] = spearman(evp["a"], evp["b"])

    for prefijo in ("ZI", "ZD"):
        sub = zz[zz.index.str.startswith(prefijo)]
        sp[f"spearman_{prefijo}_puntaje_sin_eventos_vs_eventos"] = spearman(
            sub["puntaje_medio_sin_eventos"], sub["eventos"]
        )
    return sp


def validar(inm: pd.DataFrame, eventos: pd.DataFrame, nivel_de) -> dict:
    """Devuelve `{auc, calibracion, spearman_zona}` conforme a `contracts/indicadores.schema.json`."""
    y = inm["eventos_previos"] >= 2
    return {
        "auc": auc(inm["puntaje_sin_eventos"], y),
        "calibracion": calibracion_por_nivel(inm, nivel_de),
        "spearman_zona": spearman_por_zona(inm, eventos, nivel_de),
    }
