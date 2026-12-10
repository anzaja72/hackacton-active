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
- **Texto e instrucciones (`modelo_texto`):** `QWEN3_4B_INST_Q4_K_M` (~2,50 GB; cargado con `model_config={"tools": True, "ctx_size": 4096}`). Redacta el asistente salvo que se active el adaptador LoRA.
- **Voz / dictado (`modelo_voz`):** `WHISPER_SPANISH_TINY_Q8_0` (~0,04 GB). Transcribe notas de visita en este equipo.
- **Embeddings multilingües (`modelo_embeddings`):** `EMBEDDINGGEMMA_300M_Q4_0` (~0,28 GB).
- **Opcional, apagado por defecto:** `QWEN3_1_7B_INST_Q4` (~1,06 GB) + adaptador LoRA en `modelos/ajuste/` (ver [`docs/ajuste_fino.md`](ajuste_fino.md)).

Una vez descargados, la carga desde el caché local en disco funciona **sin conexión a internet**.

---

## 3. Asistente «Pregúntele al plan» (P7): 8 intenciones y `completion_orchestrate`

El panel P7 (`web/js/asistente.js`) atiende únicamente al rol **funcionario** (`POST /api/ia/preguntar`, HTTP `401` sin token) y se oculta en la vista pública. Sigue cuatro pasos en `src/ia_local/`:

1. **Enrutamiento (`src/ia_local/enrutador.py`):** clasifica por reglas deterministas (normalización sin tildes, códigos `INM-#####` y `Z[IDF]-##`, localidades, tipos de amenaza y medidas) en una de **9 intenciones**:
   - `zonas_prioritarias` (filtros opcionales: `localidad`, `tipo_amenaza`, `medida`)
   - `meta_plan` (efecto completo y mitad)
   - `por_que_inmueble` (`id_inmueble`)
   - `resumen_zona` (`id_zona`)
   - `vulnerables_critico`
   - `construcciones_sin_visita`
   - `alertas_lluvia` (filtro opcional: `id_zona`)
   - `calidad_lote`
   - `inmuebles_por_localidad` (inmuebles en riesgo crítico y alto por localidad o de una localidad; filtros opcionales: `localidad`, `tipo_amenaza`, `barrio`)
   - **Orquestación con herramientas (`completion_orchestrate`):** cuando ninguna regla coincide y `activo: true`, `motor.orquestar()` invoca `completion_orchestrate` del SDK de QVAC entregando las 9 intenciones como herramientas declaradas con esquema JSON y `max_tool_turns=2`. Si la pregunta no corresponde al dominio territorial, devuelve `FUERA_DE_ALCANCE` y se muestra el mensaje guía con 3 ejemplos.
2. **Extracción de hechos (`src/ia_local/hechos.py`):** lee directamente de `data/out/`, `data/clean/`, `lotes/` o módulos internos (sin llamadas HTTP) y entrega una lista `{dato, valor, fuente}` sanitizada. Bloquea mediante expresión regular cualquier término prohibido (`sisben`, `tenencia`, `id_hogar`, `telefono`, `HOG-###`).
3. **Redacción (`src/ia_local/motor.py`):** el singleton `_MotorQVAC` mantiene un bucle `asyncio` dedicado en memoria y redacta en máximo 3 frases en español usando solo los hechos entregados (`/no_think`, limpiando etiquetas `<think>` si aparecen).
4. **Verificación es-CO y anti-alucinación (`src/ia_local/verificador.py`):**
   - Formatea decimales con coma y miles con punto (`formatear_es_co`), preservando códigos (`ZI-01`, `INM-00473`) y años (`1990`–`2035`).
   - Verifica que **todo número** en la respuesta exista en los hechos (excluyendo códigos de entidad/regla), que **todo código** mencionado esté en los hechos y que **el primer código nombrado como prioridad sea el primero de los hechos**.
   - Si falla, reintenta 1 vez con recordatorio estricto; si falla nuevamente, responde con la **plantilla determinista** (`modo: "plantilla"`). El límite total de la solicitud es **20 s** (carga + generación).
   - **Origen y motivo de respaldo:** cada respuesta lleva `origen` (`qvac`, `plantilla_prevista`, `plantilla_respaldo` o `servidor_delegado`) y, si hubo respaldo, `motivo_respaldo`. El indicador del asistente lo muestra.
   - **Regla fija para `meta_plan`:** siempre responde con plantilla fija (`forzar_plantilla`) para garantizar la presentación obligatoria del rango `122–160` críticos (`735–1.003` personas) sin perder el extremo inferior.
   - **Privacidad de logs:** `logs/ia_local.log` registra `fecha_hora`, `intencion`, `modo`, `origen`, `motivo_respaldo`, `verificada` y `tiempo_s`; **nunca** guarda el texto de la pregunta.

---

## 4. Sugerencias en limpieza (`src/ia_local/sugerencias.py`)

En la pantalla de calidad (P5), para filas en cuarentena de tipo `Q01` (columna sin alias), `Q02` (valor fuera de enumeración) y `Q31` (barrio desconocido), `sugerir(valor, candidatos, k=3)` calcula el **promedio** (nunca el máximo) entre:
- Similitud de texto (`difflib.SequenceMatcher`), útil para errores de tipeo (`"Esperansa Alta"` → `"La Esperanza"`).
- Similitud coseno sobre embeddings locales de `EMBEDDINGGEMMA_300M_Q4_0`, útil para sinónimos y nombres reformulados (`"año de construcción"` → `anio_construccion_aprox`).

Solo se proponen candidatos con puntaje ≥ `umbral_sugerencia` (`0.45`). La interfaz muestra *«¿Quiso decir…? [Aplicar] [Otra] [Excluir]»* con la etiqueta *«Sugerencia de IA local · usted decide»*; **nunca** se aplica sin acción del funcionario y, si se acepta, queda anotada en `bitacora_cambios.csv`.

---

## 5. Evaluación medida en hardware local

Resultados medidos sobre `tests/fixtures/preguntas_ia.yaml` (**13** preguntas de referencia) y la suite de pruebas:
- **Aprobación de `make evaluar-ia`:** al menos el **80 %** del conjunto (11 de 13), redondeado hacia arriba. Cada caso comprueba intención, esquema, verificación estricta, hechos esperados, textos que debe y no debe traer, modo esperado y tiempo total.
- **Evaluación con modelo real (Apple M5, `QWEN3_4B_INST_Q4_K_M`):** **13/13** aprobados; 12 redactadas con Qwen3 4B + 1 plantilla prevista de `meta_plan`; **0** respaldos; ≈ `3 s/pregunta` (máximo ≈ `8 s`; límite 20 s).
- **Sugerencias con `EMBEDDINGGEMMA_300M_Q4_0`:** top-1 correcto en 9/9 barrios/columnas de referencia y 5/5 columnas renombradas de `tests/fixtures/generar_sucio.py`.

### Dictado de notas de visita
En la agenda de campo (`web/campo.html`) el funcionario puede **dictar** una nota. El audio se normaliza a PCM 16 kHz mono, se transcribe con Whisper español en este equipo (`src/ia_local/voz.py`) y se muestra como **borrador**: la persona lo revisa y confirma. El audio no se guarda ni se registra; la nota confirmada queda en `data/visitas/` (fuera del repositorio), ligada al inmueble y al lote, sin cambiar puntajes. Si la transcripción no está disponible, la nota se escribe a mano. Ensayo de punta a punta sin salida a internet: `make ensayo-sin-conexion` (macOS, `sandbox-exec`; no apaga el wifi).

### Ajuste fino (LoRA)
Experimento comparativo documentado en [`docs/ajuste_fino.md`](ajuste_fino.md): 96 ejemplos sintéticos, Qwen3 1.7B con LoRA, comparación frente al 4B. **El adaptador queda apagado** (`redaccion_ajustada.activo: false`): gana en acierto y latencia de la medida automática, pero al leer las respuestas escribe peor en las 13 preguntas de producción. El motor determinista y el verificador no se tocan.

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
