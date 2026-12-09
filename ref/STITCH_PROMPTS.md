# Prompts para el MCP de Stitch — Territorio Previene

Uso: en cada pantalla se pega **§0 Estilo** + el prompt de la pantalla. Desde la segunda pantalla se agrega: «Usa exactamente el mismo sistema visual que la pantalla "Tablero de decisión"». Cada edición pide un solo cambio.
Datos: todo es del sample sintético (`ref/resultados_preliminares/`). No se pegan filas de hogares ni teléfonos reales. Los números son de ejemplo para la maqueta; en el código salen de la API.

---

## §0 Estilo (va en todos los prompts)

```
Aplicación web institucional en español de Colombia para el equipo de prevención del riesgo de una alcaldía. Tono sobrio, claro y confiable, para funcionarios públicos que no son técnicos. Tema claro. Fondo #F7F8FA, tarjetas blancas con borde #E5E7EB y radio de 8 px, sin sombras fuertes. Color de marca y botones primarios #0F4C81. Tipografía Public Sans; números tabulares; los indicadores grandes en 40 px negrita. Formato numérico es-CO (1.220; 55,6).
Niveles de riesgo, siempre con etiqueta de texto y forma además del color: Crítico #B42318 con triángulo, Alto #E86A12 con rombo, Medio #F4C430 con círculo, Bajo #5B7A99 con círculo vacío.
Medidas del plan como chips con borde de color y fondo blanco: Mitigar #1D4ED8, Reubicar #6D28D9, Vigilar #B45309, Comunicar #047857.
Tipos de amenaza con íconos Material Symbols y polígonos en el mapa (alta: relleno fuerte con borde continuo; media: relleno claro con borde punteado): inundación (water) azul #1E5AA8 / #6FA8DC, deslizamiento (landslide) café #7B4B2A / #C49A6C, incendio (local_fire_department) morado #8E24AA / #CE93D8. Cauces en azul #0284C7. El mapa tiene un control segmentado «Amenaza | Riesgo» arriba a la derecha.
Íconos de población: child_care (menores de 5), elderly (adultos mayores), accessible (discapacidad).
Sin fotos, sin ilustraciones decorativas, sin logos reales de entidades. Trato de «usted». Accesible: contraste AA.
```

---

## P0 — Tablero de decisión (escritorio)

```
Pantalla de escritorio "Tablero de decisión" de la app "Territorio Previene".
Barra superior: nombre de la app a la izquierda; pestañas Tablero (activa), Mapa, Plan, Alertas, Datos; a la derecha un selector "Ver como: Funcionario" y un sello verde "Datos aprobados · lote sample v1".
Debajo, una frase destacada en 20 px: "Atienda primero ZI-01, ZI-05 y ZI-04 (inundación): concentran 57 de los 153 inmuebles críticos."
Fila de 4 indicadores en tarjetas: "153 inmuebles críticos de 910" con etiqueta Crítico; "940 personas en riesgo crítico"; "En riesgo crítico: 193 menores de 5 · 100 adultos mayores · 18 personas con discapacidad" con íconos; "Meta del plan: 109–136 de 153 críticos bajan de nivel · 641–849 personas salen de crítico".
Sección de dos columnas. Izquierda: "Zonas a atender primero", lista numerada de 5 tarjetas con zona, ícono de amenaza, chip de medida, inmuebles, personas, menores de 5 y un enlace "Ver plan →":
1 ZI-01 Inundación · Mitigar · 50 inmuebles · 290 personas · 72 menores de 5
2 ZI-05 Inundación · Mitigar · 46 · 288 · 56
3 ZI-04 Inundación · Mitigar · 44 · 241 · 47
4 ZD-04 Deslizamiento · Mitigar · 39 · 204 · 48
5 ZD-01 Deslizamiento · Mitigar · 30 · 173 · 31
Derecha: un recuadro gris de mapa con el texto "Mapa de 14 zonas" (se reemplaza por Leaflet).
Abajo: barra horizontal apilada "Inmuebles por nivel" con Crítico 153, Alto 317, Medio 259, Bajo 181, y una fila de pendientes: "39 construcciones nuevas sin visita vigente", "992 hogares aceptan notificaciones", "1 dato por revisar".
```
Variantes: pedir 3. Elegir la que deje ver la zona prioritaria y la meta sin desplazarse a 1440 × 900.

---

## P1 — Mapa y lista priorizada (escritorio)

```
Pantalla de escritorio "Mapa" con la misma barra superior (pestaña Mapa activa). Tres columnas.
Izquierda (260 px): filtros con selectores Localidad, Barrio, Zona, Tipo de amenaza y Nivel; casillas "Solo con menores de 5, adultos mayores o discapacidad" y "Solo construcciones nuevas"; chips de filtros activos que se pueden quitar; botón "Quitar filtros".
Centro: recuadro grande de mapa (se reemplaza por Leaflet) con una leyenda fija abajo a la izquierda en dos bloques: "Amenaza del sitio" (polígonos tenues: inundación azul, deslizamiento ocre, incendio magenta; alta con borde continuo, media punteado; cauce como línea azul) y "Riesgo del inmueble" (puntos Crítico, Alto, Medio, Bajo con sus formas).
Derecha (380 px): "Lista priorizada · 910 inmuebles", ordenable por puntaje o impacto. Cada fila: posición, puntaje con barra pequeña, etiqueta de nivel, barrio y zona, chip de medida e íconos de población vulnerable. Ejemplos:
1 · 88,8 Crítico · Las Palmas · ZD-05 Deslizamiento · Reubicar
2 · 88,7 Crítico · Las Garzas · ZI-07 Inundación · Mitigar · 3 menores de 5 · 3 adultos mayores
3 · 88,1 Crítico · El Mirador · ZD-04 Deslizamiento · Reubicar
```

---

## P2 — Ficha del inmueble (panel lateral sobre P1)

```
Sobre la pantalla Mapa, un panel lateral derecho de 440 px con botón cerrar. Encabezado "INM-00473 · Las Garzas · ZI-07 Inundación".
Indicador circular grande "88,7" con etiqueta Crítico y el texto "Posición 2 de 910".
Sección "Por qué tiene este puntaje" con 3 razones numeradas, cada una con una barra horizontal proporcional y los puntos a la derecha:
1. "Está a 12 m del río, en zona de amenaza alta" +33
2. "La estructura está en mal estado" +8
3. "Viven 12 personas" +7
Tres barras pequeñas: Amenaza 0,99 · Vulnerabilidad física 0,80 · Vulnerabilidad social 0,79.
Sección "Quiénes viven aquí": 2 hogares · 12 personas · 3 menores de 5 · 3 adultos mayores · 0 con discapacidad (con íconos). "Contacto preferido: WhatsApp · 3XX***XXXX (enmascarado)".
Sección "Medida recomendada": chip Mitigar; "Obra de control del cauce y mejoramiento de vivienda"; "Con el plan: 88,7 → 67,3 (Alto)" con una flecha; enlace pequeño "Ver regla técnica".
Etiqueta de aviso ámbar: "Sin visita técnica vigente".
Botones al pie: primario "Generar ficha familiar", secundario "Agregar a visitas".
```

---

## P3 — Plan de prevención por zona (escritorio)

```
Pantalla de escritorio "Plan de prevención" (pestaña Plan activa).
Encabezado: "Si se ejecuta el plan, entre 109 y 136 de los 153 inmuebles críticos bajan de nivel, y entre 641 y 849 personas salen de riesgo crítico." Control segmentado "Efecto: Completo | Mitad". A la derecha, un gráfico de barras apiladas por nivel "Antes" y "Después".
Cuatro tarjetas por medida con borde del color de la medida: Mitigar 404 inmuebles · Reubicar 36 inmuebles, 219 personas, con la nota "Última opción: solo riesgo no mitigable" · Vigilar y controlar la ocupación 54 · Comunicar 416. Cada una con su regla en una línea.
Tabla "Orden de intervención" con columnas: Orden, Zona, Amenaza, Medida (chip), Inmuebles, Personas, Menores de 5, Adultos mayores, Discapacidad, Críticos, Justificación, acción "Ver en el mapa". Filas que se expanden. Ejemplos:
1 ZI-01 Inundación Mitigar 50 290 72 27 5 18 "Críticos y altos mitigables: obra en el cauce + mejoramiento"
2 ZI-05 Inundación Mitigar 46 288 56 27 2 7
3 ZI-04 Inundación Mitigar 44 241 47 20 10 13
12 ZI-01 Inundación Reubicar 7 51 9 5 0 7 "Crítico y no mitigable: a 30 m o menos del cauce con 2 o más emergencias"
Botones arriba a la derecha: "Exportar CSV" y "Versión para imprimir".
```

---

## P5 — Calidad de datos (escritorio)

```
Pantalla de escritorio "Datos" (pestaña Datos activa). Indicador de pasos arriba: 1 Cargar, 2 Revisar (activo), 3 Aprobar, 4 Qué cambió.
Tarjeta del lote: "Lote sample · 5 archivos · 915 inmuebles recibidos → 910 limpios · cargado hoy".
Tres tarjetas grandes:
- Verde con check: "Corregido automáticamente: 51" con la lista: 5 duplicados eliminados (se conserva uno), 3 coordenadas invertidas, 6 nombres de barrio normalizados, 37 datos vacíos completados con el peor caso y marcados como inciertos. Enlace "Ver cambios".
- Ámbar con bandera: "Marcado para tener en cuenta: 138" con la lista: 39 construcciones de 2026 sin visita vigente, 27 visitas anteriores a la construcción, 19 inmuebles en dos zonas, 23 inmuebles sin hogares, 23 eventos fuera de su zona, 7 niveles que no coinciden con el mapa. Enlace "Ver".
- Roja con mano: "Necesita su decisión: 1". Fila: "EVT-0133 · evento con fecha futura (13 dic 2026)" con botones "Aprobar tal cual", "Corregir", "Excluir".
Al pie: botón primario "Aprobar y recalcular" desactivado, con el texto "Resuelva 1 decisión pendiente para aprobar". Enlace "Detalle técnico y bitácora" y "Descargar informe (CSV / JSON)".
Nota pequeña: "Nada se borra: el archivo original se guarda sin cambios."
```
Edición para las sugerencias con IA local (opción 2 de QVAC; se muestra con el archivo sucio): «Agrega en la tarjeta roja una fila "Barrio "Esperansa Alta" no está en el catálogo" con la sugerencia "¿Quiso decir "La Esperanza"? 0,91" y los botones "Aplicar", "Otra" y "Excluir", y una etiqueta pequeña gris "Sugerencia de IA local · usted decide"».
Pantalla extra del paso 4 (edición de la misma pantalla): «Qué cambió: versión 1 → versión 2 · Críticos 153 → 153 · Personas en crítico 940 → 940 · Inmuebles que cambiaron de nivel: 0 · [Ver lista]».

---

## C1 — Mi barrio (público, celular)

```
Pantalla de celular (390 px) pública "¿Cómo está mi barrio?" de Territorio Previene. Sin menú de funcionario; arriba a la derecha un enlace pequeño "Acceso funcionarios".
Buscador grande "Buscar barrio". Resultado: tarjeta "Las Garzas · Localidad Norte", "Amenazas: Inundación por desbordamiento e Incendio de cobertura vegetal" con íconos, "Nivel predominante" con etiqueta de nivel, y un aviso verde "Sin alerta de lluvia activa".
Sección "Qué hacer" con tres pestañas Antes, Durante y Después, y tarjetas cortas por amenaza (por ejemplo: "Tenga lista una maleta con documentos y medicamentos", "Si el río sube, vaya al punto de encuentro de su barrio").
Mapa pequeño con solo polígonos de zonas coloreados (sin puntos de viviendas).
Tabla "Inmuebles por nivel en su zona" donde los valores pequeños se muestran como "menos de 5".
Letra mínima de 16 px, botones de 44 px de alto.
```

---

## M1 — Agenda de visitas (celular, funcionario de campo)

```
Pantalla de celular (390 px) "Visitas pendientes" para un funcionario de campo. Encabezado con contador "54 visitas · Localidad Suroccidente" y un filtro de localidad.
Lista de tarjetas en orden de prioridad. Cada tarjeta: número de orden, barrio, dirección aproximada, motivo en una línea con ícono ("Construcción de 2026 sin visita técnica" o "Amenaza alta sin visita vigente"), etiqueta de nivel y dos botones: "Cómo llegar" y "Ver ficha".
Barra inferior con dos pestañas: Visitas y Mapa.
```

---

## C2 — Ficha familiar imprimible (A4)

```
Documento A4 vertical para imprimir, en blanco y negro legible. Título "Ficha de riesgo de su vivienda". Encabezado genérico "Oficina de Gestión del Riesgo — Municipio" sin logos.
Datos: barrio Las Garzas, zona ZI-07, amenaza Inundación por desbordamiento. Sin nombres, documentos ni teléfonos.
Recuadro grande: "Nivel de riesgo: CRÍTICO" con triángulo y el texto "88,7 de 100".
"Por qué": 3 frases ("Su vivienda está a 12 m del río, en zona de amenaza alta", "La estructura está en mal estado", "En la vivienda viven niños menores de 5 años y adultos mayores").
Tres columnas "Antes", "Durante" y "Después" con 3 o 4 acciones cada una.
Recuadro "En caso de emergencia: llame a la línea de emergencias de su municipio. Punto de encuentro: (lo indica el funcionario)".
Pie: "Datos del lote sample v1 · generado el (fecha)".
```

---

## P6 — Alertas de lluvia (escritorio, bonus)

```
Pantalla de escritorio "Alertas" (pestaña Alertas activa). Selector de estación (EST-01 a EST-04) y rango de fechas "1 al 30 de septiembre de 2026".
Gráfico de línea de lluvia por hora (mm/h) con una línea horizontal punteada del umbral de cada zona; las horas sobre el umbral se marcan en rojo.
Tarjetas por zona: "ZI-06 · superó su umbral de 25 mm/h 5 veces"; "ZI-01 · 3 veces"; "ZI-04 · 3 veces"; "ZI-05 · 3 veces"; "ZD-02 · 0 veces"; "ZF-01 · Sin umbral de lluvia (amenaza de incendio)".
Cada tarjeta con el botón "Simular alerta a la zona". Al lado, un panel "Registro de alertas simuladas" con filas del tipo "ZI-06 · alerta general + 31 mensajes a hogares que aceptaron notificaciones (simulado)".
```
*(El 31 es de ejemplo: en el código sale de los hogares de la zona con `acepta_notificaciones = True`.)*

---

## P7 — Pregúntele al plan (panel lateral, escritorio, IA local con QVAC)

```
Sobre la pantalla "Tablero de decisión", un panel lateral derecho de 420 px titulado "Pregúntele al plan" con botón cerrar. En la barra superior, un botón "Preguntar" con ícono de chat.
Arriba del panel, tres chips de ejemplo: "¿Qué zona atiendo primero?", "¿Cuánto baja el riesgo con el plan?", "¿Por qué INM-00473 es crítico?".
Conversación: burbuja del usuario alineada a la derecha "¿Qué hago primero en inundación?". Respuesta alineada a la izquierda, sin avatar de robot: "Atienda primero ZI-01: el plan propone mitigar 50 inmuebles donde viven 290 personas, 72 de ellas menores de 5 años. Siguen ZI-05 (46 inmuebles) y ZI-04 (44)."
Debajo de la respuesta: una etiqueta verde con check "Redactado con IA local · cifras verificadas", el texto pequeño "Fuentes: Plan por zona · lote sample v1" y dos botones secundarios "Ver en el plan →" y "Ver en el mapa →".
Al pie: campo "Escriba su pregunta…" con botón "Enviar" y una nota pequeña "La IA corre en este equipo; nada sale a internet."
Estilo sobrio e institucional, sin brillos ni degradados de "IA".
```
Variante de estado (edición): «Cambia la etiqueta verde por una gris "Respuesta automática (la IA local no está disponible)"».
