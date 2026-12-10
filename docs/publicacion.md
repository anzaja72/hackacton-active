# Publicar la vista ciudadana en internet

Solo la vista ciudadana sale a internet: **«Mi barrio»** y **«Terreno 3D»**, con el logo de la alcaldía y totales por zona y barrio.
El resto de la aplicación corre en el equipo local de la alcaldía: pantallas de funcionarios, datos por inmueble y hogar, plan, visitas y la IA con QVAC.

```
Equipo local (funcionario)                              Internet (Netlify, sitio estático)
  lote aprobado → modelo → plan                           publico.html · terreno3d.html
  Pantalla «Publicar» o make publicar  ── ZIP (HTTPS) ──▶  estatico/api/publico/*.json
  revisión de privacidad + manifiesto                     sin servidor, sin acceso de funcionarios
```

## Cómo se actualiza

1. El funcionario aprueba el lote en **Datos**. Así se recalculan el modelo y el plan.
2. En **Publicar** (`/publicar.html`, solo funcionario):
   - **Armar y revisar** genera `sitio_publico/`.
   - **Publicar en internet** lo sube a Netlify como despliegue de producción.
3. La ciudadanía ve en «Mi barrio» la fecha del lote y la fecha en que la alcaldía actualizó la página.

Desde la consola se hace lo mismo:

- `make publico`: solo arma.
- `make publicar`: arma y sube.

Para subir hace falta, en `.env`:

- `NETLIFY_AUTH_TOKEN`: token personal de Netlify.
- `NETLIFY_SITE_ID`: el ID del sitio. Si falta, se usa el de `.netlify/state.json`.

Sin esas dos variables se puede armar el paquete y subir la carpeta `sitio_publico/` a mano, arrastrándola a Netlify.

## Qué viaja y qué no

| Sí se publica | No se publica |
|---|---|
| Polígonos de zonas de amenaza y cauces | Inmuebles, direcciones y coordenadas de viviendas |
| Totales por zona y barrio; si son menos de 5, se publica «menos de 5» | Hogares, teléfonos, SISBÉN, tenencia |
| Alertas de lluvia por zona | Plan por inmueble, notas y fotos de visita |
| Conteos de calidad del lote por regla | Asistente de IA (QVAC sigue solo en el equipo local) |
| Fecha del lote y fecha de publicación (sin el nombre de quien publicó) | Pantallas e ingreso de funcionarios |

## Controles (Ley 1581 de 2012)

- **Solo rutas públicas.** El paquete se arma pidiendo las rutas `/api/publico/*` y las capas de zona sin sesión. Si alguna exige sesión, la publicación falla.
- **Lista cerrada de archivos.** Si aparece un archivo que no está en la lista (por ejemplo `ingresar.html`), no se publica.
- **Búsqueda de rastros individuales.** Se buscan identificadores `INM-` y `HOG-`, campos de hogar o de inmueble, coordenadas y geometrías de punto. Usa los mismos patrones que `src/privacidad`. Si encuentra alguno, no se publica.
- **Manifiesto.** `manifiesto.json` guarda el SHA-256 de cada archivo y una huella del conjunto. Sirve para comprobar qué versión está en línea.
- **Bitácora local.** `data/publicaciones/historial.jsonl` registra quién publicó, cuándo, qué lote, con qué huella y si se subió. No se versiona en el repositorio.
- **Cabeceras de seguridad.** `_headers` define `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy` y `Permissions-Policy`.

## Pruebas

`tests/test_publicacion.py` comprueba:

- que el paquete solo trae las páginas ciudadanas;
- que no lleva datos individuales;
- que no tiene acceso de funcionarios;
- que la revisión rechaza un identificador o un archivo de más;
- que las rutas de publicar exigen funcionario;
- que la subida envía a la API de Netlify el mismo ZIP del manifiesto.
