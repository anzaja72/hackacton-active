"""Sugerencias de limpieza (Q01 columnas, Q02 valores, Q31 barrios) con QVAC.

Combina la similitud de texto (difflib) y la similitud coseno de embeddings locales
(EMBEDDINGGEMMA_300M_Q4_0) mediante su PROMEDIO (nunca el máximo; ver §14.7).
Si QVAC está apagado o no disponible, devuelve solo similitud de texto.
Nunca modifica ni aplica cambios sobre los datos: una persona siempre decide.
"""
from __future__ import annotations

import difflib
from typing import Sequence

import numpy as np

from .motor import cargar_config, embeber

_CACHE_CATALOGOS: dict[tuple[str, ...], np.ndarray] = {}


def _normalizar_etiqueta(s: str) -> str:
    return s.replace("_", " ").strip()


def _coseno(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    na = np.linalg.norm(a, axis=-1, keepdims=True)
    nb = np.linalg.norm(b, axis=-1, keepdims=True)
    na = np.where(na == 0, 1.0, na)
    nb = np.where(nb == 0, 1.0, nb)
    return (a / na) @ (b / nb).T


def limpiar_cache_sugerencias() -> None:
    """Limpia el caché en memoria de embeddings de catálogos."""
    _CACHE_CATALOGOS.clear()


def sugerir(
    valor: str,
    candidatos: Sequence[str],
    k: int = 3,
    umbral: float | None = None,
) -> list[tuple[str, float, str]]:
    """Devuelve hasta k sugerencias [(candidato, puntaje, fuente)] ordenadas de mayor a menor.

    - fuente = 'ia_local' cuando combina el promedio de difflib + embeddings QVAC.
    - fuente = 'texto' cuando QVAC está desactivado o sin modelo disponible.
    """
    lista = [str(c) for c in candidatos if str(c).strip()]
    texto = (valor or "").strip()
    if not texto or not lista or k <= 0:
        return []

    cfg = cargar_config()
    corte = float(cfg.get("umbral_sugerencia", 0.45)) if umbral is None else float(umbral)

    texto_norm = _normalizar_etiqueta(texto).casefold()
    etiquetas_cat = [_normalizar_etiqueta(c) for c in lista]
    sim_txt = np.array(
        [difflib.SequenceMatcher(None, texto_norm, et.casefold()).ratio() for et in etiquetas_cat],
        dtype=np.float32,
    )

    fuente = "texto"
    puntajes = sim_txt

    if cfg.get("activo", True):
        clave_cat = tuple(lista)
        vec_cat = _CACHE_CATALOGOS.get(clave_cat)
        if vec_cat is None:
            vec_cat = embeber(etiquetas_cat)
            if vec_cat is not None and len(vec_cat) == len(lista):
                _CACHE_CATALOGOS[clave_cat] = vec_cat
            else:
                vec_cat = None
        if vec_cat is not None:
            vec_val = embeber([_normalizar_etiqueta(texto)])
            if vec_val is not None and len(vec_val) == 1:
                sim_ia = _coseno(vec_val, vec_cat)[0]
                # Regla dura (§14.7): PROMEDIO de difflib + coseno embeddings (nunca máximo)
                puntajes = (sim_txt + sim_ia) / 2.0
                fuente = "ia_local"

    indices = np.argsort(-puntajes)
    salida: list[tuple[str, float, str]] = []
    for idx in indices:
        p = float(puntajes[int(idx)])
        if p < corte:
            continue
        salida.append((lista[int(idx)], round(p, 2), fuente))
        if len(salida) >= k:
            break
    return salida


def sugerir_dicts(
    valor: str,
    candidatos: Sequence[str],
    k: int = 3,
    umbral: float | None = None,
) -> list[dict[str, object]]:
    """Formato serializable [{candidato, puntaje, fuente}] para filas de cuarentena en API."""
    return [
        {"candidato": cand, "puntaje": punt, "fuente": fte}
        for cand, punt, fte in sugerir(valor, candidatos, k=k, umbral=umbral)
    ]
