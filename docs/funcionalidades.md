# Territorio Previene — qué hace cada pantalla y qué puntúa

Guía para explicar la demo. El lenguaje y los colores son los de la interfaz: fondo `#FAF8FF`, marca `#0943B5`, texto `#142334`, Public Sans. Los niveles de riesgo se dicen con palabra y con forma (▲ crítico, ◆ alto, ● medio, ○ bajo), no solo con color.

Los datos del recorrido son el lote sintético `sample`. Ninguna cifra de esta guía está inventada: salen de `data/out/` o de la pantalla.

Video del mismo recorrido, con subtítulos y música: `video/recorrido/out/recorrido.mp4`.

Demo local: `make api` y entrar en `http://127.0.0.1:8000` con `funcionario.demo` / `Previene-2026`.

---

## Cómo abrirlo en cinco minutos

| Minuto | Dónde | Frase | Criterio |
|---|---|---|---|
| 0:00 | Tablero | «179 críticos, 1.104 personas, y la meta es un rango.» | Impacto 25 % |
| 1:00 | Plan | «53 grupos, en orden de impacto, con la regla a la vista.» | Plan 15 % |
| 2:00 | Simulador | «Con este presupuesto entra esto; lo que falta medir queda pendiente.» | Plan + bonus de costeo |
| 3:00 | Datos | «Primero se limpia. El puntaje se explica con tres variables.» | Calidad técnica 25 % |
| 3:40 | Vista pública | «La ciudadanía ve el barrio, no el hogar.» | Privacidad 10 % |
| 4:10 | Campo | «La nota se dicta aquí. Cero envíos a internet.» | QVAC 25 % + bonus de visitas |
| 4:40 | Alertas | «La lluvia se compara con el umbral de la zona.» | Bonus |

---

## 1. Tablero — dónde actuar primero

**Qué es.** La pantalla de inicio del funcionario (`/index.html`). Resume el lote y el orden del plan.

**Qué se ve.** 179 inmuebles en riesgo crítico, de 910 analizados. 1.104 personas en esos inmuebles: 229 menores de 5 años, 114 adultos mayores y 24 personas con discapacidad. Las zonas ZI-01, ZI-05 y ZI-04 concentran 57 de esos 179. Abajo, el reparto por nivel: 179 crítico, 330 alto, 254 medio, 147 bajo.

**Ventaja.** La prioridad no es «el puntaje más alto», es el grupo que más impacto tiene. La meta del plan no es un solo número: si se ejecuta, bajan de nivel entre 122 y 160 inmuebles críticos y salen de riesgo crítico entre 735 y 1.003 personas. En la misma tarjeta, el tablero parte ese efecto entre menores de 5 años, adultos mayores y personas con discapacidad (de la mitad del efecto al efecto completo). Los subgrupos pueden solaparse: una persona puede contarse en más de uno. Son proyecciones del motor del plan, no una cifra que arme la interfaz.

**Qué suma.** Impacto en la prevención y en la población vulnerable (25 %, y desempate). El pie de página deja escrito el factor de incendio: decisión del 9 de diciembre de 2026, valor 1,0, solo para incendio de cobertura vegetal.

## 2. Plan por zona — la medida y la regla

**Qué es.** `/plan.html`. Los 53 grupos del plan, en el orden técnico.

**Qué se ve.** Por grupo: zona, amenaza, medida (mitigar, reubicar, vigilar o comunicar), inmuebles, personas y la regla (R1 a R5) que justifica la medida. Reubicar son 36 inmuebles y 219 personas. Mitigar son 443 inmuebles. Arriba, el efecto se cambia entre **Completo** y **Mitad**: barras de inmuebles por nivel antes y después, cuántos de los que salen de crítico son reubicación, y el desglose de menores de 5 años, adultos mayores y personas con discapacidad en ese escenario. El rango 122–160 y 735–1.003 queda escrito al lado.

**Ventaja.** Quien presenta puede abrir un grupo y decir por qué esa medida y no otra. Reubicar no se elige para «bajar más el puntaje»: sale de la regla R2. El mismo desglose de población vulnerable está en el resumen para decidir (`/resumen.html`).

**Qué suma.** Calidad del plan de prevención (15 %).

## 3. Simulador de inversión — el presupuesto

**Qué es.** `/simulador.html`. Pregunta: con este presupuesto, ¿qué grupos caben y cuántas personas saldrían de riesgo crítico?

**Qué se ve.** El costo unitario sale de `data/raw/costos_referencia.csv`. La cantidad sale del lote (inmuebles, estado, visitas) o de lo que alguien mida en terreno. Si la cantidad no está, el grupo queda **pendiente de levantamiento** y no entra. Un grupo entra completo o no entra. El efecto lo calcula el mismo motor del plan; cada inmueble cuenta una sola vez.

Con $ 2.000.000.000 entran 16 grupos ($ 1.908.900.000), 9 no caben, 14 siguen pendientes de levantamiento y 14 no tienen costo de referencia (la comunicación a las familias). Esos 16 cubren 68 inmuebles y 331 personas. Con el efecto calculado salen de riesgo crítico 14 inmuebles y 82 personas.

**Ventaja.** El jurado cambia el presupuesto y ve qué entra y qué se queda por fuera, con el costo trazado al archivo de referencia. La ficha del escenario se imprime. El factor de incendio se muestra como decisión documentada (valor 1,0, solo incendio de cobertura vegetal, 9 de diciembre de 2026) y el simulador no lo cambia. El costo de reubicar cuenta una solución de vivienda por inmueble.

**Qué suma.** Calidad del plan (15 %), viabilidad y el bonus de costeo (mitigar frente a reubicar).

## 4. Datos y calidad — antes de calcular

**Qué es.** `/calidad.html`. Cargar, revisar, aprobar y ver qué cambió.

**Qué se ve.** 915 inmuebles de entrada, 910 limpios, 51 correcciones automáticas, 138 marcas, 1 registro en cuarentena y 0 errores bloqueantes. 39 construcciones de 2026 sin visita vigente. Para un valor raro, la pantalla puede sugerir una corrección con similitud de texto y embeddings locales. La persona decide: Aplicar, Otra o Excluir. Nada se aplica solo.

**Ventaja.** El puntaje de un inmueble se puede abrir y leer: las tres variables que más lo suben, con los puntos de cada una. No hay una caja negra.

**Qué suma.** Uso de datos y calidad técnica (25 %, el otro desempate).

## 5. Mapa, ficha y terreno

**Mapa** (`/mapa.html`). Los inmuebles del lote sobre las zonas, para el funcionario con sesión. Sirve para bajar de la zona al predio.

**Ficha familiar.** Desde la agenda de campo se imprime una hoja para la visita, sin los datos que no deben salir de la oficina.

**Terreno 3D** (`/terreno3d.html`). Relieve del Copernicus DEM GLO-30 e imagen Sentinel-2 del mismo recuadro, solo como contexto visual. No entra al modelo: no recalcula el riesgo ni cambia un puntaje. La ortofoto del IGAC no está en el equipo.

**Qué suma.** Interfaz (bonus) y, en QVAC, diseño y experiencia (15 %).

## 6. Vista pública — el barrio, no el hogar

**Qué es.** `/publico.html`. No pide clave.

**Qué se ve.** Agregados por barrio y por zona, y la alerta de lluvia escrita para quien vive ahí. Un conteo menor de 5 se muestra como «menos de 5». No hay código de inmueble, dirección, teléfono, SISBÉN ni hogar.

**Qué no sale de la oficina.** Los puntos de inmuebles, sus fichas y los datos de hogares se sirven solo por la API local, con sesión de funcionario. El paquete estático (`web/estatico/`, el que iría a un sitio sin servidor) es una lista cerrada de agregados: no incluye un recurso por inmueble. El sitio que ya está publicado sigue con el paquete anterior hasta que se vuelva a publicar.

**Ventaja.** Se puede enseñar el contraste en vivo: la misma pregunta de «quién vive en este inmueble» al funcionario trae la ficha; a la ciudadanía, la cifra del barrio. El acceso de funcionario es usuario y clave (`funcionario.demo` / `Previene-2026` en la demo), no un token fijo en el navegador.

**Qué suma.** Privacidad y protección de datos (10 %). En el reto QVAC, también problema e impacto (25 %): es la puerta hacia el portal de la Alcaldía y la Línea 123, que la propia pantalla recuerda.

## 7. Alertas de lluvia

**Qué es.** `/alertas.html`. Lluvia por hora de cada estación, comparada con el umbral de las zonas de inundación y de deslizamiento.

**Qué se ve.** Las horas que superan el umbral quedan marcadas. Las zonas de incendio de cobertura vegetal no usan ese umbral: se alertan por temporada seca. En septiembre de 2026 superaron el umbral ZI-06, ZI-01, ZI-04 y ZI-05.

**Qué suma.** Bonus de alerta por lluvia. Las notificaciones de prueba solo consideran hogares que aceptan recibirlas.

## 8. Agenda de campo y dictado

**Qué es.** `/campo.html`, pensada para el celular. Las visitas salen en el orden del plan. El filtro «2026 sin visita» deja las 39 construcciones nuevas.

**Qué se hace.** En cada tarjeta: cómo llegar, ficha familiar, **Dictar nota de visita** y marcar visitada. El audio se transcribe en el equipo con Whisper en español y vuelve como borrador. La persona lo corrige y confirma. El audio no se guarda. La nota queda en el servidor, ligada al inmueble y al lote, sin cambiar el puntaje: queda pendiente de revisión técnica.

Si no hay micrófono (por ejemplo, el teléfono por HTTP en la red local), la nota se escribe a mano y se guarda igual.

**Ventaja.** `make ensayo-sin-conexion` recorre dictar, guardar y preguntar con la salida a internet cortada. No apaga el wifi: aísla el proceso.

**Qué suma.** Implementación de QVAC (25 %) y el bonus de registro de visitas desde el celular.

## 9. Pregúntele al plan

**Qué es.** El panel del funcionario. Ocho intenciones: prioridades, meta del plan, por qué un inmueble, resumen de zona, población vulnerable, construcciones sin visita, lluvia y calidad del lote.

**Cómo responde.** El enrutador elige la intención. Los hechos salen del lote ya calculado. Qwen3 4B solo redacta. El verificador exige que cada cifra y cada código estén en esos hechos, y que el orden de prioridad no se altere. Si no pasa, hay un segundo intento; si tampoco, sale la plantilla. La meta del plan (122–160 y 735–1.003) siempre sale de la plantilla, para no perder el extremo bajo del rango.

Cada respuesta muestra de dónde salió: QVAC en este equipo, plantilla prevista o plantilla de respaldo, y el motivo si hubo respaldo. El límite de la solicitud es 20 segundos en total, con un reintento. El indicador dice el modelo, el equipo y «0 envíos a internet». En este Mac la evaluación de las 13 preguntas de referencia da 13 de 13. El panel solo atiende al funcionario; la ciudadanía no llama al modelo.

**Qué no hace.** No calcula puntajes, niveles ni medidas. El experimento de ajuste fino (Qwen3 1.7B con LoRA) está medido y **apagado**: gana en la prueba automática y escribe peor en las preguntas reales. El detalle está en `docs/ajuste_fino.md`.

**Qué suma.** QVAC 25 %, creatividad (el verificador) y presentación (se puede mostrar el origen de cada respuesta).

## 10. Lo que conviene decir si preguntan

| Pregunta | Respuesta corta |
|---|---|
| ¿De dónde salen los números? | Del lote sintético, después de limpiar y de correr el modelo. Si un dato no está, la pantalla dice «pendiente». |
| ¿La IA inventa? | No publica una cifra que no esté en los hechos. Si falla, queda la plantilla. |
| ¿Funciona sin internet? | Sí, con los modelos ya descargados. El ensayo de la visita lo comprueba. |
| ¿Y el incendio? | Solo cobertura vegetal, factor 1,0, decidido el 9 de diciembre de 2026. Inundación y deslizamiento no lo llevan. |
| ¿Se puede contratar con estos costos? | No. Son costos de referencia del sample, para comparar escenarios. |

## Cómo regenerar el video

```bash
cd video/recorrido
npm install
npm run voces     # voz local de macOS (Paulina) y música original
npm run render    # video/recorrido/out/recorrido.mp4
```
