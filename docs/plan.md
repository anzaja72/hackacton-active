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
- Los inmuebles en **`vigilar_controlar_ocupacion`** y **`comunicar`** conservan su puntaje hasta la inspección o intervención posterior (los 19 críticos de `R1` no bajan de nivel sin visita).

---

## 3. Cifras exactas del plan (`data/out/plan_por_grupo.json` e `indicadores.json`)

### 3.1 Resumen por medida (**53 grupos**, **910 inmuebles**, **4.560 personas**)

| Medida | Grupos | Inmuebles | Personas | Reglas aplicadas |
|---|---:|---:|---:|---|
| `mitigar` | 14 | **443** | 2.452 | `R3` |
| `reubicar` | 11 | **36** | **219** | `R2` (solo `critico` con `personas > 0`) |
| `vigilar_controlar_ocupacion` | 14 | **54** | 249 | `R1` (39) + `R4` (15) |
| `comunicar` | 14 | **377** | 1.640 | `R5` |

### 3.2 Meta de reducción de riesgo crítico (rango obligatorio)

De los **179 inmuebles críticos** (**1.104 personas**; **229** menores de 5 años, **114** adultos mayores, **24** personas con discapacidad), con el factor de severidad de incendio ya aplicado (`docs/modelo.md` §6):

| Escenario | Críticos que bajan de nivel | De ellos reubicados | Personas que salen de crítico | Registros vulnerables que salen* |
|---|---:|---:|---:|---:|
| **Efecto completo** (`1.0`) | **160** de 179 | 36 | **1.003** de 1.104 | **339** de 367 |
| **Mitad del efecto** (`0.5`) | **122** de 179 | 36 | **735** de 1.104 | **228** de 367 |

*\*Suma de registros en menores de 5, adultos mayores y discapacidad; una misma persona puede pertenecer a más de un subgrupo.*

La meta oficial se reporta siempre como rango: **122–160 inmuebles críticos bajan de nivel** y **735–1.003 personas salen de riesgo crítico**.

Desglose por subgrupo de los registros vulnerables que dejan de estar en crítico (su suma son los 339 y 228 de la tabla anterior):

| Subgrupo | En crítico hoy | Salen con efecto completo | Salen con la mitad del efecto |
|---|---:|---:|---:|
| Menores de 5 años | 229 | **213** | **145** |
| Adultos mayores | 114 | **103** | **73** |
| Personas con discapacidad | 24 | **23** | **10** |

---

## 4. Orden de intervención

`agrupar_plan()` ordena primero las medidas activas (`mitigar`, `reubicar`, `vigilar_controlar_ocupacion`) por **impacto acumulado descendente** y coloca todos los grupos de `comunicar` al final.

**Primeros 10 grupos prioritarios en `data/out/plan_por_grupo.json`** (los tres primeros, `ZI-01`, `ZI-05` y `ZI-04`, son la Prioridad 1, 2 y 3 del plan):

| Orden | Zona | Amenaza | Medida | Inmuebles | Personas | Críticos | Puntaje medio | Impacto | Sin visita vigente | Hogares notificables |
|---:|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | **ZI-01** | Inundación | `mitigar` | 50 | 290 | 18 | 67,0 | 271,4 | 12 | 61 |
| 2 | **ZI-05** | Inundación | `mitigar` | 46 | 288 | 7 | 65,4 | 248,0 | 15 | 60 |
| 3 | **ZI-04** | Inundación | `mitigar` | 44 | 241 | 13 | 66,1 | 211,2 | 14 | 46 |
| 4 | **ZD-04** | Deslizamiento (remoción en masa) | `mitigar` | 39 | 204 | 8 | 64,1 | 174,5 | 9 | 47 |
| 5 | **ZD-01** | Deslizamiento (remoción en masa) | `mitigar` | 30 | 173 | 8 | 66,4 | 165,2 | 7 | 40 |
| 6 | **ZF-02** | Incendio forestal | `mitigar` | 27 | 161 | 15 | 70,1 | 153,1 | 8 | 37 |
| 7 | **ZD-03** | Deslizamiento (remoción en masa) | `mitigar` | 32 | 174 | 5 | 63,5 | 150,1 | 10 | 36 |
| 8 | **ZF-01** | Incendio forestal | `mitigar` | 33 | 174 | 11 | 66,6 | 148,5 | 11 | 39 |
| 9 | **ZI-07** | Inundación | `mitigar` | 29 | 143 | 12 | 68,4 | 137,5 | 13 | 32 |
| 10 | **ZI-03** | Inundación | `mitigar` | 24 | 151 | 6 | 66,7 | 130,6 | 8 | 25 |

**Grupos con reubicación (`R2`, 36 inmuebles / 219 personas):** orden **14** `ZI-01` (7 inm., 51 pers.), **16** `ZI-07` (7 inm., 31 pers.), **19** `ZI-04` (3 inm., 24 pers.), **20** `ZD-01` (3 inm., 24 pers.), **23** `ZI-05` (3 inm., 19 pers.), **24** `ZI-03` (4 inm., 18 pers.), **26** `ZI-06` (2 inm., 19 pers.), **29** `ZD-04` (3 inm., 12 pers.), **32** `ZD-05` (1 inm., 10 pers.), **33** `ZI-02` (2 inm., 8 pers.) y **37** `ZD-03` (1 inm., 3 pers.).

---

## 5. Simulador de inversión por zona

Pantalla `web/simulador.html` (funcionario) y `POST /api/plan/simular`. Con un presupuesto pregunta qué grupos del plan caben y cuántas personas saldrían de riesgo crítico.

- El costo unitario sale de `data/raw/costos_referencia.csv`; la cantidad, de los datos del lote o de lo que se mide en terreno. Si falta, el costo queda «pendiente de levantamiento» y el grupo no entra.
- Se recorre el **orden técnico del plan**; un grupo entra completo o no entra.
- El efecto (críticos que bajan, personas y población vulnerable) lo calcula el mismo motor del plan (`detalle_escenario`); cada inmueble cuenta una sola vez.
- **No toca** pesos, umbrales ni el factor de severidad de incendio (valor 1,0 en `config/pesos.yaml`, decisión documentada del 9 dic 2026). La ficha lo presenta como decisión del modelo.
- Ejemplo con presupuesto de `$ 2.000.000.000`: entran 16 grupos (`$ 1.908.900.000`), 9 no caben, 14 quedan pendientes de levantamiento y 14 no tienen costo de referencia (comunicación). Cobertura: 68 inmuebles / 331 personas; con efecto completo salen 14 críticos y 82 personas de riesgo crítico.
