# Decisiones de diseño

1. **Diseño ejecutado en Stitch MCP:**
   - **Proyecto Stitch:** `Territorio Previene` (`projectId`: `6826472169028159254`).
   - **Sistema de diseño reutilizado (`designSystem`):** `assets/5bfeac02475743de8f8da4241e3579fb` (generado desde la pantalla ancla `P0` y aplicado de forma consistente al resto de pantallas).
   - **Pantallas generadas y exportadas a `diseno/stitch/` (10 HTML + 10 PNG reales vía `stitch.download_file`):**
     - `P0` — Tablero de decisión (ancla `c6c33b8c08bb4e6e8672ffc0716526ec` → 3 variantes de layout `REFINE` → variante elegida: **`c221c8f1b0c344aaae40a7d7492f56e8`** *«Tablero — Lista densa y mapa alineado (1440×900)»*).
     - `P1` — Mapa y lista priorizada (`6d11e4b1a7b746dea189b225725c5247`).
     - `P2` — Ficha del inmueble (`7b66846256ae44f691a18295c3dda208`).
     - `P3` — Plan de prevención por zona (`d7060f07f0f2451ba32c837ec944f24b`).
     - `P5` — Calidad de datos con sugerencia de IA local para `Esperansa Alta` → `La Esperanza` (`05fc227b9d5045c096d212742b5b15e9`).
     - `P6` — Alertas de lluvia (`6b04c0dc92ee453cb0a15e5461c13e80`).
     - `P7` — Pregúntele al plan (`448b7a2b0ec24ec8b7471e8f0dca2f49`).
     - `C1` — Mi barrio, público móvil 390 px (`d36dc7f37c34439b9ad26556c6a79c8b`).
     - `M1` — Agenda de visitas, campo móvil 390 px (`2eba12551cae40e1b7dd4f00fbeb7a5b`).
     - `C2` — Ficha familiar imprimible A4 (`73d40aeb7311442a8b589df357054af4`).

2. **Elección de variante de `P0`:**
   - Se solicitaron 3 variantes (`variantCount=3`, `creativeRange="REFINE"`, `aspects=["LAYOUT"]`):
     1. `430ff4fc135947718f1981a0fc129ed3` (*Compactación equilibrada*)
     2. `ccffce88d2794c7ca4499a812f7bda1f` (*Jerarquía superior compacta*, donde las tarjetas 2–5 envuelven a dos líneas)
     3. **`c221c8f1b0c344aaae40a7d7492f56e8`** (*Lista densa y mapa alineado*)
   - Se eligió la **variante 3 (`c221c8f1b0c344aaae40a7d7492f56e8`)** porque compacta uniformemente las 5 tarjetas de *Zonas a atender primero* en una sola línea cada una, alinea la altura del mapa *«Mapa de 14 zonas»* con el cierre de la lista y garantiza que la frase de zona prioritaria (`ZI-01, ZI-05, ZI-04`), los 4 indicadores clave incluida la meta `109–136 de 153 críticos`, la lista prioritaria, el mapa y la barra *«Inmuebles por nivel»* quepan completos sin desplazarse (above the fold) a `1440×900`.

3. **Prevalencia de `ref/PLAN_UX_STITCH.md` §6 sobre cualquier desvío de Stitch:**
   - **`ref/PLAN_UX_STITCH.md` §6, `web/css/tokens.css` y `config/estilos_mapa.json` prevalecen** sobre cualquier detalle generado por Stitch en las maquetas:
     - En `C1`, Stitch incluyó el control segmentado *«Amenaza | Riesgo»* sobre el mapa pequeño; por §6.5 y privacidad, la vista pública muestra únicamente polígonos de amenaza coloreados (sin puntos individuales de viviendas ni selector a riesgo individual) y suprime conteos de 1 a 4 como «menos de 5».
     - En `P3`, las cifras del gráfico «Antes» generadas como relleno por Stitch (`153 / 245 / 312 / 200`) se sustituyen en la implementación por los totales reales del backend (`153 / 317 / 259 / 181` en el sample v1).
     - En `P1` y `P6`, los ítems adicionales de ejemplo generados por Stitch y los recuadros de mapa se reemplazan en producción local por Leaflet y los datos servidos por FastAPI.
     - Se mantiene obligatoriamente: tema claro único, `Public Sans` + `Material Symbols Outlined` locales en `web/vendor/` (0 CDN en ejecución), números tabulares `es-CO`, nivel siempre con etiqueta de texto y forma (`▲ ◆ ● ○`), contraste AA y tamaño mínimo de 16 px en móvil (`C1`/`M1`).

4. **Declaración de privacidad:**
   - **Cero datos de hogares, filas de `data/raw/hogares.csv`, nombres reales, documentos, teléfonos reales, SISBÉN ni tenencia fueron enviados a Stitch.**
   - Todos los prompts enviados a Stitch usaron exclusivamente las especificaciones de `ref/STITCH_PROMPTS.md` y cifras agregadas sintéticas de `ref/resultados_preliminares/` (con identificadores ficticios de ejemplo como `INM-00473` y teléfonos enmascarados `3XX***XXXX`).

5. **Reglas pendientes del proyecto:**
   - Factor de severidad de incendio: pendiente de decisión de Ángel; no tocado.
