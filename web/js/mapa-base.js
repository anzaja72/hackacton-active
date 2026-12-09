/* Base de mapa compartida — Territorio Previene
 * Contrato window.TPMapa (ver PLAN_INTERFAZ §2). Lo usan mapa.js, tablero.js y publico.js.
 * Requiere Leaflet (window.L) y comun.js (window.TP). Sin CDN: el único recurso externo
 * son las teselas OSM cuya URL viene de /api/estilos-mapa.
 */
(function () {
  "use strict";

  const esc = (s) => (window.TP ? window.TP.escapar(s) : String(s == null ? "" : s));
  let cacheEstilos = null;

  /* Estilos del mapa (una sola petición, en caché) */
  function cargarEstilos() {
    if (!cacheEstilos) {
      cacheEstilos = fetch("/api/estilos-mapa")
        .then((r) => {
          if (!r.ok) throw new Error("Error HTTP " + r.status + " en /api/estilos-mapa");
          return r.json();
        })
        .catch((e) => {
          cacheEstilos = null; // permite reintentar
          throw e;
        });
    }
    return cacheEstilos;
  }

  /* Crea el mapa con teselas OSM y Plan B si no cargan en 3 s */
  function crearMapa(el, estilos, opciones) {
    const opts = Object.assign({ teselas: true, zoomControl: true }, opciones || {});
    const mapa = L.map(el, { preferCanvas: true, zoomControl: opts.zoomControl, attributionControl: opts.teselas });
    mapa.setView([10.99, -74.8], 12);
    mapa._tpOffline = !opts.teselas;
    if (!opts.teselas) {
      el.classList.add("tp-sin-teselas");
      return mapa;
    }
    const base = (estilos && estilos.mapa_base) || {};
    if (!base.url) { // sin URL de teselas en los estilos: se usa directamente el Plan B
      mapa._tpOffline = true;
      el.classList.add("tp-sin-teselas");
      return mapa;
    }
    const url = base.url;
    const capa = L.tileLayer(url, { attribution: base.atribucion || "© OpenStreetMap", maxZoom: 19 });
    let cargo = false;
    capa.on("tileload", () => {
      cargo = true;
    });
    capa.addTo(mapa);
    setTimeout(() => {
      if (cargo || mapa._tpOffline) return;
      // Plan B: sin teselas, solo zonas y cauces
      mapa.removeLayer(capa);
      mapa._tpOffline = true;
      el.classList.add("tp-sin-teselas");
      const aviso = L.control({ position: "topright" });
      aviso.onAdd = () => {
        const d = L.DomUtil.create("div", "tp-aviso-offline");
        d.setAttribute("role", "status");
        d.textContent = "Sin conexión: se muestran solo zonas y cauces";
        return d;
      };
      aviso.addTo(mapa);
    }, 3000);
    return mapa;
  }

  const esCauce = (f) => f && f.properties && f.properties.elemento === "cauce";

  /* Estilo Leaflet de un polígono de zona o de un cauce */
  function estiloZona(feature, estilos, factor) {
    const f = factor == null ? 1 : factor;
    if (esCauce(feature)) {
      const c = estilos.cauce || {};
      return { color: c.color, weight: c.weight, opacity: c.opacity, fill: false };
    }
    const p = feature.properties || {};
    const e = estilos.amenaza && estilos.amenaza[p.tipo_amenaza] && estilos.amenaza[p.tipo_amenaza][p.nivel_amenaza];
    if (!e) return { color: "#6B7280", weight: 1, fillColor: "#9CA3AF", fillOpacity: 0.15 * f };
    return Object.assign({}, e, { fillOpacity: e.fillOpacity * f, dashArray: e.dashArray || null });
  }

  /* Orden de dibujo: media → alta → cauce (lo último queda encima) */
  function ordenarZonas(features) {
    const peso = (f) => (esCauce(f) ? 2 : f.properties.nivel_amenaza === "media" ? 0 : 1);
    return (features || []).slice().sort((a, b) => peso(a) - peso(b));
  }

  /* Capa GeoJSON de zonas y cauces con tooltip y clic opcional */
  function capaZonas(geojson, estilos, opciones) {
    const opts = Object.assign({ factor: 1, alClic: null, tooltip: true }, opciones || {});
    const datos = { type: "FeatureCollection", features: ordenarZonas(geojson.features) };
    return L.geoJSON(datos, {
      style: (f) => estiloZona(f, estilos, opts.factor),
      onEachFeature: (f, capa) => {
        const p = f.properties || {};
        if (opts.tooltip) {
          let txt;
          if (esCauce(f)) {
            txt = "Cauce · " + (p.nombre_zona || p.id_zona || "");
          } else {
            const nomAm = window.TP ? TP.nombreAmenaza(p.tipo_amenaza) : p.tipo_amenaza;
            txt = `<strong class="tp-lugar">${esc(p.nombre_zona || p.id_zona)}</strong> · ${esc(nomAm)} · amenaza ${esc(p.nivel_amenaza)}`;
          }
          capa.bindTooltip(esCauce(f) ? esc(txt) : txt, { sticky: true });
        }
        if (typeof opts.alClic === "function") {
          capa.on("click", (ev) => opts.alClic(f, capa, ev));
        }
      },
    });
  }

  /* SVG por forma de nivel: ▲ crítico, ◆ alto, ● medio, ○ bajo */
  function iconoNivel(nivel, estilos, resaltado) {
    const r = (estilos.riesgo && estilos.riesgo[nivel]) || { color: "#5B7A99", borde: "#FFFFFF", forma: "circulo" };
    const t = 18;
    const c = t / 2;
    let forma;
    if (r.forma === "triangulo") {
      forma = `<polygon points="${c},1.5 ${t - 1.5},${t - 2} 1.5,${t - 2}" fill="${r.color}" stroke="${r.borde}" stroke-width="1.5" stroke-linejoin="round"/>`;
    } else if (r.forma === "rombo") {
      forma = `<polygon points="${c},1.5 ${t - 1.5},${c} ${c},${t - 1.5} 1.5,${c}" fill="${r.color}" stroke="${r.borde}" stroke-width="1.5" stroke-linejoin="round"/>`;
    } else if (r.forma === "circulo_vacio") {
      forma = `<circle cx="${c}" cy="${c}" r="5.5" fill="#FFFFFF" fill-opacity="0.6" stroke="${r.color}" stroke-width="2"/>`;
    } else {
      forma = `<circle cx="${c}" cy="${c}" r="5.5" fill="${r.color}" stroke="${r.borde}" stroke-width="1.5"/>`;
    }
    return L.divIcon({
      className: "tp-marker-icon" + (resaltado ? " resaltado" : ""),
      html: `<svg width="${t}" height="${t}" viewBox="0 0 ${t} ${t}" aria-hidden="true">${forma}</svg>`,
      iconSize: [t, t],
      iconAnchor: [c, c],
    });
  }

  /* HTML de la leyenda de amenaza: por tipo, ícono + nombre y dos muestras (alta intensa / media clara) */
  function htmlLeyendaAmenaza(estilos, opciones) {
    const opts = Object.assign({ corto: false }, opciones || {});
    const filas = Object.keys(estilos.amenaza || {})
      .map((tipo) => {
        const a = estilos.amenaza[tipo];
        const nombre = window.TP ? TP.nombreAmenaza(tipo, opts.corto) : a.etiqueta;
        const ico = window.TP ? TP.iconoAmenaza(tipo, "alta", { tamano: 18 }) : "";
        return `<div class="tp-ley-fila"><span class="tp-ley-tipo">${ico}<span>${esc(nombre)}</span></span>` +
          `<span class="tp-ley-niv"><span class="tp-sw-poligono" style="background:${esc(a.alta.fillColor)};border:1.5px solid ${esc(a.alta.color)}"></span>alta</span>` +
          `<span class="tp-ley-niv"><span class="tp-sw-poligono" style="background:${esc(a.media.fillColor)};border:1.5px dashed ${esc(a.media.color)}"></span>media</span></div>`;
      })
      .join("");
    return `<div class="tp-ley-amenaza">${filas}</div>`;
  }

  /* Leyenda abajo a la izquierda: amenaza (y riesgo si se pide) con forma + etiqueta */
  function controlLeyenda(estilos, opciones) {
    const opts = Object.assign({ riesgo: true }, opciones || {});
    const ctl = L.control({ position: "bottomleft" });
    ctl.onAdd = () => {
      const d = L.DomUtil.create("div", "tp-leyenda-mapa");
      let h = '<p class="tp-leyenda-titulo">Amenaza del sitio</p>' + htmlLeyendaAmenaza(estilos);
      const cauce = estilos.cauce || {};
      h += `<div class="tp-leyenda-grid"><span class="tp-leyenda-item"><span class="tp-sw-cauce" style="background:${esc(cauce.color)}"></span>${esc(cauce.etiqueta || "Cauce")}</span></div>`;
      if ((estilos.amenaza || {}).incendio_forestal && window.TP && TP.chipIncendioPendiente) {
        h += `<p class="tp-leyenda-nota" style="margin:4px 0 0">${TP.chipIncendioPendiente()}</p>`;
      }
      if (opts.riesgo) {
        h += '<p class="tp-leyenda-titulo" style="margin-top:7px">Riesgo del inmueble</p><div class="tp-leyenda-grid">';
        ["critico", "alto", "medio", "bajo"].forEach((n) => {
          const r = (estilos.riesgo || {})[n];
          if (!r) return;
          const svg = iconoNivel(n, estilos, false).options.html.replace('width="18" height="18"', 'width="14" height="14"');
          h += `<span class="tp-leyenda-item">${svg}${esc(r.etiqueta)}</span>`;
        });
        h += "</div>";
      }
      d.innerHTML = h;
      L.DomEvent.disableClickPropagation(d);
      return d;
    };
    return ctl;
  }

  /* Centroide (ponderado por área) del anillo exterior más grande de un Polygon/MultiPolygon */
  function centroideGeo(geom) {
    if (!geom) return null;
    const polis = geom.type === "Polygon" ? [geom.coordinates] : geom.type === "MultiPolygon" ? geom.coordinates : [];
    let mejor = null;
    let mayor = -1;
    polis.forEach((p) => {
      const anillo = p[0] || [];
      let a2 = 0, cx = 0, cy = 0;
      for (let k = 0; k < anillo.length - 1; k++) {
        const [x0, y0] = anillo[k];
        const [x1, y1] = anillo[k + 1];
        const f = x0 * y1 - x1 * y0;
        a2 += f;
        cx += (x0 + x1) * f;
        cy += (y0 + y1) * f;
      }
      const area = Math.abs(a2) / 2;
      if (area > mayor && a2 !== 0) {
        mayor = area;
        mejor = [cy / (3 * a2), cx / (3 * a2)];
      }
    });
    if (!mejor && polis.length && polis[0][0] && polis[0][0].length) {
      const pts = polis[0][0];
      mejor = [pts.reduce((s, q) => s + q[1], 0) / pts.length, pts.reduce((s, q) => s + q[0], 0) / pts.length];
    }
    return mejor;
  }

  /* Un marcador por zona (en el centroide del polígono de mayor intensidad), siempre visible
   * encima del relleno y debajo de los inmuebles. opciones:
   *   etiqueta(props) -> HTML corto junto al ícono (p. ej. «ZI-01 · 15»), alClic(props), popup(props) -> HTML */
  function capaIconosZonas(mapa, geojson, opciones) {
    const opts = Object.assign({ etiqueta: null, alClic: null, popup: null, tamano: 28 }, opciones || {});
    if (!mapa.getPane("tp-iconos-zona")) {
      const pane = mapa.createPane("tp-iconos-zona");
      pane.style.zIndex = 450; // sobre los polígonos (400), bajo los inmuebles (600)
    }
    const porZona = new Map();
    (geojson.features || []).forEach((f) => {
      const p = f.properties || {};
      if (p.elemento === "cauce" || !p.id_zona) return;
      const previo = porZona.get(p.id_zona);
      if (!previo || (p.nivel_amenaza === "alta" && previo.properties.nivel_amenaza !== "alta")) porZona.set(p.id_zona, f);
    });
    const grupo = L.layerGroup();
    const piezas = [];
    porZona.forEach((f) => {
      const c = centroideGeo(f.geometry);
      if (!c) return;
      const p = f.properties;
      const et = opts.etiqueta ? opts.etiqueta(p) : "";
      const html = TP.htmlMarcadorAmenaza(p.tipo_amenaza, p.nivel_amenaza, et);
      const t = opts.tamano;
      const m = L.marker(c, {
        pane: "tp-iconos-zona",
        keyboard: !!(opts.alClic || opts.popup),
        interactive: !!(opts.alClic || opts.popup),
        icon: L.divIcon({ className: "tp-amz-marcador", html, iconSize: [t, t], iconAnchor: [t / 2, t / 2] }),
        title: p.nombre_zona || p.id_zona,
      });
      if (opts.popup) m.bindPopup(opts.popup(p), { maxWidth: 280 });
      if (opts.alClic) m.on("click", () => opts.alClic(p, f));
      grupo.addLayer(m);
      piezas.push({ m, c, w: Math.round(String(et).replace(/<[^>]*>/g, "").length * 6.4 + 12) });
    });

    // Etiquetas permanentes sin encimarse: para cada marcador se prueba derecha, izquierda, arriba y abajo
    function colocar() {
      if (!opts.etiqueta || !mapa._loaded) return;
      const T = opts.tamano;
      const H = 16;
      const ocupados = piezas.map((q) => {
        const pt = mapa.latLngToContainerPoint(q.c);
        return { x: pt.x - T / 2, y: pt.y - T / 2, w: T, h: T };
      });
      const choca = (r, lista) => lista.reduce((n, o) => n + (r.x < o.x + o.w && r.x + r.w > o.x && r.y < o.y + o.h && r.y + r.h > o.y ? 1 : 0), 0);
      const colocados = [];
      piezas.forEach((q, idx) => {
        const pt = mapa.latLngToContainerPoint(q.c);
        const cand = [
          ["r", { x: pt.x + T / 2 + 3, y: pt.y - H / 2, w: q.w, h: H }],
          ["l", { x: pt.x - T / 2 - 3 - q.w, y: pt.y - H / 2, w: q.w, h: H }],
          ["t", { x: pt.x - q.w / 2, y: pt.y - T / 2 - 3 - H, w: q.w, h: H }],
          ["b", { x: pt.x - q.w / 2, y: pt.y + T / 2 + 3, w: q.w, h: H }],
        ];
        const otros = ocupados.filter((_, k) => k !== idx);
        let mejor = null;
        cand.forEach(([pos, r]) => {
          const costo = choca(r, otros) * 2 + choca(r, colocados);
          if (!mejor || costo < mejor.costo) mejor = { pos, r, costo };
        });
        colocados.push(mejor.r);
        const el = q.m.getElement && q.m.getElement();
        const et = el && el.querySelector(".tp-amz-pin-et");
        if (et) et.className = "tp-amz-pin-et pos-" + mejor.pos;
      });
    }
    grupo.tpColocar = colocar;
    grupo.on("add", () => {
      mapa.on("zoomend", colocar);
      setTimeout(colocar, 0);
    });
    return grupo;
  }

  /* Acerca el mapa a todas las piezas de una zona (polígonos y cauce con ese id) */
  function encuadrarZona(mapa, geojson, idZona) {
    const feats = (geojson.features || []).filter((f) => f.properties && f.properties.id_zona === idZona);
    if (!feats.length) return false;
    const b = L.geoJSON({ type: "FeatureCollection", features: feats }).getBounds();
    if (!b.isValid()) return false;
    mapa.flyToBounds(b, { duration: 0.3, padding: [30, 30] });
    return true;
  }

  window.TPMapa = {
    cargarEstilos,
    crearMapa,
    estiloZona,
    ordenarZonas,
    capaZonas,
    controlLeyenda,
    htmlLeyendaAmenaza,
    capaIconosZonas,
    centroideGeo,
    iconoNivel,
    encuadrarZona,
  };
})();
