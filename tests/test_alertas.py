from src.alertas import calcular_alertas


def test_conteos_sep_2026():
    r = {a["id_zona"]: a for a in calcular_alertas()["alertas"]}
    assert r["ZI-06"]["horas_sobre_umbral"] == 5
    for z in ("ZI-01", "ZI-04", "ZI-05"):
        assert r[z]["horas_sobre_umbral"] == 3
    for z in ("ZD-02", "ZD-05"):
        assert r[z]["horas_sobre_umbral"] == 0
    for z in ("ZF-01", "ZF-02"):
        assert not r[z]["tiene_umbral"] and r[z]["horas_sobre_umbral"] == 0


def test_filtro_fechas():
    r = calcular_alertas("2026-09-01", "2026-09-01")
    assert all(s["fecha_hora"].startswith("2026-09-01") for s in r["serie"])
