# Plan de Prevención por Zona — Territorio Previene

El módulo `src/plan/` convierte los puntajes explicables de `src/modelo/` en un plan accionable agrupado por **`zona × tipo_amenaza × medida`**, con orden de intervención y meta de reducción expresada como rango de sensibilidad (`data/out/plan_por_grupo.json`, `data/out/plan_por_grupo.csv` y `data/out/indicadores.json`).

---

## 1. Reglas de decisión por inmueble (`R1`–`R5`)

Evaluadas en orden en `src/plan/reglas.py` (`regla_de()`):

1. **`R1` → `vigilar_controlar_ocupacion`:** construcciones nuevas de 2026 en zona de amenaza sin visita técnica vigente (`construccion_nueva_2026 == True` y `visita_vigente == False`). Se prioriza control e inspección temprana antes de consolidar ocupación.
2. **`R2` → `reubicar`:** última opción. Solo aplica a inmuebles **`critico`**, habitados (`num_personas > 0`) y **físicamente no mitigables**:
   - Deslizamiento en amenaza `alta` con `pendiente_terreno_pct >= 40 %`, (`Informal` o estado `Malo`) y `eventos_previos >= 2`; o
   - Inundación en amenaza `alta` a `distancia_cauce_m <= 30` m y `eventos_previos >= 2`.
   La reubicación nunca se elige por «bajar más el puntaje»; su efecto se reporta aparte como personas y viviendas que salen de la zona.
3. **`R3` → `mitigar`:** inmuebles `critico` o `alto` mitigables. Asigna obra física según amenaza (canalización/limpieza de cauce en inundación; muro de contención con drenaje en deslizamiento; franja cortafuego en incendio) más mejoramiento estructural en viviendas con estado regular o malo.
4. **`R4` → `vigilar_controlar_ocupacion`:** resto de inmuebles en amenaza `alta` sin visita vigente → visita técnica en terreno.
5. **`R5` → `comunicar`:** inmuebles en nivel `medio` o `bajo` → plan familiar de emergencia, rutas de evacuación y alertas por zona.

---

## 2. Efecto del plan y sensibilidad (completo vs. mitad)

El efecto de `mitigar` **no** multiplica el puntaje por un porcentaje arbitrario: recalcula el modelo (`src.modelo.risk_model.puntaje_post_plan`) modificando las variables físicas intervenidas:

| Tipo / componente | Efecto completo (`efecto = 1.0`) | Mitad del efecto (`efecto = 0.5`) |
|---|---|---|
| Mejoramiento estructural | `estado` → `Bueno` (`0.0`) | `estado` → `Regular` (`0.5`) |
| Muro + drenaje (deslizamiento) | `sin_muro = 0`, `alcantarillado = 1`, `A` baja **½ banda** (`0.15`) | `sin_muro = 0`, `alcantarillado = 1`, `A` baja **¼ banda** (`0.075`) |
| Cauce (inundación) / Cortafuego (incendio) | `A` baja **1 banda** (`0.30`) | `A` baja **½ banda** (`0.15`) |

- Los inmuebles en **`reubicar`** pasan a estado `reubicado` (salen de la zona en ambos escenarios).
- Los inmuebles en **`vigilar_controlar_ocupacion`** y **`comunicar`** conservan su puntaje hasta la inspección o intervención posterior (los 17 críticos de `R1` no bajan de nivel sin visita).

---

## 3. Cifras exactas del plan (`data/out/plan_por_grupo.json` e `indicadores.json`)

### 3.1 Resumen por medida (**53 grupos**, **910 inmuebles**, **4.560 personas**)

| Medida | Grupos | Inmuebles | Personas | Reglas aplicadas |
|---|---:|---:|---:|---|
| `mitigar` | 14 | **404** | 2.229 | `R3` |
| `reubicar` | 11 | **36** | **219** | `R2` (solo `critico` con `personas > 0`) |
| `vigilar_controlar_ocupacion` | 14 | **54** | 249 | `R1` (39) + `R4` (15) |
| `comunicar` | 14 | **416** | 1.863 | `R5` |

### 3.2 Meta de reducción de riesgo crítico (rango obligatorio)

De los **153 inmuebles críticos** (**940 personas**; **193** menores de 5 años, **100** adultos mayores, **18** personas con discapacidad):

| Escenario | Críticos que bajan de nivel | De ellos reubicados | Personas que salen de crítico | Registros vulnerables que salen* |
|---|---:|---:|---:|---:|
| **Efecto completo** (`1.0`) | **136** de 153 | 36 | **849** de 940 | **286** de 311 |
| **Mitad del efecto** (`0.5`) | **109** de 153 | 36 | **641** de 940 | **200** de 311 |

*\*Suma de registros en menores de 5, adultos mayores y discapacidad; una misma persona puede pertenecer a más de un subgrupo.*

La meta oficial se reporta siempre como rango: **109–136 inmuebles críticos bajan de nivel** y **641–849 personas salen de riesgo crítico**.

---

## 4. Orden de intervención

`agrupar_plan()` ordena primero las medidas activas (`mitigar`, `reubicar`, `vigilar_controlar_ocupacion`) por **impacto acumulado descendente** y coloca todos los grupos de `comunicar` al final.

**Primeros 10 grupos prioritarios en `data/out/plan_por_grupo.json`:**

| Orden | Zona | Amenaza | Medida | Inmuebles | Personas | Críticos | Puntaje medio | Impacto | Sin visita vigente | Hogares notificables |
|---:|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | **ZI-01** | Inundación | `mitigar` | 50 | 290 | 18 | 67,0 | 271,4 | 12 | 61 |
| 2 | **ZI-05** | Inundación | `mitigar` | 46 | 288 | 7 | 65,4 | 248,0 | 15 | 60 |
| 3 | **ZI-04** | Inundación | `mitigar` | 44 | 241 | 13 | 66,1 | 211,2 | 14 | 46 |
| 4 | **ZD-04** | Deslizamiento | `mitigar` | 39 | 204 | 8 | 64,1 | 174,5 | 9 | 47 |
| 5 | **ZD-01** | Deslizamiento | `mitigar` | 30 | 173 | 8 | 66,4 | 165,2 | 7 | 40 |
| 6 | **ZD-03** | Deslizamiento | `mitigar` | 32 | 174 | 5 | 63,5 | 150,1 | 10 | 36 |
| 7 | **ZI-07** | Inundación | `mitigar` | 29 | 143 | 12 | 68,4 | 137,5 | 13 | 32 |
| 8 | **ZI-03** | Inundación | `mitigar` | 24 | 151 | 6 | 66,7 | 130,6 | 8 | 25 |
| 9 | **ZI-06** | Inundación | `mitigar` | 24 | 149 | 9 | 66,0 | 125,1 | 8 | 31 |
| 10 | **ZI-02** | Inundación | `mitigar` | 25 | 127 | 7 | 65,6 | 111,1 | 8 | 26 |

**Grupos con reubicación (`R2`, 36 inmuebles / 219 personas):** orden **12** `ZI-01` (7 inm., 51 pers.), **16** `ZI-07` (7 inm., 31 pers.), **19** `ZI-04` (3 inm., 24 pers.), **20** `ZD-01` (3 inm., 24 pers.), **23** `ZI-05` (3 inm., 19 pers.), **24** `ZI-03` (4 inm., 18 pers.), **26** `ZI-06` (2 inm., 19 pers.), **29** `ZD-04` (3 inm., 12 pers.), **32** `ZD-05` (1 inm., 10 pers.), **33** `ZI-02` (2 inm., 8 pers.) y **37** `ZD-03` (1 inm., 3 pers.).
