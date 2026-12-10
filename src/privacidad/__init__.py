"""Privacidad (Ley 1581 de 2012): supresión k<5, enmascaramiento y minimización."""
import re
from collections import Counter

K_MIN = 5
CAMPOS_PRIVADOS = {"id_inmueble", "id_hogar", "latitud", "longitud", "telefono", "telefono_enmascarado", "direccion", "direccion_aprox", "codigo_predial"}

# Rastros de un registro por inmueble o por hogar. Un archivo publicado sin control de acceso
# (sitio estático o paquete ciudadano) no puede contener ninguno.
PATRONES_PROHIBIDOS: tuple[tuple[str, str], ...] = (
    (r"INM-\d", "identificador de inmueble"),
    (r"HOG-\d", "identificador de hogar"),
    (r"\"(id_inmueble|ids_inmuebles|id_hogar|hogares|hogares_resumen|direccion|direccion_aprox)\"\s*:", "campo por inmueble u hogar"),
    (r"\"(lat|lon|latitud|longitud)\"\s*:", "coordenada de un inmueble"),
    (r"\"type\"\s*:\s*\"(Multi)?Point\"", "geometría de punto"),
    (r"grupo_sisben|\"sisben\"|tenencia|telefono|jefe_hogar|canal_contacto|acepta_notificaciones", "dato del hogar"),
)
_PROHIBIDOS = tuple((re.compile(patron), nombre) for patron, nombre in PATRONES_PROHIBIDOS)


def rastros_individuales(texto: str) -> list[str]:
    """Qué rastros de registros por inmueble u hogar hay en un texto publicado (vacío si ninguno)."""
    return [f"{nombre} ({m.group(0)[:40]})" for patron, nombre in _PROHIBIDOS if (m := patron.search(texto))]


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
