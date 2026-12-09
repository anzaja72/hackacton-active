#!/usr/bin/env bash
# Convierte capas de una geodatabase (.gdb), shapefile (.shp) o GeoPackage (.gpkg) a GeoJSON
# en EPSG:4326 (RFC 7946) dentro de data/capas/, para que el mapa las muestre como contexto.
# Las capas externas nunca entran al modelo de riesgo sin pasar por el componente de limpieza.
#
# Uso:  scripts/importar_capas.sh <ruta.gdb|.shp|.gpkg> "<fuente>" [capa1 capa2 ...]
#   Sin nombres de capa, convierte todas las capas vectoriales de la fuente.
# Ejemplo: scripts/importar_capas.sh ~/Descargas/amenazas_POT.gdb "POT Barranquilla 2026" amenaza_inundacion
# Requiere GDAL (ogr2ogr y ogrinfo):  brew install gdal
set -euo pipefail

if [ $# -lt 2 ]; then
  sed -n '2,10p' "$0"; exit 1
fi
command -v ogr2ogr >/dev/null || { echo "Falta GDAL: brew install gdal" >&2; exit 1; }

ORIGEN="$1"; FUENTE="$2"; shift 2
RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
DESTINO="$RAIZ/data/capas"
mkdir -p "$DESTINO"

if [ $# -gt 0 ]; then
  CAPAS=("$@")
else
  CAPAS=()
  while IFS= read -r capa; do CAPAS+=("$capa"); done < <(ogrinfo -ro -q "$ORIGEN" | sed -nE 's/^([0-9]+: |Layer: )([^ ]+).*/\2/p')
fi
[ ${#CAPAS[@]} -gt 0 ] || { echo "No se encontraron capas vectoriales en $ORIGEN" >&2; exit 1; }

for capa in "${CAPAS[@]}"; do
  nombre="$(echo "$capa" | tr '[:upper:]' '[:lower:]' | tr -c 'a-z0-9_\n' '_')"
  salida="$DESTINO/$nombre.geojson"
  ogr2ogr -f GeoJSON "$salida" "$ORIGEN" "$capa" \
    -t_srs EPSG:4326 -lco RFC7946=YES -lco COORDINATE_PRECISION=6 -makevalid -overwrite
  n="$(ogrinfo -ro -so -al "$salida" | sed -nE 's/^Feature Count: //p' | head -1)"
  cat > "$DESTINO/$nombre.fuente.json" <<EOF
{"capa": "$nombre", "capa_original": "$capa", "fuente": "$FUENTE", "archivo_original": "$(basename "$ORIGEN")", "elementos": ${n:-0}, "importado": "$(date +%Y-%m-%d)"}
EOF
  echo "✔ $capa → data/capas/$nombre.geojson (${n:-0} elementos)"
done
