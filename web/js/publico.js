/* C1 · Vista ciudadana «¿Cómo está mi barrio?».
 * Solo endpoints públicos y campos *_texto (con supresión de conteos pequeños).
 * No usa sesión de funcionario ni encabezados de autorización.
 */
(function () {
  "use strict";

  TP.asegurarSesionInicial(true);

  const raiz = document.getElementById("raiz-publico");
  const NIVELES = ["critico", "alto", "medio", "bajo"];
  const ESTADO = { resumen: null, geo: null, cauces: [], alertas: null, estilos: null, barrio: null, mapa: null, pestana: "antes" };

  // Enlace de acceso a funcionarios: fija el rol y va al tablero
  const acceso = document.getElementById("acceso-funcionarios");
  if (acceso) {
    acceso.addEventListener("click", (ev) => {
      ev.preventDefault();
      TP.establecerRol("funcionario");
      location.href = "/index.html";
    });
  }

  /* --- Utilidades --- */
  const esc = TP.escapar;

  function obtenerPublico(url) {
    return fetch(url).then((r) => {
      if (!r.ok) throw new Error("HTTP " + r.status + " en " + url);
      return r.json();
    });
  }

  // Normaliza para buscar sin tildes ni mayúsculas
  function normalizar(s) {
    return String(s == null ? "" : s).normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().trim();
  }

  function iconoAmenaza(tipo, px) {
    const i = TP.INFO_AMENAZA[tipo] || { icono: "warning", color: "#4B5563" };
    return `<span class="material-symbols-outlined" style="font-size:${px || 26}px;color:${i.color}" aria-hidden="true">${i.icono}</span>`;
  }

  function pintarCarga(el, txt) {
    el.innerHTML = `<div class="tp-estado-carga" role="status" aria-live="polite"><div class="tp-spinner" aria-hidden="true"></div><p class="text-base">${esc(txt || "Cargando…")}</p></div>`;
  }

  function pintarError(el, txt) {
    el.innerHTML = `<div class="tp-estado-vacio" role="alert">
      <span class="material-symbols-outlined" style="font-size:32px" aria-hidden="true">error</span>
      <p class="text-base">${esc(txt)}</p>
      <button type="button" class="btn-primario" id="pub-reintentar" style="min-height:48px;font-size:1rem">Reintentar</button></div>`;
    const b = el.querySelector("#pub-reintentar");
    if (b) b.addEventListener("click", iniciar);
  }

  /* --- Carga inicial --- */
  async function iniciar() {
    pintarCarga(raiz, "Cargando información de los barrios…");
    try {
      const [resumen, geo, zonas, alertas, estilos] = await Promise.allSettled([
        obtenerPublico("/api/publico/resumen"),
        obtenerPublico("/api/publico/zonas.geojson"),
        obtenerPublico("/api/zonas"),
        obtenerPublico("/api/alertas"),
        window.TPMapa ? window.TPMapa.cargarEstilos() : Promise.resolve(null),
      ]);
      if (resumen.status !== "fulfilled") throw resumen.reason;
      ESTADO.resumen = resumen.value;
      ESTADO.geo = geo.status === "fulfilled" ? geo.value : null;
      ESTADO.cauces = zonas.status === "fulfilled" ? (zonas.value.features || []).filter((f) => f.properties && f.properties.elemento === "cauce") : [];
      ESTADO.alertas = alertas.status === "fulfilled" ? alertas.value : null;
      ESTADO.estilos = estilos.status === "fulfilled" ? estilos.value : null;
    } catch (_) {
      pintarError(raiz, "No se pudo cargar la información. Revise su conexión e intente de nuevo.");
      return;
    }
    pintarBase();
    const q = new URLSearchParams(location.search).get("barrio");
    const inicial = q ? buscarBarrio(q) : null;
    if (inicial) {
      document.getElementById("pub-buscar").value = inicial.barrio;
      mostrar(inicial);
    } else if (q) {
      pintarNoEncontrado(q);
    } else {
      pintarSugerencias();
    }
  }

  /* --- Estructura fija: título + buscador --- */
  function pintarBase() {
    const barrios = ESTADO.resumen.por_barrio || [];
    raiz.innerHTML = `
      <h1 class="text-3xl font-bold tracking-tight">¿Cómo está mi barrio?</h1>
      <div>
        <label for="pub-buscar" class="block text-lg font-semibold mb-2">Buscar barrio</label>
        <div class="relative">
          <span class="material-symbols-outlined absolute left-3 top-1/2 -translate-y-1/2 text-on-surface-variant" aria-hidden="true">search</span>
          <input id="pub-buscar" type="search" list="pub-lista-barrios" autocomplete="off" placeholder="Escriba el nombre de su barrio"
            class="w-full bg-surface-container-lowest border border-outline rounded-lg pl-12 pr-3 text-base" style="min-height:52px"/>
        </div>
        <datalist id="pub-lista-barrios">${barrios.map((b) => `<option value="${esc(b.barrio)}"></option>`).join("")}</datalist>
      </div>
      <div id="pub-resultado" class="space-y-6" aria-live="polite"></div>`;
    const inp = document.getElementById("pub-buscar");
    const alCambiar = () => {
      const b = buscarBarrio(inp.value);
      if (b) {
        mostrar(b);
      } else if (inp.value.trim()) {
        // Solo avisa si ya no hay coincidencias parciales
        if (!coincidencias(inp.value).length) pintarNoEncontrado(inp.value);
      } else {
        pintarSugerencias();
      }
    };
    inp.addEventListener("change", alCambiar);
    inp.addEventListener("input", () => {
      if (buscarBarrio(inp.value)) alCambiar();
    });
    inp.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter") alCambiar();
    });
  }

  function coincidencias(txt) {
    const n = normalizar(txt);
    if (!n) return [];
    return (ESTADO.resumen.por_barrio || []).filter((b) => normalizar(b.barrio).includes(n));
  }

  // Coincidencia exacta, o única coincidencia parcial
  function buscarBarrio(txt) {
    const n = normalizar(txt);
    if (!n) return null;
    const lista = ESTADO.resumen.por_barrio || [];
    const exacto = lista.find((b) => normalizar(b.barrio) === n);
    if (exacto) return exacto;
    const parc = coincidencias(txt);
    return parc.length === 1 ? parc[0] : null;
  }

  function botonesBarrios() {
    return `<div class="flex flex-wrap gap-2">${(ESTADO.resumen.por_barrio || [])
      .map((b) => `<button type="button" class="pub-barrio-btn" data-barrio="${esc(b.barrio)}">${esc(b.barrio)}</button>`)
      .join("")}</div>`;
  }

  function enlazarBotonesBarrio(el) {
    el.querySelectorAll("[data-barrio]").forEach((b) =>
      b.addEventListener("click", () => {
        const dato = buscarBarrio(b.dataset.barrio);
        if (!dato) return;
        document.getElementById("pub-buscar").value = dato.barrio;
        mostrar(dato);
        window.scrollTo({ top: 0, behavior: "smooth" });
      })
    );
  }

  function destruirMapa() {
    if (ESTADO.mapa) {
      try { ESTADO.mapa.remove(); } catch (_) {}
      ESTADO.mapa = null;
    }
  }

  function pintarSugerencias() {
    destruirMapa();
    ESTADO.barrio = null;
    const el = document.getElementById("pub-resultado");
    el.innerHTML = `<section class="bg-surface-container-lowest border border-outline-variant rounded-xl p-4 space-y-3">
      <h2 class="text-xl font-semibold">Escoja su barrio</h2>
      <p class="text-base text-on-surface-variant">Escríbalo arriba o toque uno de la lista.</p>
      ${botonesBarrios()}</section>`;
    enlazarBotonesBarrio(el);
  }

  function pintarNoEncontrado(txt) {
    destruirMapa();
    ESTADO.barrio = null;
    const el = document.getElementById("pub-resultado");
    el.innerHTML = `<section class="bg-surface-container-lowest border border-outline-variant rounded-xl p-4 space-y-3">
      <h2 class="text-xl font-semibold">No encontramos ese barrio</h2>
      <p class="text-base text-on-surface-variant">No hay un barrio llamado «${esc(txt)}» en esta información. Revise cómo lo escribió o escoja de la lista:</p>
      ${botonesBarrios()}</section>`;
    enlazarBotonesBarrio(el);
  }

  /* --- Resultado de un barrio --- */
  function mostrar(b) {
    ESTADO.barrio = b;
    ESTADO.pestana = "antes";
    try {
      const u = new URL(location.href);
      u.searchParams.set("barrio", b.barrio);
      history.replaceState(null, "", u.pathname + u.search);
    } catch (_) {}
    destruirMapa();
    const el = document.getElementById("pub-resultado");
    el.innerHTML = `
      ${tarjetaResultado(b)}
      <section aria-labelledby="pub-h-hacer" class="space-y-3">
        <h2 id="pub-h-hacer" class="text-2xl font-bold">Qué hacer</h2>
        <div id="pub-hacer"></div>
      </section>
      <section aria-labelledby="pub-h-mapa" class="bg-surface-container-lowest border border-outline-variant rounded-xl p-4 space-y-3">
        <h2 id="pub-h-mapa" class="text-xl font-semibold">Mapa de su zona</h2>
        <div id="pub-mapa" class="pub-mapa rounded-lg overflow-hidden border border-outline-variant" role="region" aria-label="Mapa de las zonas de amenaza de su barrio"></div>
        <div id="pub-leyenda" class="flex flex-wrap gap-x-4 gap-y-2 text-base"></div>
        <p class="text-base text-on-surface-variant">Toque una zona del mapa para ver cuántos inmuebles hay en ella.</p>
      </section>
      ${tablaNiveles(b)}`;
    pintarHacer();
    pintarMapa(b);
  }

  function tarjetaResultado(b) {
    const tipos = b.tipos_amenaza || [];
    const etiquetas = b.etiquetas_amenaza || [];
    const lista = etiquetas
      .map((e, i) => `<li class="flex items-center gap-3 text-lg">${iconoAmenaza(tipos[i])}<span>${esc(e)}</span></li>`)
      .join("");
    return `<section aria-labelledby="pub-h-barrio" class="bg-surface-container-lowest border border-outline-variant rounded-xl p-4 space-y-4">
      <h2 id="pub-h-barrio" class="text-2xl font-bold">${esc(b.barrio)} · ${esc(b.localidad)}</h2>
      <div>
        <p class="text-lg font-semibold mb-2">Amenaza: ${esc(etiquetas.join(" e ")) || "sin dato"}</p>
        <ul class="space-y-2 list-none p-0 m-0">${lista}</ul>
      </div>
      <div class="flex items-center justify-between gap-3 border-t border-outline-variant pt-3">
        <span class="text-lg font-semibold">Nivel predominante</span>
        ${TP.chipNivel(b.nivel_predominante)}
      </div>
      ${estadoLluvia(b)}
    </section>`;
  }

  // Estado de lluvia por zona del barrio, desde /api/alertas
  function estadoLluvia(b) {
    if (!ESTADO.alertas) {
      return `<p class="text-base text-on-surface-variant border border-outline-variant rounded-lg p-3">No se pudo consultar el estado de lluvia en este momento.</p>`;
    }
    const zonas = b.zonas || [];
    const varias = zonas.length > 1;
    const lineas = zonas.map((idz) => {
      const a = (ESTADO.alertas.alertas || []).find((x) => x.id_zona === idz);
      const pref = varias ? `<strong>Zona ${esc(idz)}:</strong> ` : "";
      if (!a) return null;
      if (!a.tiene_umbral) {
        return `<p class="text-base rounded-lg p-3 bg-surface-container border border-outline-variant">${pref}Sin umbral de lluvia (amenaza de incendio)</p>`;
      }
      const n = Number(a.horas_sobre_umbral || 0);
      if (n > 0) {
        return `<p class="text-base rounded-lg p-3 border" style="background:#FFF7ED;border-color:#FDBA74;color:#7C2D12"><span class="material-symbols-outlined" style="font-size:22px" aria-hidden="true">warning</span> ${pref}En septiembre de 2026 la lluvia superó el umbral de su zona ${TP.numEntero(n)} ${n === 1 ? "vez" : "veces"}</p>`;
      }
      return `<p class="text-base rounded-lg p-3 border" style="background:#ECFDF5;border-color:#A7F3D0;color:#065F46">${pref}✓ Sin alerta de lluvia registrada</p>`;
    }).filter(Boolean);
    return `<div class="space-y-2">${lineas.join("")}</div>`;
  }

  /* --- Qué hacer: pestañas Antes / Durante / Después --- */
  function pintarHacer() {
    const b = ESTADO.barrio;
    const el = document.getElementById("pub-hacer");
    if (!b || !el) return;
    const rec = ESTADO.resumen.recomendaciones || {};
    const pestanas = [["antes", "Antes"], ["durante", "Durante"], ["despues", "Después"]];
    const tabs = pestanas
      .map(([id, txt]) => `<button type="button" role="tab" id="pub-tab-${id}" class="pub-tab flex-1" aria-selected="${ESTADO.pestana === id}" aria-controls="pub-panel" data-tab="${id}">${txt}</button>`)
      .join("");
    const items = [];
    (b.tipos_amenaza || []).forEach((tipo) => {
      const l = (rec[tipo] && rec[tipo][ESTADO.pestana]) || [];
      l.forEach((t) => items.push(`<li class="flex items-start gap-3 bg-surface-container-lowest border border-outline-variant rounded-xl p-4 text-lg">${iconoAmenaza(tipo)}<span>${esc(t)}</span></li>`));
    });
    const cuerpo = items.length
      ? `<ul class="space-y-3 list-none p-0 m-0">${items.join("")}</ul>`
      : `<p class="text-base text-on-surface-variant">No hay recomendaciones disponibles para este barrio.</p>`;
    el.innerHTML = `<div role="tablist" aria-label="Momento de la emergencia" class="flex gap-2 mb-3">${tabs}</div>
      <div id="pub-panel" role="tabpanel" aria-labelledby="pub-tab-${ESTADO.pestana}">${cuerpo}</div>`;
    el.querySelectorAll("[data-tab]").forEach((btn) =>
      btn.addEventListener("click", () => {
        ESTADO.pestana = btn.dataset.tab;
        pintarHacer();
        const nuevo = document.getElementById("pub-tab-" + ESTADO.pestana);
        if (nuevo) nuevo.focus();
      })
    );
  }

  /* --- Mapa: solo polígonos de las zonas del barrio y sus cauces --- */
  function popupZona(p) {
    const filas = NIVELES.map((n) => `<li>${TP.chipNivel(n)} <strong>${esc((p.por_nivel_texto || {})[n] || "—")}</strong></li>`).join("");
    return `<div><strong>${esc(p.nombre_zona || p.id_zona)}</strong>
      <div>Inmuebles: ${esc(p.inmuebles_texto)}</div>
      <div>Personas: ${esc(p.personas_texto)}</div>
      <ul style="list-style:none;padding:0;margin:6px 0 0;display:grid;gap:4px">${filas}</ul></div>`;
  }

  function pintarMapa(b) {
    const cont = document.getElementById("pub-mapa");
    const ley = document.getElementById("pub-leyenda");
    if (!cont) return;
    if (!window.TPMapa || !window.L || !ESTADO.estilos || !ESTADO.geo) {
      cont.innerHTML = `<div class="tp-estado-vacio" style="height:100%;border:0;border-radius:0"><span class="material-symbols-outlined" aria-hidden="true">map</span><p class="text-base">Mapa no disponible</p></div>`;
      if (ley) ley.innerHTML = "";
      return;
    }
    const estilos = ESTADO.estilos;
    const ids = b.zonas || [];
    const feats = (ESTADO.geo.features || []).filter((f) => ids.includes(f.properties.id_zona));
    if (!feats.length) {
      cont.innerHTML = `<div class="tp-estado-vacio" style="height:100%;border:0;border-radius:0"><p class="text-base">No hay polígonos para mostrar en este barrio.</p></div>`;
      return;
    }
    try {
      const mapa = window.TPMapa.crearMapa(cont, estilos, { teselas: true, zoomControl: true });
      ESTADO.mapa = mapa;
      const geo = { type: "FeatureCollection", features: window.TPMapa.ordenarZonas ? window.TPMapa.ordenarZonas(feats) : feats };
      const capaZ = window.TPMapa.capaZonas(geo, estilos, { factor: 1, tooltip: false });
      capaZ.addTo(mapa);
      capaZ.eachLayer((l) => {
        if (l.feature && l.feature.properties) l.bindPopup(popupZona(l.feature.properties), { maxWidth: 260 });
      });
      const cauces = ESTADO.cauces.filter((f) => ids.includes(f.properties.id_zona));
      let capaC = null;
      if (cauces.length) {
        capaC = L.geoJSON({ type: "FeatureCollection", features: cauces }, { style: () => estilos.cauce, interactive: false }).addTo(mapa);
      }
      const bounds = capaZ.getBounds();
      if (bounds.isValid()) mapa.fitBounds(bounds, { padding: [20, 20], maxZoom: 17 });
      setTimeout(() => { if (ESTADO.mapa === mapa) mapa.invalidateSize(); }, 150);
      // Leyenda propia a 16 px: tipos de amenaza presentes + cauce
      const tipos = [...new Set(feats.map((f) => f.properties.tipo_amenaza))];
      const items = tipos.map((t) => {
        const e = (estilos.amenaza || {})[t];
        const col = e && e.alta ? e.alta.fillColor : "#999";
        return `<span class="inline-flex items-center gap-2"><span class="pub-sw" style="background:${esc(col)}"></span>${esc((TP.INFO_AMENAZA[t] || {}).etiqueta || t)}</span>`;
      });
      if (capaC) items.push(`<span class="inline-flex items-center gap-2"><span class="pub-sw" style="height:4px;background:${esc((estilos.cauce || {}).color || "#0284C7")}"></span>Cauce</span>`);
      if (ley) ley.innerHTML = items.join("");
    } catch (e) {
      destruirMapa();
      cont.innerHTML = `<div class="tp-estado-vacio" style="height:100%;border:0;border-radius:0"><p class="text-base">Mapa no disponible</p></div>`;
    }
  }

  /* --- Inmuebles por nivel (solo textos con supresión de conteos pequeños) --- */
  function tablaNiveles(b) {
    const t = b.por_nivel_texto || {};
    const filas = NIVELES.map((n) => `<tr class="border-t border-outline-variant">
        <th scope="row" class="text-left py-3 px-4 font-normal">${TP.chipNivel(n)}</th>
        <td class="py-3 px-4 text-right text-lg font-semibold">${esc(t[n] != null ? t[n] : "—")}</td></tr>`).join("");
    return `<section aria-labelledby="pub-h-niv" class="bg-surface-container-lowest border border-outline-variant rounded-xl overflow-hidden">
      <h2 id="pub-h-niv" class="text-xl font-semibold p-4">Inmuebles por nivel en su barrio</h2>
      <table class="w-full text-base">
        <thead><tr class="bg-surface-container-low"><th scope="col" class="text-left py-2 px-4 font-semibold">Nivel</th><th scope="col" class="text-right py-2 px-4 font-semibold">Inmuebles</th></tr></thead>
        <tbody>${filas}</tbody>
      </table>
      <p class="text-base text-on-surface-variant p-4 border-t border-outline-variant">En total: ${esc(b.inmuebles_texto)} inmuebles y ${esc(b.personas_texto)} personas. Los conteos muy pequeños se muestran como «menos de 5» para proteger la privacidad.</p>
    </section>`;
  }

  iniciar();
})();
