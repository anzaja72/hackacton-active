# Prueba de QVAC (9 dic 2026, Apple M5, 16 GB)

Script y salidas de la prueba descrita en `PLAN_UX_STITCH.md` §14.7. No incluye el entorno virtual (160 MB) ni los modelos (2,6 GB en `~/.qvac/models`): se recrean así, desde la raíz del paquete:

```bash
uv venv --python 3.11 .venv-qvac
uv pip install --python .venv-qvac/bin/python numpy "tetherto-qvac-sdk==0.26.0" -f https://github.com/tetherto/qvac/releases/expanded_assets/sdk-v0.26.0
.venv-qvac/bin/python -I ref/qvac_prueba/prueba_qvac.py data/raw/inmuebles.csv
```

La primera corrida descarga `QWEN3_4B_INST_Q4_K_M` (2,50 GB) y `EMBEDDINGGEMMA_300M_Q4_0` (0,28 GB) al caché de QVAC.

- `salida_prueba.txt`: primera corrida (con descarga). Las sugerencias combinan las dos señales con el **máximo**.
- `salida_prueba2.txt`: segunda corrida (modelos ya en caché), con la combinación por **promedio**, que es la que se adoptó.
