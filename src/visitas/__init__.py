"""Notas de visita en campo: se guardan en el servidor local, aparte de los datos que calculan el riesgo."""
from src.visitas.almacen import ESTADO_PENDIENTE, guardar_nota, listar_notas

__all__ = ["ESTADO_PENDIENTE", "guardar_nota", "listar_notas"]
