# Territorio Previene: carpeta de construcción

Esta carpeta es la raíz del proyecto. Se abre completa en Antigravity y el swarm construye todo dentro de ella. Trae los datos del reto, todo el diseño y las pruebas hechas. El código (`src/`, `web/`, `tests/`, `docs/`) lo genera el swarm.

## 1. Antes de abrirla en Antigravity (unos 15 minutos)

**a) Herramientas en la Mac:** Python 3.11, `uv` y, solo si va a importar una geodatabase, GDAL (`brew install gdal`).

**b) QVAC y los modelos** (unos 2,8 GB; si ya están en `~/.qvac/models`, no se vuelven a descargar):

```bash
uv venv --python 3.11 .venv-qvac
```
```bash
uv pip install --python .venv-qvac/bin/python numpy "tetherto-qvac-sdk==0.26.0" -f https://github.com/tetherto/qvac/releases/expanded_assets/sdk-v0.26.0
```
```bash
.venv-qvac/bin/python -I ref/qvac_prueba/prueba_qvac.py data/raw/inmuebles.csv
```

La última línea es la prueba: debe mostrar 3 respuestas «verificada» y 9 de 9 sugerencias acertadas.

**c) MCP de Stitch en Antigravity:** agréguelo en la configuración de MCP de Antigravity e inicie sesión con su cuenta de Google. Lo usa solo el agente @diseno. Si no se conecta, el swarm sigue sin él: @mapa maqueta con `ref/config/estilos_mapa.json` y la vista previa del mapa.

**d) Si la alcaldía le entrega una geodatabase (.gdb)** con polígonos de amenaza, conviértala antes de empezar:

```bash
scripts/importar_capas.sh ~/Downloads/archivo.gdb "Nombre de la fuente"
```

Las capas quedan en `data/capas/` y el mapa las muestra como contexto, con su fuente.

**e) Secretos:** copie `.env.example` como `.env`. No escriba ningún token en otro archivo.

## 2. Construir

1. En Antigravity, abra esta carpeta (`territorio-previene/`) como espacio de trabajo.
2. Abra el chat del agente y pegue **todo** el contenido de `PROMPT_ANTIGRAVITY_SWARM.md`. Empieza con `/swarm`.
3. El swarm lee primero `ref/` y luego reparte el trabajo por fases: contratos → diseño ‖ limpieza, modelo, plan e IA local → API, mapa y privacidad → documentos → verificación.
4. Revise el tablero del swarm. **No apruebe el peso de incendio**: esa decisión es de Ángel (ver `ref/PLAN_CONSOLIDADO.md` §11).

## 3. Cómo saber que quedó bien

- `uvicorn src.api.app:app` levanta la app en `http://127.0.0.1:8000`, y `/docs` muestra la API.
- El mapa se ve como `ref/vista_previa/mapa_estilos.html` (ábrala para comparar): polígonos de colores por tipo de amenaza, tres modos y la leyenda separada.
- Las cifras coinciden con `ref/resultados_preliminares/` (153 críticos; meta de 109 a 136).
- Con el wifi apagado, el asistente responde y el indicador dice «IA local».
- `docs/entregables.md` tiene todo en ✔ para los dos retos.

## 4. Qué hay en cada ruta

```
territorio-previene/
├── LEEME_PRIMERO.md               ← este archivo
├── PROMPT_ANTIGRAVITY_SWARM.md    ← el prompt que se pega en Antigravity
├── .env.example                   ← variables (copiar como .env; nunca subir .env)
├── .gitignore                     ← excluye secretos, entornos, salidas y ref/retos/
├── data/
│   ├── raw/                       ← sample del reto: inmuebles, hogares, zonas_amenaza.geojson, eventos, lluvia, costos, diccionario
│   └── capas/                     ← capas externas convertidas desde .gdb/.shp/.gpkg (vacía al inicio)
├── scripts/
│   └── importar_capas.sh          ← .gdb/.shp/.gpkg → GeoJSON EPSG:4326 con su ficha de fuente (probado)
└── ref/                           ← todo lo que el swarm lee antes de construir
    ├── PLAN_CONSOLIDADO.md        ← resumen del plan completo
    ├── DESCRIPCION_NO_TECNICA.md  ← explicación sin tecnicismos (base del README y del pitch)
    ├── DISENO.md                  ← auditoría de datos, modelo de riesgo, plan, privacidad, limpieza
    ├── PLAN_UX_STITCH.md          ← usuarios, pantallas, sistema visual, mapa (§6.5), IA local (§14), reto QVAC (§15)
    ├── STITCH_PROMPTS.md          ← prompts para generar cada pantalla en Stitch
    ├── config/
    │   ├── reglas_calidad.yaml    ← 21 reglas de limpieza
    │   └── estilos_mapa.json      ← colores de polígonos, cauces, niveles de riesgo y modos del mapa
    ├── vista_previa/              ← mapa_estilos.html y el script que lo genera
    ├── modelo_prototipo.py        ← prototipo del modelo de riesgo
    ├── limpieza_prototipo.py      ← prototipo de la limpieza
    ├── analisis_incendio.py       ← análisis para la decisión pendiente de incendio
    ├── resultados_preliminares/   ← salida de referencia para comparar
    ├── lotes/                     ← ejemplos de lote limpio y lote sucio con bitácora y cuarentena
    ├── qvac_prueba/               ← prueba real de QVAC en la Mac (script, salidas, cómo recrearla)
    └── retos/                     ← documentos originales de los dos retos (no se suben al repositorio)
```

Datos: todos son sintéticos y los entregaron los organizadores. No describen barrios ni familias reales.
