# Territorio Previene: pantallas y respuesta al reto

Documento de apoyo al prototipo. Explica qué contiene cada pantalla y cómo el proyecto responde al enunciado «Hackatón Territorios Inteligentes — Reto Prevención del Riesgo en el Territorio» (Ley 1523 de 2012).

Los números de resultado salen del cálculo sobre el sample: limpieza en `lotes/sample/informe_calidad.json`, riesgo en `data/out/indicadores.json` y plan en `data/out/plan_por_grupo.json`, resumidos en el README. Si un dato no está calculado, se escribe «pendiente».

## La pregunta del reto

El enunciado pregunta: ¿cómo usar los datos de amenaza, inmuebles y hogares para que el equipo de prevención construya un plan por zona, que defina qué inmuebles intervenir, con qué medida (mitigar, reubicar, vigilar o comunicar) y en qué orden, antes del desastre?

La herramienta debe responder en pocos minutos dos cosas: qué zonas se atienden primero, con qué medida y por qué; y cuántos inmuebles críticos bajarían de nivel si se ejecuta el plan.

Territorio Previene responde así, en este orden:

1. Carga y limpia el sample (duplicados, coordenadas invertidas, vacíos y nombres de barrio inconsistentes).
2. Calcula un puntaje explicable por inmueble: amenaza, vulnerabilidad física y vulnerabilidad social. La IA local no calcula ni inventa puntajes.
3. Muestra el territorio en un mapa con polígonos, cauces e inmuebles por nivel.
4. Ordena un plan por zona y grupo, con medida, personas cubiertas y meta de reducción.
5. Separa la vista de funcionario de la vista ciudadana. La ciudadanía solo ve totales por zona.

Resultado del sample ya calculado: 915 inmuebles de entrada quedan en 910 limpios y 1.220 hogares. Hay 179 inmuebles críticos (1.104 personas: 229 menores de 5 años, 114 adultos mayores y 24 con discapacidad), 330 altos, 254 medios y 147 bajos. El plan tiene 53 grupos: 443 inmuebles a mitigar, 36 a reubicar (219 personas), 54 a vigilar y 377 a comunicar. La meta, según se ejecute la mitad o todo el efecto supuesto de las medidas, es que bajen de nivel crítico entre 122 y 160 inmuebles, y que salgan de riesgo crítico entre 735 y 1.003 personas.

El incendio de cobertura vegetal lleva factor de severidad 1,00. Material, estado y distancia a la vegetación no recogen lo destructivo de ese evento. Inundación y deslizamiento no llevan el factor. La nota está en el pie y en el chip del mapa.

## Qué contiene cada pantalla

El rediseño sigue las siete pantallas de Stitch para la Alcaldía de Barranquilla: cobalto `#0943B5`, logo local de la Alcaldía, barra «Gestión del Riesgo · Barranquilla» y las cuatro tareas del inicio. Las cifras de las pantallas las pone la API; no están escritas en el diseño.

### 1. Inicio — ¿Qué va a hacer hoy?

Archivo: `web/inicio.html`.

Es la puerta. Cuatro tarjetas eligen la tarea y guardan el perfil:

- Planear la prevención (analista, P1): tablero, mapa y plan.
- Cargar y revisar datos (gestor de datos, P2): calidad del lote.
- Resumen para decidir (quien decide, P3).
- Salir a campo (equipo de campo, P4): agenda.

Cada tarjeta muestra un pendiente que viene de la API (registros por revisar, meta de críticos que bajan, visitas). Abajo hay dos salidas: «Ver mi barrio» (consulta pública) y el recorrido de demostración de cinco pasos.

Cubre el requisito de dos roles (funcionario y consulta pública) y de una interfaz que un funcionario entiende sin capacitación larga.

### 2. Tablero ejecutivo

Archivo: `web/index.html`.

Primera pantalla de quien planea. Abre con la frase de decisión: qué zonas atender primero y cuántos de los inmuebles críticos concentran. Debajo están las personas en riesgo crítico, con menores de 5 años, adultos mayores y personas con discapacidad. La meta es el rango 122–160 inmuebles y 735–1.003 personas, y parte ese efecto entre los tres grupos vulnerables (de la mitad al completo). Los subgrupos pueden solaparse.

Cubre indicadores y metas, y el criterio de impacto en poblaciones vulnerables (25 %).

### 3. Mapa

Archivo: `web/mapa.html`.

Tres columnas. A la izquierda, filtros en tres bloques, como en el diseño: Dónde (localidad, barrio, zona), Qué (tipo de amenaza, nivel, medida) y A quién (hogares con menores, adultos mayores o discapacidad, y construcciones de 2026 sin visita). Al centro, el mapa con zonas de amenaza (polígonos y cauces) e inmuebles por nivel. A la derecha, la lista priorizada, ordenable por posición en el plan, por personas o por personas vulnerables.

Al abrir un inmueble se ve el puntaje desarmado: amenaza, vulnerabilidad física y vulnerabilidad social, y las variables que más suben el puntaje.

Cubre el mapa interactivo, la lista priorizada con filtros y la explicación por inmueble.

### 4. Plan de prevención por zona y grupo

Archivo: `web/plan.html`.

Tabla del plan: orden, zona y amenaza, medida (mitigar, reubicar, vigilar y controlar la ocupación, o comunicar), inmuebles y personas. La meta se cambia entre efecto completo y mitad, con barras antes y después, la frase de cuántos son reubicación y el desglose de menores, adultos mayores y personas con discapacidad. Esos supuestos están declarados; no son una caja negra. Se puede exportar CSV e imprimir.

Cubre el entregable 3 y el criterio de calidad del plan (15 %).

### 4.1 Simulador de inversión

Archivo: `web/simulador.html`. Solo funcionario.

Con un presupuesto recorre el orden del plan y dice qué grupos entran, cuáles no caben y cuáles siguen pendientes de levantamiento. El precio unitario sale de `data/raw/costos_referencia.csv`. El efecto lo calcula el mismo motor del plan. No cambia el factor de incendio. La ficha del escenario se imprime.

### 5. Alertas de lluvia

Archivo: `web/alertas.html`.

Bonus del enunciado. Si una zona supera el umbral de lluvia de su estación, el aviso va arriba. Se puede simular la alerta. El texto dice qué hacer según la amenaza y recuerda las líneas públicas de Barranquilla: 123 en emergencia, 119 en incendio, 195 si no hay emergencia en curso. Esas líneas son de la Alcaldía, no teléfonos de hogares.

### 6. Revisión y calidad de datos (P2)

Archivo: `web/calidad.html`.

Cuatro pasos: Cargar, Revisar, Aprobar, Qué cambió. Se arrastran CSV, Excel o GeoJSON, o se usa el sample. La barra muestra cuántas decisiones de cuarentena faltan. La corrección se escribe en la misma fila, sin ventanas emergentes. La sección Versiones lista los lotes publicados; volver a publicar uno anterior no está disponible.

En el sample el motor dejó 910 inmuebles limpios, 51 correcciones automáticas, 1 evento en cuarentena (`EVT-0133`) y 0 bloqueantes pendientes. El enunciado pide tratar duplicados, coordenadas invertidas, vacíos y barrios inconsistentes; eso es este paso.

Cubre el criterio de uso de datos y calidad técnica (25 %).

### 7. Agenda de campo — Mis visitas de hoy

Archivo: `web/campo.html`.

Pensada para el celular. Las visitas salen en el orden del plan. Hay filtros «Todas» y «Construcciones 2026 sin visita». Cada tarjeta dice el nivel, qué decir a la familia, abre la ficha, permite dictar la nota y marcar la visita. El dictado se transcribe en el equipo (Whisper); el audio no se guarda. La nota confirmada queda en el servidor y no cambia el puntaje. Si no hay micrófono, la nota se escribe a mano. La barra inferior tiene Visitas, Mapa, Alertas y Tarea.

Cubre el bonus de registro de visitas y la detección de construcciones nuevas del sample (el enunciado señala 41 construcciones de 2026 en zona de amenaza; el informe de calidad marca 39 sin visita vigente).

### 8. Resumen para decidir

Archivo: `web/resumen.html`.

Una sola lectura para quien va a decidir: personas en riesgo, efecto del plan (mitad y completo) con el desglose de población vulnerable, y los supuestos de la meta. No sustituye al plan; lo resume.

### 9. Mi barrio (consulta pública)

Archivo: `web/publico.html`.

Solo totales por zona. No muestra hogares, documentos, SISBÉN, tenencia ni teléfonos. Si la zona está sobre el umbral de lluvia, el aviso va primero, con el 123. Según el tipo de amenaza se listan las líneas oficiales (123, 119, 195, CRUE 379 3333, WhatsApp y correo de la Alcaldía). El pie recuerda: en emergencia, 123; si no hay emergencia, 195.

Cubre la regla de la Ley 1581 de 2012: vistas públicas agregadas y dos roles con accesos distintos (10 %).

### 10. Ficha familiar

Se abre desde la agenda o desde `GET /api/ficha/{id}`. Es una hoja para imprimir en A4: nivel de riesgo, qué hacer según la amenaza y a quién llamar en Barranquilla. No lleva SISBÉN, tenencia ni teléfonos del hogar. Las notificaciones dirigidas a un hogar solo usan registros con `acepta_notificaciones` verdadero; una alerta general por zona no tiene esa restricción, como pide el enunciado.

### 11. Recorrido de demostración

Cinco pasos para el pitch de 5 minutos: calidad (cargar), calidad (revisar), mapa, plan y vista ciudadana. Se abre desde el inicio con `?demo=1`. Se cierra con Escape.

## Cómo se cubre el alcance obligatorio

| Pedido del enunciado | Dónde queda resuelto |
| --- | --- |
| Cargar y limpiar el sample | Pantalla de calidad. 915 de entrada, 910 limpios. |
| Mapa con polígonos, cauces e inmuebles por nivel | Pantalla Mapa. |
| Puntaje 0–100 y nivel crítico, alto, medio o bajo, explicable | Modelo en `config/pesos.yaml`. El panel del inmueble muestra amenaza, vulnerabilidad física, vulnerabilidad social y las variables que más suben el puntaje. |
| Lista priorizada con filtros | Columna derecha del mapa y tabla del plan. |
| Explicación por inmueble | Panel del mapa y ficha. |
| Plan por zona: medida, cobertura, orden y regla | Pantalla Plan. 53 grupos. |
| Indicadores y meta de reducción | Tablero, resumen y plan. Meta 122–160 inmuebles y 735–1.003 personas. |
| Dos roles y vistas públicas agregadas | Selector «Ver como» y pantalla Mi barrio. |
| Prototipo con URL o instrucciones locales | Sitio publicado (solo lectura del sample) y, en local, `make api`. |

## Bonus que ya funcionan

El enunciado da hasta 5 puntos si al menos un bonus se ve en la demo. En el prototipo hay varios:

- Alertas por lluvia sobre el umbral y simulación de aviso.
- Ficha imprimible para la familia.
- Agenda de visitas en el celular. La nota se dicta, Whisper la transcribe en el equipo y queda en el servidor (`data/visitas/`), sin guardar el audio y sin cambiar el puntaje. Si no hay micrófono, se escribe a mano.
- Marca de construcciones de 2026 sin visita.
- Simulador de inversión (`/simulador.html`): con un presupuesto dice qué grupos entran. El precio sale de `data/raw/costos_referencia.csv`. Lo que no está medido queda «pendiente de levantamiento».
- Interfaz con el rediseño de la Alcaldía.

Queda fuera de alcance, y no se construyó: integración real con catastro, SISBÉN o sistemas de emergencias. La vista 3D usa el Copernicus DEM y una imagen Sentinel-2 solo como contexto; no alimenta el modelo de riesgo. Cómo se conectaría está en `docs/integracion.md` (entregable de máximo 3 páginas). El modelo y el plan detallados están en `docs/modelo.md` y `docs/plan.md`.

## Criterios del jurado

- Impacto (25 %). El orden sale de críticos y de personas vulnerables. La meta dice cuántos bajan de nivel si el plan se ejecuta.
- Datos y técnica (25 %). El sample trae errores a propósito (5 duplicados, coordenadas invertidas, barrios en mayúsculas, vacíos, construcciones de 2026). El informe de calidad los deja contados. Cada puntaje se explica. Los pesos viven en YAML, no escondidos en el código.
- Calidad del plan (15 %). Cada grupo tiene medida, orden y justificación. La meta es un rango calculado, no una cifra suelta.
- Viabilidad en una entidad pública (15 %). Corre en local con Python. La IA es QVAC en el equipo, sin llamadas a la nube. El sitio publicado es una foto del sample: se puede mostrar sin servidor. Cambiar datos se hace en local.
- Interoperabilidad (10 %). Zonas en GeoJSON, API REST documentada y el documento de integración.
- Privacidad (10 %). Ley 1581: minimización, roles, supresión cuando el grupo es menor de 5, y sin teléfonos de hogares en el JSON público. Las líneas 123, 119 y 195 son públicas de la Alcaldía.

## Límites que hay que decir en el pitch

- Todos los datos son sintéticos. No hay predios, hogares ni teléfonos reales. El Excel predial corrupto no se usa.
- El factor de incendio ya está aplicado, solo en esa amenaza, con valor 1,00.
- La publicación en la web no recalcula el modelo. Sirve para la demo. El flujo completo (cargar, aprobar, recalcular) es local.
- Ninguna cifra de este documento está puesta a mano en la interfaz: si la API no la trae, la pantalla dice que no está disponible.
