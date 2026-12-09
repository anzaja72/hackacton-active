# Capas externas

Aquí quedan las capas de contexto convertidas a GeoJSON (EPSG:4326) desde una geodatabase (.gdb), un shapefile o un GeoPackage, por ejemplo las de amenaza del POT o los estudios de la alcaldía:

```bash
scripts/importar_capas.sh <ruta.gdb> "<fuente>" [capa ...]
```

Cada capa deja dos archivos: `<capa>.geojson` y `<capa>.fuente.json` (fuente, archivo original, número de elementos y fecha). El mapa las muestra como contexto que se puede apagar (GET /api/capas). **No entran al modelo de riesgo** sin pasar por el componente de limpieza. Si una capa trae datos personales, no se copia aquí.
