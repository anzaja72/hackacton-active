# Territorio Previene — Plan consolidado

> Versión del 9 dic 2026. Este documento resume en un solo lugar lo que se construye, para quién, en qué orden y qué falta decidir. El detalle está en los documentos del índice (§13). Las cifras salen del sample de datos sintéticos del reto y son **preliminares**.

---

## 1. Qué es

Una aplicación web para el equipo de prevención del riesgo de la alcaldía. Responde las dos preguntas del reto: **«¿Qué zonas atiendo primero, con qué medida y por qué?»** y **«¿Cuánto baja el riesgo si se ejecuta el plan?»**.

Reúne en un mapa los inmuebles en zona de amenaza (inundación, deslizamiento e incendio de cobertura vegetal). A cada uno le da un puntaje de riesgo explicable y propone un plan de prevención por zona. Incluye un asistente con inteligencia artificial que corre **en el propio equipo de la entidad**, con QVAC, sin enviar datos a internet.

**Se presenta a dos retos con el mismo producto:** el de prevención del riesgo (Hackatón Territorios Inteligentes) y el de QVAC de Tether Caribe Hack 2026, «Sé tu propio centro de datos», en Barranquilla.

---

## 2. Para quién

| Perfil | Qué necesita | Dónde lo resuelve |
|---|---|---|
| **Coordinación de prevención** (usuario principal) | Decidir zonas, medidas y orden, y presentar el plan | Tablero de decisión, plan por zona y asistente |
| **Analista de datos** | Cargar datos nuevos y confiar en ellos | Pantalla de calidad de datos |
| **Funcionario de campo** | Saber qué visitar y por qué | Agenda de visitas en el celular |
| **Ciudadanía** | Saber si su barrio está en riesgo y qué hacer | «Mi barrio», vista pública sin datos personales |
| **Familia** | Entender el riesgo de su casa | Ficha impresa que entrega el funcionario |

---

## 3. Qué se construye (núcleo)

1. **Carga y limpieza de datos.** El funcionario sube su archivo (CSV, Excel o GeoJSON). La app separa lo que ya corrigió sola (duplicados, coordenadas invertidas, barrios mal escritos, vacíos) de lo que marcó para tener en cuenta y de lo que necesita su decisión. Para los nombres que no reconoce, propone opciones con IA local, pero nunca las aplica sola. No borra nada: guarda el original y registra cada cambio. El riesgo se recalcula solo después de que el funcionario aprueba, y la app muestra qué cambió.
2. **Puntaje de riesgo de 0 a 100 por inmueble.** Combina la amenaza con la vulnerabilidad física de la casa y la social de la familia (más peso a niños menores de 5, adultos mayores y personas con discapacidad). Lo clasifica en crítico, alto, medio o bajo, y da 3 razones en lenguaje claro (por ejemplo, «Está a 12 m del río, en zona de amenaza alta»). Es una fórmula explicable; la IA no participa en el cálculo.
3. **Tablero de decisión.** Es la pantalla de inicio y responde las dos preguntas sin hacer clic: zonas a atender primero, críticos, personas en riesgo, población vulnerable y meta del plan.
4. **Mapa y lista priorizada.** Muestra las zonas de amenaza como polígonos de colores por tipo (inundación en azules, deslizamiento en cafés, incendio en morados; alta más intensa y media más clara con borde punteado), con tres modos: Amenaza, Riesgo y Vista pública. Si la alcaldía entrega una geodatabase (.gdb), sus capas se suman como contexto. Los inmuebles se colorean por nivel. Se filtra por localidad, barrio, zona, tipo y nivel. Al hacer clic en un inmueble se abre su ficha: por qué tiene ese puntaje, quién vive ahí (sin teléfonos completos), la medida recomendada y cuánto bajaría el riesgo con el plan.
5. **Plan de prevención por zona.** Cada inmueble queda en una medida: mitigar, reubicar, vigilar o comunicar. Reubicar es la última opción y solo se usa para riesgo que no se puede mitigar. El plan tiene un orden de intervención y una meta en rango: con los datos del reto, **bajan de nivel entre 109 y 136 de los 153 inmuebles críticos**.
6. **Indicadores.** Inmuebles y personas por nivel; menores de 5, adultos mayores y personas con discapacidad en riesgo crítico; construcciones nuevas sin visita técnica; y hogares que aceptan notificaciones.
7. **Asistente «Pregúntele al plan» con IA local (QVAC).** El funcionario pregunta en sus palabras y recibe la respuesta con cifras verificadas contra el plan, junto con un enlace a la pantalla que la respalda. Si la IA escribe una cifra que no está en los datos, la respuesta se descarta y se usa un texto automático. Un indicador muestra que la IA corre en el equipo.
8. **Vistas separadas por privacidad.** La vista pública («Mi barrio») muestra solo datos agregados por zona y barrio y oculta los grupos de menos de 5. La del funcionario muestra cada inmueble, pero nunca teléfonos completos. Un selector «Ver como» deja ver la diferencia en la demo.
9. **Conexión con otros sistemas y red propia.** Tiene una API documentada para conectarse con catastro, SISBÉN o emergencias. Los equipos de campo se conectan al equipo de la oficina por un túnel P2P (Holesail), sin nube y sin abrir puertos.

---

## 4. Extras, en orden y si hay tiempo

1. **Alerta por lluvia por zona**, con los datos de septiembre de 2026 (ya calculada: ZI-06 superó su umbral 5 veces) y aviso simulado a los hogares que aceptaron notificaciones.
2. **Ficha familiar imprimible** en una hoja A4.
3. **Alerta hablada** con IA local (texto a voz de QVAC). Falta verificar que hable español.
4. **Agenda de visitas** en el celular para el funcionario de campo.
5. **Costeo** dentro del plan (mitigar frente a reubicar, con costos de referencia ficticios).

---

## 5. Lo que no entra

Login real, base de datos paga, envío real de SMS o WhatsApp (se simula), app móvil nativa y cualquier IA en la nube: el reto QVAC descalifica si la inferencia sale a una API externa. El **peso de incendio** sigue esperando la decisión de Ángel; el modelo no lo aplica.

---

## 6. Cómo se construye

- **Herramientas:** Python con FastAPI, mapa con Leaflet y OpenStreetMap, y datos en archivos (sin servicios pagos). IA local con el SDK de QVAC (Python 3.11): Qwen3 4B para el asistente y EmbeddingGemma 300M para las sugerencias.
- **Diseño:** las pantallas se generan con el MCP de Stitch a partir de un sistema visual fijo (colores por nivel con etiqueta y forma, lenguaje claro y formato de números colombiano). Stitch se usa solo para diseñar; la app no depende de él.
- **Construcción:** un swarm de agentes en Antigravity, con un dueño por pieza: contratos, diseño, limpieza, modelo, plan, API, privacidad, mapa, lluvia, IA local, documentación y verificación.

---

## 7. Cronograma

| Momento | Qué se hace |
|---|---|
| **Antes del evento** | ✔ Auditoría de datos y prototipos de limpieza y modelo · ✔ Diseño de experiencia y prompts de Stitch · ✔ QVAC instalado y probado en la Mac, con los modelos descargados · Pendiente: conectar el MCP de Stitch y verificar Holesail |
| **Día 1, mañana** | Componente de limpieza ‖ sprint de diseño con Stitch (estilo y pantallas principales) ‖ base del asistente con QVAC |
| **Día 1, tarde** | Modelo de riesgo, mapa, lista y ficha del inmueble; pantalla de calidad conectada; asistente conectado a los datos |
| **Día 2, temprano** | Plan por zona, tablero de decisión, vista pública y roles |
| **Día 2, media mañana** | Sugerencias de limpieza, alerta por lluvia, indicador de IA local · **prueba de 15 minutos con el mentor** |
| **Día 2, mediodía** | Corte de código. Documentos: integración (máximo 3 páginas), arquitectura, README y los dos guiones del pitch |
| **Día 2, tarde** | Pitches (5 minutos + preguntas), con demo en vivo y el wifi apagado |

**Si el tiempo no alcanza**, se recorta de abajo hacia arriba:
1. Mapa, ficha, plan, vista pública, roles y limpieza.
2. Asistente con QVAC e indicador de IA local.
3. Sugerencias de limpieza con QVAC.
4. Tablero de decisión.
5. Alerta por lluvia.
6. Ficha familiar.
7. Alerta hablada.
8. Agenda de campo y túnel Holesail.
9. Costeo.

---

## 8. Entregables (los dos retos)

| Entregable | Prevención | QVAC |
|---|---|---|
| Prototipo funcional en local con instrucciones | ✔ | ✔ |
| Repositorio **abierto** (sin tokens ni `.env`) | ✔ | ✔ |
| Modelo de riesgo documentado + resultados por inmueble (id, puntaje, nivel, posición) | ✔ | |
| Plan por zona con meta en inmuebles y personas | ✔ | |
| Documento de integración (máximo 3 páginas) | ✔ | |
| Arquitectura con la ruta de datos e inferencia | | ✔ |
| Pasos de configuración, incluida QVAC | ✔ | ✔ |
| Pitch de 5 minutos con demo en vivo | ✔ (versión prevención) | ✔ (versión QVAC, con el wifi apagado) |

---

## 9. Cifras clave del sample (preliminares)

- **Datos:** 910 inmuebles, 1.220 hogares y 4.560 personas en 14 zonas.
- **Limpieza:** 51 correcciones automáticas, 138 marcas y 1 dato que necesita decisión (un evento con fecha futura).
- **Riesgo:**
  - 153 inmuebles críticos, con 940 personas: 193 menores de 5, 100 adultos mayores y 18 personas con discapacidad.
  - 317 altos, 259 medios y 181 bajos.
- **Plan:**
  - Mitigar 404 inmuebles, reubicar 36 (219 personas), vigilar 54 y comunicar 416.
  - Meta: 109 a 136 críticos bajan de nivel, y entre 641 y 849 personas salen de riesgo crítico.
- **Zonas prioritarias:** ZI-01, ZI-05 y ZI-04 (inundación), seguidas de ZD-04 y ZD-01 (deslizamiento).
- **IA local en la Mac** (Apple M5, 16 GB):
  - Respuestas en 2 a 3 segundos, con 3 de 3 preguntas de prueba verificadas.
  - Sugerencias de limpieza: 9 de 9 aciertos en las pruebas.

---

## 10. Estado

**Hecho:**
- Auditoría de datos, con hallazgos más allá de los errores declarados.
- Prototipos de limpieza (21 reglas) y del modelo.
- Diseño de experiencia completo, con 10 pantallas, sistema visual y criterios.
- Prompts de Stitch.
- Prompt del swarm actualizado.
- QVAC instalado y probado.

**Falta:**
- Construir el producto con el swarm.
- Conectar Stitch.
- Probar las 10 preguntas de referencia del asistente y las llamadas a herramientas.
- Probar que todo funcione con el wifi apagado.
- Verificar Holesail.

---

## 11. Decisiones abiertas

1. **Peso de incendio** (Ángel, idealmente con el mentor): hoy incendio queda con solo 2 inmuebles críticos, aunque es la amenaza más destructiva por vivienda en los datos históricos.
2. **Modelo de texto:** Qwen3 4B (probado) o Qwen3.5 4B (más reciente, sin probar).
3. **Reglamento:** ¿se exige una URL desplegada o basta la demo local? ¿Se puede usar IA en el diseño (Stitch) y en la construcción (Antigravity)?
4. **Agenda de campo:** queda como extra (recomendado) o entra al núcleo.

---

## 12. Riesgos principales

- **Validación débil del modelo contra eventos históricos** (señal moderada). Se presenta con honestidad.
- **La IA podría redactar algo engañoso sin inventar números.** Por eso hay plantillas fijas para la meta y reglas que prohíben opiniones y comparaciones.
- **Wifi del evento:** los modelos ya están descargados, y el mapa tiene una versión sin internet.
- **Holesail y el MCP de Stitch todavía no están probados.** Si fallan, el núcleo no depende de ellos.

---

## 13. Índice de documentos

| Documento | Para qué |
|---|---|
| **`territorio-previene/`** | **Carpeta de construcción: se abre en Antigravity. Empezar por su `LEEME_PRIMERO.md`** |
| `DESCRIPCION_NO_TECNICA.md` | Explicación del proyecto para cualquier persona |
| `DISENO.md` | Auditoría de datos, modelo de riesgo, reglas del plan y privacidad (técnico) |
| `PLAN_UX_STITCH.md` | Usuarios, pantallas, sistema visual, flujo con Stitch, IA local (§14) y reto QVAC (§15) |
| `STITCH_PROMPTS.md` | Prompts listos para generar cada pantalla en Stitch |
| `PROMPT_ANTIGRAVITY_SWARM.md` | Instrucciones de construcción para el swarm |
| `ref/qvac_prueba/` | Script de prueba de QVAC, sus resultados y cómo recrear el entorno |
| `ref/retos/` | Documentos originales de los dos retos (prevención del riesgo y QVAC) |
| `data/raw/` | Sample de datos sintéticos del reto |
