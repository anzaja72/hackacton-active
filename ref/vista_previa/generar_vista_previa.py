"""Genera ref/vista_previa/mapa_estilos.html: vista previa de los estilos del mapa (no es la app).

Uso (desde la raíz del repositorio):  python3 -I ref/vista_previa/generar_vista_previa.py
Lee data/raw/zonas_amenaza.geojson, data/raw/inmuebles.csv, ref/resultados_preliminares/resultados_inmuebles.csv
y ref/config/estilos_mapa.json. Leaflet se carga desde una CDN solo en esta vista previa; la app final lo guarda en web/vendor/.
"""
import csv
import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
zonas = json.loads((RAIZ / "data/raw/zonas_amenaza.geojson").read_text(encoding="utf-8"))
estilos = json.loads((RAIZ / "ref/config/estilos_mapa.json").read_text(encoding="utf-8"))

coords = {}
with open(RAIZ / "data/raw/inmuebles.csv", encoding="utf-8") as f:
    for r in csv.DictReader(f):
        lat, lon = float(r["latitud"]), float(r["longitud"])
        if lat < 0 < lon:  # coordenadas invertidas (regla Q20)
            lat, lon = lon, lat
        coords[r["id_inmueble"]] = (lat, lon)

puntos = []
with open(RAIZ / "ref/resultados_preliminares/resultados_inmuebles.csv", encoding="utf-8") as f:
    for r in csv.DictReader(f):
        lat, lon = coords[r["id_inmueble"]]
        puntos.append({"id": r["id_inmueble"], "lat": lat, "lon": lon, "nivel": r["nivel"],
                       "puntaje": float(r["puntaje"]), "zona": r["id_zona"]})

HTML = """<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><title>Vista previa de estilos del mapa · Territorio Previene</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" integrity="sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=" crossorigin="">
<style>
 body{margin:0;font-family:system-ui,-apple-system,"Public Sans",sans-serif;color:#111827;background:#F7F8FA}
 header{display:flex;gap:16px;align-items:center;padding:10px 16px;background:#fff;border-bottom:1px solid #E5E7EB}
 header h1{font-size:16px;margin:0}
 .seg button{border:1px solid #0F4C81;background:#fff;color:#0F4C81;padding:6px 12px;font-size:13px;cursor:pointer}
 .seg button.on{background:#0F4C81;color:#fff}
 .nota{font-size:12px;color:#4B5563;margin-left:auto}
 #mapa{height:calc(100vh - 50px)}
 .leyenda{background:#fff;padding:10px 12px;border:1px solid #E5E7EB;border-radius:8px;font-size:12px;line-height:1.6;max-width:240px}
 .leyenda b{display:block;margin-top:4px}
 .sw{display:inline-block;width:14px;height:10px;margin-right:6px;vertical-align:middle;border:1px solid #0003}
</style></head><body>
<header><h1>Vista previa de estilos del mapa</h1>
 <div class="seg" id="modos"></div>
 <span class="nota">Datos sintéticos del reto · Riesgo preliminar · No es la app</span></header>
<div id="mapa"></div>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js" integrity="sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo=" crossorigin=""></script>
<script>
const ZONAS = __ZONAS__, ESTILOS = __ESTILOS__, PUNTOS = __PUNTOS__;
const mapa = L.map('mapa', {preferCanvas:true});
L.tileLayer(ESTILOS.mapa_base.url, {attribution: ESTILOS.mapa_base.atribucion, maxZoom: 19}).addTo(mapa);
let capas = [];
function estiloZona(f, factor){
  const p = f.properties;
  if (p.elemento !== 'zona') return {color: ESTILOS.cauce.color, weight: ESTILOS.cauce.weight, opacity: ESTILOS.cauce.opacity};
  const e = ESTILOS.amenaza[p.tipo_amenaza][p.nivel_amenaza];
  return {...e, fillOpacity: e.fillOpacity * factor};
}
function dibujar(modo){
  capas.forEach(c => mapa.removeLayer(c)); capas = [];
  const m = ESTILOS.modos[modo];
  const orden = f => f.properties.elemento !== 'zona' ? 2 : (f.properties.nivel_amenaza === 'media' ? 0 : 1);
  const feats = [...ZONAS.features].sort((a,b) => orden(a) - orden(b));
  const z = L.geoJSON({type:'FeatureCollection', features: feats}, {
    style: f => estiloZona(f, m.factor_opacidad_poligonos),
    onEachFeature: (f, l) => { const p = f.properties;
      l.bindTooltip(p.elemento === 'zona' ? `${p.id_zona} · ${ESTILOS.amenaza[p.tipo_amenaza].etiqueta} · amenaza ${p.nivel_amenaza}<br>${p.nombre_zona}` : `Cauce ${p.id_zona}`); }
  }).addTo(mapa);
  capas.push(z);
  if (m.puntos !== 'nunca'){
    const rango = {bajo:0, medio:1, alto:2, critico:3};
    [...PUNTOS].sort((a,b) => rango[a.nivel] - rango[b.nivel]).forEach(p => {
      const r = ESTILOS.riesgo[p.nivel];
      const gris = m.puntos === 'grises';
      const c = L.circleMarker([p.lat, p.lon], {
        radius: gris ? 2 : r.radio, color: gris ? '#6B7280' : r.borde, weight: gris ? 0.5 : 1.2,
        fillColor: gris ? '#9CA3AF' : r.color, fillOpacity: gris ? 0.55 : (r.forma === 'circulo_vacio' ? 0.15 : 0.95)
      }).bindTooltip(`${p.id} · ${p.zona} · ${p.puntaje.toFixed(1).replace('.', ',')} · ${r.etiqueta}`);
      c.addTo(mapa); capas.push(c);
    });
  }
  document.querySelectorAll('#modos button').forEach(b => b.classList.toggle('on', b.dataset.m === modo));
}
const leyenda = L.control({position:'bottomleft'});
leyenda.onAdd = () => { const d = L.DomUtil.create('div','leyenda'); let h = '<b>Amenaza del sitio</b>';
  for (const [k,v] of Object.entries(ESTILOS.amenaza)){ h += `<span class="sw" style="background:${v.alta.fillColor}"></span>${v.etiqueta} alta<br><span class="sw" style="background:${v.media.fillColor};border-style:dashed"></span>${v.etiqueta} media<br>`; }
  h += `<span class="sw" style="background:${ESTILOS.cauce.color};height:3px"></span>Cauce<b>Riesgo del inmueble</b>`;
  for (const v of Object.values(ESTILOS.riesgo)) h += `<span class="sw" style="background:${v.color};border-radius:50%"></span>${v.etiqueta}<br>`;
  d.innerHTML = h; return d; };
leyenda.addTo(mapa);
for (const [k,v] of Object.entries(ESTILOS.modos)){ const b = document.createElement('button'); b.textContent = v.etiqueta; b.dataset.m = k; b.onclick = () => dibujar(k); document.getElementById('modos').appendChild(b); }
mapa.fitBounds(L.geoJSON(ZONAS).getBounds(), {padding:[20,20]});
dibujar('amenaza');
</script></body></html>"""

salida = Path(__file__).with_name("mapa_estilos.html")
salida.write_text(HTML.replace("__ZONAS__", json.dumps(zonas, ensure_ascii=False))
                  .replace("__ESTILOS__", json.dumps(estilos, ensure_ascii=False))
                  .replace("__PUNTOS__", json.dumps(puntos, ensure_ascii=False)), encoding="utf-8")
print(f"Vista previa: {salida} ({len(puntos)} inmuebles, {len(zonas['features'])} elementos de zona)")
