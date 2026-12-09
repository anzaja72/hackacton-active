"""Cada contrato JSON Schema es válido y acepta un ejemplo válido (y rechaza uno roto)."""
import json
from pathlib import Path

import pytest
import yaml
from jsonschema import Draft202012Validator, ValidationError

RAIZ = Path(__file__).resolve().parent.parent
CONTRATOS = RAIZ / "contracts"

_conteos = dict(inmuebles=3, personas=10, menores_5=1, adultos_mayores=2, discapacidad=0)
_efecto = dict(criticos_que_bajan=5, reubicados=1, personas_que_salen=4)

EJEMPLOS = {
    "inmueble_resultado": dict(
        id_inmueble="INM-00001", id_zona="ZI-01", tipo_amenaza="inundacion", barrio="CENTRO", localidad="L1",
        lat=10.4, lon=-75.5, puntaje=72.5, nivel="critico", posicion=1, A=0.9, VF=0.8, VS=0.6,
        explicacion=[dict(variable="estado", puntos=6.1), dict(variable="material", puntos=4.0), dict(variable="eventos", puntos=2.5)],
        medida="mitigar", regla="R3",
        banderas=dict(incierto=False, construccion_nueva_2026=False, visita_vigente=True, incoherencia_nivel=False, multiamenaza=False),
        puntaje_post_plan=60.0, nivel_post_plan="alto", personas=4, menores_5=1, adultos_mayores=0, discapacidad=0),
    "grupo_plan": dict(
        orden=1, id_zona="ZI-01", tipo_amenaza="inundacion", medida="mitigar", regla="R3", justificacion="Texto",
        inmuebles=3, personas=10, menores_5=1, adultos_mayores=2, discapacidad=0, criticos=2, puntaje_medio=65.0,
        impacto=12.5, sin_visita_vigente=1, hogares_notificables=2, ids_inmuebles=["INM-00001"]),
    "indicadores": dict(
        por_nivel={n: _conteos for n in ("critico", "alto", "medio", "bajo")},
        vulnerables_en_critico=dict(menores_5=1, adultos_mayores=2, discapacidad=0),
        meta=dict(efecto_completo=_efecto, efecto_mitad=_efecto),
        validacion=dict(auc=0.7, calibracion={"critico": 1.0}, spearman_zona={"rho": 0.3}),
        limpieza={"Q10": 5}),
    "informe_calidad": dict(
        lote=dict(id="L-001", huella="abc", archivos=["inmuebles.csv"], fecha="2026-12-09", estado="pendiente_de_aprobacion", aprobado_por=None),
        totales=dict(inmuebles_entrada=915, inmuebles_limpios=910, inmuebles_cuarentena=0, hogares_limpios=1220,
                     eventos_limpios=139, correcciones_automaticas=51, marcas=138, registros_en_cuarentena=1),
        por_regla={"Q10": dict(nombre="Duplicado exacto", severidad="correccion_auto", accion="eliminar", registros=5, corregidos=5, marcados=0, en_cuarentena=0)},
        construcciones_2026=dict(total=41, nunca_visitadas=30, sin_visita_vigente=39),
        bloqueantes_pendientes=0,
        cuarentena=[dict(archivo="eventos.csv", registro="EVT-0133", regla="Q51", detalle="Evento futuro", estado="pendiente")]),
    "bitacora": dict(lote="L-001", archivo="inmuebles.csv", registro="INM-00067", campo="lat", valor_anterior="-75.5",
                     valor_nuevo="10.4", regla="Q20", accion="intercambio lat/lon", destino="bitacora", usuario=None, fecha="2026-12-09"),
    "respuesta_ia": dict(
        respuesta="Atienda primero ZI-01.", modo="plantilla", intencion="zonas_prioritarias", verificada=True,
        hechos=[dict(dato="prioridad 1", valor="ZI-01", fuente="plan_por_grupo")], fuentes=["plan_por_grupo"],
        enlaces=[dict(texto="Plan", ruta="/plan.html")], tiempo_s=0.1, advertencia=None),
}


def _esquema(nombre):
    return json.loads((CONTRATOS / f"{nombre}.schema.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("nombre", EJEMPLOS)
def test_esquema_valido_y_ejemplo_pasa(nombre):
    esquema = _esquema(nombre)
    Draft202012Validator.check_schema(esquema)
    Draft202012Validator(esquema).validate(EJEMPLOS[nombre])


@pytest.mark.parametrize("nombre", EJEMPLOS)
def test_ejemplo_roto_falla(nombre):
    roto = dict(EJEMPLOS[nombre]); roto.pop(next(iter(roto)))
    with pytest.raises(ValidationError):
        Draft202012Validator(_esquema(nombre)).validate(roto)


def test_pesos_suman_uno():
    p = yaml.safe_load((RAIZ / "config" / "pesos.yaml").read_text(encoding="utf-8"))
    assert sum(p["W_V"].values()) == pytest.approx(1)
    assert sum(p["W_VS"].values()) == pytest.approx(1)
    for tipo, w in p["W_VF"].items():
        assert sum(w.values()) == pytest.approx(1), tipo
