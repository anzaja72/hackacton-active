"""make publico  -> arma sitio_publico/ y lo revisa.
make publicar -> además lo sube a Netlify (NETLIFY_AUTH_TOKEN y NETLIFY_SITE_ID en .env)."""
import getpass
import sys

from src.publicacion import DESTINO, ErrorPublicacion, publicar

subir = "--subir" in sys.argv
try:
    r = publicar(f"consola:{getpass.getuser()}", subir=subir)
except ErrorPublicacion as e:
    sys.exit(f"No se publicó: {e}")
print(f"Vista ciudadana armada en {DESTINO}: {r['archivos']} archivos, lote {r['lote']} ({r['lote_estado']}), "
      f"sin datos por inmueble ni por hogar.")
if r["subido"]:
    print(f"Publicada en {r['despliegue']['url']} (despliegue {r['despliegue']['id']}).")
