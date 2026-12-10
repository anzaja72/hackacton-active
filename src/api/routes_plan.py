"""Rutas del plan que no forman parte de los contratos: detalle por escenario (Mitad / Completo) y simulador de inversión."""
import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from src.api import routes_datos
from src.api.auth import requiere_funcionario
from src.modelo import risk_model as rm
from src.modelo.generar import cargar_pesos, preparar_filas
from src.rutas import ruta_zonas
from src.plan import simulador
from src.plan.generar import ejecutar_plan
from src.plan.reglas import agrupar_plan

router = APIRouter()


def cargar_escenarios() -> dict[str, Any]:
    """Lee `data/out/escenarios_plan.json`; si falta (salidas viejas) regenera el plan del lote activo."""
    routes_datos._asegurar_salidas()
    ruta = routes_datos.DIR_OUT / "escenarios_plan.json"
    if not ruta.exists():
        ejecutar_plan(dir_clean=routes_datos.DIR_CLEAN, dir_out=routes_datos.DIR_OUT)
    return routes_datos._cargar_json(ruta)


@router.get("/api/plan/escenarios", tags=["plan"], summary="Efecto del plan por escenario, con población vulnerable (funcionario)")
def obtener_escenarios(_rol: str = Depends(requiere_funcionario)) -> dict[str, Any]:
    """Por escenario (efecto_mitad, efecto_completo): críticos que bajan, reubicados, personas que salen de
    riesgo crítico, su desglose (menores de 5 años, adultos mayores, personas con discapacidad; los subgrupos
    pueden solaparse) e inmuebles por nivel después del plan. Son proyecciones del motor del plan."""
    return cargar_escenarios()


class SolicitudSimulacion(BaseModel):
    presupuesto_cop: int = Field(..., ge=0, le=10**13, description="Presupuesto disponible en pesos")
    id_zona: str | None = Field(default=None, max_length=10, description="Una zona; vacío = toda la ciudad")
    cantidades: dict[str, dict[str, float]] = Field(
        default_factory=dict, description="Cantidades medidas en terreno: {grupo: {intervención: cantidad}}"
    )


def _nombres_zona() -> dict[str, str]:
    geo = json.loads(ruta_zonas().read_text(encoding="utf-8"))
    return {
        f["properties"]["id_zona"]: f["properties"].get("nombre_zona", f["properties"]["id_zona"])
        for f in geo["features"] if f["properties"].get("elemento") == "zona"
    }


@router.post("/api/plan/simular", tags=["plan"], summary="Simulador de inversión: qué grupos caben en un presupuesto (funcionario)")
def simular_inversion(cuerpo: SolicitudSimulacion, _rol: str = Depends(requiere_funcionario)) -> dict[str, Any]:
    """Recorre el plan en su orden técnico y dice qué grupos caben, cuáles quedan pendientes y por qué.

    El costo unitario sale del archivo de costos de referencia y la cantidad de los datos del lote; lo que
    hay que medir en terreno queda «pendiente de levantamiento» salvo que se digite. El efecto (inmuebles que
    salen de crítico, personas y población vulnerable) lo calcula el mismo motor del plan. No cambia pesos ni
    el factor de severidad de incendio.
    """
    pesos = cargar_pesos()
    filas = preparar_filas(routes_datos._dir_clean_efectivo(), pesos=pesos)
    resultados = rm.calcular_todos(filas, pesos)
    grupos = agrupar_plan(filas, resultados)
    nombres = _nombres_zona()
    zonas = sorted({g["id_zona"] for g in grupos})
    if cuerpo.id_zona is not None and cuerpo.id_zona not in zonas:
        raise HTTPException(status_code=404, detail=f"La zona {cuerpo.id_zona} no está en el plan.")
    config = simulador.cargar_config()
    costos = simulador.cargar_costos(routes_datos.RAIZ / config["fuente_costos"])
    try:
        res = simulador.simular(
            grupos, filas, {x["id_inmueble"]: x for x in resultados}, pesos, costos, config,
            presupuesto_cop=cuerpo.presupuesto_cop, id_zona=cuerpo.id_zona, cantidades=cuerpo.cantidades,
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    for g in res["grupos"]:
        g["nombre_zona"] = nombres.get(g["id_zona"], g["id_zona"])
    lote, fecha = routes_datos._info_lote_activo()
    return {
        **res,
        "lote": lote,
        "fecha_lote": fecha,
        "zonas": [{"id_zona": z, "nombre_zona": nombres.get(z, z)} for z in zonas],
        "fuente_costos": config["fuente_costos"],
        "nota_costos": config["nota_costos"],
        "costos_referencia": [{"intervencion": k, **v} for k, v in costos.items()],
        "factor_incendio": {
            "valor": pesos["SEVERIDAD"]["incendio_forestal"],  # se lee; el simulador no lo cambia
            **config["factor_incendio"],
            "modificado_por_el_simulador": False,
        },
    }
