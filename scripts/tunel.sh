#!/usr/bin/env bash
# Comparte el servidor local de Territorio Previene (puerto 8000 por defecto)
# mediante un túnel P2P cifrado con Holesail, sin abrir puertos ni usar nube.
#
# Comandos verificados en la documentación oficial de Holesail:
#   Instalación:  npm install -g holesail
#   Servidor:     holesail --live <PUERTO> [--host <HOST>] [--public] [--key <CLAVE>] [--force] [--log]
#   Cliente:      holesail <CLAVE_CONEXION>   (ejemplo: holesail hs://...)
#   Ayuda CLI:    holesail --help
#
# Uso de este script:
#   ./scripts/tunel.sh              # comparte 127.0.0.1:8000 en modo privado (clave hs://... generada)
#   ./scripts/tunel.sh 8000         # especifica el puerto local
#   ./scripts/tunel.sh 8000 --public
set -euo pipefail

PUERTO="${1:-8000}"
MODO_EXTRA="${2:-}"
HOST="${HOLESAIL_HOST:-127.0.0.1}"

if ! command -v holesail >/dev/null 2>&1; then
  cat >&2 <<'EOF'
ERROR: 'holesail' no está instalado en este equipo.

Pasos verificables para instalarlo y compartir la app por P2P:
  1. Requiere Node.js y npm. Verifique con: node -v && npm -v
  2. Instale Holesail globalmente:
       npm install -g holesail
  3. Verifique los flags disponibles en su versión instalada:
       holesail --help
  4. Inicie primero la app en otra terminal:
       make api
  5. En esta terminal, comparta el puerto local 8000:
       holesail --live 8000 --host 127.0.0.1
  6. En el equipo de campo, conéctese con la clave hs://... generada:
       holesail <clave-hs://...>
EOF
  exit 1
fi

echo "== Compartiendo http://${HOST}:${PUERTO} por túnel P2P Holesail =="
echo "   En el equipo de campo ejecute: holesail <clave-hs://...>"
echo "   La inferencia QVAC y los datos permanecen en este equipo."

if [ "$MODO_EXTRA" = "--public" ]; then
  exec holesail --live "$PUERTO" --host "$HOST" --public
fi

exec holesail --live "$PUERTO" --host "$HOST"
