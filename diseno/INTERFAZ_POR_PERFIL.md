# Interfaz por perfil: rediseño con Laws of UX

> Versión del 9 dic 2026. **Este documento es para confirmar antes de implementar** (método del prompt de interfaz, §5).
>
> - **Base:** `PROMPT_CLAUDE_INTERFAZ.md`, `PERFILES_USUARIO.md` (6 arquetipos hipotéticos) y una auditoría de la interfaz que ya está en `main` (7 pantallas).
> - **Leyes:** solo las de la lista real de lawsofux.com.
> - **Datos:** son sintéticos y ninguna cifra se inventa; en los wireframes aparecen como `[dato de la API]`.
> - **Incendio:** el factor de severidad sigue **pendiente de decisión de Ángel**.

---

## 0. Diagnóstico: qué ya funciona y qué falta

**Ya funciona:**
- Mapa y lista con filtros, y ficha del inmueble con razones en lenguaje llano.
- Plan por grupo con la regla a un paso.
- Meta en rango.
- Calidad con cuarentena, bitácora y «Qué cambió».
- Vista pública sin ids y con «menos de 5».
- Agenda de campo con botones de 48 px.

| # | Hueco | Perfil | Ley que lo explica |
|---|---|---|---|
| 1 | El menú es igual para todos y no dice en qué perfil se está | todos | Hick's Law, Jakob's Law |
| 2 | El tablero muestra unas 12 cifras arriba y no hay vista para quien decide | P3 | Miller's Law, Cognitive Load |
| 3 | La meta se muestra en rango, pero **sin los supuestos a la vista** | P1, P3 | Cognitive Bias, Tesler's Law |
| 4 | No se explican las bandas del puntaje (crítico ≥ 70…) | P1, P5 | Mental Model |
| 5 | Calidad: no hay arrastrar y soltar, no hay barra de avance hacia «aprobado», «Corregir» usa `window.prompt` y no hay lista de versiones | P2 | Jakob's Law, Goal-Gradient Effect, Zeigarnik Effect |
| 6 | La ficha familiar no se puede abrir desde la agenda de campo; no hay filtro «2026 sin visita», ni botón fijo abajo, ni respaldo sin conexión | P4 | Fitts's Law, Hick's Law, Doherty Threshold |
| 7 | En la vista pública, la alerta va dentro de la tarjeta y no arriba; no explica los niveles ni la fuente | P5 | Selective Attention, Von Restorff Effect |
| 8 | No hay un recorrido único para la demo | P6 | Peak-End Rule, Serial Position Effect |
| 9 | La marca de «datos sintéticos» solo aparece en la vista pública; el aviso de incendio pendiente no aparece en ninguna parte | todos | Requisito del prompt §3 |
| 10 | Hay jerga en pantalla: «ejecute make datos…», «sample», «SHA-256», «Qwen3 4B», «C2» y errores en inglés («Failed to fetch») | todos | Mental Model, Cognitive Load |
| 11 | No hay enlace para saltar al contenido; la confirmación de alertas no se cierra con Esc ni recibe el foco; varios botones miden menos de 44 px | todos | Fitts's Law (y WCAG 2.1 AA) |

---

## 1. Mapa de pantallas por perfil

| Perfil | Rol | Pantalla de entrada | Otras pantallas | Tarea principal en la app |
|---|---|---|---|---|
| **P1** Analista | funcionario | **Tablero** (P0) | Mapa y lista (P1) → Ficha del inmueble (P2) · Plan (P3) · Alertas (P6) · Preguntar (P7) | Decidir zonas, medida y orden, y justificarlo |
| **P2** Datos y calidad | funcionario | **Datos** (P5): cargar → revisar → aprobar → qué cambió | Versiones (dentro de P5) · Bitácora (dentro de P5) | Dejar un lote aprobado, con trazabilidad |
| **P3** Dirección | funcionario | **Resumen para decidir** (D1, *nueva*) | Plan, en modo lectura (P3) · Imprimir o proyectar | Aprobar el plan y entender el impacto en la población vulnerable |
| **P4** Campo | funcionario | **Agenda** (M1, celular) | Ficha del inmueble (resumen) · **Ficha familiar** (C2) | Llegar a la vivienda correcta con la ficha correcta |
| **P5** Ciudadanía | público | **Mi barrio** (C1, celular) | Alerta de su zona · Qué hacer | Saber el nivel de su zona y qué hacer |
| **P6** Jurado | cualquiera | **Recorrido de demo** (capa guiada sobre las pantallas) | Datos → Mapa y ficha → Plan y meta → Mi barrio | Ver todo en 5 minutos |

**Cómo se separan los perfiles:** P1 a P4 comparten el permiso «funcionario». El perfil cambia **el orden del menú y la pantalla de entrada**, no los permisos (PERFILES §0). Si se quiere que solo P2 apruebe lotes, eso es una decisión aparte (ver §10).

---

## 2. Navegación

**Entrada.** `/` muestra **«¿Qué va a hacer hoy?»** (nueva, S0) con 4 tarjetas grandes y un enlace. Lo elegido se guarda (`tp_perfil`) y se puede cambiar desde la cabecera.
- *Planear la prevención* (P1)
- *Cargar y revisar datos* (P2)
- *Revisar el resumen para decidir* (P3)
- *Salir a campo* (P4)
- Enlace: *Ver mi barrio* (P5)

**Cabecera:** siempre visible y la misma en todas las pantallas. Se elimina la cabecera duplicada de `calidad.html`.
```
[Territorio Previene]  [menú según el perfil ≤ 5]      [● Vista funcionario · Planear ▾] [IA local] [Preguntar]
```

**Menú por perfil** (máximo 5 entradas; la primera es la entrada del perfil, por Serial Position Effect). Lo que no está en el menú queda en «Más ▾»:

| Perfil | Menú en orden |
|---|---|
| P1 Planear | Tablero · Mapa · Plan · Alertas · Datos |
| P2 Datos | Datos · Versiones · Mapa · Tablero |
| P3 Decidir | Resumen · Plan · Mapa |
| P4 Campo (celular) | Barra inferior fija: **Agenda · Mapa · Ficha** |
| P5 Público | Sin menú: Mi barrio · Alertas de su zona · Acceso funcionarios |

**Marca de vista:** un chip permanente. «● Vista funcionario» va en azul institucional; «○ Vista pública · datos agregados» va en gris con borde. Así el usuario siempre sabe en qué vista está (requisito de privacidad del prompt §3).

---

## 3. Wireframes

Convenciones de los wireframes:
- `▲ ◆ ● ○` son niveles con palabra, color y forma.
- `[API]` es una cifra que viene de la API.
- `ⓘ` es una ayuda que se abre con un toque o con el foco.

### S0 · ¿Qué va a hacer hoy? (nueva)
```
┌──────────────────────────────────────────────────────────────┐
│ Territorio Previene              ● Vista funcionario          │
│ ¿Qué va a hacer hoy?                                          │
│ ┌──────────────┐┌──────────────┐┌──────────────┐┌───────────┐ │
│ │ map          ││ upload_file  ││ insights     ││ directions│ │
│ │ Planear la   ││ Cargar y     ││ Resumen para ││ Salir a   │ │
│ │ prevención   ││ revisar datos││ decidir      ││ campo     │ │
│ │ Zonas, medida││ [n] por      ││ Meta [API]   ││ [n] visitas│ │
│ │ y orden      ││ revisar      ││              ││ pendientes │ │
│ └──────────────┘└──────────────┘└──────────────┘└───────────┘ │
│ ¿Es ciudadano? → Ver cómo está mi barrio                      │
│ Datos sintéticos de demostración · Incendio: peso pendiente   │
└──────────────────────────────────────────────────────────────┘
```
- **Hick's Law y Choice Overload:** cuatro opciones, cada una con su tarea.
- **Zeigarnik Effect:** cada tarjeta muestra lo pendiente («[n] por revisar»).

### D1 · Resumen para decidir (P3; nueva, apta para proyectar)
```
┌ Resumen para decidir · lote [API] · Datos sintéticos ──── [Proyectar] [Imprimir] ┐
│ Atienda primero ZI-01, ZI-05 y ZI-04 (inundación).                               │
│ ┌ Personas en riesgo crítico ┐┌ De ellas ────────────────┐┌ Si se ejecuta el plan ─┐ │
│ │       [API]                ││ child_care [API] menores ││ [API]–[API] críticos   │ │
│ │ en [API] viviendas ▲       ││ elderly    [API] mayores ││ bajan de nivel         │ │
│ │                            ││ accessible [API] discap. ││ [API]–[API] personas   │ │
│ └────────────────────────────┘└──────────────────────────┘└───────────ⓘ supuestos┘ │
│ Supuestos de la meta: «efecto completo» supone que cada medida baja la            │
│ vulnerabilidad física según la regla; «mitad» supone la mitad de ese efecto.      │
│ Reubicar ([API] viviendas) es última opción y se cuenta aparte.                   │
│ Por medida: Mitigar [API] · Reubicar [API] · Vigilar [API] · Comunicar [API]      │
└───────────────────────────────────────────────────────────────────────────────────┘
```
- **Miller's Law y Cognitive Load:** 5 indicadores.
- **Chunking:** dos bloques, «personas» y «si se ejecuta el plan».
- **Cognitive Bias:** el rango va con sus supuestos al lado, nunca como un número solo.
- **Law of Prägnanz:** solo barras simples.
- **Aesthetic-Usability Effect:** el modo «Proyectar» usa tipografía de 20 px o más y oculta los controles.

### P0 · Tablero (P1, ajuste)
- **Arriba:** la frase de prioridad y 4 tarjetas (se mantienen).
- **Franja inferior:** pasa a un chip **«Pendientes: 3 ▾»** que se despliega con construcciones 2026 sin visita, hogares notificables y registros en cuarentena. Así el bloque superior queda en 7 cifras o menos.
- **Ayuda en «Crítico»:** ⓘ con «Crítico: 70 o más de 100 · Alto: 55 a 69,9 · Medio: 40 a 54,9 · Bajo: menos de 40».
- **Pie:** «Datos sintéticos · Incendio: peso de severidad pendiente de decisión».
- Leyes: **Pareto Principle** (las 5 zonas que concentran el impacto, arriba) y **Mental Model** (las bandas explicadas).

### P1/P2 · Mapa y ficha del inmueble (ajuste)
- **Filtros:** se agrupan en «Dónde» (localidad, barrio, zona), «Qué» (amenaza, nivel, medida) y «A quién» (vulnerables, 2026 sin visita). **Chunking** y **Law of Common Region.**
- **Nueva casilla:** «Construcciones 2026 sin visita vigente».
- **Ficha:** se mantiene el orden. Arriba van el nivel, la medida y «Con el plan», y abajo los avisos y la regla (**Serial Position Effect**). La regla cruda sigue en «Ver por qué se recomienda esta medida» (**Tesler's Law**).
- **Leyenda:** en la amenaza de incendio aparece «peso pendiente de decisión».

### P3 · Plan (ajuste)
- Bajo el rango de la meta va un bloque **«Supuestos de esta meta»**. La lista de supuestos se cierra con Ángel (ver §10).
- La columna Reubicar sigue separada: «Personas que salen de la zona». **Cognitive Bias.**
- Las filas de amenaza ZF (incendio) llevan el chip «Peso de incendio pendiente».

### P5 · Datos (P2, rediseño)
```
1 Cargar ──── 2 Revisar ──── 3 Aprobar ──── 4 Qué cambió
┌ Arrastre aquí sus archivos (CSV, XLSX o GeoJSON) o [Elegir archivos] ┐
│ Aceptamos nombres de columna distintos, tildes y mayúsculas.          │
└───────────────────────────────────────────────────────────────────────┘
Avance hacia «lote aprobado»  ███████████░░░  [n] de [m] decisiones resueltas
┌ Corregido solo [API] ┐ ┌ Para tener en cuenta [API] ┐ ┌ Necesita su decisión [API] ┐
                                                         │ EVT-0133 · fecha futura    │
                                                         │ [Aprobar tal cual] [Corregir ▾] [Excluir]
                                                         │  └ formulario en línea: campo, valor nuevo, motivo
[Aprobar y recalcular]  (desactivado: «Falta 1 decisión bloqueante: EVT-0133»)
Versiones: v2 (actual, aprobada 9 dic) · v1 (9 dic) [Ver qué cambió]
```
- **Jakob's Law:** arrastrar y soltar.
- **Postel's Law:** el texto de tolerancia a formatos.
- **Goal-Gradient Effect y Zeigarnik Effect:** la barra de avance y el contador de pendientes.
- **Selective Attention y Von Restorff Effect:** el bloqueante va en rojo y aislado.
- **Peak-End Rule:** el paso 4 cierra con «Lote aprobado · se recalcularon modelo y plan · [n] inmuebles cambiaron de nivel».
- El formulario en línea reemplaza a `window.prompt`.
- El motivo del bloqueo se ve en pantalla, no solo como `title`.
- **Versiones:** la lista sale de `GET /api/lotes`. «Volver a una versión» **necesita un endpoint nuevo**, que el contrato no permite: se deja como decisión (§10).

### M1 · Agenda de campo (P4, 390 px)
```
┌──────────────────────────────┐
│ Agenda · [n] visitas         │
│ (●Todas) (2026 sin visita)   │  ← 2 filtros (Hick's Law)
│ Localidad: [Todas ▾]         │
│ ┌──────────────────────────┐ │
│ │ 1  ▲ Crítico             │ │  ← nivel y motivo arriba (Serial Position Effect)
│ │ Construcción 2026 sin    │ │
│ │ visita técnica           │ │
│ │ Las Garzas · Calle [API] │ │
│ │ [Cómo llegar][Ficha fam.]│ │  ← 48 px
│ └──────────────────────────┘ │
│ Agenda guardada 10:42 · sin conexión se ve igual │
├──────────────────────────────┤
│ [ Siguiente visita → ]       │  ← barra fija al alcance del pulgar (Fitts's Law)
│  Agenda · Mapa · Ficha       │
└──────────────────────────────┘
```
- **Ficha familiar** se abre desde la tarjeta: genera e imprime la C2.
- **Doherty Threshold y sin conexión:** la agenda se guarda en el equipo. Si falla la red, la tarjeta dice «Sin conexión: mostrando la agenda guardada a las 10:42».
- **Parkinson's Law:** «Marcar visitada» es un solo toque, sin formulario.

### C1 · Mi barrio (P5, 390 px)
```
┌──────────────────────────────┐
│ ○ Vista pública · datos por zona │
│ ⚠ Alerta de lluvia en su zona │  ← arriba de todo si existe (Selective Attention)
│ ¿Cómo está mi barrio?         │
│ [🔍 Buscar barrio      ]      │
│ Las Garzas · Localidad Norte  │
│ Riesgo predominante: ◆ Alto   │
│ «Alto quiere decir: hay       │  ← nivel en palabras de todos los días (Mental Model)
│ viviendas con riesgo          │
│ importante; prepárese y siga  │
│ las recomendaciones.»         │
│ Qué hacer: (Antes)(Durante)(Después) │
│ Mapa de su zona (sin casas)   │
│ Esta página no muestra casas  │  ← tranquiliza: no está marcado (Cognitive Bias)
│ ni personas: solo totales por │
│ zona; si son menos de 5, dice │
│ «menos de 5».                 │
│ Fuente: datos sintéticos del  │
│ reto · fecha del lote [API]   │
└──────────────────────────────┘
```

### Recorrido de demo (P6; capa opcional, `?demo=1`)
Una franja pequeña abajo: **«Paso 2 de 5 · Así detectamos los errores del archivo → [Siguiente]»**. Los pasos son:
1. Datos sucios
2. Calidad y cuarentena (momento pico)
3. Mapa y por qué es crítico
4. Plan y meta en rango
5. Mi barrio y privacidad (cierre)

Leyes:
- **Peak-End Rule:** el pico y el cierre se eligen a propósito.
- **Serial Position Effect:** empieza con la pregunta y termina con la cifra.
- **Hick's Law:** un solo camino.
- La capa se cierra con Esc y no tapa los controles.

### C2 · Ficha familiar (ajuste del HTML que genera la API)
- Se quita «(C2)» del texto visible.
- «lote sample v1» pasa a «Datos del [fecha]».
- Se agrega «Datos sintéticos de demostración».
- Se mantiene la hoja A4 en blanco y negro.

---

## 4. Sistema visual

Se mantiene el sistema actual: tokens de Stitch, Public Sans, nivel con forma, color y palabra, polígonos de `estilos_mapa.json` y el azul `#0F4C81`. Los cambios son estos:
- **Botones:** `min-height: 44px` en todos (48 px en celular), por **Fitts's Law** y WCAG 2.5.5.
- **Chip de vista:** dos variantes, funcionario (relleno) y pública (borde).
- **Componente «Supuestos» (ⓘ):** se despliega en su lugar, no como tooltip, para que funcione con el teclado y en celular.
- **Barra de avance:** con texto «[n] de [m]» además del color.
- **Pie común:** «Datos sintéticos de demostración · Incendio: peso pendiente de decisión».
- **Modo «Proyectar»:** escala 125 %, oculta los controles y deja contraste AA.

---

## 5. Microcopy (reemplazos)

| Hoy | Propuesta |
|---|---|
| «No se pudieron cargar los datos (ejecute make datos modelo plan)» | «Todavía no hay resultados calculados. Pida al equipo de datos que apruebe un lote.» El comando queda en «Detalle técnico». |
| «Failed to fetch» | «No hay conexión con el servidor. Revise la red e intente de nuevo.» |
| «Lote en revisión · lote sample» | «Datos en revisión · lote de ejemplo» |
| «Huella SHA-256» | «Huella de verificación (prueba que el original no cambió)» |
| «IA local · QWEN3 4B · Apple M5» | «IA local en este equipo · 0 envíos a internet». El modelo se ve al pasar el cursor. |
| «Esta vista requiere rol funcionario» | «Esta pantalla es para funcionarios. Si es ciudadano, vea cómo está su barrio.» |
| «Solo construcciones nuevas» | «Construcciones 2026 sin visita vigente» |
| Puntaje sin contexto | «88,7 de 100 · Crítico (70 o más)» |

---

## 6. Estados (texto de cada uno)

- **Carga:** «Cargando [qué]…», con spinner y `aria-live`.
- **Vacío:** «Ningún [elemento] cumple estos filtros» y botón [Quitar filtros].
- **Error:** el de §5 y botón [Reintentar].
- **Sin permisos:** el de §5 y enlace a Mi barrio.
- **Lote bloqueado:** «No se puede aprobar todavía: falta resolver [n] decisión(es) bloqueante(s). La primera es [id · motivo].»
- **Cuarentena sin pendientes:** «Todo revisado. Puede aprobar y recalcular.»
- **Sin conexión:**
  - En el mapa (ya existe): «Sin conexión: se muestran solo zonas y cauces».
  - En la agenda: «mostrando la agenda guardada a las [hora]».
  - En lo público: «No hay conexión; intente de nuevo».

---

## 7. Pantallas para generar en Stitch

Proyecto existente `6826472169028159254`, reutilizando su sistema de diseño.

| Orden | Pantalla | Tipo | Prompt base |
|---|---|---|---|
| 1 | S0 ¿Qué va a hacer hoy? | nueva | Wireframe S0 y §2 |
| 2 | D1 Resumen para decidir (normal y «Proyectar») | nueva | Wireframe D1 |
| 3 | P5 Datos v2 (arrastrar, avance, corrección en línea, versiones) | edición de P5 | Wireframe P5 |
| 4 | M1 Agenda v2 (filtros, ficha familiar, barra fija, sin conexión) | edición de M1 | Wireframe M1 |
| 5 | C1 Mi barrio v2 (alerta arriba, nivel explicado, fuente, aviso de privacidad) | edición de C1 | Wireframe C1 |
| 6 | P0 Tablero v2 (chip «Pendientes», ayuda de bandas, pie) | edición de P0 | §3 P0 |
| 7 | Capa «Recorrido de demo» | componente | §3 Recorrido |

Cada prompt agrega lo mismo:
- «Español de Colombia, lenguaje llano, nivel con palabra, color y forma».
- «Datos sintéticos de demostración».
- «botones de 44 px o más».
- «sin cifras inventadas: use [dato de la API]».

---

## 8. Checklist de leyes por pantalla

| Pantalla | Ley | Cómo se aplica | Perfil |
|---|---|---|---|
| S0 | Hick's Law · Choice Overload | 4 tareas, sin menú completo | P1–P4 |
| S0 | Zeigarnik Effect | Pendientes en cada tarjeta | P2, P4 |
| Cabecera | Jakob's Law | La misma cabecera en todas; marca a la izquierda y acciones a la derecha | todos |
| Cabecera | Serial Position Effect | La primera entrada del menú es la tarea del perfil | P1–P4 |
| D1 | Miller's Law · Cognitive Load | 5 indicadores | P3 |
| D1 | Chunking | Bloques «personas» y «si se ejecuta el plan» | P3 |
| D1, P3 | Cognitive Bias | Rango con supuestos; Reubicar aparte | P1, P3 |
| D1 | Law of Prägnanz · Aesthetic-Usability Effect | Barras simples; modo proyectar | P3, P6 |
| P0 | Pareto Principle | Las 5 zonas con más impacto arriba | P1 |
| P0, C1 | Mental Model | Bandas y niveles explicados con palabras | P1, P5 |
| P1 | Chunking · Law of Common Region | Filtros agrupados en Dónde, Qué y A quién | P1 |
| P2 | Serial Position Effect · Tesler's Law | Medida arriba; regla a un paso | P1 |
| P5 | Jakob's Law · Postel's Law | Arrastrar y soltar; tolerancia a formatos | P2 |
| P5 | Goal-Gradient Effect · Zeigarnik Effect | Barra «[n] de [m]» hacia aprobado | P2 |
| P5 | Selective Attention · Von Restorff Effect | Bloqueante en rojo y aislado | P2 |
| P5 | Peak-End Rule | Cierre con «qué se recalculó» | P2, P6 |
| M1 | Fitts's Law | Botones de 48 px; barra fija abajo | P4 |
| M1 | Hick's Law | 2 filtros | P4 |
| M1 | Doherty Threshold | Agenda guardada; respuesta inmediata sin red | P4 |
| M1 | Parkinson's Law | «Marcar visitada» con un toque | P4 |
| C1 | Selective Attention | Alerta arriba de todo | P5 |
| C1 | Cognitive Bias | «Esta página no muestra casas ni personas» | P5 |
| C1 | Fitts's Law | Áreas táctiles de 48 px | P5 |
| Demo | Peak-End Rule · Serial Position Effect · Hick's Law | Un camino; pico en calidad; cierre en privacidad | P6 |

---

## 9. Checklist de accesibilidad y privacidad (cómo se verificará)

| Qué | Cómo |
|---|---|
| Contraste AA | Script con la fórmula WCAG sobre los pares de color de `tokens.css` y `estilos_mapa.json` (texto sobre chips de nivel) |
| Teclado | Recorrido con Tab por cada pantalla; Esc cierra la ficha, el asistente, la confirmación de alertas y el recorrido; foco visible; enlace «Saltar al contenido» |
| 390 px | `scrollWidth ≤ 390` en S0, M1, C1 y D1; texto de 16 px o más en C1 y M1 |
| 44 px | Script que mide `getBoundingClientRect` de botones y enlaces de acción |
| Supresión k < 5 | Prueba: ningún conteo de 1 a 4 en las respuestas públicas (`tests/test_app.py` y `tests/test_privacidad.py`) |
| Ni ids ni teléfonos en lo público | Prueba existente: claves y textos `INM-`, `HOG-` y teléfono, en JSON y en el DOM de C1 |
| Vista visible | Prueba: cada página tiene el chip de vista |
| Datos sintéticos e incendio | Prueba: el pie común está en todas las páginas |

---

## 10. Supuestos y decisiones del equipo

1. **Peso de incendio:** pendiente de Ángel. La interfaz solo lo anuncia y no cambia ni cifras ni etiquetas.
2. **Supuestos de la meta:** el texto de D1 y P3 se arma con DISENO §3.4 y §12. Ángel confirma la redacción final.
3. **Volver a una versión de lote:** necesita un endpoint nuevo (`POST /api/lotes/{id}/activar`). El contrato dice que no se cambien los endpoints. ¿Se agrega o se deja la lista solo para consulta?
4. **Permisos por perfil:** hoy P1 a P4 tienen los mismos permisos. ¿Solo P2 aprueba lotes?
5. **Acceso de funcionario:** la demostración entra con un token de prueba sin contraseña. Es aceptable para el hackatón, no para producción.
6. **P3 con o sin inmuebles:** se propone que D1 muestre solo agregados, pero que P3 pueda abrir el mapa.
