"""Configuración común de pruebas.

1. Lote de referencia: las pruebas comprueban cifras exactas del lote de ejemplo del reto (data/raw/).
   Antes de cargar la aplicación se arma ese lote en una carpeta temporal (limpieza, modelo y plan,
   igual que `make datos modelo plan`) y TP_DIR_DATOS / TP_DIR_LOTES apuntan ahí. Así las pruebas no
   dependen del lote que el funcionario tenga aprobado en este equipo, y tampoco lo modifican.
2. Token de servicio (solo para pruebas y scripts) y sesiones limpias entre pruebas. En producción no
   existe ese token salvo que se defina FUNCIONARIO_TOKEN de forma explícita.
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

TOKEN_SERVICIO_PRUEBAS = "demo-territorio-previene"
RAIZ = Path(__file__).resolve().parents[1]
_TEMPORAL = Path(tempfile.mkdtemp(prefix="tp-pruebas-"))


def _armar_lote_de_referencia() -> None:
    os.environ["TP_DIR_DATOS"] = str(_TEMPORAL / "data")
    os.environ["TP_DIR_LOTES"] = str(_TEMPORAL / "lotes")
    (_TEMPORAL / "lotes").mkdir(parents=True)
    for modulo in ("src.limpieza.procesar", "src.modelo.generar", "src.plan.generar"):
        r = subprocess.run([sys.executable, "-m", modulo], cwd=RAIZ, env=os.environ.copy(),
                           capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError(f"No se pudo armar el lote de referencia ({modulo}):\n{r.stdout}\n{r.stderr}")


_armar_lote_de_referencia()


def pytest_unconfigure(config):
    shutil.rmtree(_TEMPORAL, ignore_errors=True)


@pytest.fixture(autouse=True)
def _token_de_servicio_y_sesiones_limpias(monkeypatch):
    from src.api import auth

    monkeypatch.setenv("FUNCIONARIO_TOKEN", TOKEN_SERVICIO_PRUEBAS)
    auth._sesiones.clear()
    auth._fallos.clear()
    yield
    auth._sesiones.clear()
    auth._fallos.clear()
