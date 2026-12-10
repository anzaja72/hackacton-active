# AGENTS.md — Territorio Previene

Reglas para todo agente del swarm. Todo en español (código comentado, UI, documentos). Diseño de referencia en `ref/`; especificación completa en `PROMPT_ANTIGRAVITY_SWARM.md`.

## 1. Reglas duras
1. **Solo datos sintéticos** de `data/raw/`. Nada de datos, teléfonos, servicios, APIs con tarjeta o claves reales. No usar el `.xlsx` (predial corrupto).
2. **Todo en español.**
3. **0 APIs ni librerías de IA en la nube** (openai, anthropic, google-generativeai, openrouter y similares): no se instalan ni se importan. La IA es local con QVAC (`requirements-ia.txt`, fuera de `requirements.txt`). El servidor delegado de los organizadores es solo contingencia, apagado por defecto, token en `.env`.
4. **Todo puntaje es explicable**: A, VF, VS y las 3 variables que más suben el puntaje. Sin cajas negras. La IA nunca calcula ni inventa puntajes, niveles, medidas o cifras.
5. **Ninguna cifra inventada**: todo número sale de los datos o de lo generado; si no existe, se escribe «pendiente».
6. **Factor de severidad de incendio: decidido por Ángel (2026-12-09).** Solo incendio de cobertura vegetal, factor `1.0` en `config/pesos.yaml` (`SEVERIDAD`). Fórmula `A' = 1 - (1 - A) * (1 - factor)`. Inundación y deslizamiento no lo llevan. No se cambia el valor sin una decisión nueva.
7. **No desplegar, no publicar, no hacer push.** Todo corre en local. Nunca subir `.env` ni tokens.
8. Cada agente edita **solo sus archivos**; un cambio en archivo ajeno se pide en el board con @mención al dueño.
9. Los contratos de `contracts/` no se cambian sin acuerdo en el board. Los pesos viven en `config/pesos.yaml` y las reglas de calidad en `config/reglas_calidad.yaml`, nunca en el código.

## 2. Ponytail (full)
- Mínimo código claro; sin abstracciones, clases ni capas que no se necesiten hoy.
- Reutiliza `ref/` (limpieza, modelo, config) antes de escribir desde cero; no lo modifiques sin avisar.
- Tests para la lógica no trivial (reglas, modelo, plan, privacidad, verificador); no para código trivial.
- Funciones puras donde se pueda; I/O en los bordes.

## 3. Graphify + Hydrogen (ahorro de tokens)
- Antes de leer `ref/` completo, consulta `graphify-out/` (`graph.json`, `GRAPH_REPORT.md`) o pregunta a **@lector** en el board.
- Lee solo el fragmento exacto que necesites (`sed -n`/rangos de línea).
- Los resúmenes del board se citan por número (#n), no se repiten.

## 4. Entorno y comandos
- Python 3.11 en `.venv-qvac` (ya incluye `tetherto-qvac-sdk==0.26.0`; no tocarlo). El `Makefile` detecta ese intérprete.
- `make datos | modelo | plan | api | test | evaluar-ia`.
- Instalar base: `uv pip install --python .venv-qvac/bin/python -r requirements.txt`.

## 5. Commits
- Quien trabaje en `workspace:"share"` o `"branch"` **hace commit de su trabajo antes de reportar `[done]`** (`git add -A && git commit -m "feat(<área>): ..."`), para que el coordinador pueda integrarlo. Sin push.
- Reporta en el board resultados, no estados, empezando por `[done]` al terminar.
