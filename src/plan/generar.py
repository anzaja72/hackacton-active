"""Entrypoint del plan y la validación: `python -m src.plan.generar` (`make plan`).

Lee los datos limpios de `data/clean/` (con fallback a `ref/lotes/sample/limpios/` si aún no existe),
recalcula escenarios con `src.modelo.risk_model`, valida contra eventos históricos y escribe:
- `data/out/plan_por_grupo.json` y `data/out/plan_por_grupo.csv` (contrato `grupo_plan.schema.json`)
- `data/out/indicadores.json` (contrato `indicadores.schema.json`)
- `data/out/escenarios_plan.json` (detalle por escenario: desglose de población vulnerable que sale de
  riesgo crítico e inmuebles por nivel después del plan). No amplía ningún contrato de `contracts/`.
"""
import json
import sys
import time
from pathlib import Path

import pandas as pd
from jsonschema import Draft202012Validator

from src.modelo import risk_model as rm
from src.modelo.generar import DIR_CLEAN, DIR_FALLBACK, DIR_OUT, cargar_pesos, preparar_filas
from src.rutas import DIR_LOTES, DIR_RAW
from src.plan.reglas import agrupar_plan, calcular_meta, detalle_escenario, resumen_por_nivel
from src.validacion.validar import validar

RAIZ = Path(__file__).resolve().parents[2]
RUTA_SCHEMA_GRUPO = RAIZ / "contracts" / "grupo_plan.schema.json"
RUTA_SCHEMA_INDICADORES = RAIZ / "contracts" / "indicadores.schema.json"
RUTA_EVENTOS_RAW = DIR_RAW / "eventos_historicos.csv"

COLUMNAS_GRUPO = [
    "orden", "id_zona", "tipo_amenaza", "medida", "regla", "justificacion",
    "inmuebles", "personas", "menores_5", "adultos_mayores", "discapacidad",
    "criticos", "puntaje_medio", "impacto", "sin_visita_vigente",
    "hogares_notificables", "ids_inmuebles",
]


def _resolver_dir_clean(dir_clean=None) -> Path:
    if dir_clean is not None:
        return Path(dir_clean)
    return DIR_CLEAN if (DIR_CLEAN / "inmuebles.csv").exists() else DIR_FALLBACK


def _resolver_eventos(d_clean: Path, ruta_eventos=None) -> Path:
    if ruta_eventos is not None:
        return Path(ruta_eventos)
    for candidato in (d_clean / "eventos.csv", d_clean / "eventos_historicos.csv", RUTA_EVENTOS_RAW):
        if candidato.exists():
            return candidato
    return RUTA_EVENTOS_RAW


def cargar_conteos_limpieza(d_clean: Path, ruta_informe=None) -> dict[str, int]:
    """Extrae `{regla_id: conteo}` desde `informe_calidad.json` del lote activo o de referencia."""
    if ruta_informe is not None:
        candidatos = [Path(ruta_informe)]
    else:
        candidatos = [d_clean / "informe_calidad.json", d_clean.parent / "informe_calidad.json"]
        for base_lotes in (d_clean.parent / "lotes", d_clean.parent.parent / "lotes", DIR_LOTES):
            if base_lotes.is_dir():
                informes = sorted(base_lotes.glob("*/informe_calidad.json"), key=lambda p: p.stat().st_mtime, reverse=True)
                candidatos.extend(informes)
        candidatos.append(RAIZ / "ref" / "lotes" / "sample" / "informe_calidad.json")
    for ruta in candidatos:
        if ruta.exists():
            datos = json.loads(ruta.read_text(encoding="utf-8"))
            por_regla = datos.get("por_regla", {})
            return {
                str(k): (int(v) if isinstance(v, int) else int(v.get("registros", 0)))
                for k, v in por_regla.items()
            }
    return {}


def _tabla_validacion(filas: list[dict], resultados_por_id: dict[str, dict], pesos: dict) -> pd.DataFrame:
    registros = []
    for r in filas:
        res = resultados_por_id[r["id_inmueble"]]
        r_sin, a_val, _, _ = rm.puntaje(r, pesos, usar_eventos=False)
        registros.append(dict(
            id_inmueble=r["id_inmueble"],
            id_zona=r["id_zona"],
            tipo_amenaza=r["tipo_amenaza"],
            eventos_previos=int(r["eventos_previos"]),
            puntaje=float(res["puntaje"]),
            A=float(a_val),
            puntaje_sin_eventos=float(r_sin),
        ))
    return pd.DataFrame(registros)


def ejecutar_plan(
    dir_clean=None,
    dir_out=None,
    pesos=None,
    ruta_zonas=None,
    ruta_eventos=None,
    ruta_informe=None,
) -> dict:
    """Genera y valida `plan_por_grupo.csv`, `plan_por_grupo.json` e `indicadores.json`.

    Devuelve `{"grupos": list[dict], "indicadores": dict}`.
    """
    t0 = time.time()
    pesos = pesos or cargar_pesos()
    d_clean = _resolver_dir_clean(dir_clean)
    d_out = Path(dir_out) if dir_out is not None else DIR_OUT
    d_out.mkdir(parents=True, exist_ok=True)

    filas = preparar_filas(d_clean, ruta_zonas=ruta_zonas, pesos=pesos)
    resultados = rm.calcular_todos(filas, pesos)
    res_por_id = {x["id_inmueble"]: x for x in resultados}

    grupos = agrupar_plan(filas, resultados)
    val_grupo = Draft202012Validator(json.loads(RUTA_SCHEMA_GRUPO.read_text(encoding="utf-8")))
    for g in grupos:
        val_grupo.validate(g)

    por_nivel, vulnerables_en_critico = resumen_por_nivel(resultados)
    meta = dict(
        efecto_completo=calcular_meta(filas, res_por_id, pesos, efecto=1.0),
        efecto_mitad=calcular_meta(filas, res_por_id, pesos, efecto=0.5),
    )

    ev_path = _resolver_eventos(d_clean, ruta_eventos)
    eventos = pd.read_csv(ev_path)
    df_val = _tabla_validacion(filas, res_por_id, pesos)
    validacion = validar(df_val, eventos, lambda p: rm.nivel(p, pesos))
    limpieza = cargar_conteos_limpieza(d_clean, ruta_informe)

    indicadores = dict(
        por_nivel=por_nivel,
        vulnerables_en_critico=vulnerables_en_critico,
        meta=meta,
        validacion=validacion,
        limpieza=limpieza,
    )
    val_ind = Draft202012Validator(json.loads(RUTA_SCHEMA_INDICADORES.read_text(encoding="utf-8")))
    val_ind.validate(indicadores)

    (d_out / "plan_por_grupo.json").write_text(
        json.dumps(grupos, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    filas_csv = [
        {**g, "ids_inmuebles": json.dumps(g["ids_inmuebles"], ensure_ascii=False)}
        for g in grupos
    ]
    pd.DataFrame(filas_csv, columns=COLUMNAS_GRUPO).to_csv(d_out / "plan_por_grupo.csv", index=False)
    (d_out / "indicadores.json").write_text(
        json.dumps(indicadores, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    escenarios = {
        clave: detalle_escenario(filas, res_por_id, pesos, efecto=efecto)
        for clave, efecto in (("efecto_completo", 1.0), ("efecto_mitad", 0.5))
    }
    for clave, esc in escenarios.items():  # las mismas cifras de la meta, nunca dos cálculos distintos
        assert all(esc[k] == meta[clave][k] for k in meta[clave]), f"Escenario {clave} no coincide con la meta"
    (d_out / "escenarios_plan.json").write_text(
        json.dumps(escenarios, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    ec, em = meta["efecto_completo"], meta["efecto_mitad"]
    print(
        f"plan: {len(grupos)} grupos en {time.time() - t0:.2f} s · "
        f"meta {em['criticos_que_bajan']}–{ec['criticos_que_bajan']} críticos "
        f"({em['personas_que_salen']}–{ec['personas_que_salen']} personas) · "
        f"AUC={validacion['auc']} → {d_out}"
    )
    return dict(grupos=grupos, indicadores=indicadores, escenarios=escenarios)


def cargar_plan(dir_out=None) -> list[dict]:
    """Lee `plan_por_grupo.json` desde `dir_out` (o lo genera si aún no existe)."""
    d_out = Path(dir_out) if dir_out is not None else DIR_OUT
    ruta = d_out / "plan_por_grupo.json"
    if not ruta.exists():
        return ejecutar_plan(dir_out=d_out)["grupos"]
    return json.loads(ruta.read_text(encoding="utf-8"))


def cargar_indicadores(dir_out=None) -> dict:
    """Lee `indicadores.json` desde `dir_out` (o lo genera si aún no existe)."""
    d_out = Path(dir_out) if dir_out is not None else DIR_OUT
    ruta = d_out / "indicadores.json"
    if not ruta.exists():
        return ejecutar_plan(dir_out=d_out)["indicadores"]
    return json.loads(ruta.read_text(encoding="utf-8"))


def cargar_escenarios(dir_out=None) -> dict:
    """Lee `escenarios_plan.json` desde `dir_out` (o lo genera si aún no existe)."""
    d_out = Path(dir_out) if dir_out is not None else DIR_OUT
    ruta = d_out / "escenarios_plan.json"
    if not ruta.exists():
        return ejecutar_plan(dir_out=d_out)["escenarios"]
    return json.loads(ruta.read_text(encoding="utf-8"))


if __name__ == "__main__":
    ejecutar_plan()
    sys.exit(0)
