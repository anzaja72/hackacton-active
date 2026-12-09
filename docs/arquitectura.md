# Arquitectura Técnica y Ruta de Datos e Inferencia — Territorio Previene

> Documento de arquitectura para el reto **QVAC Tether Caribe Hack 2026 («Sé tu propio centro de datos»)** y el reto de prevención del riesgo.

La premisa arquitectónica de Territorio Previene es que **la entidad territorial conserva la custodia física y lógica de sus datos y de su inferencia**: el servidor FastAPI, los archivos de población y los modelos de QVAC corren en un único equipo local de la oficina de gestión del riesgo, sin nubes de IA ni bases de datos externas.

---

## 1. Diagrama de ruta de datos e inferencia (100 % local)

```text
 OFICINA DE GESTIÓN DEL RIESGO (equipo propio local — ej. Mac Apple M5, 16 GB)
 ┌──────────────────────────────────────────────────────────────────────────────┐
 │                                                                              │
 │  [Archivos locales: data/, lotes/, config/*.yaml]                            │
 │   ├─ data/raw/ · data/clean/inmuebles.csv                                    │
 │   ├─ data/clean/hogares.csv  <── NUNCA sale del backend ni entra a IA        │
 │   └─ ~/.qvac/models/         <── Caché local (Qwen3 4B + EmbeddingGemma 300M)│
 │          │                                                                   │
 │          ▼                                                                   │
 │  [FastAPI + Uvicorn :8000]  (mismo proceso Python 3.11)                      │
 │   ├─ src/limpieza/motor.py   ──► Reglas Q01-Q81 (YAML) + SHA-256 + bitácora  │
 │   ├─ src/modelo/risk_model.py ─► Fórmula explicable R=100*sqrt(A*V) + top-3  │
 │   ├─ src/plan/reglas.py      ──► Reglas R1-R5 + meta completo/mitad          │
 │   ├─ src/privacidad/         ──► Roles, supresión k<5, enmascaramiento tel.  │
 │   ├─ src/alertas/            ──► Cruce lluvia horaria vs umbral por zona     │
 │   └─ src/ia_local/           ──► Enrutador 8 intenciones + Hechos sanitizados│
 │          │                                                                   │
 │          ├──► SDK Python QVAC (tetherto-qvac-sdk==0.26.0)                    │
 │          │     ├─ Worker Qwen3 4B (QWEN3_4B_INST_Q4_K_M) ─► redacta/orquesta │
 │          │     └─ Worker EmbeddingGemma (EMBEDDINGGEMMA_300M_Q4_0) ─► Q01/31 │
 │          │                                                                   │
 │          └──► Verificador es-CO (verificador.py)                             │
 │                └─ Valida números/códigos/orden -> si falla: plantilla fija   │
 │                                                                              │
 │  [Llamadas externas de IA = 0] · [logs/ia_local.log sin texto de preguntas]  │
 └──────────────▲───────────────────────────────────▲───────────────────────────┘
                │                                   │
                │ Navegador local (P0..P7, C1, C2)  │ Túnel P2P cifrado Holesail
                │ (http://127.0.0.1:8000)           │ (sin IP pública, sin abrir
                │                                   │  puertos, sin nube)
 ┌──────────────┴──────────────┐     ┌──────────────┴───────────────────────────┐
 │ Coordinación / Analista     │     │ Funcionario de campo (portátil/celular)  │
 │ P0 Tablero, P1/P2 Mapa,     │     │ M1 Agenda de visitas en terreno          │
 │ P3 Plan, P5 Calidad, P7 IA  │     │ (la inferencia sigue ocurriendo en la    │
 └─────────────────────────────┘     │  oficina, no en el celular)              │
                                     └──────────────────────────────────────────┘
```

---

## 2. Dónde corre cada componente y cada modelo

| Componente / Modelo | Dónde corre | Tamaño / Formato | Función exacta |
|---|---|---|---|
| **FastAPI + lógica territorial** (`src/limpieza`, `src/modelo`, `src/plan`, `src/privacidad`, `src/alertas`) | Proceso Python 3.11 en el equipo de la oficina (puerto `8000`) | Código local + CSV/GeoJSON | Toda la matemática de riesgo, limpieza, agregación pública `k < 5`, autenticación por token y generación de HTML/JSON |
| **`QWEN3_4B_INST_Q4_K_M`** | Worker local de `tetherto-qvac-sdk` en el mismo equipo | ~2,50 GB en `~/.qvac/models` | Redacta respuestas breves del asistente P7 y selecciona herramientas con `completion_orchestrate` |
| **`EMBEDDINGGEMMA_300M_Q4_0`** | Worker local de `tetherto-qvac-sdk` en el mismo equipo | ~0,28 GB en `~/.qvac/models` | Calcula embeddings locales para sugerir correcciones en cuarentena (`Q01`, `Q02`, `Q31`) promediados con `difflib` |
| **Interfaz web (`web/`)** | Navegador del usuario (estáticos servidos por FastAPI) | Leaflet, Tailwind browser, Public Sans, Material Symbols en `web/vendor/` | Funciona sin CDNs externas; el mapa incluye Plan B sin internet cuando no hay mosaicos OSM |

---

## 3. Por qué 0 inferencias y 0 datos sensibles salen del equipo

1. **Cero dependencias de IA en la nube:** ni `requirements.txt` ni `requirements-ia.txt` ni `src/` importan SDKs externos (`openai`, `anthropic`, `google-generativeai`, `openrouter`). Todo pasa por `tetherto.qvac_sdk` en el equipo local (`llamadas_externas_ia: 0` reportado en `GET /api/ia/estado`).
2. **Aislamiento de `hogares.csv` y sanitización previa al LLM:**
   - El archivo `data/clean/hogares.csv` solo es leído por el backend en Python.
   - `src/ia_local/hechos.py` aplica una lista explícita de bloqueo (`_TERMINOS_PROHIBIDOS`) que rechaza `sisben`, `tenencia`, `id_hogar`, `telefono` y códigos `HOG-###` antes de construir el prompt del modelo local.
   - El verificador de salida (`src/ia_local/verificador.py`) nunca guarda el texto de las preguntas del funcionario en `logs/ia_local.log`.
3. **Separación de vista pública y funcionario:** la ciudadanía accede solo a datos agregados por zona y barrio con supresión de celdas entre 1 y 4 (`<5`) y sin acceso al asistente de IA ni al detalle de calidad.
4. **Contingencia apagada por defecto:** `config/ia_local.yaml` define `servidor_delegado.activo: false`. El servidor delegado de los organizadores es únicamente una contingencia operativa si el equipo de demostración fallara; permanece apagado, su token solo puede residir en `.env` (excluido por `.gitignore`), nunca recibe datos de hogares y la interfaz cambia el indicador visible cuando está activo.

---

## 4. Topología P2P para trabajo de campo con Holesail

Para que un funcionario en terreno consulte la agenda de visitas (`M1`) o verifique fichas sin exponer el servidor municipal a internet público ni contratar una nube:

1. La oficina ejecuta FastAPI en `127.0.0.1:8000` (con `FUNCIONARIO_TOKEN` activo).
2. El equipo de la oficina abre un túnel P2P cifrado extremo a extremo mediante **Holesail** (Hypercore DHT) ejecutando `scripts/tunel.sh` (`holesail --live 8000 --host 127.0.0.1`).
3. Holesail genera una clave de conexión privada (`hs://...`) sin abrir puertos en el router, sin IP pública fija y sin intermediarios en la nube.
4. El equipo de campo se conecta ejecutando `holesail <clave-hs://...>` y accede localmente a la aplicación. Toda la inferencia de QVAC y el almacenamiento de datos continúan ejecutándose únicamente en el equipo de la oficina (inferencia delegada en hardware propio).
