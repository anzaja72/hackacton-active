# Territorio Previene — Análisis crítico y diseño de la solución

> **Estado:** diseño previo a la construcción. Los resultados del §3 son **PRELIMINARES**: salen de `modelo_prototipo.py` corrido sobre el sample (datos 100 % sintéticos). Los pesos y umbrales son una propuesta para validar con el mentor en la Mentoría 1.
> Fecha: 9 dic 2026 · Carpeta: `/workspace/missions/HACKATON-territorio-previene-2026-12-09/`
> Reproducir: `python -m venv .venv && .venv/bin/pip install pandas shapely && .venv/bin/python modelo_prototipo.py` → `resultados_preliminares/`

---

## 1. Auditoría de datos (cifras calculadas con pandas/shapely)

### 1.1 Errores que el enunciado declara (todos confirmados)

| Error declarado | Verificado | Detalle / ids |
|---|---|---|
| 5 duplicados | **Sí, 5 filas idénticas** en todas las columnas | INM-00033, INM-00122, INM-00210, INM-00307, INM-00739 (copias al final del archivo, filas 911-915). 915 → 910 inmuebles |
| 3 lat/lon invertidas | **Sí** (latitud ≈ −74, longitud ≈ 10.9) | INM-00067 (ZI-01), INM-00142 (ZI-02), INM-00259 (ZI-04). Tras intercambiarlas caen en su zona |
| 6 barrios en MAYÚSCULAS | **Sí** | INM-00020 y INM-00083 «LA ESPERANZA», INM-00045 «VILLA DEL SOL», INM-00296 «VILLA PARAÍSO», INM-00483 «ALTO BONITO», INM-00590 «LOMA VERDE». Ojo: `.title()` rompe «Villa del Sol»; hay que normalizar contra el catálogo canónico (casefold) |
| 37 vacíos material/estado | **Sí: 15 material + 22 estado = 37 inmuebles distintos** (ninguno tiene ambos vacíos) | material: INM-00028, 043, 088, 117, 130, 145, 260, 414, 419, 478, 479, 501, 516, 545, 772 · estado: INM-00020, 150, 185, 249, 318, 339, 353, 378, 380, 407, 417, 528, 533, 563, 579, 607, 610, 769, 790, 804, 830, 840 |
| 41 construcciones 2026 en zona de amenaza, la mayoría sin visita | **Sí: 41, todas informales; 30 nunca visitadas** | Por nivel del sitio: 21 alta, 16 media, 4 baja. Por zona: ZD-01/02/03 = 5 c/u, ZD-04 = 4, ZI-01/05/07 y ZD-05 = 3 c/u, ZI-02/03/04/06 = 2 c/u, ZF-01/02 = 1 c/u. **De las 11 «visitadas», 9 tienen la visita antes de 2026** (antes de que existiera la construcción) → solo 2 tienen visita vigente; **39 de 41 sin visita vigente** |

### 1.2 Hallazgos adicionales (no declarados)

1. **`codigo_predial` pierde precisión si se lee como número.** Tiene 17 dígitos; pandas lo lee como float. **En el Excel ya está corrompido**: 505 filas del xlsx tienen el predial distinto al del CSV (p. ej. …46924 → …46928). Regla: leer siempre el CSV con `dtype=str`; no usar el xlsx como fuente.
2. **Visitas anteriores a la construcción: 27 inmuebles** tienen `fecha_ultima_visita` con año < `anio_construccion_aprox`. Esa visita no evaluó la edificación actual → se trata como «sin visita vigente».
3. **23 inmuebles sin hogares** (num_hogares = 0, num_personas = 0), **todos de uso Comercial** (14 informales, 9 formales). No son error, pero no pueden reubicarse «familias» ahí; quedan con riesgo físico y sin exposición social.
4. **Inmuebles ↔ hogares cuadran exactamente**: 1.220 hogares, 0 huérfanos, 0 ids duplicados; en los 887 inmuebles con hogares, num_hogares, num_personas, menores_5, adultos_mayores y discapacidad coinciden con la suma de hogares. Totales: **4.560 personas, 865 menores de 5, 431 adultos mayores, 85 con discapacidad**.
5. **Subgrupos se solapan**: en 8 hogares (y 1 inmueble) menores+mayores+discapacidad > num_personas. Es plausible (un adulto mayor con discapacidad cuenta dos veces) → nunca sumar subgrupos como «personas».
6. **`nivel_amenaza` es casi una función de la distancia (doble conteo):**
   - Inundación: alta = 0–90 m, media = 91–220 m, baja = 221–388 m del cauce (cortes limpios; Spearman −0,88).
   - Incendio: alta 0–68 m, media 42–213 m, baja 133–241 m de la vegetación (Spearman −0,80).
   - Deslizamiento: pendiente vs nivel solo Spearman 0,62 (alta 18,8–54,6 %, baja 4–38,7 %) → el nivel aporta información propia (geología).
7. **Atributo vs polígono:** 7 inmuebles cuyo `nivel_amenaza` no coincide con el polígono que los contiene: INM-00056 e INM-00422 (alta en polígono media), INM-00481, INM-00704, INM-00844 (media en polígono alta), INM-00065 e INM-00860 (media fuera del polígono). Los 151 de nivel «baja» quedan fuera de los polígonos (los polígonos solo son alta y media).
8. **Multiamenaza real:** el polígono media de ZD-04 se superpone con ZI-05 (13,3 % del área de ZD-04). **19 inmuebles** están dentro del polígono de otra zona: 11 de ZD-04 también en ZI-05, 8 de ZI-05 también en ZD-04. Ningún inmueble trae dos `tipo_amenaza` en el atributo; solo se detecta por geometría.
9. **Barrios repartidos en dos zonas:** Las Garzas (ZI-07 y ZF-02) y Puerto Nuevo (ZI-06 y ZF-02). Cada zona pertenece a una sola localidad.
10. **Campos específicos por tipo:** distancia_cauce solo existe en inundación (480/480), distancia_vegetacion solo en incendio (90/90), tiene_muro solo en deslizamiento (340/340). Los vacíos de esas columnas son «no aplica», **no** vacíos por imputar.
11. **85 inmuebles con `fecha_ultimo_evento` anterior al año de construcción** (evento en el sitio antes de la casa actual). `eventos_previos` > 0 ⇔ fecha presente (consistente).
12. **Evento con fecha futura:** EVT-0133 (ZF-02, incendio) fechado **2026-12-13**, posterior a hoy (9 dic 2026). Marcar y excluir de métricas históricas.
13. **Eventos:** 140, ids EVT-0001…0140 sin duplicados, sin vacíos; tipo de evento coherente con el tipo de zona en 140/140; lluvia 0 en los 19 incendios y 31–154,6 mm/24 h en los demás. **117/140 caen dentro de un polígono de su zona** (23 en la franja baja). Por zona: ZI-05 = 15, ZF-01 = 14, ZD-04 = 12, ZD-02/ZD-03/ZI-01/ZI-04 = 11, ZD-01/ZD-05 = 10, ZI-02/ZI-07 = 9, ZI-06 = 7, ZI-03/ZF-02 = 5.
14. **Las zonas de incendio tienen la mayor tasa de eventos**: 21,1 eventos por 100 inmuebles (ZF) vs 15,9 (ZD) y 14,0 (ZI); ZF-01 = 28 por 100. Importa para comparar amenazas (§2.4).
15. **Hogares:** acepta_notificaciones = True en **992 de 1.220** (228 no); SISBÉN A 373, B 485, C 271, D 48, Sin encuesta 43; tenencia: posesión sin título 446, propia 415, arriendo 294, familiar 65. Teléfonos enmascarados con patrón válido en 1.220/1.220 (3 colisiones de máscara, normal).
16. **GeoJSON:** 35 features, EPSG:4326, 28 polígonos válidos (alta+media por cada una de las 14 zonas) + 7 LineString de cauce (solo zonas ZI). El polígono alta está contenido en el media en las 14 zonas (en las ZI comparte borde). Umbral de lluvia: 20–40 mm/h en ZI y ZD; vacío en ZF (correcto).
17. **Lluvia:** 4 estaciones × 720 horas (1–30 sep 2026), sin vacíos, duplicados ni negativos; cada zona la cubre exactamente una estación. Máximos: EST-01 31,9; EST-02 38,0; EST-03 43,0; EST-04 47,0 mm/h.
18. **Excel:** mismas tablas y columnas que los CSV (sin GeoJSON); único desajuste real: el predial corrupto (punto 1).

El informe de limpieza fila por fila está en `resultados_preliminares/informe_limpieza.csv` (85 registros: 5 duplicados, 3 coordenadas, 6 barrios, 15 + 22 vacíos, 27 visitas anteriores a la construcción, 7 incoherencias de nivel).

### 1.3 Reglas de limpieza decididas
> **Actualización:** estas reglas ya no son una limpieza única: pasan a ser un **componente del producto** (§13), con las reglas en `config/reglas_calidad.yaml` y no en el código. Lo de abajo es el criterio base que ese componente aplica.
- Duplicados exactos: se quita la segunda aparición; se registra.
- Coordenadas: si lat < 0 y lon > 0, se intercambian; se verifica que el punto quede dentro de su zona o su franja.
- Barrio: normalización contra el catálogo canónico (casefold), no `.title()`.
- Vacíos material/estado: **peor categoría** (Materiales recuperados / Malo) + bandera `incierto=True` visible en la ficha y en la lista. Sensibilidad: si se imputara la moda en vez del peor valor, cambian de nivel 12 inmuebles (críticos 153 → 148).
- Nunca se imputan las columnas «no aplica» por tipo.
- `visita_vigente = visita existe y año_visita ≥ año_construcción`.
- Incoherencia atributo/polígono: se usa el atributo (lo da la entidad) y se marca para revisión en campo.
- Evento futuro EVT-0133: se marca y no entra en series históricas (en el componente: cuarentena hasta que el funcionario lo corrija o lo apruebe).

---

## 2. Modelo de riesgo explicable (0–100)

### 2.1 Estructura
```
R = 100 × √( A × V )                      media geométrica: sin amenaza o sin vulnerabilidad no hay riesgo
V = 0,55 · VF + 0,45 · VS                 física + social/exposición
```
La media geométrica evita que un factor «gane» por multiplicación en cadena (A×V×E con E→0) y mantiene el criterio de la Ley 1523 (amenaza × vulnerabilidad, con la exposición dentro de VS).

**Niveles (umbrales fijos, no cuantiles):** crítico ≥ 70 · alto 55–69,9 · medio 40–54,9 · bajo < 40.

### 2.2 Amenaza A ∈ [0,1], normalizada por tipo, sin doble conteo — resuelve (iv)
- El `nivel_amenaza` del sitio fija la **banda**: alta [0,70–1,00], media [0,40–0,70], baja [0,10–0,40].
- La variable continua del tipo solo **afina la posición dentro de la banda** (no suma aparte):
  inundación `1 − d_cauce/300`; deslizamiento `pendiente/45`; incendio `1 − d_veg/200` (recortadas a [0,1]).
- **Multiamenaza:** si el inmueble cae en el polígono de otra zona (19 casos), `A = 1 − (1−A₁)(1−A₂)`, con A₂ = centro de banda del polígono secundario.
- Los eventos de zona **no** entran en A, para poder validar contra ellos sin circularidad.

### 2.3 Vulnerabilidad física VF ∈ [0,1] (pesos por tipo, suman 1)
| Variable | Valor | Inundación | Deslizamiento | Incendio |
|---|---|---|---|---|
| material | concreto 0,2 · mixto 0,5 · bahareque 0,7 · madera 0,8 · recuperados 1,0 | 0,25 | 0,25 | 0,35 |
| estado estructural | bueno 0 · regular 0,5 · malo 1 | 0,25 | 0,25 | 0,25 |
| ocupación informal | 1/0 | 0,15 | 0,15 | 0,15 |
| eventos previos | min(n,4)/4 | 0,15 | 0,15 | 0,25 |
| sin alcantarillado | 1/0 | 0,10 | 0,05 | — |
| un solo piso (sin refugio vertical) | 1/0 | 0,10 | — | — |
| sin muro de contención | 1/0 | — | 0,15 | — |

### 2.4 Vulnerabilidad social y exposición VS ∈ [0,1] — resuelve (vi)
| Variable | Valor | Peso |
|---|---|---|
| personas (exposición) | min(personas/8, 1) | 0,25 |
| menores de 5 | min(n/2, 1) | 0,15 |
| adultos mayores | min(n/2, 1) | 0,15 |
| personas con discapacidad | min(n, 1) | 0,15 |
| SISBÉN (peor hogar del inmueble) | A 1 · B 0,7 · C 0,4 · D 0,1 · sin encuesta 0,7 | 0,20 |
| tenencia (peor hogar) | posesión sin título 1 · arriendo/cedida 0,6 · propia 0,2 | 0,10 |

Niños, mayores y discapacidad suman 0,45 del peso de VS de forma explícita, a propósito: es el criterio de más peso (25 %) y el de desempate.

### 2.5 Explicación por inmueble (requisito 5)
Contrafactual por variable: «si esta variable estuviera en su mejor valor, el puntaje bajaría X puntos». Se guardan las 3 que más suben el puntaje (`explicacion_top3`), p. ej. INM-00786: «nivel_amenaza_sitio +32,6; estado +8,1; personas +6,5». La ficha muestra además A, VF, VS y las banderas (incierto, construcción 2026, visita vigente, incoherencia de nivel).

### 2.6 Priorización
`impacto = R/100 × (personas + menores_5 + adultos_mayores + discapacidad)`: cada persona vulnerable cuenta doble. La lista de inmuebles se ordena por R y desempata por impacto; los grupos del plan se ordenan por impacto.

---

## 3. Resultados preliminares (sample, PRELIMINAR)

Archivos en `resultados_preliminares/`: `resultados_inmuebles.csv` (id_inmueble, puntaje, nivel, posición, A, VF, VS, explicación, medida, regla, banderas, post-plan), `plan_por_grupo.csv`, `distribucion_por_nivel.csv`, `top_zonas.csv`, `meta_y_sensibilidad_efecto.csv`, `sensibilidad_pesos.csv`, `validacion_por_zona.csv`, `validacion_calibracion_por_nivel.csv`, `vista_publica_zona_nivel.csv`, `informe_limpieza.csv`, `resumen.json`.

### 3.1 Distribución
Puntaje: mín 13,2 · mediana 55,6 · máx 88,8.

| Nivel | Inmuebles | Personas | Menores 5 | Adultos mayores | Discapacidad |
|---|---|---|---|---|---|
| Crítico | 153 | 940 | 193 | 100 | 18 |
| Alto | 317 | 1.670 | 325 | 160 | 33 |
| Medio | 259 | 1.166 | 202 | 100 | 21 |
| Bajo | 181 | 784 | 145 | 71 | 13 |

Por tipo, los críticos son 111 de inundación, 40 de deslizamiento y **solo 2 de incendio** (ver riesgo abierto R2). De los 37 inciertos, 10 quedan críticos y 16 altos.

### 3.2 Top de zonas por impacto
| Zona | Puntaje medio | Críticos | Personas en crítico | Impacto |
|---|---|---|---|---|
| ZI-01 | 58,7 | 27 | 199 | 421,3 |
| ZI-05 | 56,4 | 12 | 83 | 374,0 |
| ZI-04 | 56,9 | 18 | 99 | 353,6 |
| ZD-04 | 55,6 | 11 | 59 | 275,7 |
| ZD-01 | 54,1 | 13 | 99 | 275,6 |
| ZD-03 | 50,9 | 6 | 25 | 252,1 |
| ZI-07 | 61,7 | 22 | 128 | 245,8 |

### 3.3 Plan preliminar
53 grupos (zona × tipo × medida): mitigar 404 inmuebles, reubicar 36 (219 personas; 28 de inundación, 8 de deslizamiento), vigilar/controlar ocupación 54 (39 por regla R1 de construcción 2026, 15 por R4), comunicar 416. Reubicar 36 viviendas al costo de referencia ficticio = 36 × 135.000.000 = 4.860.000.000 COP.

### 3.4 Meta de reducción y sensibilidad — resuelve (ii)
| Escenario | Críticos que bajan de nivel | de ellos reubicados | Personas que salen de crítico | Registros vulnerables que salen* |
|---|---|---|---|---|
| Efecto completo | **136 de 153** | 36 | 849 de 940 | 286 de 311 |
| Mitad del efecto | **109 de 153** | 36 | 641 de 940 | 200 de 311 |

\*menores + mayores + discapacidad (una persona puede contar en dos grupos).
Los 17 críticos que no bajan son los que reciben «vigilar» (construcciones 2026 sin visita): no se les asigna efecto hasta la visita.
**La meta se debe presentar como rango (109–136 inmuebles; 641–849 personas), no como un número.**

Sensibilidad de pesos: con V = 70/30 cambian de nivel 81 inmuebles (críticos 158); con 40/60, 123 (críticos 146). Con vacíos imputados por moda, 12.

### 3.5 Validación contra eventos (calculada) — resuelve (ii)
- **A nivel de inmueble** (modelo recalculado **sin** `eventos_previos`, para no ser circular): AUC frente a «≥ 2 eventos previos» = **0,578** (inundación 0,568; deslizamiento 0,568; incendio 0,494). Solo la amenaza: 0,624. Calibración monotónica: tienen ≥ 2 eventos el **56,8 %** de los críticos, 52,1 % de los altos, 42,4 % de los medios y 38,6 % de los bajos.
- **A nivel de zona** (14 zonas): **no valida.** Spearman puntaje medio vs nº de eventos = −0,04; vs eventos por 100 inmuebles = −0,33; vs personas afectadas = −0,51. Pero los propios eventos de zona son inestables: el conteo 2015–2020 vs 2021–2026 por zona tiene Spearman 0,11, y la media de `eventos_previos` por zona tampoco se relaciona con los eventos de zona (−0,29). Con 14 zonas y esa inestabilidad, la serie de zona no sirve como verdad de terreno.
- **Cómo decirlo en el pitch:** «Validamos en el inmueble, donde hay 910 casos: el modelo ordena bien, pero con señal moderada (AUC 0,58). A nivel de zona los eventos del sample no son estables en el tiempo, así que no forzamos el modelo a reproducirlos». Es honesto y le gana al equipo que «valida» con los mismos eventos que metió en el modelo.

---

## 4. Plan de prevención: reglas, orden e indicadores

### 4.1 Reglas de medida (por inmueble → se agrupan por zona × tipo × medida) — resuelve (i), (iii), (v)
| Regla | Condición | Medida |
|---|---|---|
| R1 | Construcción 2026 sin visita vigente | **Vigilar y controlar ocupación** + visita técnica prioritaria (cubre el bonus «detección de construcciones nuevas») |
| R2 | Crítico **y no mitigable** y con personas: deslizamiento alta con pendiente ≥ 40 %, informal o estado malo y ≥ 2 eventos; o inundación alta a ≤ 30 m del cauce con ≥ 2 eventos | **Reubicar** (última opción) |
| R2b (bonus costeo) | Costo de mitigar el inmueble > 135 M (costo de reubicar) | Reubicar |
| R3 | Crítico o alto, mitigable | **Mitigar**: inundación → limpieza/canalización de cauce + mejoramiento si estado ≠ bueno; deslizamiento → muro + drenaje + mejoramiento; incendio → franja cortafuego + mejoramiento |
| R4 | Amenaza alta sin visita vigente (resto) | Vigilar + visita |
| R5 | Medio o bajo | **Comunicar** a las familias: plan familiar, rutas, alertas por zona |

La reubicación **no** se elige porque baje más el puntaje: la eligen reglas de no mitigabilidad. Su efecto se reporta aparte («personas que salen de la zona»), no como «riesgo 0».

### 4.2 Efecto de cada medida (cambia variables de entrada, no el puntaje directo)
| Medida | Cambio en las variables | Justificación | Sensibilidad (mitad) |
|---|---|---|---|
| Mejoramiento estructural | estado → bueno | Es lo que compra el mejoramiento | estado → regular |
| Muro + drenaje en ladera | sin_muro → 0, alcantarillado/drenaje → 1, A baja ½ banda | El muro reduce la probabilidad de falla local, no la pendiente | ¼ banda |
| Canalización/limpieza de cauce | A baja 1 banda | Equivale a pasar de franja alta a media | ½ banda |
| Franja cortafuego | A baja 1 banda | Aleja efectivamente la vegetación | ½ banda |
Todos los factores son supuestos declarados; el mentor puede cambiarlos en un archivo de configuración (`config/pesos.yaml`).

### 4.3 Orden de intervención
1) Grupos con críticos por impacto (personas vulnerables ponderadas); 2) vigilancia de construcciones 2026 en paralelo (barata: 350.000 COP por visita); 3) altos; 4) comunicación a medios y bajos. Desempate: más menores de 5 + discapacidad.

### 4.4 Indicadores exigidos
Inmuebles y personas por nivel; menores de 5, adultos mayores y discapacidad en crítico; meta: inmuebles críticos y personas que bajan de nivel (rango por sensibilidad); además: nuevas 2026 sin visita vigente, % inciertos, hogares notificables (992).

---

## 5. Privacidad (Ley 1581 de 2012) — resuelve (vii)
- **Rol público:** solo agregados por zona/barrio y nivel; **supresión k < 5** (en el sample se suprimen 57 celdas de la tabla zona × nivel); los puntos del mapa público se muestran como polígonos o hexágonos, nunca inmuebles.
- **Rol funcionario:** ve inmuebles, puntajes y la ficha; nunca ve teléfonos completos (solo el enmascarado).
- **Ficha familiar:** la genera e imprime el funcionario; la familia no tiene acceso al sistema.
- **Notificaciones a un hogar:** solo `acepta_notificaciones = True`; las alertas generales por zona no tienen esa restricción. Simuladas (log), sin números reales.
- Minimización: la API pública nunca devuelve campos de hogar; `hogares.csv` solo lo lee el backend.
- Roles de demo con tokens fijos en `.env` de ejemplo (sin servicio pago de autenticación).
- **Limpieza de datos (§13):** cargar un lote, ver la pantalla de calidad, aprobar o corregir la cuarentena y descargar el informe son acciones **solo del rol funcionario**. El informe de calidad completo trae ids de inmuebles y hogares, así que no es público. La vista pública solo puede ver un resumen con **conteos por regla** (sin ids, sin datos de hogares, sin teléfonos) y con la misma supresión k < 5. Los originales y la cuarentena quedan en almacenamiento que solo lee el backend.

## 6. Arquitectura y estándares — resuelve (viii)
- **Backend:** Python 3.11 + FastAPI (OpenAPI/Swagger automático) + pandas/shapely; datos en archivos (CSV/GeoJSON) o SQLite. Sin base de datos paga.
- **Frontend:** HTML + Leaflet + OpenStreetMap; sin build pesado.
- **Modelo:** fórmula ponderada en un módulo puro (`risk_model.py`) + `config/pesos.yaml`; se recalcula en < 1 s.
- **Estándares:** GeoJSON RFC 7946 (EPSG:4326), API REST documentada con OpenAPI 3, CSV UTF-8.
- **Endpoints mínimos:** `GET /api/zonas` (GeoJSON), `GET /api/inmuebles?zona=&barrio=&localidad=&tipo=&nivel=` (funcionario), `GET /api/inmuebles/{id}` (explicación), `GET /api/plan`, `GET /api/indicadores`, `GET /api/publico/resumen` (agregado k≥5), `GET /api/alertas?desde=&hasta=` (bonus), `GET /api/ficha/{id}` (funcionario, bonus), y los endpoints de lotes de calidad de arriba.
- **Componente de limpieza (§13):** módulo `src/limpieza/` con un motor de reglas guiado por `config/reglas_calidad.yaml`, almacenamiento por lote (`lotes/<id>/originales|limpios|cuarentena|bitacora_cambios.csv|informe_calidad.json`) y el mismo pipeline para el sample y para cargas nuevas. Se agrega a la API: `POST /api/lotes` (carga CSV/XLSX/GeoJSON), `GET /api/lotes/{id}/calidad`, `GET /api/lotes/{id}/cuarentena`, `POST /api/lotes/{id}/cuarentena/{registro}` (aprobar o corregir un registro), `POST /api/lotes/{id}/aprobar` y `GET /api/lotes/{id}/informe?formato=csv|json`; todos son rol funcionario, salvo `GET /api/publico/calidad` (solo conteos). Mismo stack: Python, pandas, shapely y pyyaml; sin servicios pagos.
- **Despliegue:** local con `docker compose up` o `uvicorn`; opcional un hosting gratis solo si el reglamento pide URL.

## 7. Integración institucional (para el documento de ≤ 3 páginas)
- **Catastro:** unión por `codigo_predial` (siempre como texto); informales sin predio → id propio + geometría; actualización por carga periódica del avalúo/área.
- **SISBÉN IV:** el sistema solo consume el **grupo** (A–D), nunca la ficha; intercambio por convenio y con finalidad declarada.
- **POT:** las zonas de amenaza se cargan como capas GeoJSON/Shapefile de la entidad; la ronda hídrica y suelos de protección alimentan la regla R2.
- **Atención de emergencias:** exportar eventos y alertas en GeoJSON/CSV; webhook hacia la sala de crisis.
- **Notificaciones:** adaptador por canal (SMS/WhatsApp/correo) detrás de una interfaz; en la demo, simulador.
- **Crecimiento:** nuevas amenazas = nueva fila de pesos + función de posición; nuevos territorios = nuevas capas.

## 8. Alcance de dos días — resuelve (ix)
1. Día 1 mañana: componente de limpieza (§13): motor de reglas, bitácora, cuarentena e informe, corriendo sobre el sample (✔ ya prototipado en `limpieza_prototipo.py`: reproduce las cifras de la auditoría y detecta un archivo sucio nuevo). La pantalla de carga y calidad va el mismo día, antes del modelo. Día 1 tarde: modelo + mapa + lista + ficha de explicación.
2. Día 2 mañana: plan + indicadores + vista pública + roles. Luego **un** bonus: **alerta por lluvia** (ya calculada: ZI-06 supera su umbral de 25 mm/h 5 veces en sep 2026; ZI-01, ZI-04 y ZI-05, 3 veces; ZD-02 y ZD-05, ninguna). Segundo bonus si sobra tiempo: ficha familiar imprimible o costeo mitigar vs reubicar.
3. Día 2 mediodía: congelar código; documento de integración, README, guion.

## 9. Pitch de 5 minutos
0:00–0:30 problema y pregunta del funcionario · 0:30–1:30 datos: «cargamos el archivo en la app: detecta los 5 duplicados, 3 coordenadas invertidas, 6 barrios, 37 vacíos y 41 construcciones 2026, más los extra (27 visitas anteriores a la construcción, 7 niveles que no cuadran con el polígono, 19 inmuebles en dos zonas, 23 inmuebles sin hogares, 23 eventos fuera de su zona y 1 evento futuro), y nada se borra: queda la bitácora y la cuarentena; el funcionario aprueba y recién ahí se recalcula» (demo: subir un archivo sucio nuevo y mostrar la pantalla de calidad) · 1:30–2:40 demo: mapa → filtro ZI-01 → abrir un crítico y ver por qué → plan de la zona · 2:40–3:35 meta en rango (109–136 críticos; 641–849 personas) y personas vulnerables · 3:35–4:15 privacidad: vista pública vs funcionario, k<5 · 4:15–5:00 viabilidad (costo casi cero, Leaflet/FastAPI) y bonus (alerta de lluvia en vivo). Preguntas preparadas: ¿qué pasa con datos que vengan mal? (respuesta: §13), ¿por qué esos pesos?, ¿validaron?, ¿por qué no reubican más?, ¿qué pasa con incendio?

## 10. Verificación contra criterios
| Criterio | Peso | Qué lo cubre |
|---|---|---|
| Impacto | 25 | VS con 45 % en niños/mayores/discapacidad; meta en personas y vulnerables; orden por impacto |
| Calidad técnica | 25 | **Componente de limpieza como funcionalidad (§13):** 21 reglas parametrizables en YAML, validación de esquema con alias, originales intactos, cuarentena, bitácora de cada cambio, informe descargable, versionado del lote y pruebas con fixtures reales del sample y con un archivo sucio nuevo; además modelo sin doble conteo, explicación contrafactual, validación honesta y tests |
| Plan | 15 | Reglas R1–R5 con justificación por grupo; meta en rango con sensibilidad |
| Viabilidad | 15 | Stack gratis, fórmula y reglas de calidad en YAML editables sin programar, un funcionario carga, revisa y aprueba datos nuevos sin depender de un técnico, y la entidad puede ajustar el área, el catálogo de barrios y los umbrales a su municipio |
| Interoperabilidad | 10 | GeoJSON, OpenAPI (incluye `/lotes`), carga CSV/XLSX/GeoJSON con alias de columnas, documento de integración catastro/SISBÉN/POT |
| Privacidad | 10 | Roles, agregados k<5, ficha por funcionario, notificaciones solo con consentimiento; carga, cuarentena e informe de calidad solo para funcionario (la vista pública ve solo conteos por regla) |
| Bonus | +5 | Alerta por lluvia; detección de construcciones 2026; (ficha o costeo) |

## 11. Riesgos y vacíos abiertos
- **R1. Validación débil:** AUC 0,58 y validación de zona negativa. Mitigación: presentar con honestidad; preguntar al mentor si la serie de zona es ruido intencional.
- **R2. Incendio queda casi sin críticos (2)** aunque las ZF tienen la mayor tasa de eventos (21 por 100 inmuebles). **PENDIENTE DE DECISIÓN DE ÁNGEL** (con el mentor, idealmente): si se añade un factor de severidad por tipo (§12). El diseño y el prompt NO lo aplican; el modelo queda como está hasta que decida.
- **R3. `nivel_amenaza_sitio` domina la explicación (~+33 puntos)**: es esperable, pero el jurado puede decir que «el modelo es el nivel del mapa». Respuesta: dentro de cada banda ordenan la distancia/pendiente, la vulnerabilidad física y la social (falta medir cuánto mueven en promedio).
- **R4. Factores de efecto supuestos** (banda, mejoramiento). Sin fuentes técnicas citadas todavía; hay que justificarlos con el mentor o con literatura abierta.
- **R5. El costeo de mitigar** necesita metros lineales de muro y de cauce, que el sample no trae → supuesto por inmueble o por longitud del cauce del GeoJSON.
- **R6. Umbrales de nivel (70/55/40)** elegidos por juicio; cambian el número de críticos.
- **R7.** Reglamento: ¿se exige URL desplegada o basta local? ¿Repositorio público? (No se despliega nada sin tu aprobación.)
- **R8.** ¿Se permite usar Antigravity/IA en la competencia y declararlo?
- **R9. Limpieza:** las reglas se probaron sobre este sample y sobre un archivo sucio sintético propio; no hay garantía de cubrir todos los problemas de datos reales (p. ej., predial dañado por Excel solo se detecta si cambia el largo o el formato; si pierde dígitos sin cambiar el largo, no hay forma de saberlo sin la fuente). El área (bbox) y el catálogo de barrios son supuestos configurables. Los barrios del catálogo salen de la propiedad `barrios` del GeoJSON de zonas; si el funcionario carga zonas sin esa propiedad hay que darle un catálogo aparte.

---

## 12. Incendio: causas (por qué incendio queda casi sin críticos) — PRELIMINAR
Cálculos con `analisis_incendio.py`. Salidas: `resultados_preliminares/incendio_descomposicion.csv`, `incendio_eventos_por_tipo.csv`, `incendio_eventos_por_mes.csv`, `incendio_eventos_por_anio.csv`, `incendio_escenarios.csv`, `incendio_top_zonas_por_escenario.csv`.

### 12.1 Por qué el modelo deja casi sin críticos a incendio (2 de 153)
| Promedio por inmueble | Inundación | Deslizamiento | Incendio |
|---|---|---|---|
| Amenaza A | 0,753 | 0,582 | 0,521 |
| Vulnerabilidad física VF | 0,463 | 0,545 | 0,371 |
| Vulnerabilidad social VS | 0,474 | 0,458 | 0,439 |
| Vulnerabilidad total V | 0,468 | 0,506 | 0,401 |
| Puntaje | 57,6 | 52,2 | 42,7 |
| Inmuebles / personas | 480 / 2.498 | 340 / 1.632 | 90 / 430 |

Descomposición logarítmica de la brecha del puntaje (como R = 100·√(A·V), la brecha en logaritmo se reparte mitad y mitad entre A y V):
- **Contra inundación:** el 70 % de la brecha viene de la amenaza (A) y el 30 % de la vulnerabilidad.
- **Contra deslizamiento:** el 32 % viene de A y el 68 % de V, sobre todo de la vulnerabilidad física (VF).

**Lado de la amenaza (diseño del modelo):**
- La amenaza de incendio se basa en el nivel del sitio y en la distancia a la vegetación, afinada dentro de la banda. No hay otro dato.
- Incendio tiene la menor proporción de sitios en amenaza alta: 16 de 90 (17,8 %), contra 22,6 % en deslizamiento y 56,0 % en inundación. Media: 60,0 %; baja: 22,2 %.
- Distancia a la vegetación: en nivel alta, mediana de 4 m (0–68); media, 117,5 m; baja, 189 m.
- Las 2 zonas ZF no tienen umbral de lluvia y no tienen cauce.

**Lado de la vulnerabilidad (los datos de las casas):** las casas y los hogares de ZF son realmente menos vulnerables en estas variables:
- **Material de bloque/concreto:** 67,8 % en incendio, 56,2 % en inundación y 46,5 % en deslizamiento. Material combustible (madera, bahareque o recuperados): 24,4 % contra 31,2 % y 41,2 %.
- **Estado estructural:** malo en 23,3 % de los casos, contra 32,1 % en inundación y 37,9 % en deslizamiento. Bueno: 36,7 %, 30,6 % y 25,0 %.
- **Ocupación informal:** 32,2 %, contra 34,2 % en inundación y 55,0 % en deslizamiento.
- **Eventos previos por inmueble:** 1,23, contra 1,84 en inundación y 1,46 en deslizamiento.
- **Personas:** 4,78 por inmueble, contra 5,20 en inundación. Menores de 5: 0,86; adultos mayores: 0,37; discapacidad: 0,09 (parecidos a los de las otras amenazas).
- **SISBÉN:** los hogares en A o B son el 61,9 %, contra 73,0 % en inundación y 68,7 % en deslizamiento.

### 12.2 Qué dicen los eventos históricos de incendio
| Eventos 2015–2026 | Inundación | Deslizamiento | Incendio |
|---|---|---|---|
| Nº de eventos | 67 | 54 | 19 |
| Eventos por 100 inmuebles | 13,96 | 15,88 | **21,11** |
| Viviendas afectadas por evento (media) | 5,75 | 6,76 | **8,58** |
| Personas afectadas por evento (media / mediana / máx.) | 23,1 / 15 / 175 | 26,0 / 15 / 140 | **33,0 / 15 / 140** |
| Viviendas destruidas (total) | 33 | 27 | 22 |
| **Viviendas destruidas por 100 inmuebles** | 6,88 | 7,94 | **24,44** |
| Personas afectadas por 100 personas | 61,9 | 86,0 | **145,6** |
| Eventos en temporada seca (dic–mar) | 6,0 % | 7,4 % | **79,0 %** (15 de 19) |
| Peso de los 3 eventos más grandes en las personas afectadas | 23,3 % | 25,0 % | **47,9 %** |

- **Meses de incendio:** diciembre 5, enero 4, febrero 4, marzo 2, julio 1, agosto 3. Abril–junio, septiembre–noviembre: 0.
- **Concentración:** los 3 mayores (EVT-0131: 2025-08-08, ZF-02, «Incendio que alcanzó viviendas», 35 viviendas afectadas, 7 destruidas y 140 personas; EVT-0138: 2017-01-15, ZF-01, 100 personas; EVT-0062: 2017-12-14, ZF-01, 60 personas) concentran el 47,9 % de las personas afectadas por incendio. Son pocos eventos grandes y muchos pequeños: 7 de 19 afectan a 10 personas o menos, y 5 afectan a 50 o más.
- **Tipo de evento:** 15 «Incendio de cobertura vegetal» y 4 «Incendio que alcanzó viviendas». Por zona: ZF-01 tiene 14 eventos (11 + 3) y ZF-02 tiene 5 (4 + 1).
- **Tendencia:** 2015–2020, 11 eventos y 354 personas afectadas; 2021–2026, 8 eventos y 272 personas. No hay tendencia creciente.
- **Causa:** **el sample no trae campo de causa ni descripción.** Revisé todas las columnas de los CSV, del Excel (incluida la hoja LEEME) y del GeoJSON, y el diccionario. `tipo_evento` dice qué pasó, no por qué se inició el fuego. Tampoco hay datos meteorológicos de temporada seca más allá de la lluvia de 24 h del día del evento, que es 0 en los 19 incendios.
- **Atención:** Bomberos atendió el 37 % de los incendios, contra el 22 % de las inundaciones.

### 12.3 ¿Qué trae el sample para la amenaza de incendio?
- **Sí trae:** `distancia_vegetacion_m` (solo en ZF), `nivel_amenaza` del sitio, los polígonos ZF alta y media, los eventos por zona con viviendas destruidas y la fecha, que da la temporada.
- **No trae:**
  - tipo o densidad de vegetación;
  - combustible disponible;
  - pendiente en ZF (el campo existe, pero no se usa en la fórmula de incendio);
  - viento;
  - índices de sequía o temperatura;
  - causa de ignición;
  - umbral de lluvia para ZF (vacío, correcto);
  - franjas de protección.

### 12.4 Conclusión
- **No es «alta frecuencia y bajo impacto».** Por inmueble y por persona, incendio es la amenaza **más severa** del sample: 24,4 viviendas destruidas por 100 inmuebles, contra 7,9 y 6,9, y 145,6 personas afectadas por 100 personas, contra 86,0 y 61,9.
- **El bajo puntaje es en parte un defecto del modelo.** El modelo mira la susceptibilidad del sitio (`nivel_amenaza`) y la vulnerabilidad de la casa, pero no la intensidad o severidad que muestran los eventos. La otra parte sí refleja los datos: las casas de ZF son más de concreto, están en mejor estado y son menos informales.
- **Ajuste propuesto (preliminar):** un factor de severidad por tipo de amenaza que no usa la susceptibilidad del sitio, así que no cuenta dos veces. Sale de las viviendas destruidas por 100 inmuebles, normalizadas al tipo más severo: incendio 1,00, deslizamiento 0,325, inundación 0,281. Entra como «amenaza secundaria»: A' = 1 − (1 − A)(1 − severidad).
  - **Con el factor completo:** los críticos de incendio pasan de **2 a 27**; los de deslizamiento, de 40 a 57; los de inundación, de 111 a 119; el total, de 153 a 203. Personas en crítico de incendio: 14 → 167.
  - **Con la mitad del factor (incendio 0,5):** los críticos de incendio pasan de **2 a 7**; el total, a 169.
  - **Sin el evento futuro EVT-0133:** el resultado es igual para incendio (27 críticos).
  - **Top de zonas por impacto:** en los tres escenarios se mantienen las 6 primeras (ZI-01, ZI-05, ZI-04, ZD-04, ZD-01, ZD-03). Con el factor completo, ZF-01 y ZF-02 pasan de los puestos 12 y 14 a los puestos 12 y 13, y superan a ZD-05.
- **Lectura:** el ajuste sube a incendio sin cambiar las zonas prioritarias. Tiene un costo: al sumar severidad a todos los tipos, los críticos totales crecen. Conviene mostrarlo como escenario alternativo y dejar la decisión a Ángel con el mentor. Otra opción más suave es no tocar el puntaje y usar la severidad solo en el orden del plan y en la comunicación de temporada seca (dic–mar).

---

## 13. Componente de limpieza y tratamiento de datos (funcionalidad del producto) — PRELIMINAR
**Por qué:** los funcionarios cargarán datos nuevos que pueden venir con los mismos problemas del sample y con otros parecidos. Una limpieza que corre una sola vez no sirve. El criterio «Uso de datos y calidad técnica» (25 %) premia justamente detectar y tratar los errores; hacerlo como funcionalidad repetible, trazable y configurable es lo que lo lleva a 5 y lo vuelve un argumento fuerte en Viabilidad.
**Prototipo:** `limpieza_prototipo.py` + `config/reglas_calidad.yaml` (21 reglas). Salidas de referencia en `lotes/sample/` y `lotes/sucio/`.

### 13.1 Flujo de un lote
1. **Carga** (rol funcionario): desde la interfaz o por `POST /api/lotes`, con CSV, XLSX o GeoJSON del mismo esquema del sample (inmuebles, hogares, zonas, eventos, lluvia). El sistema asigna un id de lote y una huella (hash) del contenido.
2. **Originales intactos:** el archivo se guarda tal cual en `lotes/<id>/originales/`. Nada se sobrescribe y nada se borra en silencio.
3. **Validación de esquema (Q01, Q02):** columnas faltantes → el lote queda bloqueado; columnas con otro nombre → se mapean con `alias_columnas`; tipos, enumeraciones y rangos se validan.
4. **Reglas** (§13.2): cada una corrige sola, marca o manda a cuarentena según su severidad.
5. **Separación:** `limpios/` (entra al modelo), `cuarentena/` (lo que el funcionario debe revisar) y `bitacora_cambios.csv` (cada cambio: lote, archivo, registro, campo, valor anterior, valor nuevo, regla, acción, destino).
6. **Pantalla de calidad** (§13.3): resumen por regla, lista de la cuarentena para aprobar o corregir y descarga del informe en CSV o JSON.
7. **Aprobación:** solo con `POST /api/lotes/{id}/aprobar` se recalculan el modelo y el plan, y el lote queda **versionado** (id, fecha, huella, quién aprobó). Un lote con reglas que bloquean sin resolver no se puede aprobar. Se puede volver al lote anterior.

### 13.2 Reglas (`config/reglas_calidad.yaml`)
Cada regla tiene `id`, `descripcion`, `severidad` (**bloquea** = error que impide aprobar · **advertencia** = se marca o va a cuarentena para revisión · **correccion_auto** = se corrige y se registra) y `accion`. Los umbrales y alias están en el mismo archivo (`parametros`, `alias_columnas`, `esquema`), no en el código; el funcionario los ajusta sin programar.
| Id | Regla | Severidad · acción | Sample (cifras) |
|---|---|---|---|
| Q01 | Columnas faltantes u otro nombre (alias) | bloquea · cuarentena | 0 |
| Q02 | Tipos, enumeraciones y rangos (`malo ` → `Malo` se corrige; `Pesimo` o `num_personas=-3` → cuarentena) | advertencia · cuarentena | 0 |
| Q10 | Duplicados exactos | corrección auto · eliminar copia (queda 1) | **5** |
| Q11 | Casi duplicados: mismo id con contenido distinto, o dos ids a ≤ 2 m | advertencia · cuarentena | 0 |
| Q20 | Coordenadas invertidas (el intercambio cae dentro del área y el original no) | corrección auto · intercambiar | **3** |
| Q21 | Coordenadas fuera del área (bbox configurable) | bloquea · cuarentena | 0 |
| Q30 | Barrio contra catálogo: mayúsculas, tildes, espacios, sinónimos, coincidencia aproximada ≥ 0,85 (nunca «Villa Del Sol») | corrección auto · normalizar | **6** |
| Q31 | Barrio sin coincidencia sobre el umbral | advertencia · cuarentena | 0 |
| Q40 / Q41 | Vacíos en material / estado: imputación conservadora («Materiales recuperados» / «Malo») + marca `incierto`, nunca «Bueno» | corrección auto · imputar | **15 / 22** (= 37) |
| Q50 | Visita anterior a la construcción | advertencia · marcar | **27** |
| Q51 | Evento con fecha futura | advertencia · cuarentena | **1** (EVT-0133) |
| Q52 | Construcción del año actual sin visita vigente | advertencia · marcar | **39** de las **41** de 2026 (30 nunca visitadas) |
| Q60 | `nivel_amenaza` distinto del polígono | advertencia · marcar | **7** |
| Q61 | Inmueble dentro del polígono de otra zona | advertencia · marcar | **19** |
| Q70 | Hogar sin inmueble | bloquea · cuarentena | 0 |
| Q71 | Inmueble sin hogares (p. ej. comercial) | advertencia · marcar | **23** |
| Q72 | `id_zona` inexistente | bloquea · cuarentena | 0 |
| Q73 | Evento fuera de los polígonos de su zona | advertencia · marcar | **23** |
| Q80 | Códigos como texto (predial de 17 dígitos; `.0` o largo distinto) | corrección auto · texto | 0 (los CSV se leen como texto) |
| Q81 | Cuadre de hogares, personas y subgrupos entre inmueble y suma de hogares | advertencia · cuarentena | 0 |

**Demo con el sample:** corriendo el prototipo sobre el sample salen las cifras de la auditoría: 915 inmuebles de entrada → 910 limpios, 0 en cuarentena de inmuebles, 1 evento en cuarentena (EVT-0133), 51 correcciones automáticas (5 + 3 + 6 + 15 + 22), 138 marcas y 41 construcciones de 2026 (39 sin visita vigente, 30 nunca visitadas). Eso cubre los errores declarados (5, 3, 6, 37 y 41) y los extra. El caso «sin cuarentena» en el sample es normal: sus errores son corregibles o solo se marcan; la cuarentena se ve con el archivo sucio.
**Q81:** en el sample los inmuebles y los hogares cuadran (0 diferencias). Los 23 inmuebles sin hogares suman 0 en ambos lados, así que no son una diferencia: son la marca Q71.

### 13.3 Pantalla de calidad de datos (funcionario)
- **Resumen por regla:** id, nombre, severidad, registros afectados, y cuántos se corrigieron, se marcaron o están en cuarentena.
- **Cuarentena:** lista con el registro, la regla y el detalle; botones **aprobar tal cual**, **corregir** (editar el valor) o **excluir**; cada decisión se anota en la bitácora con el usuario y la fecha.
- **Bitácora:** consultable y filtrable por registro, campo o regla.
- **Descarga** del informe de calidad en CSV y JSON (`informe_calidad.json`, `bitacora_cambios.csv`, `cuarentena/lista_revision.csv`).
- **Estado del lote:** pendiente, aprobado o bloqueado; el botón de aprobar se activa solo sin reglas bloqueantes pendientes.

### 13.4 Efecto sobre el modelo y el plan
Solo los `limpios` más lo aprobado desde la cuarentena entran al modelo. Las marcas viajan como banderas hasta la ficha del inmueble: `incierto`, `construccion_nueva_2026`, `visita_vigente`, `incoherencia_nivel`, `multiamenaza`. Al aprobar, se recalcula y se versiona; los indicadores muestran el lote vigente.

### 13.5 Pruebas
- **Una prueba por regla,** con fixtures armados con los errores reales del sample (p. ej. INM-00033 y su copia para Q10, INM-00067/00142/00259 para Q20, INM-00020/00045/00083/00296/00483/00590 para Q30, los 15 + 22 vacíos para Q40/Q41, EVT-0133 para Q51).
- **Archivo sucio nuevo, generado sintéticamente** a partir del sample, con errores inyectados y columnas renombradas. El prototipo lo hace con un generador determinista y compara lo inyectado con lo detectado (delta contra el sample). Resultado actual: **15 de 15 reglas probadas detectan exactamente lo inyectado** (4 alias de columna, 3 duplicados, 1 mismo id con contenido distinto, 4 coordenadas invertidas, 2 fuera del área, 4 barrios normalizados y 1 desconocido, 3 y 2 vacíos, 3 errores de tipo/rango/enumeración, 1 visita imposible, 1 evento futuro, 2 hogares huérfanos, 2 zonas inexistentes y 2 cuadres rotos). Las reglas Q30 con coincidencia aproximada y Q31 usan un umbral de 0,85; con otros nombres reales puede haber falsos positivos o negativos, por eso el caso dudoso va a cuarentena y no se adivina.
- **Privacidad:** una prueba confirma que sin token no se devuelve el informe de calidad completo ni ids de hogares, y que el resumen público solo trae conteos.
- **Trazabilidad:** una prueba confirma que cada corrección automática tiene su fila en la bitácora (registro, campo, valor anterior, valor nuevo y regla) y que `originales/` es idéntico (hash) al archivo cargado.

### 13.6 Límites
Las reglas cubren este sample y un archivo sucio sintético propio; los datos reales traen problemas que no vemos hoy. El diseño lo asume: el motor es extensible (nueva regla = nueva entrada en el YAML y una función registrada), y lo que no se entiende va a cuarentena en lugar de corregirse. El predial dañado por Excel solo se detecta si cambia su formato o largo; si pierde dígitos sin cambiar de largo, no hay forma de saberlo sin la fuente: por eso la carga acepta CSV con códigos como texto y avisa si recibe XLSX.
