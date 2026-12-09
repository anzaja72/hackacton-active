"""Adaptador de IA local con QVAC (texto, embeddings y orquestación de herramientas).

Todo corre en el mismo equipo mediante el SDK local de QVAC. No importa ni usa
ningún servicio de IA en la nube. Incluye caché singleton en proceso y un motor
falso determinista para pruebas unitarias.
"""
from __future__ import annotations

import asyncio
import atexit
import importlib.util
import inspect
import json
import os
import platform
import re
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Callable

import numpy as np
import yaml

RAIZ = Path(__file__).resolve().parents[2]
RUTA_CONFIG = RAIZ / "config" / "ia_local.yaml"

INSTRUCCION_REDACCION = (
    "Usted es el asistente técnico del equipo de prevención del riesgo de una alcaldía. "
    "Responda en español claro, en tercera persona o de forma impersonal (nunca en primera persona: "
    "no escriba «atiendo», «recomiendo» ni «tengo»), usando ÚNICAMENTE los datos entregados. "
    "Incluya TODOS los datos principales de la lista que se le entrega, sin omitir ninguno. "
    "Solo cuando los datos traen elementos «prioridad 1», «prioridad 2», etc., empiece con «Prioridades del plan:» y "
    "nombre cada uno en su orden, uno por línea («Prioridad 1: …»); no use «atender primero». "
    "Para cualquier otra pregunta escriba una o dos frases corridas con las cifras pedidas y no hable de prioridades. "
    "Escriba los números exactamente como aparecen en los datos y no numere listas. "
    "Si los datos traen un alcance (tipo de amenaza, zona, barrio o localidad), la respuesta solo aplica a ese alcance: "
    "nómbrelo y no lo generalice. "
    "No agregue cifras, porcentajes ni códigos que no estén en los datos. "
    "No compare cifras distintas entre sí (como inmuebles con personas) ni agregue opiniones o juicios. "
    "Respete estrictamente el orden de prioridad dado. "
    "Llame «Deslizamiento (movimiento en masa)» al deslizamiento. "
    "Escriba los decimales con coma (por ejemplo 88,7). /no_think"
)

INSTRUCCION_ORQUESTAR = (
    "Usted es el asistente técnico del plan de prevención del riesgo. "
    "Si la pregunta corresponde a una de las herramientas disponibles, llame exactamente a una herramienta "
    "y redacte la respuesta en español claro, en tercera persona, incluyendo todos los datos principales, usando SOLO los datos devueltos por ella, "
    "sin inventar cifras ni cambiar el orden de prioridad. "
    "Si la pregunta no trata sobre el plan, riesgo, inmuebles, zonas, lluvias o calidad de datos, "
    "no llame herramientas y responda únicamente: FUERA_DE_ALCANCE. /no_think"
)

_RE_THINK = re.compile(r"<think>.*?</think>", re.IGNORECASE | re.DOTALL)
_RE_THINK_ABIERTO = re.compile(r"<think>.*$", re.IGNORECASE | re.DOTALL)

_CONFIG_OVERRIDE: dict[str, Any] | None = None
_CHIP_CACHE: str | None = None


class ErrorMotorIA(RuntimeError):
    """Fallo o inactividad del motor de IA local."""


def limpiar_salida_llm(texto: str) -> str:
    """Elimina bloques <think> del modelo y espacios sobrantes."""
    sin_think = _RE_THINK.sub("", texto or "")
    sin_think = _RE_THINK_ABIERTO.sub("", sin_think)
    return sin_think.strip()


def cargar_config(ruta: Path | None = None) -> dict[str, Any]:
    """Carga config/ia_local.yaml aplicando overrides de prueba si existen."""
    base = {
        "activo": True,
        "modelo_texto": "QWEN3_4B_INST_Q4_K_M",
        "modelo_embeddings": "EMBEDDINGGEMMA_300M_Q4_0",
        "tiempo_maximo_s": 20,
        "umbral_sugerencia": 0.45,
        "servidor_delegado": {
            "activo": False,
            "url": "",
            "token_env": "IA_SERVIDOR_DELEGADO_TOKEN",
        },
    }
    archivo = ruta or RUTA_CONFIG
    if archivo.exists():
        cargado = yaml.safe_load(archivo.read_text(encoding="utf-8")) or {}
        base.update(cargado)
    if _CONFIG_OVERRIDE:
        for k, v in _CONFIG_OVERRIDE.items():
            if isinstance(v, dict) and isinstance(base.get(k), dict):
                base[k] = {**base[k], **v}
            else:
                base[k] = v
    return base


def configurar_ia(overrides: dict[str, Any] | None) -> None:
    """Fija o limpia overrides de configuración en memoria (para tests)."""
    global _CONFIG_OVERRIDE
    _CONFIG_OVERRIDE = dict(overrides) if overrides is not None else None


def qvac_instalado() -> bool:
    """Indica si tetherto-qvac-sdk está disponible en el entorno actual."""
    return importlib.util.find_spec("tetherto.qvac_sdk") is not None


def detectar_chip() -> str:
    """Devuelve el nombre del procesador local (ej. 'Apple M5')."""
    global _CHIP_CACHE
    if _CHIP_CACHE:
        return _CHIP_CACHE
    if platform.system() == "Darwin":
        try:
            r = subprocess.run(
                ["sysctl", "-n", "machdep.cpu.brand_string"],
                capture_output=True,
                text=True,
                timeout=2,
                check=False,
            )
            if r.returncode == 0 and r.stdout.strip():
                _CHIP_CACHE = r.stdout.strip()
                return _CHIP_CACHE
        except Exception:
            pass
    _CHIP_CACHE = platform.processor() or platform.machine() or "equipo local"
    return _CHIP_CACHE


def _leer_token_env(nombre_var: str) -> str:
    val = os.environ.get(nombre_var, "").strip()
    if val:
        return val
    env_file = RAIZ / ".env"
    if env_file.exists():
        for linea in env_file.read_text(encoding="utf-8").splitlines():
            if linea.startswith(f"{nombre_var}="):
                return linea.split("=", 1)[1].strip()
    return ""


class MotorFalso:
    """Implementación determinista del motor de IA para pruebas unitarias."""

    def __init__(
        self,
        respuesta_fija: str | Callable[[list[dict[str, Any]], str], str] | None = None,
        respuestas: list[str] | None = None,
        herramienta_orquestar: tuple[str, dict[str, Any]] | None = None,
        embeddings_fn: Callable[[list[str]], np.ndarray | None] | None = None,
        fallar: bool = False,
    ) -> None:
        self.respuesta_fija = respuesta_fija
        self.respuestas = list(respuestas) if respuestas is not None else None
        self.herramienta_orquestar = herramienta_orquestar
        self.embeddings_fn = embeddings_fn
        self.fallar = fallar
        self.llamadas_redactar = 0
        self.llamadas_orquestar = 0
        self.velocidad_ultima_s: float | None = 0.01

    def redactar(self, hechos: list[dict[str, Any]], pregunta: str) -> str:
        cfg = cargar_config()
        if not cfg.get("activo", True):
            raise ErrorMotorIA("IA local desactivada en configuración")
        if self.fallar:
            raise ErrorMotorIA("Fallo simulado del motor falso")
        self.llamadas_redactar += 1
        if self.respuestas:
            idx = min(self.llamadas_redactar - 1, len(self.respuestas) - 1)
            return self.respuestas[idx]
        if callable(self.respuesta_fija):
            return self.respuesta_fija(hechos, pregunta)
        if isinstance(self.respuesta_fija, str):
            return self.respuesta_fija
        partes = [f"{h['dato']}: {h['valor']}" for h in hechos[:3]]
        return ". ".join(partes) + "."

    def embeber(self, textos: list[str]) -> np.ndarray | None:
        cfg = cargar_config()
        if not cfg.get("activo", True) or self.fallar:
            return None
        if self.embeddings_fn is not None:
            return self.embeddings_fn(textos)
        return None

    def orquestar(self, pregunta: str, herramientas: list[dict[str, Any]]) -> str:
        cfg = cargar_config()
        if not cfg.get("activo", True) or self.fallar:
            raise ErrorMotorIA("IA local no disponible para orquestar")
        self.llamadas_orquestar += 1
        if self.herramienta_orquestar is None:
            return "FUERA_DE_ALCANCE"
        nombre, args = self.herramienta_orquestar
        for h in herramientas:
            if h.get("name") == nombre and h.get("handler"):
                res = h["handler"](args)
                if inspect.isawaitable(res):
                    loop = asyncio.new_event_loop()
                    try:
                        res = loop.run_until_complete(res)
                    finally:
                        loop.close()
                if isinstance(self.respuesta_fija, str):
                    return self.respuesta_fija
                hechos = res.get("hechos", []) if isinstance(res, dict) else []
                return self.redactar(hechos, pregunta)
        return "FUERA_DE_ALCANCE"

    def estado(self) -> dict[str, Any]:
        cfg = cargar_config()
        activo = bool(cfg.get("activo", True)) and not self.fallar
        return {
            "activo": activo,
            "modelo_texto": cfg["modelo_texto"],
            "modelo_embeddings": cfg["modelo_embeddings"],
            "modelos_cargados": [cfg["modelo_texto"]] if activo else [],
            "modo": "ia_local" if activo else "plantilla",
            "donde_corre": "este equipo",
            "chip": detectar_chip(),
            "velocidad_ultima_s": self.velocidad_ultima_s,
            "llamadas_externas_ia": 0,
        }


class _MotorQVAC:
    """Singleton en proceso con bucle asyncio dedicado para mantener vivo el worker de QVAC."""

    def __init__(self) -> None:
        self._lock_hilo = threading.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._hilo: threading.Thread | None = None
        self._async_lock: asyncio.Lock | None = None
        self._client_cm: Any = None
        self._client: Any = None
        self._modelos_id: dict[str, str] = {}
        self.velocidad_ultima_s: float | None = None
        self.llamadas_externas_ia: int = 0

    def _asegurar_loop(self) -> asyncio.AbstractEventLoop:
        with self._lock_hilo:
            if self._loop is not None and self._loop.is_running():
                return self._loop
            listo = threading.Event()

            def _run() -> None:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                self._loop = loop
                self._async_lock = asyncio.Lock()
                listo.set()
                loop.run_forever()

            self._hilo = threading.Thread(target=_run, name="qvac-worker-loop", daemon=True)
            self._hilo.start()
            listo.wait(timeout=5)
            assert self._loop is not None
            return self._loop

    def _correr(self, coro: Any, timeout: float) -> Any:
        loop = self._asegurar_loop()
        fut = asyncio.run_coroutine_threadsafe(coro, loop)
        return fut.result(timeout=timeout)

    async def _asegurar_cliente_async(self) -> Any:
        if self._client is not None:
            return self._client
        from tetherto.qvac_sdk import Client

        self._client_cm = Client()
        self._client = await self._client_cm.__aenter__()
        return self._client

    async def _asegurar_modelo_async(
        self, nombre_simbolo: str, on_progress: Callable[[Any], None] | None = None
    ) -> str:
        if nombre_simbolo in self._modelos_id:
            return self._modelos_id[nombre_simbolo]
        from tetherto.qvac_sdk import load_model
        from tetherto.qvac_sdk import models as qvac_models

        if not hasattr(qvac_models, nombre_simbolo):
            raise ErrorMotorIA(f"Modelo {nombre_simbolo!r} no existe en el registro de QVAC SDK")
        model_src = getattr(qvac_models, nombre_simbolo)
        client = await self._asegurar_cliente_async()
        kwargs: dict[str, Any] = {"model_src": model_src}
        if nombre_simbolo == cargar_config().get("modelo_texto"):
            kwargs["model_config"] = {"tools": True, "ctx_size": 4096}
        if on_progress is not None:
            kwargs["on_progress"] = on_progress
        model_id = await load_model(client.transport, **kwargs)
        self._modelos_id[nombre_simbolo] = model_id
        return model_id

    def precargar(
        self,
        incluir_texto: bool = True,
        incluir_embeddings: bool = True,
        on_progress_texto: Callable[[Any], None] | None = None,
        on_progress_emb: Callable[[Any], None] | None = None,
        timeout: float = 900.0,
    ) -> list[str]:
        """Carga (y descarga al caché ~/.qvac/models si falta) los modelos configurados."""
        cfg = cargar_config()

        async def _tarea() -> list[str]:
            assert self._async_lock is not None
            async with self._async_lock:
                if incluir_texto:
                    await self._asegurar_modelo_async(cfg["modelo_texto"], on_progress_texto)
                if incluir_embeddings:
                    await self._asegurar_modelo_async(cfg["modelo_embeddings"], on_progress_emb)
                return list(self._modelos_id.keys())

        return self._correr(_tarea(), timeout=timeout)

    def _redactar_servidor_delegado(
        self, cfg: dict[str, Any], hechos: list[dict[str, Any]], pregunta: str
    ) -> str:
        """Contingencia (§15.3): servidor delegado configurado explícitamente."""
        import httpx

        delegado = cfg.get("servidor_delegado") or {}
        url = str(delegado.get("url") or "").strip()
        if not url:
            raise ErrorMotorIA("Servidor delegado activo pero sin URL configurada")
        token = _leer_token_env(str(delegado.get("token_env") or "IA_SERVIDOR_DELEGADO_TOKEN"))
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        payload = {
            "messages": [
                {"role": "system", "content": INSTRUCCION_REDACCION},
                {
                    "role": "user",
                    "content": f"Pregunta: {pregunta}\nDatos: {json.dumps(hechos, ensure_ascii=False)}",
                },
            ],
            "temperature": 0.1,
        }
        t0 = time.perf_counter()
        r = httpx.post(url, json=payload, headers=headers, timeout=float(cfg.get("tiempo_maximo_s", 20)))
        r.raise_for_status()
        self.velocidad_ultima_s = round(time.perf_counter() - t0, 2)
        data = r.json()
        texto = (
            data.get("respuesta")
            or data.get("choices", [{}])[0].get("message", {}).get("content", "")
        )
        return limpiar_salida_llm(str(texto))

    def redactar(self, hechos: list[dict[str, Any]], pregunta: str) -> str:
        cfg = cargar_config()
        if not cfg.get("activo", True):
            raise ErrorMotorIA("IA local desactivada (activo: false)")
        delegado = cfg.get("servidor_delegado") or {}
        if delegado.get("activo") and delegado.get("url"):
            return self._redactar_servidor_delegado(cfg, hechos, pregunta)
        if not qvac_instalado():
            raise ErrorMotorIA("tetherto-qvac-sdk no está instalado")

        tiempo_max = float(cfg.get("tiempo_maximo_s", 20))
        modelo_nombre = str(cfg["modelo_texto"])

        async def _tarea() -> str:
            from tetherto.qvac_sdk import completion

            assert self._async_lock is not None
            async with self._async_lock:
                llm_id = await self._asegurar_modelo_async(modelo_nombre)
                assert self._client is not None
                historia = [
                    {"role": "system", "content": INSTRUCCION_REDACCION},
                    {
                        "role": "user",
                        "content": f"Pregunta: {pregunta}\nDatos: {json.dumps(hechos, ensure_ascii=False)}",
                    },
                ]
                t0 = time.perf_counter()
                run = completion(
                    self._client.transport,
                    model_id=llm_id,
                    history=historia,
                    stream=True,
                )
                bruto = await asyncio.wait_for(run.text(), timeout=tiempo_max)
                self.velocidad_ultima_s = round(time.perf_counter() - t0, 2)
                return limpiar_salida_llm(bruto)

        # Se da margen adicional solo si aún no estaba cargado el modelo en memoria
        margen = tiempo_max + (25.0 if modelo_nombre not in self._modelos_id else 2.0)
        return self._correr(_tarea(), timeout=margen)

    def embeber(self, textos: list[str]) -> np.ndarray | None:
        if not textos:
            return np.zeros((0, 1), dtype=np.float32)
        cfg = cargar_config()
        if not cfg.get("activo", True) or not qvac_instalado():
            return None
        tiempo_max = float(cfg.get("tiempo_maximo_s", 20))
        modelo_emb = str(cfg["modelo_embeddings"])

        async def _tarea() -> np.ndarray:
            from tetherto.qvac_sdk import methods as _m
            from tetherto.qvac_sdk.schemas import EmbedRequest

            assert self._async_lock is not None
            async with self._async_lock:
                emb_id = await self._asegurar_modelo_async(modelo_emb)
                assert self._client is not None
                req = EmbedRequest.model_validate(
                    {"type": "embed", "modelId": emb_id, "text": list(textos)}
                )
                r = await asyncio.wait_for(_m.embed(self._client.transport, req), timeout=tiempo_max)
                if not r.success:
                    raise ErrorMotorIA(str(r.error))
                return np.asarray(r.embedding, dtype=np.float32)

        try:
            margen = tiempo_max + (20.0 if modelo_emb not in self._modelos_id else 2.0)
            return self._correr(_tarea(), timeout=margen)
        except Exception:
            return None

    def orquestar(self, pregunta: str, herramientas: list[dict[str, Any]]) -> str:
        """Usa completion_orchestrate de QVAC SDK para elegir y ejecutar una herramienta local."""
        cfg = cargar_config()
        if not cfg.get("activo", True) or not qvac_instalado():
            raise ErrorMotorIA("IA local no disponible para orquestar herramientas")
        tiempo_max = float(cfg.get("tiempo_maximo_s", 20))
        modelo_nombre = str(cfg["modelo_texto"])

        herramientas_async: list[dict[str, Any]] = []
        for h in herramientas:
            copia = dict(h)
            fn = copia.get("handler")
            if fn is not None and not inspect.iscoroutinefunction(fn):
                def _envolver(f: Callable[..., Any]) -> Callable[[dict[str, Any]], Any]:
                    async def _async_handler(args: dict[str, Any]) -> Any:
                        return f(args)
                    return _async_handler
                copia["handler"] = _envolver(fn)
            herramientas_async.append(copia)

        async def _tarea() -> str:
            from tetherto.qvac_sdk._completion import completion_orchestrate

            assert self._async_lock is not None
            async with self._async_lock:
                llm_id = await self._asegurar_modelo_async(modelo_nombre)
                assert self._client is not None
                historia = [
                    {"role": "system", "content": INSTRUCCION_ORQUESTAR},
                    {"role": "user", "content": pregunta},
                ]
                t0 = time.perf_counter()
                run = completion_orchestrate(
                    self._client.transport,
                    model_id=llm_id,
                    history=historia,
                    tools=herramientas_async,
                    max_tool_turns=2,
                    stream=True,
                )
                bruto = await asyncio.wait_for(run.text(), timeout=tiempo_max)
                self.velocidad_ultima_s = round(time.perf_counter() - t0, 2)
                return limpiar_salida_llm(bruto)

        margen = tiempo_max + (25.0 if modelo_nombre not in self._modelos_id else 3.0)
        return self._correr(_tarea(), timeout=margen)

    def estado(self) -> dict[str, Any]:
        cfg = cargar_config()
        activo = bool(cfg.get("activo", True))
        delegado = cfg.get("servidor_delegado") or {}
        usa_delegado = bool(activo and delegado.get("activo") and delegado.get("url"))
        disponible_qvac = qvac_instalado()
        if not activo:
            modo = "plantilla"
            donde = "este equipo"
        elif usa_delegado:
            modo = "servidor_delegado"
            donde = "servidor delegado"
        elif disponible_qvac:
            modo = "ia_local"
            donde = "este equipo"
        else:
            modo = "plantilla"
            donde = "este equipo"
        return {
            "activo": activo,
            "modelo_texto": cfg["modelo_texto"],
            "modelo_embeddings": cfg["modelo_embeddings"],
            "modelos_cargados": list(self._modelos_id.keys()),
            "modo": modo,
            "donde_corre": donde,
            "chip": detectar_chip(),
            "velocidad_ultima_s": self.velocidad_ultima_s,
            "llamadas_externas_ia": self.llamadas_externas_ia,
        }

    def cerrar(self) -> None:
        if self._loop is None or not self._loop.is_running():
            return
        if self._client_cm is not None and self._client is not None:
            try:
                fut = asyncio.run_coroutine_threadsafe(
                    self._client_cm.__aexit__(None, None, None), self._loop
                )
                fut.result(timeout=5)
            except Exception:
                pass
        self._client = None
        self._client_cm = None
        self._modelos_id.clear()
        self._loop.call_soon_threadsafe(self._loop.stop)


_MOTOR_REAL = _MotorQVAC()
_MOTOR_ACTUAL: Any = _MOTOR_REAL
atexit.register(_MOTOR_REAL.cerrar)


def obtener_motor() -> Any:
    """Devuelve el motor activo (singleton QVAC o motor falso en pruebas)."""
    return _MOTOR_ACTUAL


def usar_motor(motor: Any) -> None:
    """Sustituye el motor activo (útil en tests con MotorFalso)."""
    global _MOTOR_ACTUAL
    _MOTOR_ACTUAL = motor


def restaurar_motor() -> None:
    """Restaura el motor singleton de QVAC."""
    global _MOTOR_ACTUAL
    _MOTOR_ACTUAL = _MOTOR_REAL


def modo_redaccion_actual() -> str:
    """Devuelve el modo efectivo ('ia_local', 'servidor_delegado' o 'plantilla')."""
    return str(obtener_motor().estado().get("modo", "plantilla"))


def redactar(hechos: list[dict[str, Any]], pregunta: str) -> str:
    """Redacta una respuesta breve en español usando solo los hechos dados."""
    return obtener_motor().redactar(hechos, pregunta)


def embeber(textos: list[str]) -> np.ndarray | None:
    """Calcula embeddings locales con EmbeddingGemma (o None si QVAC no está activo)."""
    return obtener_motor().embeber(textos)


def orquestar(pregunta: str, herramientas: list[dict[str, Any]]) -> str:
    """Orquesta selección de herramienta local con completion_orchestrate."""
    return obtener_motor().orquestar(pregunta, herramientas)


def estado_motor() -> dict[str, Any]:
    """Estado actual de la IA local para GET /api/ia/estado."""
    return obtener_motor().estado()
