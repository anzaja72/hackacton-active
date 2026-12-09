# Modelo de Riesgo Explicable — Territorio Previene

El modelo de riesgo (`src/modelo/risk_model.py`, funciones puras sin I/O) calcula un puntaje determinista y explicable de **0 a 100** para cada inmueble a partir de la tabla de pesos en `config/pesos.yaml`. La IA local **no** participa en el cálculo ni en la asignación de niveles.

> **Factor de severidad de incendio: decidido por Ángel (2026-12-09).** Solo incendio de cobertura vegetal, factor `1.0` en `config/pesos.yaml`. Ver sección 6.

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
El atributo `nivel_amenaza` del sitio define el piso de la banda (`BANDA`) y la variable continua propia del tipo afina la posición dentro del ancho de banda (`ANCHO_BANDA = 0.30`):
- **Pisos de banda:** `alta: 0.70` (rango $[0.70, 1.00]$), `media: 0.40` ($[0.40, 0.70]$), `baja: 0.10` ($[0.10, 0.40]$).
- **Posición en banda** (recortada a $[0, 1]$):
  - `inundacion`: $1 - \frac{\text{distancia\_cauce\_m}}{300}$
  - `deslizamiento`: $\frac{\text{pendiente\_terreno\_pct}}{45}$
  - `incendio_forestal`: $1 - \frac{\text{distancia\_vegetacion\_m}}{200}$
- **Multiamenaza geométrica (`Q61`):** si el punto cae dentro del polígono de otra zona, se combina $A = 1 - (1 - A_1)(1 - A_{\text{sec}})$, donde $A_{\text{sec}}$ es el centro de la banda secundaria. Los eventos históricos de zona **no** entran en $A$ para permitir una validación externa sin circularidad.

### 2.2 Vulnerabilidad física $VF \in [0, 1]$ (pesos por tipo)
- **Material (`MAT`):** Bloque/concreto `0.2`, Mixto `0.5`, Bahareque `0.7`, Madera `0.8`, Materiales recuperados `1.0`.
- **Estado estructural (`EST`):** Bueno `0.0`, Regular `0.5`, Malo `1.0`.
- **Variables binarias / normalizadas:** `informal` (`1.0` si `tipo_ocupacion == "Informal"`), `eventos` ($\min(\text{eventos\_previos}, 4) / 4$), `alcantarillado` (`1.0` si no tiene), `un_piso` (`1.0` si `num_pisos == 1`), `sin_muro` (`1.0` si `tiene_muro_contencion` es falso).

| Variable | Inundación | Deslizamiento | Incendio forestal |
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
- **`INM-00786`** (posición 1, `ZD-05`, deslizamiento): `R = 88,8` (`critico`, `A = 1,0`, `VF = 0,862`, `VS = 0,7`). Top-3: `nivel_amenaza_sitio` (+32,6), `estado` (+8,1), `personas` (+6,5).
- **`INM-00473`** (posición 2, `ZI-07`, inundación): `R = 88,7` (`critico`, `A = 0,988`, `VF = 0,8`, `VS = 0,79`). Top-3: `nivel_amenaza_sitio` (+33,1), `estado` (+8,1), `personas` (+6,6).

---

## 4. Distribución observada (`data/out/indicadores.json`)

Sobre los **910 inmuebles limpios** (`4.560` personas): puntaje mínimo **13,2**, mediana **55,6**, máximo **88,8**.

| Nivel | Inmuebles | Personas | Menores de 5 | Adultos mayores | Discapacidad |
|---|---:|---:|---:|---:|---:|
| **Crítico** | 153 | 940 | 193 | 100 | 18 |
| **Alto** | 317 | 1.670 | 325 | 160 | 33 |
| **Medio** | 259 | 1.166 | 202 | 100 | 21 |
| **Bajo** | 181 | 784 | 145 | 71 | 13 |

Por tipo de amenaza en nivel crítico: **111** de inundación, **40** de deslizamiento y **2** de incendio forestal.

---

## 5. Validación y sensibilidad (reporte honesto)

La validación (`src/validacion/validar.py`) recalcula el puntaje **sin `eventos_previos`** (`usar_eventos=False`, renormalizando `W_VF`) para evitar circularidad, y compara contra `eventos_previos >= 2` (431 positivos de 910 inmuebles) y contra `eventos_historicos.csv`:

- **AUC a nivel de inmueble:** **0,578** global (`0,624` usando solo la amenaza `A`; por tipo: inundación `0,568`, deslizamiento `0,568`, incendio forestal `0,494`). Señal moderada y honesta: no se ajusta el modelo para sobreajustar los datos sintéticos.
- **Calibración monotónica por nivel (sin `eventos_previos`):**
  - `critico` (155 inm.): **56,8 %** con ≥ 2 eventos (media `2,1`)
  - `alto` (309 inm.): **52,1 %** con ≥ 2 eventos (media `1,72`)
  - `medio` (262 inm.): **42,4 %** con ≥ 2 eventos (media `1,51`)
  - `bajo` (184 inm.): **38,6 %** con ≥ 2 eventos (media `1,26`)
- **Validación a nivel de zona (`n_zonas = 14`, Spearman):** el cruce agregado por zona arroja correlaciones débiles o negativas (`puntaje_medio_sin_eventos` vs eventos = `-0,018`; vs eventos por 100 inm. = `-0,207`; vs personas afectadas = `-0,407`; `pct_critico_alto` vs eventos = `0,111`; `ZI` = `0,036`; `ZD` = `0,105`). Sin embargo, la estabilidad temporal de eventos por zona entre 2015–2020 y 2021–2026 es de apenas **`0,139`** (y `eventos_previos_medio` vs eventos de zona = `-0,258`), lo que confirma que la serie agregada de 14 zonas no es estable en el tiempo y no sirve como verdad de terreno.
- **Sensibilidad de pesos (`W_V` sobre `data/clean/`):**
  - `70 % física / 30 % social`: cambian de nivel **81** inmuebles; críticos pasan de 153 a **158**.
  - `40 % física / 60 % social`: cambian de nivel **124** inmuebles; críticos pasan de 153 a **147**.
  - Imputación de vacíos por moda en lugar de peor categoría (análisis `ref/DISENO.md`): cambian 12 inmuebles (críticos 153 → 148).

---

## 6. Factor de severidad de incendio (decisión de Ángel)

El incendio de cobertura vegetal es un evento distinto. Material, estado y distancia a la vegetación no recogen su intensidad, y por eso el modelo sin factor dejaba **2** inmuebles críticos en incendio frente a **111** de inundación y **40** de deslizamiento.

Los eventos históricos muestran la disparidad: **24,44** viviendas destruidas por cada 100 inmuebles en incendio, frente a **7,94** en deslizamiento y **6,88** en inundación (`ref/analisis_incendio.py`). Normalizado al tipo más severo, el factor del incendio es **1,00**. Inundación (0,281) y deslizamiento (0,325) no se aplican: sus variables de sitio ya los diferencian.

Entra como amenaza secundaria, solo en incendio:

$$
A' = 1 - (1 - A)\,(1 - 1{,}00) = 1
$$

La amenaza de esos inmuebles parte del máximo de la escala. Lo que sigue distinguiendo una vivienda de otra es su vulnerabilidad física y social. Si el plan incluye franja cortafuego, esa obra resta un escalón (0,30) después del factor, para que la medida siga bajando el puntaje.

Con el factor, el sample queda en **179** críticos (1.104 personas: 229 menores de 5 años, 114 adultos mayores y 24 con discapacidad), **330** altos, **254** medios y **147** bajos. De los críticos, **28** son de incendio. La meta pasa a **122–160** inmuebles y **735–1.003** personas. El AUC del modelo queda en **0,566**.
