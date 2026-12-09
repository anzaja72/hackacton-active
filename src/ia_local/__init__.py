"""Módulo de IA local con QVAC: asistente verificado (P7) y sugerencias de limpieza (P5)."""
from .enrutador import INTENCIONES, enrutar
from .hechos import obtener_hechos
from .motor import (
    MotorFalso,
    cargar_config,
    configurar_ia,
    embeber,
    estado_motor,
    orquestar,
    redactar,
    restaurar_motor,
    usar_motor,
)
from .sugerencias import sugerir, sugerir_dicts
from .verificador import formatear_es_co, numeros, responder_pregunta, verificar

__all__ = [
    "INTENCIONES",
    "MotorFalso",
    "cargar_config",
    "configurar_ia",
    "embeber",
    "enrutar",
    "estado_motor",
    "formatear_es_co",
    "numeros",
    "obtener_hechos",
    "orquestar",
    "redactar",
    "responder_pregunta",
    "restaurar_motor",
    "sugerir",
    "sugerir_dicts",
    "usar_motor",
    "verificar",
]
