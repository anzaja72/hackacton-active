# Documento de Integración Institucional — Territorio Previene

**Propósito.** Territorio Previene integra en una sola plataforma local la información territorial, social y operativa de gestión del riesgo (inundación, deslizamiento —remoción en masa— e incendio de cobertura vegetal) para responder dos preguntas de decisión pública: *¿qué zonas atender primero, con qué medida y por qué?* y *¿cuántos inmuebles críticos y personas bajan de nivel si se ejecuta el plan?* Toda la información del prototipo proviene de datos sintéticos; la arquitectura está diseñada para conectarse con sistemas municipales reales mediante estándares abiertos y bajo la Ley 1581 de 2012.

---

## 1. Integración con sistemas institucionales

| Sistema fuente | Llave de cruce y formato | Qué consume Territorio Previene | Regla de calidad y resguardo |
|---|---|---|---|
| **Catastro municipal** | `codigo_predial` (texto de 17 dígitos) + coordenadas EPSG:4326 | Identificación del predio, avalúo, área construida, número de pisos, año aproximado de construcción | Lectura estricta como texto (regla `Q80`) para evitar pérdida de precisión en Excel/float (en la auditoría inicial del `.xlsx`, 505 registros diferían del CSV). Los predios informales sin código predial usan `id_inmueble` y geometría puntual. |
| **SISBÉN IV** | `id_inmueble` / `id_hogar` vía intercambio institucional | Únicamente el **grupo** (`A`, `B`, `C`, `D` o `Sin encuesta`) del peor hogar del inmueble | Minimización: nunca almacena ni expone fichas socioeconómicas completas, puntajes internos del DNP ni documentos de identidad. |
| **POT / Estudios de amenaza** | `id_zona` + polígonos vectoriales y cauces (`.gdb`, `.shp`, `.gpkg` → GeoJSON EPSG:4326) | Polígonos de amenaza alta/media, ronda hídrica, suelos de protección y umbrales de lluvia por zona | `scripts/importar_capas.sh` convierte geodatabases externas con `ogr2ogr` a `data/capas/` con ficha `.fuente.json`. Las capas externas se muestran como contexto en el mapa y no alteran el modelo sin pasar por el componente de limpieza. |
| **Atención de emergencias** | `id_zona`, fecha, tipo de evento, coordenadas y conteos agregados | Eventos históricos (`eventos_historicos.csv`) y series de estaciones pluviométricas (`estaciones_lluvia.csv`, `lluvia_horaria_sep2026.csv`) | Los eventos históricos se usan para validación externa y conteo previo; el cruce con estaciones de lluvia genera alertas cuando `lluvia_mm >= umbral_lluvia_mm_h` (zonas de incendio sin umbral). |

**Crecimiento territorial:** incorporar una nueva amenaza requiere agregar su fila de pesos en `config/pesos.yaml` y su función de posición dentro de banda en `src/modelo/risk_model.py`; incorporar nuevos barrios o municipios solo requiere cargar nuevas capas GeoJSON y actualizar el catálogo/área (`bbox`) en `config/reglas_calidad.yaml`.

---

## 2. Estándares de interoperabilidad

- **Geoespacial:** GeoJSON RFC 7946 en sistema de referencia **EPSG:4326** (`GET /api/zonas`, `GET /api/capas`, `GET /api/inmuebles.geojson`, `GET /api/publico/zonas.geojson`).
- **API REST:** FastAPI con especificación **OpenAPI 3** (`docs/openapi.json` y Swagger interactivo en `/docs`).
- **Archivos tabulares:** CSV en codificación **UTF-8** y soporte de carga para `.csv`, `.xlsx` y `.geojson`. Todos los códigos largos (`codigo_predial`, `id_inmueble`, `id_hogar`, `id_zona`, `id_evento`, `id_estacion`) se preservan como cadenas de texto.
- **Formato numérico:** presentación en interfaz y respuestas del asistente bajo convención colombiana **es-CO** (coma decimal y punto de miles).

---

## 3. Carga y limpieza de datos nuevos (componente repetible)

En la operación municipal los datos llegan de múltiples dependencias con errores recurrentes. Por ello la limpieza no es un script único, sino un componente permanente del producto (`src/limpieza/`) gobernado por `config/reglas_calidad.yaml` (21 reglas `Q01`–`Q81`, parámetros, sinónimos y alias de columnas sin umbrales fijos en el código):

1. **Cargar (`POST /api/lotes`):** el funcionario sube CSV, XLSX o GeoJSON. El sistema asigna un `id` de lote, calcula la huella **SHA-256** y guarda los archivos intactos en `lotes/<id>/originales/`. Nada se sobrescribe ni se borra en silencio.
2. **Validar y separar:** mapea columnas mediante `alias_columnas` (`Q01`), valida tipos/enumeraciones/rangos (`Q02`), ejecuta correcciones automáticas seguras (duplicados exactos `Q10`, lat/lon invertidas dentro del `bbox` `Q20`, normalización de barrios contra catálogo canónico `Q30`, imputación conservadora en vacíos de material/estado con bandera `incierto=True` `Q40`/`Q41`), marca hallazgos de revisión en campo (`Q50`, `Q52`, `Q60`, `Q61`, `Q71`, `Q73`) y envía a **cuarentena** lo dudoso o bloqueante (`Q01`, `Q11`, `Q21`, `Q31`, `Q51`, `Q70`, `Q72`, `Q81`).
3. **Revisar y aprobar (`POST /api/lotes/{id}/cuarentena/{registro}` → `POST /api/lotes/{id}/aprobar`):** cada cambio queda en `bitacora_cambios.csv` (lote, archivo, registro, campo, valor anterior, valor nuevo, regla, acción, destino, usuario y fecha). Si existen reglas con severidad `bloquea` sin resolver, la aprobación queda impedida.
4. **Versionar y recalcular:** al aprobar el lote, se registra su versión (`lotes/versiones.json`), se publican los archivos limpios en `data/clean/` y se recalculan el modelo de riesgo y el plan por zona, devolviendo un resumen de **«Qué cambió»**.

Sobre el lote base del reto (`sample`), el componente procesó 915 inmuebles de entrada → **910 inmuebles limpios** y **1.220 hogares** (51 correcciones automáticas, 138 marcas, 1 registro en cuarentena por fecha futura `EVT-0133`, 0 bloqueantes pendientes y 190 registros en bitácora).

---

## 4. Canales de entrega y notificaciones

- **Tablero y mapa para funcionarios:** tablero ejecutivo (P0), mapa y lista priorizada (P1/P2), plan por zona (P3), pantalla de calidad (P5), alertas de lluvia (P6) y agenda de visitas de campo (M1).
- **Portal ciudadano («Mi barrio», C1):** sitio estático con el logo de la alcaldía, publicado en internet (Netlify) o embebible en el portal de la alcaldía, con resumen agregado por zona y barrio, sin puntos individuales ni acceso de funcionarios. El equipo local lo arma y lo sube desde la pantalla **Publicar** (o `make publicar`) en un solo sentido: el sitio publicado no tiene servidor ni se conecta con el equipo local. Antes de subirlo se revisa con una lista cerrada de archivos y se buscan identificadores, coordenadas o datos de hogar; si aparece alguno, no se publica.
- **Ficha familiar impresa (C2):** hoja única A4 en blanco y negro generada por el funcionario para entregar en visita domiciliaria, con nivel, 3 razones en lenguaje claro y guía *Antes / Durante / Después*, sin incluir SISBÉN, tenencia, nombre, documento ni teléfono.
- **Notificaciones por zona (`POST /api/notificaciones/simular`):** arquitectura con adaptador desacoplado por canal (SMS, WhatsApp o correo institucional). En el prototipo las notificaciones son simuladas y se registran en `logs/notificaciones.log` únicamente para hogares con `acepta_notificaciones == True` (**992 de 1.220 hogares**).

---

## 5. Protección de datos personales (Ley 1581 de 2012)

- **Separación de roles (`Authorization: Bearer <token>`):** sin token el acceso es `publico`; el acceso de `funcionario` exige token validado en backend (`src/api/auth.py`).
- **Minimización y supresión $k < 5$ (`src/privacidad/`):** la vista pública y los endpoints `/api/publico/*` nunca devuelven `id_inmueble`, `id_hogar`, coordenadas de vivienda, teléfonos, grupo SISBÉN ni tenencia; cualquier conteo público entre 1 y 4 se suprime como `"<5"` (o `"menos de 5"` en texto). El informe completo de calidad y la cuarentena exigen rol funcionario; `/api/publico/calidad` expone solo conteos agregados por regla.
- **Enmascaramiento:** aun para el rol funcionario, `hogares.csv` solo reside en el backend y los teléfonos se muestran enmascarados (p. ej. `315***8037`).

---

## 6. IA local con QVAC: alcance, límites y privacidad

Territorio Previene integra IA **100 % local** mediante el SDK de Python de QVAC (`tetherto-qvac-sdk==0.26.0`, Apache 2.0) ejecutándose en el mismo equipo del servidor FastAPI, sin librerías ni APIs de IA en la nube (0 llamadas externas):

- **Qué hace:** (1) el asistente **«Pregúntele al plan»** (`QWEN3_4B_INST_Q4_K_M`) clasifica preguntas en 8 intenciones (por reglas o con `completion_orchestrate`), recibe hechos verificados del backend y redacta respuestas breves en español; (2) en la pantalla de calidad, **sugerencias de limpieza** (`EMBEDDINGGEMMA_300M_Q4_0`) promedian similitud de texto y similitud coseno para proponer correcciones en `Q01`, `Q02` y `Q31`.
- **Qué NO hace:** la IA **nunca calcula ni modifica puntajes, niveles, medidas, metas o cifras**, ni aplica correcciones automáticas en cuarentena sin clic explícito del funcionario. El verificador comprueba cada cifra y el orden de prioridad contra los hechos del backend; si detecta una discrepancia, reintenta una vez y, si persiste, responde con una plantilla determinista.
- **Por qué no expone datos:** los modelos corren en el equipo local con caché en `~/.qvac/models`; el texto de las preguntas nunca se guarda en los registros (`logs/ia_local.log` solo anota fecha, intención, modo, verificación y tiempo); y el extractor de hechos bloquea explícitamente teléfonos, `id_hogar`, SISBÉN y tenencia. Un servidor delegado de contingencia existe en `config/ia_local.yaml`, apagado por defecto (`activo: false`).

---

## 7. Decisión técnica documentada

- **Factor de severidad de incendio (decisión del 9 dic 2026):** aplicado solo a esa amenaza (factor 1,00). Los factores de sitio no recogen su intensidad. Inundación y deslizamiento no lo llevan. Detalle en `docs/modelo.md` §6.
