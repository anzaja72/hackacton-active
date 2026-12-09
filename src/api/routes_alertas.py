"""GET /api/alertas?desde=&hasta= (público)."""
from fastapi import APIRouter

from src.alertas import calcular_alertas

router = APIRouter()


@router.get("/api/alertas")
def alertas(desde: str | None = None, hasta: str | None = None):
    return calcular_alertas(desde, hasta)
