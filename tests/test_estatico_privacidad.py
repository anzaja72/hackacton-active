"""La versión estática (web/estatico) se publica sin control de acceso: no debe traer datos por hogar."""
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
ESTATICO = RAIZ / "web" / "estatico"
PROHIBIDOS = (
    "grupo_sisben",
    "tenencia",
    "telefono",
    "jefe_hogar",
    "HOG-",
    "canal_contacto",
    "id_hogar",
    "acepta_notificaciones",
)

pytestmark = pytest.mark.skipif(not ESTATICO.is_dir(), reason="web/estatico no está generado")


def test_estatico_sin_campos_sensibles_de_hogares():
    hallazgos = []
    for ruta in ESTATICO.rglob("*"):
        if not ruta.is_file():
            continue
        texto = ruta.read_text(encoding="utf-8", errors="ignore")
        for campo in PROHIBIDOS:
            if campo in texto:
                hallazgos.append(f"{ruta.relative_to(RAIZ)}: {campo}")
    assert not hallazgos, "Datos sensibles en la versión estática:\n" + "\n".join(hallazgos[:20])


def test_estatico_conserva_agregados_y_vistas_complementarias():
    import json

    inm = json.loads((ESTATICO / "api" / "inmuebles" / "INM-00473.json").read_text(encoding="utf-8"))
    assert "hogares" not in inm
    assert set(inm["hogares_resumen"]) >= {"num_hogares", "personas", "menores_5", "adultos_mayores", "personas_discapacidad"}
    assert (ESTATICO / "api" / "3d" / "terreno.json").is_file()
    assert (ESTATICO / "api" / "ia" / "respuestas.json").is_file()
