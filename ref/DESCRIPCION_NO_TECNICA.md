# Territorio Previene

*Una herramienta para que la alcaldía sepa qué casas proteger primero antes de que llegue la emergencia.*

## El problema

Cada temporada de lluvias, en Barranquilla y en muchas ciudades, hay familias que viven a pocos metros de un río o en una ladera inestable. En temporada seca, otras viven junto a lotes con vegetación que puede incendiarse. La oficina de gestión del riesgo sabe que existen, pero la información está repartida en archivos distintos: fichas de visita, bases de predios, reportes de emergencias y mapas. Con los datos así, es difícil responder rápido lo que de verdad importa: **¿dónde intervenimos primero, con qué medida y por qué?**

## Qué es Territorio Previene

Una aplicación que junta toda esa información en un solo lugar y la convierte en un plan de prevención. Funciona en cuatro pasos:

1. **Reúne y revisa los datos.** El funcionario sube sus archivos y la aplicación detecta los errores comunes: registros repetidos, direcciones mal ubicadas, nombres de barrio escritos de varias formas, datos vacíos. Corrige sola lo que es seguro y le pregunta al funcionario lo dudoso. No borra nada y deja registro de cada cambio.
2. **Calcula el riesgo de cada vivienda, y dice por qué.** Cada casa recibe un puntaje de 0 a 100 y un nivel (crítico, alto, medio o bajo). El puntaje tiene en cuenta qué tan expuesto está el lugar, qué tan frágil es la construcción y quiénes viven ahí, con especial atención a niños pequeños, adultos mayores y personas con discapacidad. La aplicación siempre muestra las razones en palabras sencillas, por ejemplo: «Está a 12 metros del río, la estructura está en mal estado y viven 12 personas».
3. **Propone un plan por zona.** Para cada grupo de viviendas recomienda una de cuatro medidas:
   - **mitigar:** hacer obras para reducir el riesgo;
   - **reubicar:** solo cuando el riesgo no se puede reducir;
   - **vigilar:** por ejemplo, construcciones nuevas que nadie ha visitado;
   - **comunicar a las familias.**

   También dice en qué orden atender las zonas y cuánto bajaría el riesgo si se ejecuta el plan.
4. **Informa a cada quien lo que necesita.** El equipo de la alcaldía ve el detalle. La ciudadanía ve un resumen por barrio, sin datos personales. Cada familia puede recibir una ficha impresa con su nivel de riesgo y qué hacer antes, durante y después de una emergencia.

## Qué puede hacer cada persona

- **La coordinadora de prevención** abre la aplicación y ve de inmediato qué zonas atender primero y cuántas personas salen de riesgo con el plan. También puede escribir una pregunta, como «¿Qué hago primero en las zonas de inundación?», y recibir la respuesta con las cifras y un enlace al mapa o al plan que la respalda.
- **El funcionario de campo** ve en el celular la lista de visitas pendientes, en orden de prioridad y con el motivo de cada una.
- **Un vecino o vecina** busca su barrio y ve si está en zona de amenaza, si hay alerta de lluvia y qué recomendaciones seguir.
- **Una familia** recibe en papel la explicación del riesgo de su casa, sin tecnicismos.

## Una inteligencia artificial que no sale de la alcaldía

La aplicación incluye un asistente con inteligencia artificial que funciona **dentro del propio computador de la entidad**, sin enviar información a internet ni a empresas externas. Esto importa por tres razones:

- **Privacidad:** los datos de las familias nunca salen de la alcaldía.
- **Costo:** no hay que pagar suscripciones ni cobros por uso.
- **Confianza:** la IA no decide nada ni calcula el riesgo. Solo explica, en palabras sencillas, las cifras que ya calculó la herramienta. Si escribe un número que no está en los datos, su respuesta se descarta.

La misma IA ayuda a revisar los datos: si alguien escribe «Esperansa Alta», sugiere «La Esperanza», pero es el funcionario quien decide.

## Qué se logra (con los datos de ejemplo del reto)

Con los datos de prueba del reto (910 viviendas inventadas, donde viven 4.560 personas):

- La herramienta identifica **153 viviendas en riesgo crítico**, donde viven 940 personas, entre ellas 193 niños menores de 5 años.
- El plan propone empezar por tres zonas de inundación y estima que, si se ejecuta, **entre 109 y 136 de esas 153 viviendas bajarían de nivel de riesgo**.
- La reubicación se propone solo en 36 casos, donde el riesgo no se puede reducir con obras.
- También encuentra **39 construcciones nuevas en zonas de amenaza sin visita técnica vigente**, para revisarlas antes de que crezcan.

*Todas estas cifras salen de datos sintéticos entregados por los organizadores. No describen barrios ni familias reales.*

## Qué no hace

- No reemplaza el criterio del equipo técnico: propone y explica, y las personas deciden.
- No envía mensajes reales en esta versión: las alertas a las familias se simulan.
- No usa datos personales reales ni servicios en la nube.

## Por qué la alcaldía podría usarla mañana

- Funciona en un computador común de la oficina, sin licencias pagas.
- Un funcionario puede cargar y revisar datos nuevos sin depender de un programador.
- Se puede conectar con los sistemas que la alcaldía ya tiene, como catastro, SISBÉN o atención de emergencias.
- Crece a todo el territorio y a otras amenazas sin empezar de cero.
