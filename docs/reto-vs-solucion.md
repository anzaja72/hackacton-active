# Reto frente a la solución

Comparación entre el enunciado «Hackatón Territorios Inteligentes — Reto Prevención del Riesgo en el Territorio» y lo que hace Territorio Previene. Las cifras de resultado salen del sample ya calculado (`lotes/sample/informe_calidad.json`, `data/out/indicadores.json`, `data/out/plan_por_grupo.json`). Si un dato no está calculado, se escribe «pendiente».

## La pregunta y la respuesta

El enunciado pregunta cómo usar amenaza, inmuebles y hogares para armar un plan por zona: qué intervenir, con qué medida (mitigar, reubicar, vigilar o comunicar) y en qué orden, antes del desastre. Pide que la herramienta responda en pocos minutos dos cosas: qué zonas se atienden primero y por qué, y cuántos inmuebles críticos bajarían de nivel si el plan se ejecuta.

La aplicación lo hace en este orden.

1. Limpia el sample en la pantalla de calidad.
2. Calcula un puntaje de 0 a 100 por inmueble. La fórmula vive en `config/pesos.yaml`. La IA local no calcula puntajes.
3. Muestra zonas, cauces e inmuebles en el mapa.
4. Ordena el plan por zona y grupo, con la medida y la meta de reducción.
5. Separa la vista de funcionario de la vista ciudadana.

Con el sample limpio hay 910 inmuebles y 1.220 hogares. El modelo, con el factor de severidad de incendio, marca 179 inmuebles críticos (1.104 personas: 229 menores de 5 años, 114 adultos mayores y 24 con discapacidad), 330 altos, 254 medios y 147 bajos. El plan tiene 53 grupos. La meta, si se ejecuta la mitad o todo el efecto supuesto de las medidas, es que bajen de nivel crítico entre 122 y 160 inmuebles y que salgan de riesgo crítico entre 735 y 1.003 personas.

## Alcance obligatorio

| Lo que pide el enunciado | Dónde está en la aplicación | Qué quedó del sample |
| --- | --- | --- |
| Cargar y limpiar el sample: duplicados, coordenadas invertidas, vacíos y barrios inconsistentes | `web/calidad.html`. Pasos Cargar, Revisar, Aprobar y Qué cambió. Se puede arrastrar el archivo o usar el sample. | 915 inmuebles de entrada, 910 limpios, 51 correcciones automáticas, 1 evento en cuarentena (`EVT-0133`) y 0 bloqueantes pendientes. El enunciado señala 5 duplicados, 3 coordenadas invertidas, 6 barrios en mayúsculas, 37 vacíos y 41 construcciones de 2026. |
| Mapa con polígonos de amenaza, cauces e inmuebles coloreados por nivel | `web/mapa.html`. Tres columnas: filtros, mapa y lista. El fondo es OpenStreetMap. | 14 zonas (7 inundación, 5 deslizamiento, 2 incendio) y 35 piezas en el GeoJSON (polígonos altos, medios y cauces). |
| Puntaje 0–100 y nivel crítico, alto, medio o bajo, con fórmula explicable | `src/modelo/` y `config/pesos.yaml`. Riesgo = 100 × raíz de (amenaza × vulnerabilidad). Vulnerabilidad = 0,55 física + 0,45 social. | Crítico desde 70, alto desde 55, medio desde 40, bajo por debajo de 40. |
| Lista priorizada con filtros por localidad, barrio, zona y tipo de amenaza | Columna derecha del mapa y tabla del plan. El mapa agrupa los filtros en Dónde, Qué y A quién. | El orden usa el puntaje y, en empate, el impacto sobre personas y grupos vulnerables. |
| Al abrir un inmueble, ver qué variables subieron el puntaje | Panel del mapa y ficha. Muestra amenaza, vulnerabilidad física, vulnerabilidad social y las tres variables que más suben el puntaje. | La explicación sale del modelo. La IA no la inventa. |
| Plan por zona: medida, inmuebles, personas, orden y la regla que justifica | `web/plan.html`, título «Plan de prevención por zona y grupo». Medidas: mitigar, reubicar, vigilar y controlar la ocupación, comunicar. | 53 grupos: 443 a mitigar, 36 a reubicar (219 personas), 54 a vigilar y 377 a comunicar. |
| Indicadores y meta de reducción, con menores, adultos mayores y discapacidad | Tablero (`web/index.html`) y resumen (`web/resumen.html`). | 179 críticos, 1.104 personas, meta 122–160 inmuebles y 735–1.003 personas. |
| Dos roles: funcionario y consulta pública. Lo público solo agregado | El selector «Ver como» y `web/publico.html`. | La vista ciudadana no muestra hogares, SISBÉN, tenencia ni teléfonos. Los grupos de menos de 5 se suprimen. |
| Prototipo con URL o instrucciones locales | Sitio publicado y, en local, `make api`. | https://boisterous-haupia-0a4c10.netlify.app muestra el sample en solo lectura. Cargar y recalcular se hace en local. |

## Entregables del enunciado

| Entregable | Dónde está |
| --- | --- |
| 1. Prototipo funcional | La web. En local: `make api` y abrir http://127.0.0.1:8000. Publicado: la URL de arriba. |
| 2. Modelo de clasificación | `docs/modelo.md`, pesos en `config/pesos.yaml`, resultados por inmueble en `data/out/`. |
| 3. Plan de prevención por zona | `docs/plan.md` y la pantalla Plan, con exportar CSV e imprimir. |
| 4. Documento de integración (máximo 3 páginas) | `docs/integracion.md`. Catastro, SISBÉN, POT, GeoJSON y API REST, sin integración real (el enunciado la deja fuera de alcance). |
| 5. Pitch de 5 minutos más 5 de preguntas | `docs/pitch.md` y el recorrido de demostración desde el inicio (`?demo=1`). |

## Bonus

El enunciado da hasta 5 puntos si al menos uno se ve en la demo.

| Bonus del enunciado | En la aplicación |
| --- | --- |
| Aviso cuando la lluvia supera el umbral de la zona | `web/alertas.html`. El aviso va arriba. Se puede simular. Las zonas de incendio no tienen umbral de lluvia: el texto dice que se llame al 119 o al 123 si hay humo o llamas. |
| Ficha para la familia, imprimible, con el nivel y qué hacer | `GET /api/ficha/{id}`, desde la agenda. Hoja A4. Sin SISBÉN, tenencia ni teléfono del hogar. Incluye las líneas públicas de Barranquilla según la amenaza. |
| Notificación solo a quien acepta avisos | Los mensajes a un hogar usan `acepta_notificaciones`. Una alerta general por zona no tiene esa restricción, como pide el enunciado. |
| Registro de visitas desde el celular | `web/campo.html`. Orden del plan, filtro de construcciones 2026 sin visita (39 en el informe de calidad), dictado con Whisper en el equipo y nota guardada en el servidor. El audio no se guarda. |
| Costeo y comparación mitigar frente a reubicar | `web/simulador.html`. Usa los costos de referencia del sample. Un grupo entra completo o no entra; si falta la cantidad, queda «pendiente de levantamiento». |
| Interfaz clara para funcionario y ciudadanía | Rediseño con el logo y el cobalto de la Alcaldía de Barranquilla. Inicio con cuatro tareas. |

Queda fuera, y no se construyó: integración real con sistemas institucionales. El enunciado permite mencionarlo; está en `docs/integracion.md`. La vista 3D muestra relieve Copernicus e imagen Sentinel-2 como contexto y no recalcula el riesgo.

## Criterios del jurado

| Criterio | Peso | Cómo lo cubre la aplicación |
| --- | --- | --- |
| Impacto en la prevención y en poblaciones vulnerables | 25 % | El orden sube a quien tiene más personas, y cada menor, adulto mayor o persona con discapacidad cuenta en el impacto. La meta dice cuántos salen de crítico. |
| Uso de datos y calidad técnica | 25 % | El sample trae errores a propósito y el informe los deja contados. Cada puntaje se desarma en amenaza, vulnerabilidad física y vulnerabilidad social. |
| Calidad del plan | 15 % | Cada grupo tiene medida, orden y regla. La meta es un rango (mitad del efecto o efecto completo), no una cifra suelta. |
| Viabilidad en una entidad pública | 15 % | Corre en local con Python. La IA es QVAC en el equipo, sin llamadas a la nube. El sitio publicado sirve para mostrar el sample sin servidor. |
| Interoperabilidad | 10 % | Zonas en GeoJSON y API REST. El documento de integración explica catastro, SISBÉN y POT. |
| Privacidad, Ley 1581 de 2012 | 10 % | Dos roles, vistas públicas agregadas, supresión si el grupo es menor de 5, y sin teléfonos de hogares en el JSON público. Las líneas 123, 119 y 195 son de la Alcaldía, no de las familias. |
| Bonus | +5 | Alertas, ficha, agenda, construcciones 2026 y la interfaz. |

## Pantallas, una por una

| Pantalla | Qué contiene | Qué parte del reto cierra |
| --- | --- | --- |
| Inicio | Cuatro tareas: planear, cargar datos, resumir para decidir, salir a campo. Cada tarjeta muestra un pendiente de la API. | Elige el rol de trabajo sin mezclar tareas. |
| Tablero | Frase de decisión (qué zonas primero), 179 críticos, 1.104 personas, vulnerables y la meta. Minimapa de las 14 zonas. | Indicadores y la pregunta «¿qué atiendo primero?». |
| Mapa | Filtros Dónde / Qué / A quién, calles, polígonos, cauces, puntos por nivel y lista. | Mapa, filtros, lista y explicación del inmueble. |
| Plan | Tabla por grupo, supuesto de efecto y meta. | Entregable del plan. |
| Alertas | Zonas sobre el umbral de lluvia y simulación. | Bonus de alerta temprana. |
| Calidad de datos | Carga, revisión, aprobación, versiones del lote. | Limpieza obligatoria. |
| Agenda de campo | Visitas de hoy, ficha, dictado de la nota y marca de visita. | Bonus de campo, QVAC y construcciones nuevas. |
| Simulador | Presupuesto, grupos que entran y personas que saldrían de crítico. | Bonus de costeo y calidad del plan. |
| Resumen para decidir | Personas en riesgo y efecto del plan en una sola lectura. | Apoyo a quien decide. |
| Mi barrio | Totales por zona y líneas 123, 119 y 195 según la amenaza. | Consulta pública y Ley 1581. |
| Ficha familiar | Nivel, qué hacer y a quién llamar. Imprimible. | Bonus de ficha. |

## Nota específica: factor de severidad de incendio

Ángel decidió aplicarlo el 2026-12-09, solo a incendio de cobertura vegetal.

El incendio es un evento distinto. Material, estado y distancia a la vegetación no le dan el peso que tienen la cercanía al cauce o la pendiente en las otras amenazas, y eso dejaba una disparidad: 2 inmuebles críticos de incendio frente a 111 de inundación y 40 de deslizamiento. Los eventos históricos van al revés: 24,44 viviendas destruidas por cada 100 inmuebles en incendio, frente a 7,94 en deslizamiento y 6,88 en inundación.

El factor es 1,00, el valor del análisis al normalizar esas tasas al tipo más severo. Entra así: la amenaza ajustada es 1 − (1 − amenaza) × (1 − 1,00), o sea el máximo de la escala. Lo que distingue una vivienda de incendio de otra es su vulnerabilidad. La franja cortafuego del plan resta después un escalón de 0,30, para que la obra siga bajando el puntaje. Inundación y deslizamiento no llevan este factor.

Con eso hay 28 inmuebles críticos de incendio. El chip de la interfaz dice «Incendio: factor de severidad 1,00».

## Límites para decir en el pitch

- Los datos son sintéticos. No hay predios, hogares ni teléfonos reales. El Excel predial corrupto no se usa.
- El factor de incendio ya está aplicado, solo en esa amenaza, con la nota del apartado anterior.
- El sitio publicado no recalcula. Muestra el sample. Cargar un lote nuevo y aprobarlo es en local.
- El mapa de calles depende de OpenStreetMap. Si no hay red, se ven las zonas y los cauces sobre fondo gris.
