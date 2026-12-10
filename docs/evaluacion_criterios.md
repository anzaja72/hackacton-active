# Evaluación frente a los criterios de los dos retos y plan para la mejor nota

> 9 dic 2026. Revisión del estado del repositorio (rama `feat/interfaz-perfiles`, PR #2) contra los documentos de origen:
> - *Hackatón Territorios Inteligentes — Reto Prevención del Riesgo v3*
> - *Tether Caribe Hack 2026 — QVAC challenge*
>
> Las notas son estimaciones propias en la escala de 1 a 5 de cada jurado; no son una predicción del resultado.

---

## 1. Resumen

| Reto | Nota estimada hoy | Nota posible con el plan | Lo que más pesa |
|---|---|---|---|
| Prevención del Riesgo (sobre 100 + 5 de bonus) | **≈ 84 + 4** | **≈ 95 + 5** | Cifras del pitch desactualizadas, datos de hogares expuestos en el sitio público, sin costeo del plan |
| QVAC (sobre 100) | **≈ 82** | **≈ 92** | QVAC se usa solo en el asistente y en la limpieza; falta mostrar en vivo que corre local y sin red |

**Tres problemas que conviene resolver antes que cualquier mejora:**

1. **Las cifras del pitch y de la documentación ya no coinciden con la aplicación.** El factor de severidad de incendio cambió los resultados. `docs/pitch.md`, `docs/modelo.md`, `docs/plan.md` y `docs/entregables.md` siguen diciendo 153 críticos, 940 personas y una meta de 109–136. Las cifras actuales son:

   | Indicador | Antes | Ahora |
   |---|---|---|
   | Inmuebles críticos | 153 | **179** |
   | Personas en riesgo crítico | 940 | **1.104** |
   | Menores de 5 / adultos mayores / discapacidad | 193 / 100 / 18 | **229 / 114 / 24** |
   | Meta: críticos que bajan de nivel | 109–136 | **122–160** |
   | Meta: personas que salen de riesgo crítico | 641–849 | **735–1.003** |
   | AUC de validación | 0,578 | **0,566** |

   Si el jurado ve un número en la diapositiva y otro en la demo, pierde confianza en todo lo demás.

2. **El sitio público expone datos de hogares.** En https://boisterous-haupia-0a4c10.netlify.app, la carpeta `/estatico/api/inmuebles/INM-xxxxx.json` entrega a cualquiera, sin iniciar sesión, los datos de cada hogar:
   - grupo SISBÉN
   - tenencia
   - teléfono enmascarado
   - sexo y edad del jefe de hogar

   Los datos son sintéticos, pero contradice lo que el reto evalúa en privacidad (10 %): roles separados y ningún dato sensible en lo público. El inicio de sesión del sitio estático no protege nada, y la pantalla lo advierte.

3. **Los enlaces del README no funcionan en GitHub.** Apuntan a `file:///Users/angelzambrano/...`. El jurado de QVAC revisa el repositorio y la documentación de instalación.

---

## 2. Reto Prevención del Riesgo

### 2.1 Criterios

| Criterio (peso) | Nota hoy | Evidencia | Qué falta para 5 |
|---|---|---|---|
| **Impacto en la prevención y en poblaciones vulnerables (25 %)** | 4,5 | La priorización combina puntaje e impacto e incluye menores de 5, adultos mayores y personas con discapacidad. El tablero muestra los vulnerables en crítico, la meta se presenta en rango (completo y mitad) y la reubicación se cuenta aparte. | Mostrar con la misma fuerza **cuántos niños, adultos mayores y personas con discapacidad salen de riesgo crítico** con el plan; el criterio dice «efecto claro sobre la población más vulnerable». Ponerlo en el tablero, en el resumen y en el pitch. Actualizar las cifras. |
| **Uso de datos y calidad técnica (25 %)** | 4,5 | 21 reglas de calidad y detección de todos los errores del sample. Cuarentena, bitácora y versiones. Modelo explicable con las 3 variables que más suben el puntaje. Validación honesta (AUC y Spearman por zona). 143 pruebas automáticas. | Documentar el factor de incendio en `docs/modelo.md` (de dónde sale, sensibilidad, efecto en el AUC). Agregar CI en GitHub para que las pruebas corran solas y se vea el sello. |
| **Calidad del plan de prevención (15 %)** | 4 | Reglas R1–R5 escritas, 53 grupos, orden por impacto, regla y justificación por grupo, meta en rango y supuestos visibles. | **Costeo del plan y comparación mitigar vs. reubicar** con `data/raw/costos_referencia.csv`, que el sample trae y hoy no se usa (la regla R2b de DISENO lo prevé). Da puntos aquí y en el bonus. |
| **Viabilidad para una entidad pública (15 %)** | 4 | Sin licencias ni nube. Corre en un portátil, funciona sin conexión, con acceso por usuario y clave, limpieza que no exige saber programar e interfaz por perfil. | Una tabla de **costo de operación** (equipo, horas de un técnico al mes, actualización de lotes) y una **guía de una página** para el funcionario. |
| **Interoperabilidad y escalabilidad (10 %)** | 4 | GeoJSON, API REST con Swagger en `/docs`, contratos en `contracts/`, documento de integración (catastro, SISBÉN, POT, 123) y amenazas configurables en YAML. | Exportar `docs/openapi.json` al repositorio. Mostrar en el documento de integración un ejemplo real de carga (p. ej., capa de catastro en GeoJSON, estándar LADM-COL) y cómo se agrega una amenaza nueva sin código. |
| **Privacidad y protección de datos (10 %)** | 3,5 | Dos roles, vista pública solo con agregados y «<5», teléfono enmascarado, notificaciones solo a hogares que aceptan e inicio de sesión real en local. | **Corregir la exposición del sitio estático** (problema 2). Con eso sube a 5. |

**Puntaje estimado:** (4,5·25 + 4,5·25 + 4·15 + 4·15 + 4·10 + 3,5·10) / 5 = **84**.

### 2.2 Bonus (+5)

| Bonus | Estado |
|---|---|
| Notificaciones o alertas simuladas | ✔ (registro de pruebas, solo hogares que aceptan) |
| Ficha para la familia | ✔ (imprimible A4, sin datos personales) |
| Alerta por lluvia | ✔ (umbral por zona; incendio por temporada seca) |
| Detección de construcciones nuevas | ✔ (39 de 2026 sin visita vigente) |
| Registro de visitas desde el celular | ◐ (marcar visitada; se guarda solo en el navegador) |
| Interfaz estética y fácil | ✔ (perfiles, Laws of UX, 390 px, accesibilidad) |
| Costeo del plan / mitigar vs. reubicar | ✘ |

Basta con un bonus funcionando en la demo. Con varios, el bonus de 5 es probable. El costeo es el único que falta.

### 2.3 Entregables

| Entregable | Estado | Pendiente |
|---|---|---|
| 1. Prototipo funcional (URL o local) | ✔ Local con `make api`; Netlify en solo lectura | Regenerar el sitio estático: el exportador borra la vista 3D y expone los hogares |
| 2. Modelo y archivo de resultados | ✔ `data/out/resultados_inmuebles.csv` con id, puntaje, nivel y posición | Actualizar `docs/modelo.md` con el factor de incendio |
| 3. Plan por zona con meta | ✔ `plan_por_grupo.csv` y pantalla Plan | Cifras nuevas en `docs/plan.md` |
| 4. Documento de integración (≤ 3 páginas) | ✔ `docs/integracion.md` (≈ 1.300 palabras) | Revisar que no pase de 3 páginas al exportarlo |
| 5. Pitch (5 + 5 min) | ◐ `docs/pitch.md` | Cifras desactualizadas; ensayar con el recorrido `?demo=1` |

**Desempate:** gana el mejor puntaje en Impacto y luego el de Calidad técnica. Son justamente los dos criterios de 25 %.

---

## 3. Reto QVAC (Tether)

### 3.1 Criterios

| Criterio (peso) | Nota hoy | Evidencia | Qué falta para 5 |
|---|---|---|---|
| **Problema e impacto (25 %)** | 4,5 | Riesgo de inundación, deslizamiento e incendio en Barranquilla; herramienta que la Alcaldía podría adoptar; vista ciudadana. | Decir en el pitch cómo se integra con los **servicios digitales de la Alcaldía** (portal ciudadano, Línea 123, Oficina de Gestión del Riesgo), que es parte explícita de la misión. Uno de los premios lo elige la institución. |
| **Implementación de QVAC (25 %)** | 3,5 | SDK 0.26 en el mismo proceso, Qwen3 4B redacta y EmbeddingGemma sugiere correcciones en la limpieza. Herramientas locales, verificador contra alucinaciones, modo sin red y «0 llamadas externas». | QVAC se usa en funciones laterales. Para subir:<br>(a) **dictado de notas de visita** en la agenda de campo con el addon de transcripción;<br>(b) **lectura de fichas de visita en papel** con el addon de OCR, que alimenta el lote de datos;<br>(c) **lectura en voz alta** de la alerta y de «qué hacer» en Mi barrio (TTS), por accesibilidad;<br>(d) mostrar en pantalla tokens por segundo, modelo, equipo y llamadas externas = 0. |
| **Diseño y experiencia (15 %)** | 4,5 | Interfaz por perfil, móvil, accesibilidad y recorrido de demo. | Ajustes menores: «Preguntar» visible en la versión sin servidor, términos uniformes. |
| **Creatividad y originalidad (15 %)** | 4 | Verificador que descarta cifras inventadas, la IA nunca calcula, campo sin conexión y túnel P2P documentado. | Demostrar **Holesail en vivo**: un celular de campo entra al equipo de la oficina por el túnel P2P y usa la IA del portátil (inferencia delegada en hardware propio). Es el ejemplo que el propio reto menciona. |
| **Presentación (15 %)** | 3,5 | Guion en `docs/pitch.md` y recorrido `?demo=1`. | Cifras al día, **demo con el wifi apagado** (prueba de ejecución local), monitor de actividad o de red visible durante la respuesta y un video de respaldo. |
| **Arquitectura técnica (5 %)** | 4 | Pruebas, documentación, `docs/arquitectura.md` con la ruta de datos e inferencia y `scripts/tunel.sh`. | Enlaces del README relativos, CI y probar `tunel.sh` de punta a punta. |

**Puntaje estimado:** (4,5·25 + 3,5·25 + 4,5·15 + 4·15 + 3,5·15 + 4·5) / 5 = **≈ 82**.

**Regla de juego limpio:** se descalifica a quien envíe inferencia a una nube cerrada. Hoy no hay ninguna llamada externa de IA. El servidor de inferencia que ofrece Tether (Qwen3.8-27B) está permitido, pero usarlo le quita fuerza al mensaje de «todo en su propio equipo». Recomiendo no usarlo, salvo como plan B declarado si el portátil falla.

---

## 4. Plan para la mejor nota

### P0 — Antes de cualquier demo (bloqueantes, ~2 h)

| # | Acción | Sube | Archivos |
|---|---|---|---|
| 1 | ✔ Hecho (9 dic). Actualizar todas las cifras (179 · 1.104 · 229/114/24 · 122–160 · 735–1.003 · AUC 0,566) y explicar el factor de incendio | Impacto, Calidad técnica, Presentación (ambos retos) | `docs/pitch.md`, `docs/modelo.md`, `docs/plan.md`, `docs/entregables.md` |
| 2 | ✔ Hecho (9 dic; falta volver a publicar en Netlify). Sitio estático sin datos de hogares: exportar solo agregados para lo público, y para lo de funcionario quitar SISBÉN, tenencia, teléfono y jefe de hogar (o cifrarlo con la clave demo). Regenerar incluyendo la vista 3D y volver a publicar | Privacidad 10 % | `scripts/exportar_estatico.py`, `web/estatico/` |
| 3 | ✔ Hecho (9 dic). Enlaces del README relativos | Arquitectura QVAC | `README.md` |
| 4 | ✔ Hecho (9 dic): el término visible es **«Deslizamiento (remoción en masa)»**, igual que en el documento del reto | Coherencia frente al jurado | `TP.nombreAmenaza` y textos de `src/` |

### P1 — Puntos adicionales (~1 día)

| # | Acción | Sube |
|---|---|---|
| 5 | **Costeo del plan y mitigar vs. reubicar** con `costos_referencia.csv`: costo por grupo y total, costo por persona que sale de crítico, regla R2b (si mitigar cuesta más que reubicar) y columna en Plan y Resumen | Plan 15 %, Bonus, Viabilidad |
| 6 | **Efecto del plan sobre los vulnerables**: «salen de riesgo crítico N niños, N adultos mayores y N personas con discapacidad» (rango) en el tablero, el resumen y el pitch | Impacto 25 % (y desempate) |
| 7 | **QVAC en campo**: dictado de notas de visita (transcripción) guardado con la visita, y la visita registrada en el servidor (no solo en el navegador) | QVAC 25 %, Bonus «registro de visitas» |
| 8 | Indicador de ejecución local en «Preguntar»: modelo, equipo, tokens/s y llamadas externas = 0 | QVAC 25 %, Presentación |
| 9 | `docs/openapi.json` y un ejemplo de integración con catastro en el documento de integración | Interoperabilidad 10 % |
| 10 | CI en GitHub Actions con `pytest` | Calidad técnica, Arquitectura |

### P2 — Si queda tiempo

| # | Acción | Sube |
|---|---|---|
| 11 | OCR de fichas de visita en papel con QVAC para cargar un lote | Creatividad, QVAC |
| 12 | Lectura en voz alta de alertas en Mi barrio (TTS QVAC) | Diseño y accesibilidad, QVAC |
| 13 | Holesail en vivo: celular de campo conectado al portátil de la oficina | Creatividad, Arquitectura |
| 14 | Guía de una página para el funcionario y tabla de costo de operación | Viabilidad 15 % |

### Presentación (los dos retos)

- **Dos guiones sobre el mismo producto.**
  - Prevención: problema → datos sucios detectados (pico) → por qué un inmueble es crítico → plan con costo y meta sobre los vulnerables → privacidad (cierre).
  - QVAC: problema en Barranquilla → **wifi apagado** → pregunta en lenguaje natural → respuesta verificada con tokens/s y 0 llamadas → campo por túnel P2P → integración con la Alcaldía.
- Ensayar dos veces con el cronómetro (5 min) y llevar un video de respaldo de 2 minutos.
- Llevar preparadas respuestas cortas sobre el AUC moderado (0,566), por qué solo se reubican 36, el factor de incendio y por qué la IA no calcula cifras.

---

## 5. Supuestos

- Las notas son de esta revisión, no del jurado. El peso de cada criterio sí sale de los documentos oficiales.
- El sitio de Netlify revisado es el que cita `docs/reto-vs-solucion.md`; no confirmé qué versión está publicada hoy.
- El uso del logo y del nombre de la Alcaldía de Barranquilla debe estar autorizado por la organización del evento.
