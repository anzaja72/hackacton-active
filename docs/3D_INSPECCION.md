# Inspección de la vista 3D

La aplicación es FastAPI (`src/api/app.py`) más archivos estáticos en `web/`. `make api` abre `http://127.0.0.1:8000`. En Netlify no hay Python: `web/js/comun.js` reescribe `/api` hacia `web/estatico` si la ruta falla. El terreno no pasa por esa reescritura: la página pide `/datos3d/terreno.json` y los PNG, que StaticFiles y Netlify sirven igual. `GET /api/3d/terreno` devuelve el mismo JSON cuando el servidor Python está encendido.

`TP.apiFetch` añade el token de funcionario y, si `/api` no responde, lee `/estatico`. La vista pública solo llama `/api/publico/zonas.geojson`. La de funcionario, además, `/api/inmuebles.geojson`. El relieve no entra al modelo: los puntajes siguen saliendo de `config/pesos.yaml`, con el factor de severidad 1,00 solo para incendio de cobertura vegetal.

`scripts/preparar_dem.py --fuente copernicus` recorta el Copernicus DEM GLO-30 (dos celdas, sin cuenta) y baja una imagen Sentinel-2 cloudless alineada al mismo recuadro. La ortofoto del IGAC (`Orto500_08001_20220325`) no está en el equipo: Colombia en Mapas pide iniciar sesión. `es_terreno_real` queda en true. El modo `--fuente sintetico` sigue disponible para las pruebas, sin red. three.js 0.170.0 está en `web/vendor/three`, sin CDN. Las pruebas viven en `tests/test_3d_terreno.py`.
