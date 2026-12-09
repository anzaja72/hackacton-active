# Limpieza y Calidad de Datos — Territorio Previene

En gestión del riesgo municipal los datos llegan de distintas dependencias (catastro, visitas de campo, reportes de emergencias y pluviometría) con errores recurrentes. Por eso la limpieza en Territorio Previene es un **componente permanente del producto** (`src/limpieza/`) gobernado por `config/reglas_calidad.yaml`, sin umbrales ni alias quemados en el código.

---

## 1. Flujo de trabajo de un lote

La pantalla de calidad (`web/calidad.html`, P5) y la API (`/api/lotes`) operan en cuatro pasos trazables:

1. **Cargar (`POST /api/lotes`):** el funcionario carga archivos `.csv`, `.xlsx` o `.geojson` (inmuebles, hogares, eventos, zonas y/o lluvia). El sistema crea un identificador único de lote, calcula la huella **SHA-256** de cada archivo y guarda copias intactas en `lotes/<id>/originales/` (y `sha256.json`).
2. **Revisar:** el motor (`src/limpieza/motor.py`) aplica las 21 reglas de `config/reglas_calidad.yaml` y separa:
   - `limpios/`: registros válidos y corregidos automáticamente.
   - `cuarentena/`: registros que requieren decisión del funcionario (o bloquean la aprobación).
   - `bitacora_cambios.csv`: registro completo de cada cambio (`lote`, `archivo`, `registro`, `campo`, `valor_anterior`, `valor_nuevo`, `regla`, `accion`, `destino`, `usuario`, `fecha`).
   - En filas `Q01`, `Q02` y `Q31`, el sistema muestra hasta 3 sugerencias bajo el criterio **«¿Quiso decir…? [Aplicar] [Otra] [Excluir]»** con la etiqueta *«Sugerencia de IA local · usted decide»*. Ninguna sugerencia se aplica automáticamente.
3. **Aprobar (`POST /api/lotes/{id}/aprobar`):** solo se habilita cuando `bloqueantes_pendientes == 0`. El funcionario aprueba, corrige o excluye los casos de cuarentena (`POST /api/lotes/{id}/cuarentena/{registro}`) y confirma la aprobación.
4. **Qué cambió:** al aprobar, el sistema versiona el lote (`lotes/versiones.json`, `lotes/activo.json`), publica los limpios en `data/clean/`, recalcula `src.modelo.generar` y `src.plan.generar`, y devuelve el comparativo entre la versión anterior y la nueva.

---

## 2. Las 21 reglas de calidad (`config/reglas_calidad.yaml`)

Niveles de severidad:
- **`bloquea`**: impide aprobar el lote hasta que el funcionario lo resuelva.
- **`advertencia`**: marca el registro (viaja como bandera al modelo/ficha) o lo envía a cuarentena para revisión humana.
- **`correccion_auto`**: corrige de forma determinista y registra el cambio en `bitacora_cambios.csv`.

| ID | Nombre en YAML | Severidad | Acción | Qué detecta / qué hace | Lote `sample` |
|---|---|---|---|---|---:|
| `Q01` | `columnas_faltantes_o_alias` | `bloquea` | `cuarentena` | Columnas obligatorias faltantes; mapea nombres alternativos desde `alias_columnas` | 0 |
| `Q02` | `tipos_enumeraciones_rangos` | `advertencia` | `cuarentena` | Tipos incorrectos, valores fuera de rango o fuera de enumeración | 0 |
| `Q10` | `duplicado_exacto` | `correccion_auto` | `eliminar_copia` | Fila idéntica en todas las columnas (conserva la primera) | 5 |
| `Q11` | `casi_duplicado` | `advertencia` | `cuarentena` | Mismo `id` con distinto contenido o dos `id` a ≤ `distancia_casi_duplicado_m` (2 m) | 0 |
| `Q20` | `coordenadas_invertidas` | `correccion_auto` | `intercambiar_latlon` | Latitud/longitud intercambiadas cuyo intercambio cae dentro del `bbox` | 3 |
| `Q21` | `coordenadas_fuera_de_area` | `bloquea` | `cuarentena` | Punto fuera del `bbox` incluso tras intentar el intercambio | 0 |
| `Q30` | `barrio_normalizar` | `correccion_auto` | `normalizar` | Mayúsculas, tildes, espacios, sinónimos o similitud ≥ `0.85` contra el catálogo canónico | 6 |
| `Q31` | `barrio_desconocido` | `advertencia` | `cuarentena` | Barrio sin coincidencia sobre `barrio_umbral_similitud` | 0 |
| `Q40` | `vacio_material` | `correccion_auto` | `imputar_conservador` | `material_predominante` vacío → `"Materiales recuperados"` + bandera `incierto=True` | 15 |
| `Q41` | `vacio_estado` | `correccion_auto` | `imputar_conservador` | `estado_estructural` vacío → `"Malo"` + bandera `incierto=True` | 22 |
| `Q50` | `visita_antes_de_construccion` | `advertencia` | `marcar` | Año de `fecha_ultima_visita` menor a `anio_construccion_aprox` | 27 |
| `Q51` | `evento_futuro` | `advertencia` | `cuarentena` | Fecha de evento posterior a la fecha del sistema (`hoy`) | 1 (`EVT-0133`) |
| `Q52` | `construccion_nueva_sin_visita_valida` | `advertencia` | `marcar` | Construcción del `anio_actual` (2026) sin visita vigente | 39 (de 41; 30 nunca visitadas) |
| `Q60` | `nivel_vs_poligono` | `advertencia` | `marcar` | `nivel_amenaza` distinto del polígono que contiene al inmueble | 7 |
| `Q61` | `inmueble_en_dos_zonas` | `advertencia` | `marcar` | Inmueble dentro del polígono de otra zona (multiamenaza geométrica) | 19 |
| `Q70` | `hogar_sin_inmueble` | `bloquea` | `cuarentena` | `id_inmueble` del hogar no existe en `inmuebles` | 0 |
| `Q71` | `inmueble_sin_hogares` | `advertencia` | `marcar` | Inmueble con 0 hogares (por ejemplo, uso comercial) | 23 |
| `Q72` | `id_zona_inexistente` | `bloquea` | `cuarentena` | `id_zona` no existe en `zonas_amenaza.geojson` | 0 |
| `Q73` | `evento_fuera_de_su_zona` | `advertencia` | `marcar` | Coordenadas del evento fuera de los polígonos de su zona (franja baja) | 23 |
| `Q80` | `codigos_como_texto` | `correccion_auto` | `texto` | Códigos largos (`codigo_predial` 17 dígitos, IDs) preservados como texto | 0 |
| `Q81` | `cuadre_hogares_inmueble` | `advertencia` | `cuarentena` | Descuadre entre `num_hogares`/personas/subgrupos del inmueble y suma de hogares | 0 |

**Totales verificados en `lotes/sample/informe_calidad.json`:**
- Inmuebles de entrada: **915** → inmuebles limpios: **910** (0 inmuebles en cuarentena).
- Hogares limpios: **1.220** · eventos limpios: **139** (140 originales menos `EVT-0133` fechado `2026-12-13` en cuarentena).
- Correcciones automáticas: **51** (`Q10=5`, `Q20=3`, `Q30=6`, `Q40=15`, `Q41=22`).
- Marcas: **138** (`Q50=27`, `Q52=39`, `Q60=7`, `Q61=19`, `Q71=23`, `Q73=23`).
- Registros en cuarentena: **1** (`EVT-0133`, `Q51`), bloqueantes pendientes: **0**, filas en `bitacora_cambios.csv`: **190** (191 líneas incluyendo encabezado).

> **Advertencia sobre archivos Excel (`.xlsx`):** la auditoría inicial demostró que el archivo `.xlsx` del paquete corrompe 505 valores de `codigo_predial` de 17 dígitos al almacenarlos como flotante. El sistema procesa prioritariamente CSV con columnas de código leídas como texto (`columnas_texto`) y advierte si se carga un `.xlsx`.

---

## 3. Parámetros configurables en `config/reglas_calidad.yaml`

Los siguientes valores se editan en YAML sin modificar código Python (validado en `tests/test_limpieza.py`):

- `bbox`: `{lat_min: 10.90, lat_max: 11.07, lon_min: -74.88, lon_max: -74.75}`
- `distancia_casi_duplicado_m`: `2`
- `barrio_umbral_similitud`: `0.85`
- `barrio_sinonimos`: diccionario clave→valor canónico (p. ej. `{"villa d. sol": "Villa del Sol"}`)
- `catalogo_barrios`: `auto` (unión de la propiedad `barrios` en `zonas_amenaza.geojson`) o ruta a un CSV externo
- `imputacion_conservadora`: `{material_predominante: "Materiales recuperados", estado_estructural: "Malo"}`
- `predial_largo`: `17`
- `anio_actual`: `2026` · `hoy`: `auto` · `tolerancia_cuadre_personas`: `0`
- `esquema`: listas de `obligatorias`, `enumeraciones` y `rangos` por archivo (`inmuebles`, `hogares`, `eventos`, `lluvia`).

---

## 4. Cómo agregar un alias, sinónimo o nueva regla

1. **Agregar un alias de columna:** añada la entrada bajo `alias_columnas.<archivo>` en `config/reglas_calidad.yaml`, por ejemplo `sector: barrio` dentro de `inmuebles`. No requiere cambios de código.
2. **Agregar un sinónimo de barrio:** agréguelo en `parametros.barrio_sinonimos`, por ejemplo `"las garzas sector 2": "Las Garzas"`.
3. **Ajustar un umbral:** modifique `barrio_umbral_similitud`, `bbox`, `distancia_casi_duplicado_m` o `esquema.<archivo>.rangos` directamente en el YAML; el motor recarga el archivo en cada ejecución.
4. **Agregar una regla nueva (`Qxx`):**
   - Registre el objeto `{id, nombre, descripcion, severidad, accion}` bajo `reglas:` en `config/reglas_calidad.yaml`.
   - Implemente su función de evaluación en `src/limpieza/motor.py` respetando `Lote.add(...)` para que deje rastro en `bitacora_cambios.csv` y aparezca en `informe_calidad.json` (validado contra `contracts/informe_calidad.schema.json`).
   - Agregue un caso unitario en `tests/test_limpieza.py`.
