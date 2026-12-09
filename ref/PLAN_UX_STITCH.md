# Territorio Previene — Plan mejorado, centrado en el usuario (con Stitch)

> Complementa `DISENO.md` (datos, modelo, plan, privacidad) y `PROMPT_ANTIGRAVITY_SWARM.md` (construcción). Aquí no se toca el modelo ni las cifras: se define **para quién es cada pantalla, qué ve primero, cómo se ve y cómo se diseña con el MCP de Stitch**. Todas las cifras citadas salen de `ref/resultados_preliminares/` (PRELIMINARES).
> Los prompts listos para pegar en Stitch están en `STITCH_PROMPTS.md`.

---

## 0. Qué cambia frente al plan original

| # | Plan original | Plan mejorado | Por qué |
|---|---|---|---|
| 1 | Organizado por módulos técnicos (limpieza, modelo, mapa, plan…) | Organizado por **usuarios y sus preguntas**; cada módulo se presenta en la pantalla de quien lo necesita | El jurado evalúa si «el equipo responsable podría tomar el plan»; el reto nombra 3 usuarios y el plan solo diseñaba para uno |
| 2 | La app arranca en la carga y limpieza de datos | Arranca en un **Tablero de decisión** que responde las 2 preguntas del reto sin hacer clic. La calidad de datos es una pestaña y un sello visible («Datos aprobados · 51 correcciones · 1 por revisar») | El reto pide responder «en pocos minutos» qué zonas atender primero. La limpieza es un paso previo, no lo primero que hay que ver |
| 3 | La unidad de trabajo es el inmueble (lista de 910) | La unidad de trabajo es la **zona** (14) y luego el inmueble | El plan del reto es «por zona». Primero se decide dónde, después se baja al detalle |
| 4 | «Dos vistas» (pública y funcionario) | **Cuatro perfiles** con permisos de solo dos roles: coordinación (funcionario), campo (funcionario en el celular), ciudadanía y familia (públicas) | El reto nombra al funcionario de campo y a la familia. Se agregan sin login nuevo |
| 5 | Explicación como `nivel_amenaza_sitio +32,6` | Explicación **en lenguaje claro**: «Está a 12 m del río, en zona de amenaza alta (+33 puntos)» | El criterio de bonus pide una interfaz «fácil de entender para funcionarios y ciudadanos» |
| 6 | Interfaz sin diseño previo (la arma `@mapa` sobre la marcha) | **Sprint de diseño con Stitch** el día 1 en la mañana, en paralelo con la limpieza; un sistema visual único y pantallas aprobadas antes de programar el frontend | Se ahorran horas de idas y vueltas y la interfaz se ve terminada, que también suma al bonus |
| 7 | Bonus 2: ficha familiar *o* costeo | **Ficha familiar** (si sobra tiempo, el costeo va dentro de la vista del plan, sin pantalla propia) | Cubre al tercer usuario del reto y es lo que mejor se ve en la demo |
| 8 | Agenda del funcionario de campo: no existe | **Agenda de visitas** en el celular: los 54 inmuebles «vigilar» (39 por construcción nueva sin visita vigente y 15 por amenaza alta sin visita), en orden | Sale de datos que ya existen (reglas R1 y R4); cuesta una vista filtrada |
| 9 | Sin validación con usuarios | **Prueba de 15 minutos** con el mentor en la Mentoría 2 (tareas cronometradas) | Da evidencia real para el pitch: «un experto encontró la zona prioritaria en X segundos» |
| 10 | Pitch por funcionalidades | Pitch como **un recorrido de un usuario** de principio a fin | Se entiende y se recuerda mejor que una lista de funciones |
| 11 | Sin IA | **IA local con QVAC** (§14): un asistente que responde preguntas sobre el plan con cifras verificadas, y sugerencias para la cuarentena de la limpieza. Ninguna de las dos calcula riesgo | Explora una tecnología nueva, como valora el reto, y no expone datos personales porque todo corre en el equipo de la entidad |

Lo que **no** cambia: el stack (FastAPI + Leaflet, sin servicios pagos), el modelo, las reglas R1–R5, la meta en rango (109–136), lo que queda fuera (login real, SMS reales, app móvil nativa) y la decisión pendiente sobre el peso de incendio.

---

## 1. Diagnóstico del plan actual

**Lo que está muy bien (se conserva):** la auditoría de datos es exhaustiva, el modelo es explicable y no cuenta dos veces, la meta se da como rango, la reubicación es la última opción por regla, la privacidad está pensada con k < 5 y roles, y la limpieza es una funcionalidad repetible.

**Lo que falta, mirado desde el usuario:**
1. **No hay una pantalla que responda las dos preguntas del reto.** Las respuestas están repartidas entre mapa, lista, plan e indicadores. Hay que juntarlas.
2. **El mapa con 910 puntos no decide nada solo.** Sin un orden de zonas, el usuario tiene que interpretar colores. El mapa debe acompañar la lista, no reemplazarla.
3. **La pantalla de calidad habla en código** (Q10, Q20, Q52…). Al funcionario le sirve agrupar por lo que tiene que hacer: «Corregido solo (51) · Marcado para tener en cuenta (138) · Necesita su decisión (1)».
4. **Después de aprobar un lote no se dice qué cambió.** Falta un resumen del tipo «2 inmuebles cambiaron de nivel; los críticos siguen en 153».
5. **La vista pública es una tabla agregada.** El ciudadano pregunta otra cosa: «¿mi barrio está en riesgo y qué hago?».
6. **El funcionario de campo y la familia no tienen pantalla**, aunque el reto los nombra como usuarios.
7. **No hay sistema visual.** Nadie decidió colores por nivel, cómo se distingue amenaza de riesgo en el mapa ni cómo se leen los números. Con 4 niveles, 3 amenazas y 4 medidas, si no se define antes, el mapa termina confuso.
8. **Riesgo de la demo:** los mapas base de OpenStreetMap necesitan internet. Hace falta un plan B sin conexión.

---

## 2. Usuarios y sus preguntas

| Perfil | Rol técnico | Contexto | Su pregunta | Dispositivo | Pantalla principal | Nunca ve |
|---|---|---|---|---|---|---|
| **Coordinación de prevención** (usuario principal) | funcionario | Oficina, planea el trimestre, presenta a la alcaldía | «¿Qué zonas atiendo primero, con qué medida y por qué?» · «¿Cuánto baja el riesgo si ejecuto el plan?» | Escritorio 1440 px | P0 Tablero → P3 Plan | Teléfonos completos |
| **Analista de datos / SIG** | funcionario | Recibe los archivos de catastro y de las visitas | «¿Puedo confiar en estos datos? ¿Qué corrijo?» | Escritorio | P5 Calidad de datos | Teléfonos completos |
| **Funcionario de campo** | funcionario | En la calle, con el celular y datos móviles | «¿Qué visito hoy, dónde queda y qué reviso?» | Celular 390 px | M1 Agenda de visitas | Teléfonos completos, puntajes de otras zonas sin relación |
| **Ciudadanía** | público | Celular, desde un enlace o un QR en la junta de acción comunal | «¿Mi barrio está en riesgo? ¿Hay alerta? ¿Qué hago?» | Celular | C1 Mi barrio | Inmuebles, puntos, ids, cualquier dato de hogar, grupos de menos de 5 |
| **Familia** | (no entra al sistema) | Recibe la ficha impresa en la visita | «¿Qué tan en riesgo está mi casa y qué hago antes, durante y después?» | Papel A4 | C2 Ficha familiar | Datos de otras familias |

Persona para diseñar y para el pitch (ficticia): **Marta, coordinadora de gestión del riesgo** de la alcaldía. Empieza la temporada de lluvias, tiene presupuesto para intervenir pocas zonas y una reunión con el alcalde el viernes. No es programadora y usa Excel a diario. Si en el primer minuto no ve qué hacer, cierra la herramienta.

---

## 3. Principios de diseño

1. **La respuesta primero, el detalle después.** Cada pantalla abre con la conclusión en una frase; el mapa, las tablas y el método van debajo o a un clic.
2. **Zona → inmueble → hogar.** Se baja de nivel solo si el usuario lo pide, y cada bajada conserva el filtro (miga de pan: Tablero › ZI-01 › INM-00473).
3. **Todo número tiene contexto:** «153 críticos **de 910**», «meta **109–136 de 153**». Formato es-CO (1.220; 55,6). La meta siempre en rango, nunca un número solo.
4. **El nivel nunca se comunica solo con color:** siempre etiqueta + forma o ícono. Contraste AA.
5. **Lenguaje claro y en «usted»:** sin nombres de variables ni códigos de regla en la vista principal. Los códigos (R2, Q30) van en un «ver detalle técnico» para el jurado y para el analista.
6. **La privacidad se ve:** un selector visible «Ver como: Funcionario | Ciudadanía» cambia la misma pantalla y los datos sensibles desaparecen delante del jurado.
7. **Nada se pierde sin aviso:** cada corrección automática se puede ver, y cada acción irreversible pide confirmación.

---

## 4. Arquitectura de información y recorridos

```
FUNCIONARIO (escritorio)                         PÚBLICO (celular primero)
┌──────────────────────────────────────────┐     ┌───────────────────────────┐
│ Barra: Tablero · Mapa · Plan · Alertas · │     │ C1 Mi barrio              │
│        Datos      [Ver como ▾] [Lote ✓]  │     │  └─ alerta por zona       │
├──────────────────────────────────────────┤     │  └─ qué hacer (por amenaza)│
│ P0 Tablero de decisión  (inicio)         │     └───────────────────────────┘
│ P1 Mapa + lista priorizada               │
│     └─ P2 Ficha del inmueble (panel)     │     FAMILIA (papel)
│           └─ C2 Ficha familiar (imprime) │     C2 Ficha familiar A4
│ P3 Plan de prevención por zona           │
│ P4 Metas e indicadores (sección de P0/P3)│     CAMPO (celular, rol funcionario)
│ P5 Calidad de datos (cargar→revisar→     │     M1 Agenda de visitas
│     aprobar→qué cambió)                  │      └─ ficha corta + cómo llegar
│ P6 Alertas de lluvia (bonus)             │
│ P7 Pregúntele al plan (panel, IA local)  │
└──────────────────────────────────────────┘
```

**Recorrido 1 — Decidir (Marta, menos de 1 minuto):** P0 muestra «Atienda primero ZI-01 (inundación): mitigar 50 inmuebles con 290 personas» → clic en la zona → P3 filtrado en ZI-01 con medida, regla y efecto → «Ver en el mapa» → P1 con la zona encuadrada.

**Recorrido 2 — Entender un caso (Marta o el jurado, 30 segundos):** P1, clic en el primer crítico → P2: «88,7 · Crítico. Por qué: está a 12 m del río en zona de amenaza alta; la casa es de madera y está en mal estado; viven 12 personas, 3 menores de 5 y 3 adultos mayores» → «Con el plan: baja a 67,3 (alto)» → «Generar ficha familiar».

**Recorrido 3 — Confiar en los datos (analista, 2 minutos):** P5, subir archivo → «Corregimos 51 cosas solas, marcamos 138 y 1 necesita su decisión» → resolver EVT-0133 → Aprobar → «Qué cambió: 0 inmuebles cambiaron de nivel. Modelo y plan recalculados (versión 2)».

**Recorrido 4 — Ciudadanía (20 segundos):** C1, escribe «Las Garzas» → «Su barrio está en zona de amenaza de inundación e incendio. Nivel predominante: {nivel}. Sin alerta activa» (Las Garzas está en ZI-07 y ZF-02) → «Qué hacer» por amenaza.

**Recorrido 5 — Campo (un día):** M1 muestra 54 visitas en orden; filtra por su localidad; abre una, ve por qué está en la lista («Construcción de 2026 sin visita técnica»), toca «Cómo llegar» (enlace a OpenStreetMap con las coordenadas).

---

## 5. Pantallas (diseño teórico)

### P0 — Tablero de decisión (inicio del funcionario) · prioridad 1
**Objetivo:** responder las dos preguntas del reto sin hacer clic.

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ Territorio Previene   Tablero · Mapa · Plan · Alertas · Datos   Ver como:[Funcionario▾] │
│                                                    ● Datos aprobados · lote sample v1 │
├──────────────────────────────────────────────────────────────────────────────┤
│ «Atienda primero ZI-01, ZI-05 y ZI-04 (inundación): concentran 57 de los     │
│   153 inmuebles críticos.»                                                    │
├───────────────┬───────────────┬────────────────────┬─────────────────────────┤
│ 153 críticos  │ 940 personas  │ En riesgo crítico: │ Meta del plan           │
│ de 910        │ en crítico    │ 193 menores de 5   │ 109–136 de 153 críticos │
│ ▲ Crítico     │               │ 100 adultos mayores│ bajan de nivel          │
│               │               │ 18 con discapacidad│ 641–849 personas salen  │
├───────────────┴───────────────┴────────────────────┴─────────────────────────┤
│ ZONAS A ATENDER PRIMERO                          │  [mapa pequeño: 14 zonas │
│ 1 ZI-01 Inundación · Mitigar · 50 inm · 290 pers │   coloreadas por puntaje │
│   72 menores de 5 · 18 críticos   [Ver plan →]   │   medio; clic = filtrar] │
│ 2 ZI-05 Inundación · Mitigar · 46 inm · 288 pers │                          │
│ 3 ZI-04 Inundación · Mitigar · 44 inm · 241 pers │                          │
│ 4 ZD-04 Deslizamiento · Mitigar · 39 · 204       │                          │
│ 5 ZD-01 Deslizamiento · Mitigar · 30 · 173       │                          │
├──────────────────────────────────────────────────┴──────────────────────────┤
│ Distribución por nivel (barra apilada 153 / 317 / 259 / 181)                │
│ Pendientes: 39 construcciones nuevas sin visita vigente · 992 hogares        │
│ notificables · 1 dato por revisar                                            │
└──────────────────────────────────────────────────────────────────────────────┘
```
- La frase de arriba se arma con datos de `/api/plan` (plantilla, no texto fijo).
- Las tarjetas de zona muestran la medida como chip de color (ver §6).
- Cifras de ejemplo tomadas de `plan_por_grupo.csv` (orden 1–5) y `resumen.json`. **Nota para el código:** las tarjetas muestran el grupo zona × tipo × medida de mayor impacto; la frase de arriba suma los críticos de las 3 zonas (27 + 12 + 18 = 57, de `top_zonas.csv`); si no coincide con lo que calcula el backend, manda el backend.

### P1 — Mapa + lista priorizada · prioridad 1
**Objetivo:** ver dónde está el riesgo y filtrar.
- **Diseño en tres columnas:** filtros (260 px) | mapa (flexible) | lista (380 px). En pantallas angostas, la lista pasa a una pestaña.
- **Filtros:** localidad, barrio, zona, tipo de amenaza y nivel (chips que se pueden quitar), más «Solo con menores de 5, adultos mayores o discapacidad» y «Solo construcciones nuevas».
- **Mapa:** polígonos de amenaza con relleno tenue por tipo y borde (alta: borde continuo; media: punteado); cauces como línea azul; inmuebles como círculos de color por nivel. Los críticos tienen borde blanco y un tamaño mayor para que se vean encima de los demás. Agrupación de puntos (clusters) cuando el zoom es bajo. Leyenda fija abajo a la izquierda, separada en «Amenaza del sitio» y «Riesgo del inmueble».
- **Lista:** cada fila tiene la posición, un puntaje con barra, el nivel con su etiqueta, el barrio y la zona, la medida y los íconos de personas vulnerables. Al pasar el cursor se resalta el punto en el mapa, y al revés.
- **Estado vacío:** «Ningún inmueble cumple estos filtros. [Quitar filtros]».

### P2 — Ficha del inmueble (panel lateral) · prioridad 1
**Objetivo:** explicar un puntaje en 10 segundos.
```
┌ INM-00473 · Las Garzas · ZI-07 Inundación ─────────── [×] ┐
│  ( 88,7 )  ▲ CRÍTICO           Posición 2 de 910          │
│  ─────────────────────────────────────────────────────── │
│  Por qué tiene este puntaje                               │
│  1. Está a 12 m del río, en amenaza alta     +33 ███████  │
│  2. La estructura está en mal estado          +8 ██       │
│  3. Viven 12 personas                         +7 ██       │
│  ─────────────────────────────────────────────────────── │
│  Amenaza ████████▉ 0,99  Vuln. física ████████ 0,80       │
│  Vuln. social ███████▉ 0,79                               │
│  ─────────────────────────────────────────────────────── │
│  Quiénes viven aquí: 2 hogares · 12 personas              │
│  👶 3 menores de 5 · 🧓 3 adultos mayores · ♿ 0          │
│  Contacto: WhatsApp · 315***8037 (enmascarado)            │
│  ─────────────────────────────────────────────────────── │
│  Medida recomendada: [MITIGAR]                            │
│  Obra de control del cauce + mejoramiento de vivienda     │
│  Con el plan: 88,7 → 67,3 (Alto)    ▸ Ver regla (R3)      │
│  ─────────────────────────────────────────────────────── │
│  Avisos: ⚠ Sin visita técnica vigente                    │
│  [Generar ficha familiar]  [Agregar a visitas]            │
└───────────────────────────────────────────────────────────┘
```
- Las barras de las razones son proporcionales a los puntos. Los avisos (incierto, construcción nueva, sin visita vigente, nivel distinto del polígono, varias amenazas) se muestran como etiquetas con una explicación al pasar el cursor.
- Si el dato es imputado (`incierto`), se muestra «Dato no reportado: se asumió el peor caso» junto a la razón.

### P3 — Plan de prevención por zona · prioridad 1
**Objetivo:** el plan que la entidad se lleva.
- **Encabezado:** la meta en grande con un control «Efecto: Completo | Mitad» que cambia las cifras (109–136; 641–849). Al lado, un gráfico antes/después de barras apiladas por nivel.
- **Cuatro columnas resumen por medida** (mitigar 404 · reubicar 36 · vigilar 54 · comunicar 416), cada una con su color y su regla en una línea.
- **Tabla ordenada de grupos** (53): orden, zona, amenaza, medida, inmuebles, personas, menores de 5, adultos mayores, discapacidad, críticos, justificación en una frase y «Ver en el mapa». Las filas se pueden expandir para ver la regla completa y los inmuebles.
- **Reubicar** lleva una nota fija: «Última opción: solo riesgo no mitigable (regla R2). 36 viviendas, 219 personas». Su efecto se muestra como «personas que salen de la zona», no como riesgo 0.
- **Exportar:** CSV y vista imprimible del plan.
- (Si sobra tiempo) el costeo entra aquí como una columna «Costo estimado (referencia ficticia)», no como pantalla nueva.

### P4 — Metas e indicadores · prioridad 2 (como secciones de P0 y P3)
No necesita pantalla propia: los indicadores exigidos (inmuebles y personas por nivel, vulnerables en crítico, meta) ya están en P0 y P3. Si se separa, es una página de impresión «Informe para la alcaldía» con los mismos bloques.

### P5 — Calidad de datos · prioridad 1 (ya prototipada en el backend)
**Objetivo:** que un funcionario sin conocimientos técnicos cargue y apruebe datos.
- **Pasos visibles:** ① Cargar → ② Revisar → ③ Aprobar → ④ Qué cambió.
- **Paso 2, en tres tarjetas por lo que el usuario debe hacer**, no por regla:
  - ✓ **Corregido automáticamente (51):** 5 duplicados, 3 coordenadas invertidas, 6 barrios, 37 vacíos con el peor caso. [Ver cambios]
  - ⚑ **Marcado para tener en cuenta (138):** 39 construcciones 2026 sin visita vigente, 27 visitas anteriores a la construcción, 19 en dos zonas… [Ver]
  - ✋ **Necesita su decisión (1):** EVT-0133, evento con fecha futura (13 dic 2026). [Aprobar tal cual] [Corregir] [Excluir]
- El botón «Aprobar y recalcular» se desactiva mientras haya decisiones pendientes que bloquean, con el motivo escrito debajo.
- **Paso 4 «Qué cambió»:** versión anterior frente a la nueva: críticos, personas en crítico e inmuebles que cambiaron de nivel (con enlace a la lista).
- La bitácora y los códigos Q van en una pestaña «Detalle técnico».

### P6 — Alertas de lluvia · bonus 1
- Línea de tiempo de septiembre de 2026 por estación, con la línea del umbral de cada zona; las horas sobre el umbral se marcan.
- Tarjetas por zona: «ZI-06 superó su umbral de 25 mm/h 5 veces» · ZI-01, ZI-04 y ZI-05: 3 · ZD-02 y ZD-05: 0. Las zonas ZF dicen «Sin umbral de lluvia (amenaza de incendio)».
- Botón «Simular alerta a la zona» → confirmación → «Alerta general registrada para ZI-06 + N mensajes a hogares con consentimiento (simulado)». Se ve el registro.
- En la vista pública, C1 muestra la alerta de la zona.

### M1 — Agenda de visitas (celular, rol funcionario) · prioridad 2
- Lista de los 54 inmuebles «vigilar», en el orden del plan, con el filtro de localidad recordado.
- Cada tarjeta: barrio, dirección aproximada, motivo en una línea («Construcción 2026 sin visita técnica»), nivel y [Cómo llegar] (abre OpenStreetMap con las coordenadas) [Ver ficha].
- Sin registro de visita (está fuera de alcance); solo «Marcar como visitada (simulado)» si sobra tiempo.

### C1 — Mi barrio (público, celular primero) · prioridad 1 (es la vista pública obligatoria)
```
┌─────────────────────────────┐
│ ¿Cómo está mi barrio?        │
│ [ Buscar barrio…        🔍 ] │
├─────────────────────────────┤
│ Las Garzas · Localidad Norte │
│ Amenaza: Inundación por      │
│ desbordamiento e incendio    │
│ Nivel predominante: ● {nivel}│
│ ✓ Sin alerta de lluvia activa│
├─────────────────────────────┤
│ Qué hacer                    │
│ Antes · Durante · Después    │
│ (tarjetas por amenaza)       │
├─────────────────────────────┤
│ [Mapa de zonas: solo         │
│  polígonos coloreados, sin   │
│  puntos de inmuebles]        │
│ Inmuebles por nivel en la    │
│ zona: Crítico «menos de 5»…  │
└─────────────────────────────┘
```
- Solo agregados por zona y barrio; los grupos de 1 a 4 se muestran como «menos de 5». Si un barrio está en dos zonas (Las Garzas, Puerto Nuevo), se muestran las dos amenazas.
- Lenguaje para cualquier persona; tamaño de letra mínimo de 16 px.

### C2 — Ficha familiar imprimible (A4) · bonus 2
- Una página: encabezado de la entidad (genérico, sin logos reales), barrio y zona (sin nombre ni documento), **nivel en grande con etiqueta**, «Por qué» (las 3 razones en lenguaje claro), «Qué hacer antes / durante / después» según la amenaza, punto de encuentro y línea de emergencias **genéricos** («línea de emergencias de su municipio»), y la fecha y el lote de datos.
- La genera el funcionario desde P2; hoja de estilo de impresión (`@media print`) en blanco y negro legible, porque el nivel no depende del color.

---

## 6. Sistema visual

### 6.1 Color
**Riesgo del inmueble** (el color más fuerte del sistema; siempre con etiqueta y forma):

| Nivel | Color | Texto sobre el color | Forma del ícono | Uso |
|---|---|---|---|---|
| Crítico | `#B42318` rojo profundo | blanco | ▲ triángulo lleno | puntos, chips, KPI |
| Alto | `#E86A12` naranja | negro `#1A1A1A` | ◆ rombo | |
| Medio | `#F4C430` amarillo | negro | ● círculo | |
| Bajo | `#5B7A99` azul pizarra | blanco | ○ círculo vacío | se evita el verde para que no se confunda con el rojo |

**Amenaza del sitio** (polígonos del mapa; el tono indica el tipo y la intensidad indica el nivel). La fuente única es `ref/config/estilos_mapa.json`, que leen @diseno y @mapa:

| Tipo | Alta (relleno 38 %, borde continuo de 2 px) | Media (relleno 22–24 %, borde punteado de 1,5 px) | Ícono |
|---|---|---|---|
| Inundación | `#1E5AA8` azul | `#6FA8DC` azul claro | water |
| Deslizamiento | `#7B4B2A` café | `#C49A6C` arena | landslide |
| Incendio de cobertura vegetal | `#8E24AA` morado | `#CE93D8` lila | local_fire_department |

Cauces: línea `#0284C7` de 3 px. El morado de incendio no se confunde con el naranja de «alto», y ningún tono de amenaza usa rojo, naranja ni amarillo, que quedan reservados para el riesgo del inmueble.

**Medida del plan** (chips con borde, no con relleno sólido, para no competir con el nivel):
mitigar `#1D4ED8` · reubicar `#6D28D9` · vigilar y controlar `#B45309` · comunicar `#047857`.

**Base:** fondo `#F7F8FA`, superficies `#FFFFFF`, texto `#111827` / `#4B5563`, bordes `#E5E7EB`, color de marca (acciones primarias) `#0F4C81` azul institucional. Solo tema claro: es más legible al proyectar en el pitch.

### 6.2 Tipografía y números
- **Public Sans** (libre, pensada para gobierno) o Inter; se guardan los archivos en el proyecto para no depender de internet.
- Números con `font-variant-numeric: tabular-nums`; KPI de 40 px en negrita; texto de 14 px en escritorio y 16 px en celular.
- Formato es-CO con `Intl.NumberFormat('es-CO')`: 1.220 · 55,6 · «109–136».

### 6.3 Íconos
Material Symbols (libres, en el proyecto): `water` inundación, `landslide` deslizamiento, `local_fire_department` incendio, `child_care` menores de 5, `elderly` adultos mayores, `accessible` discapacidad, `construction` mitigar, `home_work` reubicar, `visibility` vigilar, `campaign` comunicar.

### 6.4 Lenguaje: de variable a frase (para P2, C1 y C2)
| Variable del modelo | Frase en la interfaz |
|---|---|
| `nivel_amenaza_sitio` + `distancia_cauce_m` | «Está a {d} m del río, en zona de amenaza {nivel}» |
| `nivel_amenaza_sitio` + `pendiente_terreno_pct` | «Está en una ladera con pendiente de {p} %, en zona de amenaza {nivel}» |
| `nivel_amenaza_sitio` + `distancia_vegetacion_m` | «Está a {d} m de vegetación que puede incendiarse» |
| `estado` | «La estructura está en estado {malo/regular}» |
| `material` | «La casa es de {material}» |
| `informal` | «Es una ocupación informal» |
| `eventos_previos` | «Ha tenido {n} emergencias antes» |
| `sin_alcantarillado` | «No tiene alcantarillado» |
| `un_piso` | «Tiene un solo piso (no hay a dónde subir en una inundación)» |
| `sin_muro` | «No tiene muro de contención» |
| `personas` | «Viven {n} personas» |
| `menores_5` / `adultos_mayores` / `discapacidad` | «Hay {n} niños menores de 5 años» / «{n} adultos mayores» / «{n} personas con discapacidad» |
| `sisben` | «El hogar está en el grupo {A/B} de SISBÉN» (solo para el funcionario) |
| `tenencia` | «La familia no tiene título de la vivienda» (solo para el funcionario) |

SISBÉN y tenencia **nunca** aparecen en C1 ni en C2.

### 6.5 Mapa
- **Tres modos con un control segmentado encima del mapa** (definidos en `estilos_mapa.json` → `modos`):
  - **Amenaza:** los polígonos a color completo, como un mapa de amenazas de una geodatabase institucional, con los inmuebles como puntos grises de 2 px. Responde «¿dónde está el peligro?».
  - **Riesgo** (por defecto para el funcionario): los polígonos atenuados al 40 % como contexto y los inmuebles coloreados por nivel, con los críticos dibujados encima. Responde «¿a quién afecta?».
  - **Vista pública:** solo polígonos; al tocar uno se ve el resumen agregado de la zona, sin puntos y con supresión de los grupos de 1 a 4.
- **Orden de dibujo:** media → alta → cauces → puntos (bajo → crítico). La leyenda está separada en «Amenaza del sitio» y «Riesgo del inmueble».
- **Capas externas (geodatabase u otra fuente abierta):** si la alcaldía entrega una `.gdb` (por ejemplo, el POT o los estudios de amenaza), `scripts/importar_capas.sh` la convierte con `ogr2ogr` a GeoJSON en EPSG:4326 dentro de `data/capas/`, y el mapa la muestra como capa de contexto que se puede apagar, con su fuente y el estilo `capas_externas`. Nunca entra al modelo de riesgo sin pasar por la limpieza. Por ahora no hay ninguna `.gdb` en el paquete; las zonas vienen del GeoJSON del reto.
- **Vista previa ejecutable:** `ref/vista_previa/mapa_estilos.html` (se regenera con `python3 -I ref/vista_previa/generar_vista_previa.py`). Muestra los tres modos con los datos del sample y el riesgo preliminar. Es una referencia visual, no la app.
- Base: OpenStreetMap (claro). **Plan B sin internet:** un fondo neutro con solo los polígonos y los cauces del GeoJSON, que se activa solo si los mosaicos no cargan en 3 segundos. Se prueba con el wifi apagado antes del pitch.
- Encuadre inicial: los límites de las 14 zonas. Al hacer clic en una zona del tablero, el mapa la encuadra con una animación de 300 ms.

### 6.6 Accesibilidad mínima
Contraste AA, foco visible al usar el teclado, etiquetas en los controles, nivel con texto además del color, tablas con encabezados, y uso a 390 px de ancho (C1 y M1).

---

## 7. Flujo de diseño con el MCP de Stitch

### 7.1 Para qué sirve y para qué no
- **Sirve para:** fijar el estilo y generar en horas las ~9 pantallas, con variantes para elegir; exportar HTML y CSS (Tailwind) y capturas para el pitch y el documento.
- **No sirve para:** mapas reales (dibuja un recuadro que se reemplaza por Leaflet), datos dinámicos ni lógica. Sus pantallas son la referencia visual y la base del HTML; los datos los pone el código.
- **Es solo una herramienta de diseño:** la app final no depende de Stitch ni de ningún servicio de Google en tiempo de ejecución. Esto se dice en el criterio de viabilidad.

### 7.2 Configuración
- Hoy **el MCP de Stitch no está conectado** en esta sesión de Claude Code. Hay que agregarlo en el entorno donde corre el swarm (Antigravity) o aquí, con la clave de API que da Stitch en su configuración.
- Herramientas que se usan (los nombres pueden variar según la versión del servidor): crear proyecto, generar pantalla desde texto (con tipo de dispositivo escritorio o celular), editar pantalla, generar variantes, listar pantallas y obtener pantalla (código y captura).
- **Privacidad:** a Stitch solo se le envían textos de interfaz y cifras agregadas del sample sintético. Nunca filas de `hogares.csv`, teléfonos ni archivos completos.

### 7.3 Pasos (sprint de diseño: 3 a 4 horas, día 1 en la mañana)
1. **Proyecto** «Territorio Previene».
2. **Pantalla ancla:** generar P0 con el prompt de estilo (`STITCH_PROMPTS.md` §0) + el de P0. Pedir 3 variantes, elegir una e iterar con ediciones cortas, de un cambio por instrucción, hasta que el estilo quede fijo. **No seguir sin fijar el estilo.**
3. **Resto de pantallas** con el prompt de estilo + «mismo sistema visual que la pantalla Tablero» + el prompt de cada una, en orden de prioridad: P2, P1, P3, P5, C1, M1, C2, P6.
4. **Revisión rápida** de cada pantalla contra la lista de §11 (colores de nivel, etiquetas, es-CO, ningún dato de hogar en C1 ni C2).
5. **Exportar** cada pantalla: código en `diseno/stitch/<pantalla>.html` y captura en `diseno/stitch/<pantalla>.png`.
6. **Extraer los tokens** (colores, tipografía, radios, espaciado) a `web/css/tokens.css`, que es la única fuente de estilo para `@mapa`.

### 7.4 De Stitch al código (decisión práctica)
- Stitch entrega HTML con clases de Tailwind cargado desde una CDN. Para no reescribir horas de CSS: **se guarda el script de Tailwind para navegador en `web/vendor/`** (sin bundler, sin internet) y se reusa el HTML de Stitch casi tal cual. Se documenta que en producción se compilaría el CSS.
- Se cambia: el recuadro del mapa por el `div` de Leaflet; el texto y los números de ejemplo por datos de la API (**regla 3 del swarm: ninguna cifra fija en el HTML**); las imágenes de relleno se quitan; fuentes e íconos van al proyecto.
- Si el HTML de Stitch se aparta del sistema de §6 (por ejemplo, otro rojo), **gana §6**.

---

## 8. Alcance y cronograma revisado

| Momento | Backend / datos | Diseño y frontend | Hito para el usuario |
|---|---|---|---|
| **Día 1, mañana** | Componente de limpieza (ya prototipado) + API de lotes | **Sprint Stitch** (§7.3): estilo + P0, P2, P1, P3, P5, C1 | Pantallas aprobadas por el equipo a las 12:00 |
| **Día 1, tarde** | Modelo + resultados + `/api/inmuebles`, `/api/plan` | P1 mapa + lista + P2 ficha sobre el HTML de Stitch; P5 calidad conectada | Recorridos 2 y 3 funcionando de punta a punta |
| **Día 2, temprano** | Plan, indicadores, vista pública agregada, roles | P0 tablero con datos reales, P3 plan, C1 público + selector «Ver como» | Recorridos 1 y 4 funcionando |
| **Día 2, media mañana** | Alertas de lluvia · IA local con QVAC (§14; el modelo ya se descargó antes del evento) | P6 alertas · P7 asistente · sugerencias en P5 · M1 agenda (vista filtrada de P1) | **Prueba con el mentor (Mentoría 2), §9** |
| **Día 2, antes del corte** | — | Ajustes de la prueba · C2 ficha familiar si hay tiempo | — |
| **Día 2, mediodía** | **Corte de código** | Capturas finales | Documentos: integración (≤ 3 páginas), README, guion |

**Escalera de recorte** (si el tiempo no alcanza, se quita de abajo hacia arriba):
1. *Imprescindible:* P1 + P2 + P3 + C1 + selector de rol + P5 → cubre todos los requisitos mínimos del reto de prevención.
2. P7 Asistente con IA local (QVAC) + indicador «IA local» → requisito del reto QVAC (§15).
3. Sugerencias de limpieza con IA local (QVAC) → segundo uso de QVAC.
4. P0 Tablero (si falta tiempo, P3 hace de inicio).
5. P6 Alertas de lluvia (bonus 1).
6. C2 Ficha familiar (bonus 2).
7. Extra de QVAC de §15.4 (alerta hablada).
8. M1 Agenda de visitas + túnel Holesail.
9. Costeo dentro de P3.

---

## 9. Prueba con usuario (15 minutos en la Mentoría 2)

Con el mentor experto en gestión del riesgo, en la app real, sin explicarle nada antes:
1. «¿Qué zona atendería primero y con qué medida?» → se mide el tiempo hasta la respuesta (meta: menos de 60 s).
2. «¿Por qué este inmueble es crítico?» (el primero de la lista) → ¿lo explica con sus palabras?
3. «¿Cuántos inmuebles críticos bajan si se ejecuta el plan?» → ¿encuentra el rango?
4. «Cambie a la vista de ciudadanía. ¿Ve algo que no debería ser público?»
5. Una pregunta abierta: «¿Qué le falta para usarla el lunes?».

Se anotan los tiempos y las frases textuales; las 2 o 3 correcciones más baratas se hacen antes del corte. Los tiempos van al pitch.

---

## 10. Pitch de 5 minutos, como recorrido

| Tiempo | Momento | Qué se ve |
|---|---|---|
| 0:00–0:30 | «Marta tiene una semana y presupuesto para pocas zonas. Hoy la información está en 5 archivos distintos.» | Portada |
| 0:30–1:20 | **Confiar en los datos:** sube el archivo → «51 corregidos solos, 138 marcados, 1 decisión suya» → aprueba → qué cambió | P5 |
| 1:20–2:10 | **Decidir:** el tablero responde las 2 preguntas sin hacer clic → Marta escribe «¿Qué hago primero en inundación?» y el asistente responde con cifras verificadas, sin que nada salga del equipo → «Ver en el plan» → ZI-01 | P0 → P7 → P3 |
| 2:10–2:50 | **Entender:** clic en un crítico → 3 razones en lenguaje claro → con el plan baja de 88,7 a 67,3 → ficha familiar | P1 → P2 → C2 |
| 2:50–3:30 | **Meta e impacto:** 109–136 de 153 críticos bajan; 641–849 personas; vulnerables en crítico | P3 (control Completo/Mitad) |
| 3:30–4:10 | **Privacidad en vivo:** «Ver como ciudadanía» → los puntos desaparecen, quedan las zonas; grupos de menos de 5 ocultos | C1 |
| 4:10–4:40 | **Bonus:** alerta de lluvia en ZI-06 → aviso simulado solo a hogares con consentimiento | P6 |
| 4:40–5:00 | **Viabilidad:** sin costo de licencias, todo en local, datos en GeoJSON y API abierta; el mentor encontró la zona en X s | Cierre |

---

## 11. Criterios de aceptación de experiencia (para el @verifier)

1. En P0, a 1440 × 900 y sin desplazarse, se ven la zona prioritaria, su medida, el número de críticos con su total y la meta en rango.
2. Ningún nivel se muestra solo con color (siempre etiqueta o ícono).
3. Ningún nombre de variable ni código (`nivel_amenaza_sitio`, `R3`, `Q30`) aparece en la vista principal; solo en «detalle técnico».
4. Todos los números están en formato es-CO.
5. C1 y M1 se usan sin desplazamiento horizontal a 390 px.
6. En C1 y C2 no aparece ningún id de inmueble ni de hogar, coordenada de inmueble, teléfono, SISBÉN ni tenencia, y ningún grupo de 1 a 4 (estos se suman a las pruebas de privacidad existentes).
7. C2 se imprime en una sola página A4 y se lee en blanco y negro.
8. Con el wifi apagado, la app abre y el mapa muestra zonas y cauces (plan B).
9. Contraste AA en el texto sobre los colores de nivel.
10. Cada pantalla tiene un estado vacío y un estado de carga.

---

## 12. Cambios propuestos al prompt del swarm

**Aplicado el 9 dic 2026** en `PROMPT_ANTIGRAVITY_SWARM.md` (versión ampliada en el prompt: §1, regla 4, Fase 0,5, @mapa, @verifier y verificación final). Resumen:

> **Fase 0,5 (en paralelo con @limpieza) — @diseno**: posee `diseno/` (brief, prompts de Stitch, exportaciones HTML y PNG), `web/css/tokens.css` y `web/vendor/` (Tailwind para navegador, fuentes e íconos en el proyecto). Usa el MCP de Stitch siguiendo `PLAN_UX_STITCH.md` §7 y `STITCH_PROMPTS.md`. A Stitch no le envía datos de hogares, solo textos y cifras agregadas. Hecho cuando: el estilo está fijado en P0; P0, P1, P2, P3, P5 y C1 están exportadas; `tokens.css` refleja §6; avisa a @mapa en el board.
> **@mapa** implementa sobre las exportaciones de `diseno/stitch/` y no inventa estilos. Suma C1 (`web/publico.html`), M1 (`web/campo.html`) y el selector «Ver como». Acepta además los criterios de §11.
> **@verifier** agrega los criterios de §11 a `tests/e2e/`.
> **@ia_local** (agregado el 9 dic 2026, §14): dueño del asistente P7 y de las sugerencias de limpieza con QVAC; bonus que no bloquea a nadie y se apaga con `activo: false`.

---

## 13. Decisiones abiertas (suyas)

1. **Peso de incendio:** sigue pendiente. La interfaz no lo muestra. Si se aprueba, P3 puede tener un control «Escenario con severidad por tipo», sin rediseñar nada.
2. **Conectar el MCP de Stitch** (el worker @diseno ya está en el prompt) al entorno del swarm (Antigravity) y confirmar que el reglamento permite herramientas de IA en el diseño (riesgo R8 del DISENO).
3. **Tailwind guardado en el proyecto o CSS propio:** se recomienda el primero por tiempo.
4. **¿M1 entra en el alcance obligatorio o queda como extra?** Se recomienda extra (posición 7 de la escalera de recorte).
5. **QVAC:** qué modelo de texto usar (se elige probando con las 10 preguntas de referencia) y en qué equipo se hace la demo (Mac con chip Apple o Linux/Windows x64).

---

## 14. IA local con QVAC: asistente del plan y sugerencias de limpieza

> Decidido el 9 dic 2026: se agregan las opciones 1 y 2. **Actualización:** con el reto QVAC (§15) dejan de ser bonus y pasan al núcleo. La app sigue funcionando si QVAC falla (respuestas automáticas y similitud de texto), pero la demo debe mostrar a QVAC activo y no existe ninguna alternativa en la nube.
> Fuente: documentación de QVAC (docs.qvac.tether.io, SDK v0.26). Lo que no se pudo verificar en la documentación está marcado como **verificar**.

### 14.1 Por qué QVAC y cuál es el límite
- **Qué aporta:** IA que corre en el mismo equipo de la entidad (Apache 2.0, sin costo por uso ni claves). Los datos de los hogares no salen del servidor, lo que suma en privacidad (Ley 1581) y en viabilidad.
- **Límite que no se negocia:** el puntaje, el nivel, la medida y el plan siguen saliendo de la fórmula y de las reglas R1–R5. **La IA no calcula, no cambia ni inventa ninguna cifra**: solo redacta con los datos que le pasa el backend y sugiere correcciones que una persona aprueba.
- **Integración:** SDK de Python `tetherto-qvac-sdk` (Python ≥ 3.10, sin Node) dentro de FastAPI, detrás de un adaptador `src/ia_local/motor.py` con dos funciones: `redactar(hechos, pregunta)` y `embeber(textos)`. El adaptador permite cambiar al servidor compatible con OpenAI de QVAC (`qvac serve --openai`, `localhost:11435`) sin tocar el resto, y tiene una versión falsa para las pruebas.
- **Equipo para la demo:** Mac con chip Apple (macOS 14+; los Mac Intel no son compatibles) o Linux/Windows x64, con al menos 4 GB de RAM y 5 GB libres. **Los modelos se descargan antes del evento**, no con el wifi del hackatón.

### 14.2 Opción 1 — Asistente «Pregúntele al plan» (P7)
**Para quién:** coordinación de prevención (rol funcionario). No existe en la vista pública.
**Qué resuelve:** que Marta pregunte en sus palabras («¿Qué hago primero en la localidad Suroccidente?») y reciba la respuesta con cifras verificadas y con la fuente.

**Cómo funciona (cuatro pasos, en este orden):**
1. **Entender la pregunta sin IA:** un enrutador con reglas (palabras clave, ids `INM-#####` y `Z[IDF]-##`, catálogo de localidades, barrios y tipos de amenaza) la asigna a una de 8 intenciones:
   - zonas prioritarias, con filtro opcional de localidad, tipo o medida;
   - meta del plan, con efecto completo o mitad;
   - por qué un inmueble está en su nivel;
   - resumen de una zona;
   - población vulnerable en riesgo crítico;
   - construcciones nuevas sin visita vigente;
   - alertas de lluvia;
   - calidad de datos del lote.

   Si no encaja en ninguna, responde «Todavía no sé responder eso. Pruebe con…» y muestra tres ejemplos. No hay respuestas libres de conocimiento general.
2. **Traer los hechos:** el enrutador llama a las mismas funciones del backend que usan `/plan`, `/indicadores`, `/inmuebles` y `/alertas`, y arma una lista de hechos `{dato, valor, fuente}`. Los hechos nunca incluyen teléfonos, SISBÉN, tenencia ni ids de hogar.
3. **Redactar con QVAC:** el modelo recibe la pregunta y los hechos con una instrucción fija: «Responda en español claro, en máximo 4 frases, usando solo estos datos; no agregue cifras».
4. **Verificar antes de mostrar:** cada número de la respuesta (normalizado desde el formato es-CO, sin contar los dígitos de códigos como ZI-01) debe estar en los hechos. Además, cada código de zona o inmueble mencionado debe estar en los hechos, y **el primero que se nombra como prioridad debe ser el primero de los hechos** (prueba real del 9 dic 2026: Gemma 3 1B respondió «Atendemos primero la zona 2 debido a 46 inmuebles»; el 46 estaba en los datos, así que revisar solo números no basta). Por eso los hechos se pasan con códigos y orden explícito («prioridad 1: ZI-01»), no con etiquetas como «zona 1». Si falla, se intenta una vez más; si vuelve a fallar, se responde con una **plantilla fija** armada con los mismos hechos. La respuesta indica su modo: «Redactado con IA local · verificado» o «Respuesta automática».

**Diseño de la pantalla (P7):** un panel lateral que se abre con el botón «Preguntar» de la barra superior en P0, P1 y P3.
```
┌ Pregúntele al plan ─────────────────────────── [×] ┐
│ Ejemplos: [¿Qué zona atiendo primero?]              │
│           [¿Cuánto baja el riesgo con el plan?]     │
│           [¿Por qué INM-00473 es crítico?]          │
│ ─────────────────────────────────────────────────── │
│ Usted: ¿Qué hago primero en inundación?             │
│                                                     │
│ Atienda primero ZI-01: el plan propone mitigar      │
│ 50 inmuebles donde viven 290 personas, 72 de ellas  │
│ menores de 5 años. Siguen ZI-05 (46 inmuebles) y    │
│ ZI-04 (44).                                         │
│ ✓ Redactado con IA local · cifras verificadas       │
│ Fuentes: Plan por zona · lote sample v1             │
│ [Ver en el plan →] [Ver en el mapa →]               │
│ ─────────────────────────────────────────────────── │
│ [ Escriba su pregunta…                      Enviar ] │
│ La IA corre en este equipo; nada sale a internet.   │
└─────────────────────────────────────────────────────┘
```
- Cada respuesta trae botones para ir a la pantalla que la respalda (el asistente lleva a la pantalla; no la reemplaza).
- Estados: «Cargando el modelo…» (la primera vez), «Pensando…» con un tiempo máximo, y «La IA local no está disponible: se muestran respuestas automáticas».

**Pruebas:**
- 10 preguntas de referencia en `tests/fixtures/preguntas_ia.yaml`, con su intención y sus hechos esperados.
- Con un motor falso que inventa un número, o que cambia el orden de prioridad de las zonas, la respuesta debe salir en modo plantilla.
- `make evaluar-ia` corre las 10 preguntas con el modelo real y reporta cuántas se verificaron y cuánto tardaron.

### 14.3 Opción 2 — Sugerencias en la limpieza (dentro de P5)
**Para quién:** el analista de datos, en el paso «Revisar».
**Qué resuelve:** cuando un valor no coincide con el catálogo, el sistema propone a qué corresponde en lugar de dejar solo «sin coincidencia».
- **Dónde aplica:**
  - Q31: barrio que no coincide con el catálogo.
  - Q01: columna con un nombre que no está en los alias, por ejemplo `No. personas` → `num_personas` o `material pred.` → `material_predominante`.
  - Q02: valor fuera de la lista, por ejemplo `Pesimo` → `Malo`.
- **Cómo:** se combinan dos señales con su **promedio** (probado en §14.7: tomar la mayor falla). Una es la similitud de texto, que ya existe en el motor y sirve para errores de tipeo. La otra es la similitud de embeddings de QVAC (modelo multilingüe; la documentación muestra EmbeddingGemma 300M, **verificar** su calidad en español), que sirve para sinónimos y nombres reformulados. Se proponen las 3 mejores con su puntaje.
- **Nunca se aplica sola:** la sugerencia aparece en la fila de la cuarentena como «¿Quiso decir "La Esperanza"? (0,91) [Aplicar] [Otra] [Excluir]». Al aplicarla, queda en la bitácora como corrección del usuario, con la nota «sugerencia IA local» y el puntaje.
- **Sin QVAC:** queda solo la similitud de texto; la pantalla no cambia.
- **Demo:** el sample no tiene casos para Q31 (su conteo es 0). Se muestra con el archivo sucio generado, que trae un barrio desconocido y columnas renombradas.
- **Prueba:** sobre el archivo sucio, cada columna renombrada recibe la columna correcta entre sus 3 sugerencias, y ninguna sugerencia se aplica sin una acción del usuario.

### 14.4 Privacidad
- Todo corre en local; la app no hace ninguna llamada externa para la IA.
- El texto de las preguntas no se guarda: el registro solo anota la intención, el modo, la hora y si se verificó.
- El asistente exige el rol funcionario y nunca ve teléfonos, SISBÉN, tenencia ni ids de hogar.

### 14.5 Criterios de aceptación (se suman a §11)
11. Ninguna respuesta del asistente muestra una cifra que no esté en sus hechos (lo prueba el motor falso).
12. Sin token, `/api/ia/preguntar` responde 401, y la vista pública no muestra el botón «Preguntar».
13. Con `activo: false` o sin el modelo descargado, la app funciona completa y el asistente responde en modo plantilla.
14. Ninguna sugerencia de limpieza se aplica sin una acción del usuario, y cada una aplicada queda en la bitácora.
15. Con el wifi apagado, el asistente responde (prueba de que la IA es local; la documentación no lo dice explícitamente: **verificar**).
16. `make evaluar-ia` reporta al menos 8 de 10 respuestas verificadas y el tiempo por respuesta en el equipo de la demo. Si pasa de 20 s, se cambia a un modelo más pequeño o el panel muestra solo respuestas automáticas.

### 14.6 Riesgos
- **Español en modelos pequeños:** el ejemplo de la documentación (Llama 3.2 1B) es débil en español. Hay que elegir del registro de QVAC un modelo instruct de 3–4B y probarlo con las 10 preguntas; el nombre exacto se anota en `config/ia_local.yaml`. Catálogo verificado en el SDK instalado (v0.26): `QWEN3_4B_INST_Q4_K_M` 2,50 GB · `QWEN3_5_4B_MTP_Q4_K_M` 2,83 GB · `QWEN3_8B_INST_Q4_K_M` 5,03 GB · `QWEN3_5_9B_MTP_Q4_K_M` 5,87 GB · `GEMMA4_4B_MULTIMODAL_Q4_K_M` 5,41 GB · embeddings `EMBEDDINGGEMMA_300M_Q4_0` 0,28 GB y `GTE_LARGE_FP16` 0,67 GB. Los modelos de Ollama que ya hay en la Mac no sirven: Gemma 4 y MedGemma están en un formato propio de Ollama y Gemma 3 1B confunde el orden de prioridad.
- **Madurez:** el SDK está en la versión 0.26, antes de la 1.0. Se fija la versión (`tetherto-qvac-sdk==0.26.0`, que se instala desde los releases de GitHub, no desde PyPI).
- **Tamaño:** cada modelo pesa varios GB. Se descargan antes, y en el README se explica cómo.
- **El jurado puede pensar que «la IA decide».** La respuesta del pitch: «La IA no decide ni calcula nada: redacta con las cifras del modelo explicable y, si escribe un número que no está en los datos, la descartamos».

### 14.7 Resultados de la prueba real (9 dic 2026, Apple M5, 16 GB)
Entorno: SDK `tetherto-qvac-sdk==0.26.0` con Python 3.11 en `hackaton theter/qvac-prueba/` (script `prueba_qvac.py`). Modelos en `~/.qvac/models` (2,6 GB en total).

**Asistente — `QWEN3_4B_INST_Q4_K_M` (2,50 GB):**
- Primera carga con descarga: 259 s. **Carga desde el caché: 1,7 s.** Respuesta: **1,9 a 3,0 s** por pregunta.
- 3 de 3 preguntas verificadas (sin cifras ni códigos inventados y con el orden de prioridad correcto): zona prioritaria, meta del plan y por qué INM-00473 es crítico. Se probaron 3 preguntas, no las 10 de referencia.
- Problemas que el verificador de números **no** atrapa, con su corrección:
  1. En la meta dio solo el efecto completo (136), sin el rango 109–136. → La intención «meta del plan» responde con **plantilla fija** (el rango es obligatorio y no se deja a la redacción).
  2. Hizo una comparación sin sentido entre inmuebles y personas. → La instrucción prohíbe comparar cifras entre sí.
  3. Escribió «88.7» con punto. → Se pasa la respuesta por un formateador es-CO antes de mostrarla.
  4. Agregó una opinión («refuerza la necesidad de acción inmediata»). → La instrucción prohíbe agregar juicios o recomendaciones que no estén en los hechos.

**Sugerencias — `EMBEDDINGGEMMA_300M_Q4_0` (0,28 GB):** carga desde el caché en 0,7 s. Se probaron 4 barrios mal escritos y 5 nombres de columna.
| Cómo se combinan las señales | Aciertos en el primer lugar |
|---|---|
| Solo similitud de texto | 9 de 9, pero con poca diferencia en columnas como «lat» (0,60) o «año de construcción» (0,67) |
| Solo embeddings | 8 de 9: para «Esperansa Alta» propuso «Alto Bonito» |
| Máximo de las dos (lo que decía §14.3) | 8 de 9 (mismo error) |
| **Promedio de las dos** | **9 de 9**, y el primero supera al segundo por 0,13 o más en todos los casos |
→ Se cambia la regla de §14.3: **promedio**, no máximo. Los embeddings aportan sobre todo en columnas («año de construcción» → `anio_construccion_aprox`); en barrios con errores de tipeo manda la similitud de texto.

**Pendiente de probar:** las 10 preguntas de referencia, `QWEN3_5_4B_MTP_Q4_K_M` (2,83 GB, más reciente) frente a Qwen3 4B, las llamadas a herramientas con `completion_orchestrate`, y el funcionamiento con el wifi apagado.

---

## 15. Reto QVAC (Tether Caribe Hack 2026): «Sé tu propio centro de datos»

> Fuente: `[Tether Caribe Hack 2026] QVAC challenge_final.pdf`. Este reto se suma al de prevención del riesgo: **un solo producto, dos evaluaciones** (confirmado el 9 dic 2026; entregables combinados en §15.6). Las coordenadas del sample caen en Barranquilla (lat ≈ 11,0; lon ≈ −74,8), la misma ciudad del reto de QVAC.

### 15.1 Qué exige y cómo lo cumple Territorio Previene
| Exigencia del reto QVAC | Cómo se cumple |
|---|---|
| Problema inmediato de la comunidad de Barranquilla que la alcaldía pueda implementar después | Prevención del riesgo por inundación, deslizamiento e incendio por zona, con plan de intervención. Los datos son sintéticos (no hay que presentar cifras como si fueran reales). |
| Integrarse con los servicios públicos digitales de la alcaldía | API REST documentada (OpenAPI) y GeoJSON. La vista pública C1 funciona como componente que se puede insertar en el portal de la alcaldía. Sin logos ni marca reales. |
| **100 % de la IA local con QVAC, sin APIs de inferencia externas** (si se ve inferencia en una nube cerrada, hay **descalificación**) | Toda la IA pasa por el SDK de Python de QVAC, dentro del mismo proceso que FastAPI, en el equipo de la demo. No hay ninguna librería de OpenAI, Anthropic ni similares en el repositorio (lo revisa una prueba). |
| Inferencia en el dispositivo (SDK) o en un equipo propio (inferencia delegada con QVAC Fabric por API) | Principal: SDK en el equipo. Variante de arquitectura (§15.3): un equipo de la oficina hace la inferencia y los equipos de campo se conectan a él por un túnel P2P. |
| Entrega: repositorio abierto, desglose de arquitectura con la ruta de datos e inferencia, pasos de configuración y demo en vivo en hardware local | `docs/arquitectura.md` con el diagrama de la ruta de datos e inferencia; README con instalación; demo con el wifi apagado. |

**Consecuencia para el plan:** la IA local deja de ser un bonus que se apaga. En el reto QVAC vale 25 % («Implementación de QVAC»), así que el asistente y las sugerencias pasan a ser **parte del núcleo** (posiciones 2 y 3 de la escalera de recorte). La regla de §14 se mantiene: la IA no calcula ningún puntaje ni cifra. Si el modelo falla en vivo, la respuesta automática evita una pantalla rota, pero la demo debe mostrar a QVAC funcionando.

### 15.2 Criterios del reto QVAC y qué se muestra
| Criterio | Peso | Qué lo cubre |
|---|---|---|
| Problema e impacto | 25 % | El mismo argumento del reto de prevención: qué zonas atender primero, con qué medida y cuántas personas salen de riesgo crítico. Para Barranquilla, la historia de lluvias que afectan barrios en ladera y riberas, sin inventar cifras reales. |
| Implementación de QVAC | 25 % | Cuatro usos de QVAC con propósito, no decorativos: (1) asistente con **llamadas a herramientas** del SDK (`completion_orchestrate`: el modelo pide los datos al backend), (2) embeddings para la limpieza, (3) verificación de cifras, y (4) uno de los extras de §15.4. Indicador visible «IA local · modelo · equipo · 0 llamadas externas». |
| Diseño y experiencia | 15 % | Todo el plan de experiencia de este documento (§2–§11). |
| Creatividad y originalidad | 15 % | «La alcaldía es su propio centro de datos»: los datos de las familias nunca salen del equipo de la entidad, y la IA no inventa cifras porque se verifica contra el modelo explicable. Topología P2P para el trabajo de campo (§15.3). |
| Presentación | 15 % | Demo con el wifi apagado; el indicador de IA local muestra el modelo, el equipo (Apple M5) y la velocidad. |
| Arquitectura técnica | 5 % | Código con pruebas, README, `docs/arquitectura.md` y túnel con Holesail en lugar de abrir puertos o usar una nube. |

### 15.3 Arquitectura y topología de red
```
 OFICINA DE GESTIÓN DEL RIESGO (equipo propio: la Mac de la demo)
 ┌──────────────────────────────────────────────────────────────┐
 │ Navegador ─► FastAPI ─► limpieza · modelo explicable · plan   │
 │                 │                                             │
 │                 └─► src/ia_local ─► SDK Python QVAC ─► worker │
 │                                       (Qwen3 4B, EmbeddingGemma│
 │                                        en ~/.qvac/models)     │
 │ Datos: data/, lotes/ (en disco local; hogares.csv solo backend)│
 └───────────────▲──────────────────────────────────────────────┘
                 │ túnel P2P cifrado con Holesail (sin IP pública,
                 │ sin abrir puertos, sin nube)
 ┌───────────────┴───────────────┐     ┌──────────────────────────┐
 │ Funcionario de campo           │     │ Ciudadanía               │
 │ (portátil o celular): M1       │     │ C1 publicado por el      │
 │ agenda de visitas              │     │ portal de la alcaldía    │
 └────────────────────────────────┘     └──────────────────────────┘
```
- **Ruta de inferencia:** pregunta → enrutador por reglas → hechos desde los módulos del backend → QVAC redacta en el mismo equipo → verificador → respuesta. Ningún paso sale del equipo.
- **Holesail:** el equipo de la oficina comparte el puerto de la app con un túnel P2P y el equipo de campo se conecta con la clave del túnel. Comandos exactos, compatibilidad con celular y cifrado: **verificar** en la documentación de Holesail antes de prometerlo en el pitch.
- **Inferencia delegada (opcional):** si el equipo de campo es débil, no corre modelos: usa la app del equipo de la oficina por el túnel. Esto ya es inferencia en un equipo propio y no requiere QVAC Fabric aparte.
- **Servidor de los organizadores** (Qwen3.8 27B, con token): solo como contingencia si la Mac falla. Está **apagado por defecto** (`config/ia_local.yaml → servidor_delegado.activo: false`); el token va en `.env`, nunca en el repositorio; nunca se le envían datos de hogares (los hechos ya no los incluyen); y la interfaz muestra «Inferencia: servidor del evento» cuando se usa, porque el pitch de privacidad dice que nada sale del equipo.

### 15.4 Usos extra de QVAC (uno solo, si hay tiempo)
El catálogo del SDK instalado (v0.26, 514 modelos) los trae; ninguno se ha probado todavía.
1. **Alerta hablada** (texto a voz, modelos multilingües Supertonic): C1 y la ficha familiar se pueden escuchar. Suma accesibilidad. **Verificar** que hable español.
2. **Dictado de campo** (voz a texto, Whisper base multilingüe o Parakeet): el funcionario de campo dicta la observación de la visita en M1. **Verificar** la calidad en español.
3. **Lectura de fichas de visita en papel** (OCR): convierte una ficha escaneada en un lote para la pantalla de calidad. Es la opción más original (el reto de prevención dice que hoy hay «fichas de visita» dispersas), pero también la más cara. No hay fichas escaneadas en el sample.

Recomendación: la 1, por costo y porque se ve en la demo.

### 15.5 Pitch para el jurado de QVAC (cambios frente a §10)
- Abrir con el problema en Barranquilla (prevención antes de la temporada de lluvias) y con la frase del reto: la alcaldía como su propio centro de datos.
- En la demo, **apagar el wifi** al empezar y dejar visible el indicador «IA local · Apple M5 · Qwen3 4B».
- Mostrar una llamada a herramienta: el asistente pide los datos del plan y responde con cifras verificadas.
- Cerrar con el diagrama de §15.3: ruta de datos e inferencia y túnel Holesail.

### 15.6 Entregables de los dos retos (una sola lista)
**Decisión del 9 dic 2026: Territorio Previene se presenta a los dos retos** con el mismo producto y el mismo repositorio.

| Entregable | Reto de prevención | Reto QVAC | Dónde queda |
|---|---|---|---|
| Prototipo funcional en local con instrucciones | ✔ | ✔ (demo en vivo en hardware local) | README.md |
| Repositorio | Público o ZIP | **Abierto** (obligatorio) | Se publica **abierto**, así cumple los dos. Antes de publicarlo: ningún token ni `.env`; solo datos sintéticos |
| Modelo de riesgo + `resultados_inmuebles.csv` (id, puntaje, nivel, posición) | ✔ | — | docs/modelo.md, data/out/ |
| Plan por zona con meta en inmuebles y personas | ✔ | — | docs/plan.md, data/out/ |
| Documento de integración (máximo 3 páginas) | ✔ | — | docs/integracion.md |
| Desglose de arquitectura con la ruta de datos e inferencia | — | ✔ | docs/arquitectura.md (§15.3) |
| Pasos de configuración, incluida QVAC (SDK, modelos, caché) | Instalación básica | ✔ | README.md + docs/ia_local.md |
| Pitch de 5 minutos con demo | ✔ (+5 min de preguntas) | ✔ | docs/pitch.md con **dos versiones**: §10 (prevención) y §15.5 (QVAC) |

**Cómo se reparte el énfasis en cada pitch:**
- **Prevención** (jurado de la entidad): el plan, la meta en rango, la población vulnerable, la limpieza y la privacidad. QVAC aparece en el momento «Decidir» (unos 20 s) y como argumento de privacidad y viabilidad: sin costo por uso y sin datos fuera del equipo.
- **QVAC** (jurado de Tether e institución): la ejecución local con el wifi apagado, el indicador de IA local, la llamada a herramientas con verificación de cifras, la topología con Holesail y la arquitectura. El modelo de riesgo se presenta como el «motor de verdad» que la IA no puede contradecir.
- **Lo que no cambia entre los dos:** el mismo recorrido de Marta y las mismas cifras.
