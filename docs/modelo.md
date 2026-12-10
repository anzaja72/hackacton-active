# Modelo de Riesgo Explicable — Territorio Previene

El modelo de riesgo (`src/modelo/risk_model.py`, funciones puras sin I/O) calcula un puntaje determinista y explicable de **0 a 100** para cada inmueble a partir de la tabla de pesos en `config/pesos.yaml`. La IA local **no** participa en el cálculo ni en la asignación de niveles.

> **Factor de severidad de incendio: decisión del 9 dic 2026.** Solo incendio de cobertura vegetal, factor `1.0` en `config/pesos.yaml` (bloque `SEVERIDAD`). Todas las cifras de este documento ya lo incluyen. Ver sección 6.

---

## 1. Fórmula general y niveles

$$
R = 100 \cdot \sqrt{A \cdot V} \qquad \text{donde} \qquad V = W_{V,\text{fisica}} \cdot VF + W_{V,\text{social}} \cdot VS
$$

La media geométrica garantiza que sin amenaza ($A = 0$) o sin vulnerabilidad ($V = 0$) no hay riesgo, alineado con el enfoque de la Ley 1523 de 2012.

- **Pesos entre componentes (`W_V`):** `fisica: 0.55`, `social: 0.45`.
- **Niveles (`NIVELES`, umbrales fijos en `config/pesos.yaml`):**
  - `critico`: $R \ge 70$
  - `alto`: $55 \le R < 70$
  - `medio`: $40 \le R < 55$
  - `bajo`: $R < 40$
- **Priorización (`impacto`):** $\text{impacto} = \frac{R}{100} \cdot (\text{personas} + \text{menores\_5} + \text{adultos\_mayores} + \text{discapacidad})$, de modo que cada persona perteneciente a un grupo vulnerable cuenta doble. Los inmuebles se ordenan por `puntaje` descendente y desempate por `impacto` descendente.

---

## 2. Variables de entrada y pesos (`config/pesos.yaml`)

### 2.1 Amenaza $A \in [0, 1]$ (sin doble conteo)
Las tres amenazas del reto se nombran en pantalla como **Inundación**, **Deslizamiento (remoción en masa)** e **Incendio forestal** (de cobertura vegetal); en el código y los CSV sus identificadores son `inundacion`, `deslizamiento` e `incendio_forestal`.

El atributo `nivel_amenaza` del sitio define el piso de la banda (`BANDA`) y la variable continua propia del tipo afina la posición dentro del ancho de banda (`ANCHO_BANDA = 0.30`):
- **Pisos de banda:** `alta: 0.70` (rango $[0.70, 1.00]$), `media: 0.40` ($[0.40, 0.70]$), `baja: 0.10` ($[0.10, 0.40]$).
- **Posición en banda** (recortada a $[0, 1]$):
  - `inundacion`: $1 - \frac{\text{distancia\_cauce\_m}}{300}$
  - `deslizamiento`: $\frac{\text{pendiente\_terreno\_pct}}{45}$
  - `incendio_forestal`: $1 - \frac{\text{distancia\_vegetacion\_m}}{200}$
- **Multiamenaza geométrica (`Q61`):** si el punto cae dentro del polígono de otra zona, se combina $A = 1 - (1 - A_1)(1 - A_{\text{sec}})$, donde $A_{\text{sec}}$ es el centro de la banda secundaria. Los eventos históricos de zona **no** entran en $A$ para permitir una validación externa sin circularidad.
- **Severidad de incendio (`SEVERIDAD`):** solo para `incendio_forestal`, $A' = 1 - (1 - A)(1 - f)$ con $f = 1{,}00$. Ver sección 6.

### 2.2 Vulnerabilidad física $VF \in [0, 1]$ (pesos por tipo)
- **Material (`MAT`):** Bloque/concreto `0.2`, Mixto `0.5`, Bahareque `0.7`, Madera `0.8`, Materiales recuperados `1.0`.
- **Estado estructural (`EST`):** Bueno `0.0`, Regular `0.5`, Malo `1.0`.
- **Variables binarias / normalizadas:** `informal` (`1.0` si `tipo_ocupacion == "Informal"`), `eventos` ($\min(\text{eventos\_previos}, 4) / 4$), `alcantarillado` (`1.0` si no tiene), `un_piso` (`1.0` si `num_pisos == 1`), `sin_muro` (`1.0` si `tiene_muro_contencion` es falso).

| Variable | Inundación | Deslizamiento (remoción en masa) | Incendio forestal |
|---|---:|---:|---:|
| `material` | 0,25 | 0,25 | 0,35 |
| `estado` | 0,25 | 0,25 | 0,25 |
| `informal` | 0,15 | 0,15 | 0,15 |
| `eventos` | 0,15 | 0,15 | 0,25 |
| `alcantarillado` | 0,10 | 0,05 | — |
| `un_piso` | 0,10 | — | — |
| `sin_muro` | — | 0,15 | — |

### 2.3 Vulnerabilidad social y exposición $VS \in [0, 1]$
| Variable | Normalización / tabla | Peso |
|---|---|---:|
| `personas` | $\min(\text{num\_personas} / 8, 1)$ | 0,25 |
| `menores_5` | $\min(\text{menores\_5} / 2, 1)$ | 0,15 |
| `adultos_mayores` | $\min(\text{adultos\_mayores} / 2, 1)$ | 0,15 |
| `discapacidad` | $\min(\text{personas\_discapacidad} / 1, 1)$ | 0,15 |
| `sisben` (peor hogar) | `A: 1.0`, `B: 0.7`, `C: 0.4`, `D: 0.1`, `Sin encuesta: 0.7` | 0,20 |
| `tenencia` (peor hogar) | `Posesión sin título: 1.0`, `Arriendo: 0.6`, `Familiar/cedida: 0.6`, `Propia: 0.2` | 0,10 |

Los tres grupos vulnerables (`menores_5`, `adultos_mayores`, `discapacidad`) suman **0,45** del peso de $VS$ de manera intencional.

---

## 3. Explicabilidad contrafactual (Top-3)

Para cada inmueble, `explicar()` evalúa cuánto bajaría el puntaje $R$ si cada variable pasara individualmente a su mejor valor posible (`nivel_amenaza_sitio` → `baja`, `material` → `Bloque/concreto`, `estado` → `Bueno`, `personas`/grupos → `0`, `sisben` → `D`, `tenencia` → `Propia`). Se ordenan de mayor a menor reducción y se guardan las **3 variables principales** en `explicacion`.

**Ejemplos reales en `data/out/resultados_inmuebles.csv`:**
- **`INM-00839`** (posición 1, `ZF-01`, incendio forestal): `R = 89,2` (`critico`, `A = 1,0` por el factor de severidad, `VF = 1,0`, `VS = 0,546`). Top-3: `material` (+9,1), `estado` (+8,1), `eventos` (+8,1). Como `A` ya está en el máximo, lo que explica el puntaje es la vulnerabilidad.
- **`INM-00786`** (posición 2, `ZD-05`, deslizamiento): `R = 88,8` (`critico`, `A = 1,0`, `VF = 0,862`, `VS = 0,7`). Top-3: `nivel_amenaza_sitio` (+32,6), `estado` (+8,1), `personas` (+6,5).
- **`INM-00473`** (posición 3, `ZI-07`, inundación): `R = 88,7` (`critico`, `A = 0,988`, `VF = 0,8`, `VS = 0,79`). Top-3: `nivel_amenaza_sitio` (+33,1), `estado` (+8,1), `personas` (+6,6).

---

## 4. Distribución observada (`data/out/indicadores.json`)

Sobre los **910 inmuebles limpios** (`4.560` personas): puntaje mínimo **13,2**, mediana **57,1**, máximo **89,2**.

| Nivel | Inmuebles | Personas | Menores de 5 | Adultos mayores | Discapacidad |
|---|---:|---:|---:|---:|---:|
| **Crítico** | 179 | 1.104 | 229 | 114 | 24 |
| **Alto** | 330 | 1.729 | 326 | 164 | 32 |
| **Medio** | 254 | 1.095 | 186 | 94 | 20 |
| **Bajo** | 147 | 632 | 124 | 59 | 9 |

Por tipo de amenaza en nivel crítico: **111** de inundación, **40** de deslizamiento (remoción en masa) y **28** de incendio forestal.

---

## 5. Validación y sensibilidad (reporte honesto)

La validación (`src/validacion/validar.py`) recalcula el puntaje **sin `eventos_previos`** (`usar_eventos=False`, renormalizando `W_VF`) para evitar circularidad, y compara contra `eventos_previos >= 2` (431 positivos de 910 inmuebles) y contra `eventos_historicos.csv` (cifras con el factor de severidad de incendio aplicado):

- **AUC a nivel de inmueble:** **0,566** global (`0,586` usando solo la amenaza `A`; por tipo: inundación `0,568`, deslizamiento `0,568`, incendio forestal `0,484`). Señal moderada y honesta: no se ajusta el modelo para sobreajustar los datos sintéticos.
- **Calibración monotónica por nivel (sin `eventos_previos`):**
  - `critico` (184 inm.): **53,8 %** con ≥ 2 eventos (media `1,97`)
  - `alto` (316 inm.): **51,3 %** con ≥ 2 eventos (media `1,7`)
  - `medio` (262 inm.): **43,9 %** con ≥ 2 eventos (media `1,53`)
  - `bajo` (148 inm.): **37,2 %** con ≥ 2 eventos (media `1,26`)
  - Los conteos por nivel difieren de la sección 4 porque aquí el puntaje se recalcula sin `eventos_previos`.
- **Validación a nivel de zona (`n_zonas = 14`, Spearman):** el cruce agregado por zona arroja correlaciones débiles o negativas (`puntaje_medio_sin_eventos` vs eventos = `-0,172`; vs eventos por 100 inm. = `-0,257`; vs personas afectadas = `-0,226`; `pct_critico_alto` vs eventos = `-0,004`; `ZI` = `0,036`; `ZD` = `0,105`). Sin embargo, la estabilidad temporal de eventos por zona entre 2015–2020 y 2021–2026 es de apenas **`0,139`** (y `eventos_previos_medio` vs eventos de zona = `-0,258`), lo que confirma que la serie agregada de 14 zonas no es estable en el tiempo y no sirve como verdad de terreno.
- **Sensibilidad de pesos (`W_V` sobre `data/clean/`):**
  - `70 % física / 30 % social`: cambian de nivel **88** inmuebles; críticos pasan de 179 a **181**.
  - `40 % física / 60 % social`: cambian de nivel **129** inmuebles; críticos pasan de 179 a **174**.
  - Imputación de vacíos (`Q40`/`Q41`) por moda en lugar de peor categoría (`imput="moda"` en `src/modelo/risk_model.py`): cambian **11** inmuebles (críticos 179 → 174).

---

## 6. Factor de severidad de incendio (decisión del 9 dic 2026)

### 6.1 Qué es
Un multiplicador de la amenaza que se aplica **solo al incendio de cobertura vegetal**. Vive en el bloque `SEVERIDAD` de `config/pesos.yaml` (`incendio_forestal: 1.0`) y lo aplica `amenaza()` en `src/modelo/risk_model.py`. Ángel lo decidió el 9 de diciembre de 2026; no se cambia el valor sin una decisión nueva.

### 6.2 De dónde sale
Material, estado y distancia a la vegetación, las variables de sitio del incendio, no recogen lo destructivo de ese evento. Sin factor, el incendio quedaba muy por debajo de las otras amenazas: solo **2** inmuebles críticos de incendio frente a **111** de inundación y **40** de deslizamiento.

Los eventos históricos del sample muestran lo contrario. Las viviendas destruidas por cada 100 inmuebles (`ref/analisis_incendio.py`) son:

| Amenaza | Viviendas destruidas por 100 inmuebles | Normalizado al tipo más severo |
|---|---:|---:|
| Incendio forestal | **24,44** | **1,00** |
| Deslizamiento (remoción en masa) | 7,94 | 0,325 |
| Inundación | 6,88 | 0,281 |

### 6.3 Fórmula

$$
A' = 1 - (1 - A)\,(1 - f), \qquad f = 1{,}00 \;\Rightarrow\; A' = 1
$$

$A$ es la amenaza ya calculada (banda, posición y multiamenaza). Con $f = 1{,}00$ la amenaza de todo inmueble de incendio parte del máximo de la escala. Lo que sigue distinguiendo una vivienda de otra es su vulnerabilidad física y social. Si el plan incluye franja cortafuego, esa obra resta un escalón (`0,30`) **después** del factor, para que la medida siga bajando el puntaje.

### 6.4 Por qué solo incendio
Inundación (0,281) y deslizamiento (0,325) no llevan el factor: sus variables de sitio (distancia al cauce, pendiente, muro de contención, alcantarillado) ya los diferencian de forma útil. El incendio es el único cuyas variables de sitio no recogen la severidad del evento.

### 6.5 Efecto en las cifras (antes → después del factor)

| Indicador | Antes | Después |
|---|---:|---:|
| Inmuebles críticos | 153 | **179** |
| Personas en crítico | 940 | **1.104** |
| Menores de 5 / adultos mayores / discapacidad en crítico | 193 / 100 / 18 | **229 / 114 / 24** |
| Altos / medios / bajos | 317 / 259 / 181 | **330 / 254 / 147** |
| Críticos de incendio | 2 | **28** |
| Meta: críticos que bajan (mitad–completo) | 109–136 | **122–160** |
| Meta: personas que salen de crítico | 641–849 | **735–1.003** |
| Medidas: mitigar / comunicar (inmuebles) | 404 / 416 | **443 / 377** |

Reubicar (36 viviendas, 219 personas) y vigilar (54) no cambian: los dos criterios de reubicación son de inundación y deslizamiento, y los 54 de vigilancia salen de `R1` y `R4`.

### 6.6 Efecto en la validación
El AUC global baja de **0,578** a **0,566**: el incendio ya no se ordena por distancia a la vegetación (todos parten de `A = 1`), y su AUC por tipo pasa de `0,494` a `0,484`. La calibración sigue siendo monotónica, con menos contraste entre crítico y bajo (`56,8 %` → `53,8 %` en crítico; `38,6 %` → `37,2 %` en bajo). La señal es moderada y no se ajusta el modelo para mejorarla: el factor responde a la severidad del evento, no a la correlación con el conteo previo.
