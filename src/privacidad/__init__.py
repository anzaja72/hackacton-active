"""Privacidad (Ley 1581 de 2012): supresión k<5, enmascaramiento y minimización."""
from collections import Counter

K_MIN = 5
CAMPOS_PRIVADOS = {"id_inmueble", "id_hogar", "latitud", "longitud", "telefono", "telefono_enmascarado", "direccion", "direccion_aprox", "codigo_predial"}


def suprimir(n: int, k: int = K_MIN) -> str | int:
    """Conteo para tabla/API: '<5' si 0 < n < k."""
    return "<5" if 0 < n < k else n


def suprimir_texto(n: int, k: int = K_MIN) -> str:
    return "menos de 5" if 0 < n < k else str(n)


def enmascarar_telefono(tel: str) -> str:
    """3 primeros y 4 últimos dígitos: 3151238037 -> 315***8037."""
    d = "".join(c for c in str(tel) if c.isdigit())
    return f"{d[:3]}***{d[-4:]}" if len(d) >= 7 else "***"


def hogares_notificables(hogares: list[dict]) -> list[dict]:
    """Solo hogares con acepta_notificaciones == True (acepta valores bool o texto)."""
    return [h for h in hogares if str(h.get("acepta_notificaciones")).lower() == "true"]


def agregar_publico(inmuebles: list[dict], campos=("id_zona", "barrio")) -> dict[str, list[dict]]:
    """Conteo de inmuebles por zona y por barrio con supresión k<5."""
    out = {}
    for c in campos:
        cnt = Counter(i[c] for i in inmuebles)
        out[c] = [{c: k, "inmuebles": suprimir(n)} for k, n in sorted(cnt.items())]
    return out


def minimizar_publico(registro: dict) -> dict:
    """Quita identificadores, teléfonos y coordenadas de la vista pública."""
    return {k: v for k, v in registro.items() if k not in CAMPOS_PRIVADOS}
