"""Configuración común de pruebas.

Define el token de servicio (solo para pruebas y scripts) y limpia las
sesiones y los bloqueos entre pruebas. En producción no existe ese token
salvo que se defina FUNCIONARIO_TOKEN de forma explícita.
"""
import pytest

TOKEN_SERVICIO_PRUEBAS = "demo-territorio-previene"


@pytest.fixture(autouse=True)
def _token_de_servicio_y_sesiones_limpias(monkeypatch):
    from src.api import auth

    monkeypatch.setenv("FUNCIONARIO_TOKEN", TOKEN_SERVICIO_PRUEBAS)
    auth._sesiones.clear()
    auth._fallos.clear()
    yield
    auth._sesiones.clear()
    auth._fallos.clear()
