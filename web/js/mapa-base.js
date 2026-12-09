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
            const am = estilos.amenaza[p.tipo_amenaza] || {};
            txt = `${p.nombre_zona || p.id_zona} · ${am.etiqueta || p.tipo_amenaza} · amenaza ${p.nivel_amenaza}`;
          }
          capa.bindTooltip(esc(txt), { sticky: true });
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

  /* Leyenda abajo a la izquierda: amenaza (y riesgo si se pide) con forma + etiqueta */
  function controlLeyenda(estilos, opciones) {
    const opts = Object.assign({ riesgo: true }, opciones || {});
    const ctl = L.control({ position: "bottomleft" });
    ctl.onAdd = () => {
      const d = L.DomUtil.create("div", "tp-leyenda-mapa");
      let h = '<p class="tp-leyenda-titulo">Amenaza del sitio</p><div class="tp-leyenda-grid">';
      Object.values(estilos.amenaza || {}).forEach((a) => {
        h += `<span class="tp-leyenda-item"><span class="tp-sw-poligono" style="background:${esc(a.alta.fillColor)};border:1.5px solid ${esc(a.alta.color)}"></span>${esc(a.etiqueta)} alta</span>`;
        h += `<span class="tp-leyenda-item"><span class="tp-sw-poligono" style="background:${esc(a.media.fillColor)};border:1.5px dashed ${esc(a.media.color)}"></span>${esc(a.etiqueta)} media</span>`;
      });
      const cauce = estilos.cauce || {};
      h += `<span class="tp-leyenda-item"><span class="tp-sw-cauce" style="background:${esc(cauce.color)}"></span>${esc(cauce.etiqueta || "Cauce")}</span></div>`;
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
    iconoNivel,
    encuadrarZona,
  };
})();
