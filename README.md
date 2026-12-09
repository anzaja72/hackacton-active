# Territorio Previene

Herramienta web local para la **gestión del riesgo territorial** (inundación, deslizamiento e incendio de cobertura vegetal) con modelo explicable 0–100, componente repetible de limpieza de datos, plan de prevención por zona con metas en rango, privacidad bajo Ley 1581 de 2012 e **IA 100 % local con QVAC** (sin APIs ni librerías en la nube).

> **Aviso de datos y repositorio abierto:** todos los datos incluidos en `data/raw/` son **100 % sintéticos**. Este repositorio está preparado para publicación abierta: **no contiene `.env`, tokens ni claves reales** (use `.env.example` como plantilla local).
> **Decisión técnica pendiente:** el factor de severidad de incendio forestal está **PENDIENTE DE DECISIÓN DE ÁNGEL** y no se aplica ni modifica el modelo.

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

> **Modo sin QVAC:** si no instala `requirements-ia.txt` o fija `activo: false` en `config/ia_local.yaml`, la aplicación funciona por completo degradando el asistente a plantillas deterministas verificadas y las sugerencias de limpieza a similitud de texto (`difflib`).

---

## Comandos disponibles (`Makefile`)

| Comando | Qué hace |
|---|---|
| `make datos` | Limpia `data/raw/` → `data/clean/` y genera el lote `lotes/sample/` (`21` reglas YAML, bitácora y cuarentena) |
| `make modelo` | Calcula `data/out/resultados_inmuebles.csv` y `.geojson` con puntajes `0–100` y explicabilidad top-3 |
| `make plan` | Agrupa los `53` grupos del plan, calcula metas completo/mitad y validación histórica (`indicadores.json`) |
| `make api` | Inicia FastAPI + interfaz estática en `http://localhost:8000` |
| `make test` | Ejecuta la suite de pruebas con `pytest` |
| `make evaluar-ia` | Evalúa las 10 preguntas de referencia (`tests/fixtures/preguntas_ia.yaml`) con el modelo real en caché QVAC |
| `./scripts/tunel.sh` | Comparte el puerto local `8000` mediante túnel P2P cifrado con Holesail (para equipos de campo) |

---

## Cifras clave del lote base (`sample`, datos sintéticos)

- **Limpieza (`lotes/sample/informe_calidad.json`):** `915` inmuebles de entrada → `910` limpios, `1.220` hogares, `51` correcciones automáticas, `138` marcas (`39` construcciones de 2026 sin visita vigente), `1` evento en cuarentena (`EVT-0133`) y `0` bloqueantes pendientes.
- **Riesgo (`data/out/indicadores.json`):** `153` inmuebles críticos (`940` personas: `193` menores de 5 años, `100` adultos mayores, `18` con discapacidad), `317` altos, `259` medios y `181` bajos.
- **Plan (`data/out/plan_por_grupo.json`):** `53` grupos (`404` mitigar, `36` reubicar con `219` personas, `54` vigilar, `416` comunicar). Meta de reducción: **109–136 inmuebles críticos** bajan de nivel y **641–849 personas** salen de riesgo crítico.
- **IA local (Apple M5, `QWEN3_4B_INST_Q4_K_M` + `EMBEDDINGGEMMA_300M_Q4_0`):** `10/10` respuestas verificadas en `make evaluar-ia` (`1,89 s/pregunta` en promedio), `0` llamadas externas de IA y `992` hogares que aceptan notificaciones.

---

## Documentación técnica

- [Documento de integración institucional (≤ 3 páginas)](file:///Users/angelzambrano/Downloads/Proyecto%20hackaton%20theter/docs/integracion.md)
- [Arquitectura local y topología P2P (Reto QVAC)](file:///Users/angelzambrano/Downloads/Proyecto%20hackaton%20theter/docs/arquitectura.md)
- [Guía de IA local con QVAC](file:///Users/angelzambrano/Downloads/Proyecto%20hackaton%20theter/docs/ia_local.md)
- [Componente de limpieza y 21 reglas YAML](file:///Users/angelzambrano/Downloads/Proyecto%20hackaton%20theter/docs/limpieza.md)
- [Modelo de riesgo, validación y nota de incendio](file:///Users/angelzambrano/Downloads/Proyecto%20hackaton%20theter/docs/modelo.md)
- [Plan de prevención por zona e indicadores](file:///Users/angelzambrano/Downloads/Proyecto%20hackaton%20theter/docs/plan.md)
- [Guiones de pitch (2 versiones) y preguntas del jurado](file:///Users/angelzambrano/Downloads/Proyecto%20hackaton%20theter/docs/pitch.md)
- [Lista de entregables combinada (ambos retos)](file:///Users/angelzambrano/Downloads/Proyecto%20hackaton%20theter/docs/entregables.md)
