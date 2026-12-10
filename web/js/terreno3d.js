/* Terreno 3D. El relieve es contexto visual: no recalcula amenaza, vulnerabilidad ni puntaje. */
import * as THREE from "three";
import { OrbitControls } from "/vendor/three/OrbitControls.js";

const esc = TP.escapar;
const $ = (id) => document.getElementById(id);
const q = new URLSearchParams(location.search);
// Vista ciudadana: por enlace (?vista=publica) o porque es el sitio publicado (data-sitio="publico").
const VISTA_PUBLICA = q.get("vista") === "publica" || document.documentElement.dataset.sitio === "publico";
if (VISTA_PUBLICA) TP.establecerRol("publico", { silencioso: true });

const COLOR_TIPO = {
  inundacion: "#1D4ED8",
  deslizamiento: "#7C2D12",
  incendio_forestal: "#B91C1C",
};
const COLOR_NIVEL = {
  critico: "#B42318",
  alto: "#E86A12",
  medio: "#F4C430",
  bajo: "#5B7A99",
};
const NIVELES = ["critico", "alto", "medio", "bajo"];

const estado = {
  generacion: 0,
  meta: null,
  pixeles: null,
  anchoPx: 0,
  altoPx: 0,
  exageracion: 3,
  publico: TP.obtenerRol() === "publico",
  zonas: [],
  columnas: [],
  alturas: null,
  malla: null,
  agua: null,
  grupoCauces: null,
  grupoPuntos: null,
  grupoRotulos: null,
  textura: null,
  hillshade: null,
  foto: null,
  modo: "sombreado",
  camaraInicio: null,
  objetivoInicio: null,
  renderer: null,
  scene: null,
  camera: null,
  controls: null,
  animando: false,
};

function pintarBarra() {
  if (VISTA_PUBLICA) {
    // Sin enlaces a pantallas de funcionario: el mapa por inmueble vive solo en el equipo local.
    TP.renderCabeceraPublica("terreno");
    document.querySelectorAll(".t3-mapa").forEach((a) => a.remove());
    const sinWebgl = $("t3-sin-webgl");
    if (sinWebgl) sinWebgl.innerHTML = 'Este equipo no puede mostrar el terreno en 3D. Use la página <a href="/publico.html">Mi barrio</a>.';
    return;
  }
  TP.renderBarraSuperior("terreno", {
    onCambioRol() {
      estado.publico = TP.obtenerRol() === "publico";
      pintarBarra();
      arrancar();
    },
  });
}

function hayWebGL() {
  try {
    const c = document.createElement("canvas");
    return !!(window.WebGLRenderingContext && (c.getContext("webgl2") || c.getContext("webgl")));
  } catch (_) {
    return false;
  }
}

function mensaje(texto) {
  $("t3-estado").textContent = texto;
}

async function cargarVistaPublica() {
  return TP.apiFetch("/api/publico/zonas.geojson");
}

async function cargarVistaFuncionario() {
  const zonas = await TP.apiFetch("/api/publico/zonas.geojson");
  const inmuebles = await TP.apiFetch("/api/inmuebles.geojson");
  return { zonas, inmuebles };
}

async function cargarGrupo(orden) {
  const plan = await TP.apiFetch("/api/plan");
  const lista = Array.isArray(plan) ? plan : (plan && plan.grupos) || [];
  return lista.find((g) => String(g.orden) === String(orden)) || null;
}

function textoOPendiente(v) {
  if (v == null || String(v).trim() === "") return "pendiente";
  return String(v);
}

function alturaDesdeTexto(texto) {
  const t = String(texto == null ? "" : texto).trim();
  if (/^\d+$/.test(t)) return 15 + Number(t) * 1.5;
  return 20;
}

function zonasUnicas(fc) {
  const mapa = new Map();
  (fc.features || []).forEach((f) => {
    const p = f.properties || {};
    const id = p.id_zona;
    if (!id || (f.geometry && f.geometry.type.indexOf("Line") === 0)) return;
    if (!mapa.has(id)) mapa.set(id, { id, props: p, features: [] });
    mapa.get(id).features.push(f);
  });
  return [...mapa.values()];
}

function anillosDe(geometria) {
  if (!geometria) return [];
  if (geometria.type === "Polygon") return geometria.coordinates.map((anillo) => [anillo]);
  if (geometria.type === "MultiPolygon") return geometria.coordinates.map((poly) => poly);
  return [];
}

function lineasDe(fc) {
  const lineas = [];
  (fc.features || []).forEach((f) => {
    const g = f.geometry || {};
    if (g.type === "LineString") lineas.push(g.coordinates);
    if (g.type === "MultiLineString") g.coordinates.forEach((c) => lineas.push(c));
  });
  return lineas;
}

function metrosDe(r, g, b) {
  return r * 256 + g + b / 256 - 32768;
}

function muestrear(lon, lat) {
  const meta = estado.meta;
  const [oeste, sur, este, norte] = meta.bbox_lonlat;
  const u = (lon - oeste) / (este - oeste);
  const v = (norte - lat) / (norte - sur);
  const x = Math.min(estado.anchoPx - 1, Math.max(0, u * (estado.anchoPx - 1)));
  const y = Math.min(estado.altoPx - 1, Math.max(0, v * (estado.altoPx - 1)));
  const x0 = Math.floor(x);
  const y0 = Math.floor(y);
  const x1 = Math.min(estado.anchoPx - 1, x0 + 1);
  const y1 = Math.min(estado.altoPx - 1, y0 + 1);
  const tx = x - x0;
  const ty = y - y0;
  const leer = (px, py) => {
    const i = (py * estado.anchoPx + px) * 4;
    const d = estado.pixeles;
    return metrosDe(d[i], d[i + 1], d[i + 2]);
  };
  const a = leer(x0, y0);
  const b = leer(x1, y0);
  const c = leer(x0, y1);
  const d = leer(x1, y1);
  return a * (1 - tx) * (1 - ty) + b * tx * (1 - ty) + c * (1 - tx) * ty + d * tx * ty;
}

function xz(lon, lat) {
  const meta = estado.meta;
  const [oeste, sur, este, norte] = meta.bbox_lonlat;
  const anchoM = meta.ancho_px * meta.metros_por_pixel_x;
  const altoM = meta.alto_px * meta.metros_por_pixel_y;
  return [(lon - oeste) / (este - oeste) * anchoM, (norte - lat) / (norte - sur) * altoM];
}

function centro(feature) {
  const g = feature.geometry || {};
  const anillo = g.type === "Polygon" ? g.coordinates[0] : g.type === "MultiPolygon" ? g.coordinates[0][0] : null;
  if (!anillo || !anillo.length) return null;
  let lon = 0;
  let lat = 0;
  anillo.forEach((p) => {
    lon += p[0];
    lat += p[1];
  });
  return [lon / anillo.length, lat / anillo.length];
}

function cargarImagen(url) {
  return new Promise((resolver, rechazar) => {
    const img = new Image();
    img.onload = () => resolver(img);
    img.onerror = () => rechazar(new Error(url));
    img.src = url;
  });
}

function pixelesDe(img) {
  const c = document.createElement("canvas");
  c.width = img.width;
  c.height = img.height;
  const g = c.getContext("2d", { willReadFrequently: true });
  g.drawImage(img, 0, 0);
  return g.getImageData(0, 0, img.width, img.height).data;
}

function pieTerreno() {
  if (!estado.meta) return;
  const partes = [estado.meta.atribucion];
  if (estado.modo === "foto" && estado.meta.atribucion_orto) partes.push(estado.meta.atribucion_orto);
  $("t3-atrib").textContent = partes.filter(Boolean).join(" ");
}

function canvasBase(pendiente) {
  const w = estado.anchoPx;
  const h = estado.altoPx;
  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  const g = c.getContext("2d", { willReadFrequently: true });
  if (estado.modo === "foto" && estado.foto && !pendiente) {
    g.drawImage(estado.foto, 0, 0, w, h);
    return c;
  }
  if (estado.hillshade && !pendiente) {
    g.drawImage(estado.hillshade, 0, 0, w, h);
    const pix = g.getImageData(0, 0, w, h);
    let minimo = 255;
    let maximo = 0;
    for (let i = 0; i < pix.data.length; i += 4) {
      minimo = Math.min(minimo, pix.data[i]);
      maximo = Math.max(maximo, pix.data[i]);
    }
    const rango = Math.max(1, maximo - minimo);
    for (let i = 0; i < pix.data.length; i += 4) {
      const tono = 60 + ((pix.data[i] - minimo) / rango) * 180;
      pix.data[i] = tono;
      pix.data[i + 1] = tono;
      pix.data[i + 2] = tono * 0.94;
    }
    g.putImageData(pix, 0, 0);
  } else {
    g.fillStyle = "#C5CDD4";
    g.fillRect(0, 0, w, h);
  }
  if (pendiente) {
    const img = g.createImageData(w, h);
    const mx = estado.meta.metros_por_pixel_x;
    const my = estado.meta.metros_por_pixel_y;
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        const lon = estado.meta.bbox_lonlat[0] + (x / (w - 1)) * (estado.meta.bbox_lonlat[2] - estado.meta.bbox_lonlat[0]);
        const lat = estado.meta.bbox_lonlat[3] - (y / (h - 1)) * (estado.meta.bbox_lonlat[3] - estado.meta.bbox_lonlat[1]);
        const h0 = muestrear(lon, lat);
        const hx = muestrear(
          Math.min(estado.meta.bbox_lonlat[2], lon + (estado.meta.bbox_lonlat[2] - estado.meta.bbox_lonlat[0]) / w),
          lat
        );
        const hy = muestrear(
          lon,
          Math.max(estado.meta.bbox_lonlat[1], lat - (estado.meta.bbox_lonlat[3] - estado.meta.bbox_lonlat[1]) / h)
        );
        const p = Math.min(1, Math.hypot((hx - h0) / mx, (hy - h0) / my) * 2);
        const i = (y * w + x) * 4;
        img.data[i] = 150 + p * 90;
        img.data[i + 1] = 150 - p * 60;
        img.data[i + 2] = 145 - p * 70;
        img.data[i + 3] = 255;
      }
    }
    g.putImageData(img, 0, 0);
  }
  const pix = g.getImageData(0, 0, w, h);
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const i = (y * w + x) * 4;
      const lon = estado.meta.bbox_lonlat[0] + (x / Math.max(1, w - 1)) * (estado.meta.bbox_lonlat[2] - estado.meta.bbox_lonlat[0]);
      const lat = estado.meta.bbox_lonlat[3] - (y / Math.max(1, h - 1)) * (estado.meta.bbox_lonlat[3] - estado.meta.bbox_lonlat[1]);
      if (muestrear(lon, lat) <= 0.5) {
        pix.data[i] = Math.round(pix.data[i] * 0.45 + 126 * 0.55);
        pix.data[i + 1] = Math.round(pix.data[i + 1] * 0.45 + 182 * 0.55);
        pix.data[i + 2] = Math.round(pix.data[i + 2] * 0.45 + 214 * 0.55);
      }
    }
  }
  g.putImageData(pix, 0, 0);
  return c;
}

function dibujarZonas(ctx, activas) {
  if (!activas) return;
  const lienzo = ctx.canvas;
  const [oeste, , este, norte] = estado.meta.bbox_lonlat;
  const sur = estado.meta.bbox_lonlat[1];
  const aPx = (lon, lat) => [
    ((lon - oeste) / (este - oeste)) * lienzo.width,
    ((norte - lat) / (norte - sur)) * lienzo.height,
  ];
  estado.zonas.forEach((z) => {
    z.features.forEach((f) => {
      const nivel = (f.properties && f.properties.nivel_amenaza) || "alta";
      const color = COLOR_TIPO[f.properties.tipo_amenaza] || "#4B5563";
      ctx.fillStyle = color;
      ctx.strokeStyle = color;
      ctx.lineWidth = 2;
      ctx.globalAlpha = nivel === "media" ? 0.28 : 0.5;
      anillosDe(f.geometry).forEach((polys) => {
        ctx.beginPath();
        polys.forEach((anillo) => {
          anillo.forEach((p, i) => {
            const [x, y] = aPx(p[0], p[1]);
            if (i === 0) ctx.moveTo(x, y);
            else ctx.lineTo(x, y);
          });
          ctx.closePath();
        });
        ctx.fill("evenodd");
        ctx.globalAlpha = 0.9;
        ctx.stroke();
      });
    });
  });
  ctx.globalAlpha = 1;
}

function actualizarTextura() {
  if (!estado.textura) return;
  const c = estado.textura.image;
  const g = c.getContext("2d");
  g.clearRect(0, 0, c.width, c.height);
  if (estado.modo === "foto" && estado.foto && !$("capa-pendiente").checked) {
    g.drawImage(estado.foto, 0, 0, c.width, c.height);
  } else {
    g.drawImage(canvasBase($("capa-pendiente").checked), 0, 0, c.width, c.height);
  }
  dibujarZonas(g, $("capa-zonas").checked);
  estado.textura.needsUpdate = true;
  pieTerreno();
}

function ponerModo(modo) {
  estado.modo = modo;
  $("t3-foto").setAttribute("aria-pressed", modo === "foto" ? "true" : "false");
  $("t3-sombra").setAttribute("aria-pressed", modo === "sombreado" ? "true" : "false");
  actualizarTextura();
}

function construirTerreno() {
  const meta = estado.meta;
  const anchoM = meta.ancho_px * meta.metros_por_pixel_x;
  const altoM = meta.alto_px * meta.metros_por_pixel_y;
  const n = 160;
  const geo = new THREE.BufferGeometry();
  const posiciones = new Float32Array((n + 1) * (n + 1) * 3);
  const uvs = new Float32Array((n + 1) * (n + 1) * 2);
  const alturas = new Float32Array((n + 1) * (n + 1));
  const [oeste, sur, este, norte] = meta.bbox_lonlat;
  let k = 0;
  for (let iy = 0; iy <= n; iy++) {
    for (let ix = 0; ix <= n; ix++) {
      const u = ix / n;
      const v = iy / n;
      const lon = oeste + u * (este - oeste);
      const lat = norte - v * (norte - sur);
      const h = muestrear(lon, lat);
      alturas[k] = h;
      posiciones[k * 3] = u * anchoM;
      posiciones[k * 3 + 1] = h * estado.exageracion;
      posiciones[k * 3 + 2] = v * altoM;
      uvs[k * 2] = u;
      uvs[k * 2 + 1] = 1 - v;
      k += 1;
    }
  }
  const indices = [];
  for (let iy = 0; iy < n; iy++) {
    for (let ix = 0; ix < n; ix++) {
      const a = iy * (n + 1) + ix;
      indices.push(a, a + n + 1, a + 1, a + 1, a + n + 1, a + n + 2);
    }
  }
  geo.setAttribute("position", new THREE.BufferAttribute(posiciones, 3));
  geo.setAttribute("uv", new THREE.BufferAttribute(uvs, 2));
  geo.setIndex(indices);
  geo.computeVertexNormals();
  const c = document.createElement("canvas");
  c.width = meta.ancho_px * 4;
  c.height = meta.alto_px * 4;
  const textura = new THREE.CanvasTexture(c);
  textura.colorSpace = THREE.SRGBColorSpace;
  estado.textura = textura;
  estado.alturas = alturas;
  const mat = new THREE.MeshBasicMaterial({ map: textura });
  const malla = new THREE.Mesh(geo, mat);
  estado.scene.add(malla);
  estado.malla = malla;
  actualizarTextura();

  const agua = new THREE.Mesh(
    new THREE.PlaneGeometry(anchoM, altoM),
    new THREE.MeshBasicMaterial({ color: 0x1e5aa8, transparent: true, opacity: 0.28, depthWrite: false })
  );
  agua.rotation.x = -Math.PI / 2;
  agua.position.set(anchoM / 2, 0.5 * estado.exageracion, altoM / 2);
  agua.visible = false;
  estado.scene.add(agua);
  estado.agua = agua;
  return { anchoM, altoM };
}

function aplicarExageracion() {
  if (!estado.malla) return;
  const pos = estado.malla.geometry.attributes.position;
  for (let i = 0; i < estado.alturas.length; i++) pos.setY(i, estado.alturas[i] * estado.exageracion);
  pos.needsUpdate = true;
  estado.malla.geometry.computeVertexNormals();
  if (estado.agua) estado.agua.position.y = 0.5 * estado.exageracion;
  estado.columnas.forEach(colocarColumna);
  estado.zonas.forEach((z) => {
    if (!z.malla) return;
    const y = muestrear(z.lon, z.lat) * estado.exageracion;
    z.malla.position.y = y;
    if (z.rotulo) z.rotulo.position.y = y + z.altura + 30;
  });
}

function vaciarGrupo(grupo) {
  if (!grupo) return;
  while (grupo.children.length) {
    const o = grupo.children.pop();
    if (o.geometry) o.geometry.dispose();
    if (o.material) {
      if (o.material.map) o.material.map.dispose();
      o.material.dispose();
    }
  }
}

function rotulo(texto, color) {
  const c = document.createElement("canvas");
  c.width = 256;
  c.height = 64;
  const g = c.getContext("2d");
  g.fillStyle = "rgba(255,255,255,0.94)";
  g.fillRect(0, 0, 256, 64);
  g.strokeStyle = color;
  g.lineWidth = 6;
  g.strokeRect(3, 3, 250, 58);
  g.fillStyle = "#142334";
  g.font = "700 28px Public Sans, sans-serif";
  g.textAlign = "center";
  g.textBaseline = "middle";
  g.fillText(texto, 128, 32);
  const mat = new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(c), depthTest: false });
  const s = new THREE.Sprite(mat);
  s.scale.set(420, 105, 1);
  return s;
}

function ponerPrismas() {
  vaciarGrupo(estado.grupoPuntos);
  vaciarGrupo(estado.grupoRotulos);
  estado.zonas.forEach((z) => {
    if (z.lon == null) return;
    const geo = new THREE.BoxGeometry(1, 1, 1);
    geo.translate(0, 0.5, 0);
    const texto = textoOPendiente((z.props.por_nivel_texto || {}).critico);
    z.altura = alturaDesdeTexto(texto);
    const [x, zz] = xz(z.lon, z.lat);
    const y = muestrear(z.lon, z.lat) * estado.exageracion;
    const mat = new THREE.MeshLambertMaterial({ color: COLOR_TIPO[z.props.tipo_amenaza] || "#4B5563" });
    const malla = new THREE.Mesh(geo, mat);
    malla.position.set(x, y, zz);
    malla.scale.set(220, z.altura, 220);
    malla.userData = { tipo: "zona", id: z.id };
    estado.grupoPuntos.add(malla);
    z.malla = malla;
    const etiqueta = (z.props.nombre_zona || z.id) + " · " + texto;
    const s = rotulo(etiqueta, COLOR_TIPO[z.props.tipo_amenaza] || "#4B5563");
    s.position.set(x, y + z.altura + 30, zz);
    estado.grupoRotulos.add(s);
    z.rotulo = s;
  });
}

const dummy = new THREE.Object3D();

function colocarColumna(item) {
  const [x, z] = xz(item.lon, item.lat);
  const y = muestrear(item.lon, item.lat) * estado.exageracion;
  dummy.position.set(x, y, z);
  const s = item.resaltado ? 1.5 : 1;
  dummy.scale.set(s, item.altura, s);
  dummy.rotation.set(0, 0, 0);
  dummy.updateMatrix();
  item.mesh.setMatrixAt(item.indice, dummy.matrix);
}

function ponerColumnas(fc, resaltados) {
  vaciarGrupo(estado.grupoPuntos);
  estado.columnas = [];
  NIVELES.forEach((nivel) => {
    const feats = (fc.features || []).filter((f) => (f.properties || {}).nivel === nivel);
    if (!feats.length) return;
    const geo = new THREE.CylinderGeometry(22, 22, 1, 6);
    geo.translate(0, 0.5, 0);
    const mat = new THREE.MeshLambertMaterial({ color: 0xffffff });
    const mesh = new THREE.InstancedMesh(geo, mat, feats.length);
    mesh.userData.nivel = nivel;
    mesh.userData.items = [];
    feats.forEach((f, i) => {
      const p = f.properties || {};
      const coords = (f.geometry && f.geometry.coordinates) || [0, 0];
      const item = {
        mesh,
        indice: i,
        lon: coords[0],
        lat: coords[1],
        altura: 20 + 1.2 * (Number(p.puntaje) || 0),
        nivel,
        props: p,
        resaltado: resaltados ? resaltados.has(p.id_inmueble) : false,
      };
      mesh.setColorAt(i, new THREE.Color(item.resaltado ? "#111827" : COLOR_NIVEL[nivel]));
      mesh.userData.items.push(item);
      estado.columnas.push(item);
      colocarColumna(item);
    });
    mesh.instanceMatrix.needsUpdate = true;
    if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
    estado.grupoPuntos.add(mesh);
  });
  aplicarFiltroNivel();
}

function ponerCauces(lineas) {
  vaciarGrupo(estado.grupoCauces);
  lineas.forEach((linea) => {
    const mat = new THREE.LineBasicMaterial({ color: 0x0284c7 });
    const pts = linea.map((p) => {
      const [x, z] = xz(p[0], p[1]);
      return new THREE.Vector3(x, muestrear(p[0], p[1]) * estado.exageracion + 4, z);
    });
    if (pts.length < 2) return;
    estado.grupoCauces.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), mat));
  });
  estado.grupoCauces.visible = $("capa-cauces").checked;
}

function htmlZonaPublica(props) {
  const niveles = props.por_nivel_texto || {};
  const filas = NIVELES.map((n) => {
    const info = TP.INFO_NIVEL[n];
    return `<li>${info.simbolo} ${esc(info.etiqueta)}: ${esc(textoOPendiente(niveles[n]))}</li>`;
  }).join("");
  return `
    <h2>${esc(props.nombre_zona || props.id_zona || "Zona")}</h2>
    <p>${TP.etiquetaAmenazaHtml(props.tipo_amenaza)}</p>
    <p>Inmuebles: <strong>${esc(textoOPendiente(props.inmuebles_texto))}</strong></p>
    <p>Personas: <strong>${esc(textoOPendiente(props.personas_texto))}</strong></p>
    <ul>${filas}</ul>
    <p class="t3-nota">Conteos de la zona. Un grupo de menos de 5 se muestra como &lt;5. El alto de la columna no revela ese grupo.</p>`;
}

function htmlInmueble(p) {
  const razones = (Array.isArray(p.explicacion) ? p.explicacion : []).slice(0, 3);
  const lista = razones
    .map((r) => `<li>${esc(TP.fraseExplicacion(r.variable, p, true))} · ${esc(TP.numDec1(r.puntos))} puntos</li>`)
    .join("");
  const med = TP.INFO_MEDIDA[p.medida];
  return `
    <button type="button" class="t3-cerrar" id="t3-cerrar">Cerrar</button>
    <h2>${esc(p.id_inmueble)} · ${esc(p.barrio || "")}</h2>
    <p>${TP.chipNivel(p.nivel)} ${esc(TP.puntajeConBanda(p.puntaje, p.nivel))}</p>
    <p>${TP.etiquetaAmenazaHtml(p.tipo_amenaza)} · ${esc(p.id_zona || "")}</p>
    <p>Amenaza ${esc(TP.numDec2(p.A))} · vulnerabilidad física ${esc(TP.numDec2(p.VF))} · vulnerabilidad social ${esc(TP.numDec2(p.VS))}</p>
    <p>Medida: ${esc(med ? med.etiqueta : p.medida || "pendiente")}</p>
    ${lista ? `<p>Lo que más sube el puntaje</p><ul>${lista}</ul>` : ""}
    <p class="t3-nota">Este puntaje sale del modelo. El relieve no lo modifica.</p>
    <p><a href="/mapa.html?inmueble=${encodeURIComponent(p.id_inmueble)}">Ver la ficha en el mapa</a></p>`;
}

function mostrarZona(id) {
  const z = estado.zonas.find((x) => x.id === id);
  if (!z) return;
  $("t3-panel").innerHTML = htmlZonaPublica(z.props);
  const [x, zz] = xz(z.lon, z.lat);
  encuadrar(x, zz, 900);
  const params = new URLSearchParams(location.search);
  params.set("zona", id);
  params.delete("inmueble");
  history.replaceState(null, "", location.pathname + "?" + params.toString());
}

function mostrarInmueble(props) {
  $("t3-panel").innerHTML = htmlInmueble(props);
  const cerrar = $("t3-cerrar");
  if (cerrar) cerrar.addEventListener("click", () => {
    $("t3-panel").innerHTML = "<p>Elija un inmueble o una zona en el terreno.</p>";
  });
  estado.columnas.forEach((c) => {
    c.resaltado = c.props.id_inmueble === props.id_inmueble;
    c.mesh.setColorAt(c.indice, new THREE.Color(c.resaltado ? "#111827" : COLOR_NIVEL[c.nivel]));
    colocarColumna(c);
    c.mesh.instanceMatrix.needsUpdate = true;
    if (c.mesh.instanceColor) c.mesh.instanceColor.needsUpdate = true;
  });
  const [x, zz] = xz(props.lon, props.lat);
  encuadrar(x, zz, 700);
  const params = new URLSearchParams(location.search);
  params.set("inmueble", props.id_inmueble);
  history.replaceState(null, "", location.pathname + "?" + params.toString());
  $("t3-panel").focus?.();
}

function tablaZonas() {
  const filas = estado.zonas
    .map((z) => {
      const p = z.props;
      const nv = p.por_nivel_texto || {};
      return `<tr><td><button type="button" data-zona="${esc(z.id)}">${esc(p.nombre_zona || z.id)}</button></td><td>${esc((TP.INFO_AMENAZA[p.tipo_amenaza] || {}).etiqueta || "")}</td><td>${esc(textoOPendiente(p.inmuebles_texto))}</td><td>${esc(textoOPendiente(p.personas_texto))}</td><td>▲ ${esc(textoOPendiente(nv.critico))} · ◆ ${esc(textoOPendiente(nv.alto))} · ● ${esc(textoOPendiente(nv.medio))} · ○ ${esc(textoOPendiente(nv.bajo))}</td></tr>`;
    })
    .join("");
  $("t3-tabla").innerHTML = `<table class="t3-tabla"><caption>Zonas, con los conteos que ya publica la aplicación</caption><thead><tr><th>Zona</th><th>Amenaza</th><th>Inmuebles</th><th>Personas</th><th>Niveles</th></tr></thead><tbody>${filas}</tbody></table>`;
  $("t3-tabla").querySelectorAll("button[data-zona]").forEach((b) => {
    b.addEventListener("click", () => mostrarZona(b.getAttribute("data-zona")));
  });
}

function encuadrar(x, z, distancia) {
  if (!estado.camera) return;
  const y = 40 * estado.exageracion;
  estado.controls.target.set(x, y * 0.15, z);
  estado.camera.position.set(x - distancia * 0.55, y + distancia * 0.45, z + distancia * 0.7);
  estado.controls.update();
}

function vistaInicial(anchoM, altoM) {
  const cx = anchoM / 2;
  const cz = altoM / 2;
  estado.controls.target.set(cx, 0, cz);
  estado.camera.position.set(cx - anchoM * 0.15, Math.max(anchoM, altoM) * 0.55, cz + altoM * 0.72);
  estado.controls.update();
  estado.camaraInicio = estado.camera.position.clone();
  estado.objetivoInicio = estado.controls.target.clone();
}

function vistaCenital(anchoM, altoM) {
  const cx = anchoM / 2;
  const cz = altoM / 2;
  estado.controls.target.set(cx, 0, cz);
  estado.camera.position.set(cx, Math.max(anchoM, altoM) * 0.95, cz + 1);
  estado.controls.update();
}

function orbitar(dAz) {
  const offset = new THREE.Vector3().subVectors(estado.camera.position, estado.controls.target);
  const esf = new THREE.Spherical().setFromVector3(offset);
  esf.theta += dAz;
  esf.phi = Math.max(0.25, Math.min(Math.PI / 2.08, esf.phi));
  offset.setFromSpherical(esf);
  estado.camera.position.copy(estado.controls.target).add(offset);
  estado.controls.update();
}

function acercar(factor) {
  const offset = new THREE.Vector3().subVectors(estado.camera.position, estado.controls.target);
  offset.multiplyScalar(factor);
  const d = offset.length();
  if (d < estado.controls.minDistance || d > estado.controls.maxDistance) return;
  estado.camera.position.copy(estado.controls.target).add(offset);
  estado.controls.update();
}

function reiniciarVista() {
  if (!estado.camaraInicio) return;
  estado.camera.position.copy(estado.camaraInicio);
  estado.controls.target.copy(estado.objetivoInicio);
  estado.controls.update();
}

function aplicarFiltroNivel() {
  if (estado.publico) return;
  const activos = new Set(
    [...document.querySelectorAll("#t3-niveles input:checked")].map((el) => el.getAttribute("data-nivel"))
  );
  estado.grupoPuntos.children.forEach((mesh) => {
    if (mesh.userData && mesh.userData.nivel) mesh.visible = activos.has(mesh.userData.nivel);
  });
}

function alClic(evento) {
  if (!estado.camera) return;
  const rect = estado.renderer.domElement.getBoundingClientRect();
  const rayo = new THREE.Raycaster();
  rayo.setFromCamera(
    new THREE.Vector2(
      ((evento.clientX - rect.left) / rect.width) * 2 - 1,
      -((evento.clientY - rect.top) / rect.height) * 2 + 1
    ),
    estado.camera
  );
  const objs = estado.publico ? estado.grupoPuntos.children : estado.grupoPuntos.children;
  const golpes = rayo.intersectObjects(objs, false);
  if (!golpes.length) return;
  const golpe = golpes[0];
  if (estado.publico && golpe.object.userData.tipo === "zona") {
    mostrarZona(golpe.object.userData.id);
    return;
  }
  if (golpe.instanceId != null && golpe.object.userData.items) {
    mostrarInmueble(golpe.object.userData.items[golpe.instanceId].props);
  }
}

function prepararEscena(anchoM, altoM) {
  if (estado.renderer) return;
  const canvas = $("t3-lienzo");
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
  renderer.setClearColor(0xe4eaf0);
  const camera = new THREE.PerspectiveCamera(45, 1, 1, 80000);
  const controls = new OrbitControls(camera, canvas);
  controls.enableDamping = false;
  controls.maxPolarAngle = Math.PI / 2.05;
  controls.minDistance = 200;
  controls.maxDistance = Math.max(anchoM, altoM) * 2.2;
  const scene = new THREE.Scene();
  scene.add(new THREE.AmbientLight(0xffffff, 0.75));
  const sol = new THREE.DirectionalLight(0xffffff, 1.1);
  sol.position.set(anchoM, 4000, altoM * 0.2);
  scene.add(sol);
  estado.renderer = renderer;
  estado.scene = scene;
  estado.camera = camera;
  estado.controls = controls;
  estado.grupoCauces = new THREE.Group();
  estado.grupoPuntos = new THREE.Group();
  estado.grupoRotulos = new THREE.Group();
  scene.add(estado.grupoCauces, estado.grupoPuntos, estado.grupoRotulos);
  const medir = () => {
    const caja = $("t3-vista");
    const w = Math.max(1, caja.clientWidth);
    const h = Math.max(1, caja.clientHeight);
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  };
  medir();
  window.addEventListener("resize", medir);
  let pulsado = null;
  canvas.addEventListener("pointerdown", (e) => {
    pulsado = [e.clientX, e.clientY];
  });
  canvas.addEventListener("pointerup", (e) => {
    if (!pulsado) return;
    const dx = e.clientX - pulsado[0];
    const dy = e.clientY - pulsado[1];
    pulsado = null;
    if (dx * dx + dy * dy > 16) return;
    alClic(e);
  });
  if (!estado.animando) {
    estado.animando = true;
    const cuadro = () => {
      requestAnimationFrame(cuadro);
      if (document.hidden) return;
      const norte = $("t3-norte");
      if (norte && estado.camera) {
        const ax = estado.camera.position.x - estado.controls.target.x;
        const az = estado.camera.position.z - estado.controls.target.z;
        norte.querySelector("span").style.transform = `rotate(${Math.atan2(ax, az)}rad)`;
      }
      renderer.render(scene, camera);
    };
    cuadro();
  }
}

function ligarControles(anchoM, altoM) {
  if (estado.controlesListos) return;
  estado.controlesListos = true;
  $("t3-foto").addEventListener("click", () => ponerModo("foto"));
  $("t3-sombra").addEventListener("click", () => ponerModo("sombreado"));
  $("t3-girar").addEventListener("click", () => orbitar(Math.PI / 9));
  $("t3-acercar").addEventListener("click", () => acercar(0.82));
  $("t3-cenital").addEventListener("click", () => vistaCenital(anchoM, altoM));
  $("t3-inicio").addEventListener("click", reiniciarVista);
  ["capa-zonas", "capa-pendiente"].forEach((id) => $(id).addEventListener("change", actualizarTextura));
  $("capa-cauces").addEventListener("change", () => {
    if (estado.grupoCauces) estado.grupoCauces.visible = $("capa-cauces").checked;
  });
  $("capa-puntos").addEventListener("change", () => {
    const ver = $("capa-puntos").checked;
    if (estado.grupoPuntos) estado.grupoPuntos.visible = ver;
    if (estado.grupoRotulos) estado.grupoRotulos.visible = ver && estado.publico;
  });
  $("capa-lamina").addEventListener("change", () => {
    if (estado.agua) estado.agua.visible = $("capa-lamina").checked;
  });
  document.querySelectorAll("#t3-niveles input").forEach((el) => el.addEventListener("change", aplicarFiltroNivel));
  $("t3-exageracion").addEventListener("input", () => {
    estado.exageracion = Number($("t3-exageracion").value);
    $("t3-exageracion-val").textContent = estado.exageracion + "×";
    aplicarExageracion();
  });
  document.addEventListener("keydown", (e) => {
    const tag = (e.target && e.target.tagName ? e.target.tagName : "").toLowerCase();
    if (tag === "input" || tag === "select" || tag === "textarea") return;
    if (e.key === "ArrowLeft") { e.preventDefault(); orbitar(-Math.PI / 18); }
    else if (e.key === "ArrowRight") { e.preventDefault(); orbitar(Math.PI / 18); }
    else if (e.key === "ArrowUp" || e.key === "+" || e.key === "=") { e.preventDefault(); acercar(0.9); }
    else if (e.key === "ArrowDown" || e.key === "-" || e.key === "_") { e.preventDefault(); acercar(1.1); }
    else if (e.key === "r" || e.key === "R") { e.preventDefault(); reiniciarVista(); }
  });
}

async function arrancar() {
  const gen = ++estado.generacion;
  // Versión publicada (sin servidor): no viajan los puntos de inmuebles; se muestran las columnas por zona
  estado.publico = TP.obtenerRol() === "publico" || !(await TP.servidorActivo());
  if (gen !== estado.generacion) return;
  $("t3-niveles").hidden = estado.publico;
  $("t3-nombre-puntos").textContent = estado.publico ? "Columnas de zona" : "Inmuebles";
  $("t3-chip").innerHTML = TP.chipIncendioPendiente();
  const consulta = new URLSearchParams(location.search);
  if (!consulta.get("zona") && !consulta.get("grupo") && !consulta.get("inmueble")) {
    $("t3-panel").innerHTML = estado.publico
      ? "<p>Elija una zona en el terreno o en la lista. Los conteos son de la zona.</p>"
      : "<p>Elija un inmueble en el terreno. El color repite el del mapa: ▲ crítico, ◆ alto, ● medio, ○ bajo.</p>";
  }
  if (estado.publico && consulta.get("inmueble")) {
    $("t3-panel").innerHTML = "<p>En la vista pública solo se ven las zonas, no los inmuebles.</p>";
  }
  mensaje("Cargando terreno…");
  let meta;
  let fc;
  let inmuebles = null;
  try {
    meta = await (await fetch("/datos3d/terreno.json")).json();
    if (gen !== estado.generacion) return;
    estado.meta = meta;
    $("t3-aviso").textContent = "Terreno real de referencia · datos de riesgo sintéticos";
    $("t3-sintetico").hidden = meta.es_terreno_real !== false;
    const img = await cargarImagen("/datos3d/terreno_terrarium.png");
    if (gen !== estado.generacion) return;
    estado.pixeles = pixelesDe(img);
    estado.anchoPx = img.width;
    estado.altoPx = img.height;
    try { estado.hillshade = await cargarImagen("/datos3d/hillshade.png"); } catch (_) { estado.hillshade = null; }
    estado.foto = null;
    estado.modo = "sombreado";
    if (meta.textura_orto) {
      const estrecha = window.matchMedia("(max-width: 600px)").matches && meta.textura_orto_movil;
      const archivo = estrecha ? meta.textura_orto_movil : meta.textura_orto;
      try {
        estado.foto = await cargarImagen("/datos3d/" + archivo);
        estado.modo = "foto";
      } catch (_) {
        estado.foto = null;
      }
    }
    const grupoFoto = $("t3-textura");
    if (grupoFoto) grupoFoto.hidden = !estado.foto;
    $("t3-foto").setAttribute("aria-pressed", estado.modo === "foto" ? "true" : "false");
    $("t3-sombra").setAttribute("aria-pressed", estado.modo === "foto" ? "false" : "true");
    pieTerreno();
    if (estado.publico) fc = await cargarVistaPublica();
    else {
      const paquete = await cargarVistaFuncionario();
      fc = paquete.zonas;
      inmuebles = paquete.inmuebles;
    }
  } catch (err) {
    mensaje(TP.mensajeError(err));
    return;
  }
  if (gen !== estado.generacion) return;
  estado.zonas = zonasUnicas(fc);
  estado.zonas.forEach((z) => {
    const c = centro(z.features[0]);
    if (!c) return;
    z.lon = c[0];
    z.lat = c[1];
  });
  tablaZonas();
  if (!hayWebGL()) {
    $("t3-lienzo").hidden = true;
    $("t3-sin-webgl").hidden = false;
    mensaje("Sin gráficos 3D en este equipo. La lista de zonas sigue disponible.");
    return;
  }
  const anchoM = meta.ancho_px * meta.metros_por_pixel_x;
  const altoM = meta.alto_px * meta.metros_por_pixel_y;
  prepararEscena(anchoM, altoM);
  if (estado.malla) {
    estado.scene.remove(estado.malla);
    estado.malla.geometry.dispose();
    estado.malla.material.map.dispose();
    estado.malla.material.dispose();
    estado.malla = null;
  }
  if (estado.agua) {
    estado.scene.remove(estado.agua);
    estado.agua.geometry.dispose();
    estado.agua.material.dispose();
    estado.agua = null;
  }
  construirTerreno();
  let resaltados = null;
  if (!estado.publico && consulta.get("grupo")) {
    try {
      const grupo = await cargarGrupo(consulta.get("grupo"));
      if (grupo && Array.isArray(grupo.ids_inmuebles)) {
        resaltados = new Set(grupo.ids_inmuebles);
        $("t3-panel").innerHTML = `<h2>Grupo ${esc(String(grupo.orden))}</h2><p>${esc(grupo.id_zona || "")} · ${esc((TP.INFO_MEDIDA[grupo.medida] || {}).etiqueta || grupo.medida || "")}</p><p>${esc(TP.numEntero(grupo.inmuebles))} inmuebles resaltados en el terreno.</p>`;
      } else {
        $("t3-panel").innerHTML = "<p>Ese grupo no está en el plan.</p>";
      }
    } catch (_) {
      $("t3-panel").innerHTML = "<p>No se pudo leer el grupo del plan.</p>";
    }
  }
  if (estado.publico) ponerPrismas();
  else if (inmuebles) ponerColumnas(inmuebles, resaltados);
  ponerCauces(lineasDe(fc));
  estado.grupoPuntos.visible = $("capa-puntos").checked;
  estado.grupoRotulos.visible = estado.publico && $("capa-puntos").checked;
  vistaInicial(anchoM, altoM);
  ligarControles(anchoM, altoM);
  const zonaPedida = consulta.get("zona");
  if (zonaPedida && estado.zonas.some((z) => z.id === zonaPedida)) mostrarZona(zonaPedida);
  if (!estado.publico && consulta.get("inmueble") && inmuebles) {
    const hallado = (inmuebles.features || []).find((f) => (f.properties || {}).id_inmueble === consulta.get("inmueble"));
    if (hallado) mostrarInmueble(hallado.properties);
    else $("t3-panel").innerHTML = `<p>No está en este lote.</p>`;
  }
  mensaje(meta.es_terreno_real === false ? "Relieve de demostración listo. El puntaje no se recalcula." : "Terreno listo. El puntaje no se recalcula.");
}

pintarBarra();
arrancar();
