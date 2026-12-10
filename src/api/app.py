"""API + web estática. make api → uvicorn src.api.app:app"""
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from src.api import (
    routes_3d, routes_alertas, routes_datos, routes_ia, routes_lotes, routes_plan, routes_publicacion, routes_sesion,
    routes_visitas,
)

RAIZ = Path(__file__).resolve().parents[2]
DIR_WEB = RAIZ / "web"

app = FastAPI(title="Territorio Previene", version="1.0.0")
for modulo in (
    routes_datos, routes_lotes, routes_ia, routes_alertas, routes_3d, routes_sesion, routes_plan, routes_visitas,
    routes_publicacion,
):
    app.include_router(modulo.router)


@app.get("/api/salud", include_in_schema=False)
def salud():
    return {"estado": "ok"}


@app.api_route("/api/{resto:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
def api_no_encontrada(resto: str):
    # Va después de los routers: solo atrapa rutas /api desconocidas (JSON, no HTML)
    return JSONResponse({"detail": f"Ruta de API no encontrada: /api/{resto}"}, status_code=404)


@app.get("/", include_in_schema=False)
def inicio():
    return FileResponse(DIR_WEB / "inicio.html")


# De último: sirve web/ (css, js, vendor, páginas .html)
app.mount("/", StaticFiles(directory=DIR_WEB, html=True), name="web")
