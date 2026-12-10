# IA Local con QVAC — Territorio Previene

Territorio Previene ejecuta toda su inteligencia artificial **en local** mediante el SDK de Python de QVAC (`tetherto-qvac-sdk==0.26.0`, licencia Apache 2.0) dentro del mismo proceso de FastAPI. **No instala ni importa librerías de IA en la nube** (`openai`, `anthropic`, `google-generativeai`, `openrouter` o similares) y realiza **0 llamadas externas de IA**.

La IA local cumple un principio estricto: **nunca calcula ni inventa puntajes, niveles, medidas o cifras**. El modelo de riesgo y las reglas `R1`–`R5` son la fuente determinista de verdad; QVAC solo redacta explicaciones sobre hechos verificados y propone sugerencias de limpieza que una persona aprueba.

---

## 1. Instalación de QVAC en `.venv-qvac` (Python 3.11)

La dependencia de IA está separada en `requirements-ia.txt` para que la aplicación base (`requirements.txt`) funcione incluso sin QVAC (degradando de forma segura a modo plantilla y similitud de texto).

```bash
# 1. Crear entorno con Python 3.11
uv venv --python 3.11 .venv-qvac

# 2. Instalar dependencias base del producto
uv pip install --python .venv-qvac/bin/python -r requirements.txt

# 3. Instalar QVAC SDK v0.26.0 desde los releases oficiales de GitHub
uv pip install --python .venv-qvac/bin/python -r requirements-ia.txt
```

Contenido de `requirements-ia.txt`:
- `-f https://github.com/tetherto/qvac/releases/expanded_assets/sdk-v0.26.0`
- `numpy`
- `tetherto-qvac-sdk==0.26.0`

**Requisitos de hardware:** Mac con Apple Silicon (macOS 14+; Macs Intel no son compatibles con el binario nativo) o Linux/Windows x64, mínimo 4 GB de RAM y ~5 GB libres en disco para el caché `~/.qvac/models`.

---

## 2. Descarga y caché de modelos

Antes de desconectar la red o iniciar la demostración, se descargan ambos modelos en `~/.qvac/models` ejecutando:

```bash
.venv-qvac/bin/python scripts/descargar_modelos.py
```

Modelos configurados en `config/ia_local.yaml`:
- **Texto e instrucciones (`modelo_texto`):** `QWEN3_4B_INST_Q4_K_M` (~2,50 GB; cargado con `model_config={"tools": True, "ctx_size": 4096}`).
- **Embeddings multilingües (`modelo_embeddings`):** `EMBEDDINGGEMMA_300M_Q4_0` (~0,28 GB).

Una vez descargados, la carga desde el caché local en disco funciona **sin conexión a internet**.

---

## 3. Asistente «Pregúntele al plan» (P7): 8 intenciones y `completion_orchestrate`

El panel P7 (`web/js/asistente.js`) atiende únicamente al rol **funcionario** (`POST /api/ia/preguntar`, HTTP `401` sin token) y se oculta en la vista pública. Sigue cuatro pasos en `src/ia_local/`:

1. **Enrutamiento (`src/ia_local/enrutador.py`):** clasifica por reglas deterministas (normalización sin tildes, códigos `INM-#####` y `Z[IDF]-##`, localidades, tipos de amenaza y medidas) en una de **8 intenciones**:
   - `zonas_prioritarias` (filtros opcionales: `localidad`, `tipo_amenaza`, `medida`)
   - `meta_plan` (efecto completo y mitad)
   - `por_que_inmueble` (`id_inmueble`)
   - `resumen_zona` (`id_zona`)
   - `vulnerables_critico`
   - `construcciones_sin_visita`
   - `alertas_lluvia` (filtro opcional: `id_zona`)
   - `calidad_lote`
   - **Orquestación con herramientas (`completion_orchestrate`):** cuando ninguna regla coincide y `activo: true`, `motor.orquestar()` invoca `completion_orchestrate` del SDK de QVAC entregando las 8 intenciones como herramientas declaradas con esquema JSON y `max_tool_turns=2`. Si la pregunta no corresponde al dominio territorial, devuelve `FUERA_DE_ALCANCE` y se muestra el mensaje guía con 3 ejemplos.
2. **Extracción de hechos (`src/ia_local/hechos.py`):** lee directamente de `data/out/`, `data/clean/`, `lotes/` o módulos internos (sin llamadas HTTP) y entrega una lista `{dato, valor, fuente}` sanitizada. Bloquea mediante expresión regular cualquier término prohibido (`sisben`, `tenencia`, `id_hogar`, `telefono`, `HOG-###`).
3. **Redacción (`src/ia_local/motor.py`):** el singleton `_MotorQVAC` mantiene un bucle `asyncio` dedicado en memoria y redacta en máximo 3 frases en español usando solo los hechos entregados (`/no_think`, limpiando etiquetas `<think>` si aparecen).
4. **Verificación es-CO y anti-alucinación (`src/ia_local/verificador.py`):**
   - Formatea decimales con coma y miles con punto (`formatear_es_co`), preservando códigos (`ZI-01`, `INM-00473`) y años (`1990`–`2035`).
   - Verifica que **todo número** en la respuesta exista en los hechos (excluyendo códigos de entidad/regla), que **todo código** mencionado esté en los hechos y que **el primer código nombrado como prioridad sea el primero de los hechos**.
   - Si falla, reintenta 1 vez con recordatorio estricto; si falla nuevamente, responde con la **plantilla determinista** (`modo: "plantilla"`).
   - **Regla fija para `meta_plan`:** siempre responde con plantilla fija (`forzar_plantilla`) para garantizar la presentación obligatoria del rango `122–160` críticos (`735–1.003` personas) sin perder el extremo inferior.
   - **Privacidad de logs:** `logs/ia_local.log` registra únicamente `fecha_hora`, `intencion`, `modo`, `verificada` y `tiempo_s`; **nunca** guarda el texto de la pregunta.

---

## 4. Sugerencias en limpieza (`src/ia_local/sugerencias.py`)

En la pantalla de calidad (P5), para filas en cuarentena de tipo `Q01` (columna sin alias), `Q02` (valor fuera de enumeración) y `Q31` (barrio desconocido), `sugerir(valor, candidatos, k=3)` calcula el **promedio** (nunca el máximo) entre:
- Similitud de texto (`difflib.SequenceMatcher`), útil para errores de tipeo (`"Esperansa Alta"` → `"La Esperanza"`).
- Similitud coseno sobre embeddings locales de `EMBEDDINGGEMMA_300M_Q4_0`, útil para sinónimos y nombres reformulados (`"año de construcción"` → `anio_construccion_aprox`).

Solo se proponen candidatos con puntaje ≥ `umbral_sugerencia` (`0.45`). La interfaz muestra *«¿Quiso decir…? [Aplicar] [Otra] [Excluir]»* con la etiqueta *«Sugerencia de IA local · usted decide»*; **nunca** se aplica sin acción del funcionario y, si se acepta, queda anotada en `bitacora_cambios.csv`.

---

## 5. Evaluación medida en hardware local

Resultados medidos sobre `tests/fixtures/preguntas_ia.yaml` (10 preguntas de referencia) y `tests/test_ia_local.py`:
- **Pruebas unitarias (`pytest tests/test_ia_local.py`):** **15/15** pruebas pasando en `2,0 s` (incluye motor falso que inventa cifras o altera el orden de prioridad → degradación verificada a plantilla, HTTP `401` sin token, `activo: false`, y sugerencias sobre columnas y barrios).
- **Evaluación con modelo real (`make evaluar-ia`, Apple M5, `QWEN3_4B_INST_Q4_K_M`):** **10/10** preguntas verificadas en `18,9 s` totales (**1,89 s/pregunta** en promedio, máximo `2,75 s`; 9 redactadas con Qwen3 4B + 1 plantilla fija de rango en `meta_plan`).
- **Sugerencias con `EMBEDDINGGEMMA_300M_Q4_0`:** top-1 correcto en 9/9 barrios/columnas de referencia y 5/5 columnas renombradas de `tests/fixtures/generar_sucio.py`.

---

## 6. Cómo apagar la IA local (`activo: false`) y contingencia

Para desactivar por completo la inferencia con modelos (por ejemplo, en un equipo sin capacidad o para pruebas en modo determinista), edite `config/ia_local.yaml`:

```yaml
activo: false
```

Con `activo: false`, todos los endpoints y pantallas siguen operando:
- El asistente responde inmediatamente en `modo: "plantilla"` con los mismos hechos verificados del backend.
- `sugerencias.py` calcula únicamente la similitud de texto (`difflib`) con `fuente: "texto"`.
- El servidor delegado de contingencia (`servidor_delegado.activo: false` en `config/ia_local.yaml`) permanece apagado por defecto; si llegara a habilitarse explícitamente ante un fallo de hardware en demo, su URL y token se leen por variable de entorno (`IA_SERVIDOR_DELEGADO_TOKEN` en `.env`), nunca reciben datos de hogares y la interfaz lo advierte de forma explícita.
