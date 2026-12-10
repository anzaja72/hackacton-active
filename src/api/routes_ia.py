"""Endpoints de IA local: POST /api/ia/preguntar y GET /api/ia/estado (solo funcionario)."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import jsonschema
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from src.api.auth import requiere_funcionario
from src.ia_local.motor import estado_motor
from src.ia_local.verificador import responder_pregunta

RAIZ = Path(__file__).resolve().parents[2]
_SCHEMA_RESPUESTA = json.loads(
    (RAIZ / "contracts" / "respuesta_ia.schema.json").read_text(encoding="utf-8")
)

router = APIRouter()


class SolicitudPregunta(BaseModel):
    pregunta: str = Field(..., min_length=1, max_length=600)


@router.post("/api/ia/preguntar")
async def preguntar_ia(
    cuerpo: SolicitudPregunta,
    _rol: str = Depends(requiere_funcionario),
) -> dict[str, Any]:
    """Responde una pregunta sobre el plan con cifras verificadas (requiere token de funcionario)."""
    pregunta = cuerpo.pregunta.strip()
    if not pregunta:
        raise HTTPException(status_code=422, detail="La pregunta no puede estar vacía")
    resultado = await asyncio.to_thread(responder_pregunta, pregunta)
    jsonschema.validate(instance=resultado, schema=_SCHEMA_RESPUESTA)
    return resultado


@router.get("/api/ia/estado")
async def obtener_estado_ia(
    _rol: str = Depends(requiere_funcionario),
) -> dict[str, Any]:
    """Devuelve el estado del motor local QVAC, modelos cargados, chip y llamadas externas (= 0)."""
    est = estado_motor()
    return {
        "activo": bool(est["activo"]),
        "modelo_texto": est["modelo_texto"],
        "adaptador_lora": bool(est.get("adaptador_lora", False)),
        "modelo_embeddings": est["modelo_embeddings"],
        "modelos_cargados": list(est["modelos_cargados"]),
        "modo": est["modo"],
        "donde_corre": est["donde_corre"],
        "chip": est["chip"],
        "velocidad_ultima_s": est["velocidad_ultima_s"],
        "llamadas_externas_ia": int(est.get("llamadas_externas_ia", 0)),
    }
