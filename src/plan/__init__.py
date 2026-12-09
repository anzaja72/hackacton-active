"""Paquete del plan de prevención por zona y cálculo de indicadores y metas."""
from src.plan.reglas import (
    agrupar_plan,
    asignar_medida,
    calcular_meta,
    efecto_post_plan,
    no_mitigable,
    regla_de,
    resumen_por_nivel,
)

__all__ = [
    "agrupar_plan",
    "asignar_medida",
    "calcular_meta",
    "cargar_indicadores",
    "cargar_plan",
    "efecto_post_plan",
    "ejecutar_plan",
    "no_mitigable",
    "regla_de",
    "resumen_por_nivel",
]


def __getattr__(nombre: str):
    if nombre in ("ejecutar_plan", "cargar_plan", "cargar_indicadores"):
        from src.plan import generar
        return getattr(generar, nombre)
    raise AttributeError(f"module 'src.plan' has no attribute {nombre!r}")
