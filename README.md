# Territorio Previene

Herramienta web local para la **gestión del riesgo territorial** (inundación, deslizamiento —remoción en masa— e incendio de cobertura vegetal) con modelo explicable 0–100, componente repetible de limpieza de datos, plan de prevención por zona con metas en rango, privacidad bajo Ley 1581 de 2012 e **IA 100 % local con QVAC** (sin APIs ni librerías en la nube).

> **Aviso de datos y repositorio abierto:** todos los datos incluidos en `data/raw/` son **100 % sintéticos**. Este repositorio está preparado para publicación abierta: **no contiene `.env`, tokens ni claves reales** (use `.env.example` como plantilla local).
> **Factor de severidad de incendio:** decidido. Solo incendio de cobertura vegetal, factor 1,00 en `config/pesos.yaml`. Inundación y deslizamiento no lo llevan. Ver `docs/modelo.md` §6 (decisión del 9 dic 2026).

---

## Instalación y ejecución rápida (< 5 comandos)

Requisitos previos: Python **3.11** y `uv` (opcional: GDAL si va a importar archivos `.gdb`/`.shp`/`.gpkg` con `scripts/importar_capas.sh`, y Node.js/npm para túnel P2P con `scripts/tunel.sh`).

```bash
# 1. Crear entorno Python 3.11 e instalar dependencias base + QVAC SDK (local, Apache 2.0)
uv venv --python 3.11 .venv-qvac && uv pip install --python .venv-qvac/bin/python -r requirements.txt -r requirements-ia.txt

# 2. Copiar variables de ejemplo (no subir .env al repositorio) y descargar modelos QVAC (~2,8 GB en ~/.qvac/models)
cp .env.example .env && .venv-qvac/bin/python scripts/descargar_modelos.py

# 3. Ejecutar limpieza, modelo de riesgo y plan por zona (genera data/clean/ y data/out/)
make datos && make modelo && make plan

# 4. Levantar la aplicación web y API local en http://127.0.0.1:8000 (Swagger en /docs)
make api
```

## Acceso de funcionarios (usuario y clave)

QVAC no trae autenticación de usuarios (solo una API key compartida para su servidor), así que el acceso se resuelve **localmente en FastAPI**: usuario y clave, clave guardada solo como hash PBKDF2-SHA256 con sal, sesión en memoria que vence a las 8 horas y bloqueo de 5 minutos tras 5 intentos fallidos. La vista ciudadana (`/publico.html`) no pide clave.

**DEMO para el jurado:** entre en `/ingresar.html` con usuario `funcionario.demo` y clave `Previene-2026`.
> En producción este usuario se cambia o se borra de `config/usuarios.json`. No hay token fijo en el navegador ni valor por defecto en el servidor.

- Añadir otro usuario: `.venv-qvac/bin/python scripts/crear_usuario.py nombre.apellido` (pide la clave sin mostrarla) e imprime `FUNCIONARIO_USUARIO` y `FUNCIONARIO_CLAVE_HASH` (`sal$hash`) para pegar en `.env`; con `--json` imprime la entrada para `config/usuarios.json`.
- Token de servicio para scripts y pruebas: solo existe si se define `FUNCIONARIO_TOKEN` en el entorno o en `.env`. Las pruebas lo definen en `tests/conftest.py`.
- API: `POST /api/sesion` (`usuario`, `clave`) devuelve `token`; `GET /api/sesion` informa el rol; `DELETE /api/sesion` cierra la sesión. El token se envía como `Authorization: Bearer …`.
- En internet (Netlify) **solo se publica la vista ciudadana** («Mi barrio» y «Terreno 3D», con totales por zona y barrio). No hay acceso de funcionarios en el sitio publicado: todo lo demás corre en el equipo local. Ver [Publicar la vista ciudadana](docs/publicacion.md).

> **Modo sin QVAC:** si no instala `requirements-ia.txt` o fija `activo: false` en `config/ia_local.yaml`, la aplicación funciona por completo degradando el asistente a plantillas deterministas verificadas y las sugerencias de limpieza a similitud de texto (`difflib`).

---

## Comandos disponibles (`Makefile`)

| Comando | Qué hace |
|---|---|
| `make datos` | Limpia `data/raw/` → `data/clean/` y genera el lote `lotes/sample/` (`21` reglas YAML, bitácora y cuarentena) |
| `make modelo` | Calcula `data/out/resultados_inmuebles.csv` y `.geojson` con puntajes `0–100` y explicabilidad top-3 |
| `make plan` | Agrupa los `53` grupos del plan, calcula metas completo/mitad y validación histórica (`indicadores.json`) |
| `make api` | Inicia FastAPI + interfaz estática en `http://localhost:8000` |
| `make test` | Ejecuta la suite de pruebas con `pytest`. Las pruebas arman el lote de ejemplo en una carpeta temporal: no dependen del lote aprobado en el equipo ni lo modifican |
| `make publico` | Arma `sitio_publico/` (solo la vista ciudadana con totales por zona y barrio) y revisa que no lleve datos por inmueble ni por hogar |
| `make publicar` | Igual que `make publico` y además lo sube a Netlify (`NETLIFY_AUTH_TOKEN` y `NETLIFY_SITE_ID` en `.env`); también desde la pantalla **Publicar** |
| `make evaluar-ia` | Evalúa las 13 preguntas de referencia (`tests/fixtures/preguntas_ia.yaml`) con el modelo real en caché QVAC |
| `make ensayo-sin-conexion` | Dicta, corrige, guarda y explica una visita con QVAC, sin salida a internet (macOS) |
| `make ajuste-datos` | Experimento LoRA: `data/ajuste/train.jsonl` y `eval.jsonl` desde el lote sintético |
| `make ajuste-entrenar` | Experimento LoRA: ajusta Qwen3 1.7B en este equipo (cerca de una hora) |
| `make ajuste-comparar` | Experimento LoRA: 4B actual, 1.7B base y 1.7B con LoRA sobre las mismas preguntas |
| `./scripts/tunel.sh` | Comparte el puerto local `8000` mediante túnel P2P cifrado con Holesail (para equipos de campo) |

---

## Cifras clave del lote base (`sample`, datos sintéticos)

- **Limpieza (`lotes/sample/informe_calidad.json`):** `915` inmuebles de entrada → `910` limpios, `1.220` hogares, `51` correcciones automáticas, `138` marcas (`39` construcciones de 2026 sin visita vigente), `1` evento en cuarentena (`EVT-0133`) y `0` bloqueantes pendientes.
- **Riesgo (`data/out/indicadores.json`):** `179` inmuebles críticos (`1.104` personas: `229` menores de 5 años, `114` adultos mayores, `24` con discapacidad), `330` altos, `254` medios y `147` bajos. Incluye el factor de severidad de incendio (1,00).
- **Plan (`data/out/plan_por_grupo.json`):** `53` grupos (`443` mitigar, `36` reubicar con `219` personas, `54` vigilar, `377` comunicar). Meta de reducción: **122–160 inmuebles críticos** bajan de nivel y **735–1.003 personas** salen de riesgo crítico.
- **IA local (Apple M5, `QWEN3_4B_INST_Q4_K_M` + Whisper español + `EMBEDDINGGEMMA_300M_Q4_0`):** `13/13` respuestas verificadas en `make evaluar-ia` (≈ `3 s/pregunta`), dictado de visitas en este equipo, `0` llamadas externas de IA y `992` hogares que aceptan notificaciones. El ajuste fino LoRA se midió y quedó apagado: ver [`docs/ajuste_fino.md`](docs/ajuste_fino.md).

---

## Documentación técnica

- [Documento de integración institucional (≤ 3 páginas)](docs/integracion.md)
- [Arquitectura local y topología P2P (Reto QVAC)](docs/arquitectura.md)
- [Publicar la vista ciudadana en internet (Netlify)](docs/publicacion.md)
- [Qué hace cada pantalla y qué puntúa](docs/funcionalidades.md)
- [Guía de IA local con QVAC](docs/ia_local.md)
- [Ajuste fino LoRA del asistente (experimento)](docs/ajuste_fino.md)
- [Componente de limpieza y 21 reglas YAML](docs/limpieza.md)
- [Modelo de riesgo, validación y nota de incendio](docs/modelo.md)
- [Plan de prevención por zona e indicadores](docs/plan.md)
- [Guiones de pitch (2 versiones) y preguntas del jurado](docs/pitch.md)
- [Lista de entregables combinada (ambos retos)](docs/entregables.md)
