# Lista de Entregables Combinada — Territorio Previene

Seguimiento combinado para el **Reto de Prevención del Riesgo** y el **Reto QVAC (Tether Caribe Hack 2026: «Sé tu propio centro de datos»)** según `ref/PLAN_UX_STITCH.md` §15.6.

> Estado verificado sobre archivos presentes en disco al cierre de la fase documental. Los elementos marcados con `✘` corresponden a componentes de fases paralelas o posteriores (`@api`, `@mapa`, `@verifier`).

---

## 1. Entregables oficiales de ambos retos (§15.6)

| Entregable | Prevención | QVAC | Estado en repo | Evidencia / Ruta |
|---|---|---|---|---|
| **Prototipo funcional en local con instrucciones** | ✔ | ✔ (demo en vivo local) | ✔ (backend/datos/IA listos; API/UI en integración) | `README.md`, `Makefile`, `src/` |
| **Repositorio abierto** (sin `.env`, sin tokens, solo datos sintéticos) | ✔ | ✔ (obligatorio) | ✔ | `.gitignore` excluye `.env`, `*.token`, `ref/retos/`; `.env.example` sin secretos |
| **Modelo de riesgo + `resultados_inmuebles.csv`** (`id`, puntaje, nivel, posición) | ✔ | — | ✔ | `docs/modelo.md`, `src/modelo/`, `data/out/resultados_inmuebles.csv` y `.geojson` |
| **Plan por zona con meta en inmuebles y personas** | ✔ | — | ✔ | `docs/plan.md`, `src/plan/`, `data/out/plan_por_grupo.json`/`.csv`, `data/out/indicadores.json` |
| **Documento de integración (máximo 3 páginas / ≤ 1.500 palabras)** | ✔ | — | ✔ | `docs/integracion.md` |
| **Desglose de arquitectura con ruta de datos e inferencia** | — | ✔ | ✔ | `docs/arquitectura.md` + `scripts/tunel.sh` |
| **Pasos de configuración, incluida QVAC (SDK, modelos, caché)** | ✔ | ✔ | ✔ | `README.md`, `docs/ia_local.md`, `requirements-ia.txt`, `scripts/descargar_modelos.py` |
| **Pitch de 5 minutos con demo (en dos versiones)** | ✔ | ✔ | ✔ | `docs/pitch.md` (Versión Prevención + Versión QVAC con wifi apagado + 8 preguntas) |

---

## 2. Verificación técnica de módulos y requisitos

| Componente / Criterio | Estado | Detalle verificado |
|---|---|---|
| **Contratos JSON Schema (`contracts/`)** | ✔ | 6 esquemas Draft 2020-12 (`inmueble_resultado`, `grupo_plan`, `indicadores`, `informe_calidad`, `bitacora`, `respuesta_ia`) + `tests/test_contratos.py` |
| **Componente de limpieza repetible (`src/limpieza/`)** | ✔ | 21 reglas en `config/reglas_calidad.yaml`, originales + SHA-256, `bitacora_cambios.csv`, cuarentena (`EVT-0133`), `routes_lotes.py`, `web/calidad.html`, `tests/test_limpieza.py` (`26/26`) |
| **Modelo explicable y validación (`src/modelo/`, `src/validacion/`)** | ✔ | `910` inmuebles (`179` críticos), top-3 contrafactual, AUC `0,566`, calibración, Spearman; factor de incendio `1,00`, solo en esa amenaza |
| **Plan por zona (`src/plan/`)** | ✔ | `53` grupos, `R1`–`R5`, meta `122–160` críticos (`735–1.003` personas), `tests/test_plan.py` (`8/8`) |
| **Privacidad Ley 1581 (`src/privacidad/`, `src/api/auth.py`)** | ✔ | Roles funcionario/público, supresión `k < 5`, enmascaramiento de teléfonos, `992` notificables, `tests/test_privacidad.py` (`5/5`) |
| **Alertas de lluvia (`src/alertas/`, `src/api/routes_alertas.py`)** | ✔ | Sep 2026: `ZI-06=5`, `ZI-01/04/05=3`, `ZD-02/05=0`, `ZF` sin umbral; `web/js/alertas.js`, `tests/test_alertas.py` |
| **IA local con QVAC (`src/ia_local/`, `src/api/routes_ia.py`)** | ✔ | 0 librerías de IA en nube; Qwen3 4B redacta y Whisper transcribe el dictado; límite de 20 s, origen y motivo de respaldo por respuesta; `13/13` en `make evaluar-ia`. El ajuste LoRA quedó medido y apagado (`docs/ajuste_fino.md`) |
| **Simulador de inversión (`src/plan/simulador.py`, `web/simulador.html`)** | ✔ | `POST /api/plan/simular`. Costos de `data/raw/costos_referencia.csv`. Lo no medido queda «pendiente de levantamiento». No cambia el factor de incendio |
| **Notas de visita (`src/visitas/`, `src/api/routes_visitas.py`)** | ✔ | Dictado local, borrador que la persona confirma, nota en `data/visitas/` sin guardar el audio ni cambiar el puntaje |
| **Diseño y recursos offline (`diseno/`, `web/css/tokens.css`, `web/vendor/`)** | ✔ | `diseno/stitch/` (10 pantallas HTML+PNG), `tokens.css`, `estilos_mapa.json`, Leaflet/Tailwind/Public Sans/Material Symbols en disco |
| **API unificada (`src/api/app.py`)** | ✔ | `make api` sirve API + web en `http://localhost:8000`; `/docs` (Swagger); rutas `/api` desconocidas → 404 JSON; `tests/test_app.py` (34 pruebas). Pendiente: exportar `docs/openapi.json` |
| **Interfaz principal (`web/`)** | ✔ | `index.html` (P0, cabe en 1440×900), `mapa.html` (P1 + ficha P2, modos Amenaza/Riesgo/Pública, plan B sin teselas), `plan.html` (P3), `alertas.html` (P6), `campo.html` (M1) y `publico.html` (C1, solo endpoints públicos); verificado en navegador |
| **Verificación integral E2E + demo sin wifi (`tests/e2e/`)** | ✘ | Pendiente por `@verifier` (Fase final) tras integrar `@api` y `@mapa` |
