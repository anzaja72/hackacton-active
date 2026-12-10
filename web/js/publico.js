/* C1 · Vista ciudadana «¿Cómo está mi barrio?».
 * Solo endpoints públicos y campos *_texto (con supresión de conteos pequeños).
 * No usa sesión de funcionario ni encabezados de autorización.
 */
(function () {
  "use strict";

  TP.asegurarSesionInicial(true);
  // Esta página se publica en internet: cabecera ciudadana, sin acceso de funcionarios.
  TP.renderCabeceraPublica("barrio");

  const raiz = document.getElementById("raiz-publico");
  const NIVELES = ["critico", "alto", "medio", "bajo"];
  const ESTADO = { resumen: null, geo: null, cauces: [], alertas: null, estilos: null, barrio: null, mapa: null, pestana: "antes", fechaLote: "", fechaPublicacion: "" };

  // Nivel en palabras de todos los días
  const FRASE_NIVEL = {
    critico: "hay viviendas con riesgo muy alto; esté atento a los avisos y siga de inmediato las recomendaciones.",
    alto: "hay viviendas con riesgo importante; prepárese y siga las recomendaciones.",
    medio: "hay viviendas con algún riesgo; conozca las recomendaciones y téngalas a la mano.",
    bajo: "el riesgo es menor; aun así conviene conocer las recomendaciones.",
  };
  const MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
  // "2026-09-29 18:00" -> "29 sep 2026"
  function diaLargo(fh) {
    const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(fh || "");
    return m ? `${Number(m[3])} ${MESES[Number(m[2]) - 1]} ${m[1]}` : "";
  }
  function fechaIsoLarga(iso) {
    const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || "");
    return m ? `${Number(m[3])} ${MESES[Number(m[2]) - 1]} ${m[1]}` : "";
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
    return TP.iconoAmenaza(tipo, "", { tamano: px || 26 });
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
      const [resumen, geo, zonas, alertas, estilos, calidad, publicacion] = await Promise.allSettled([
        obtenerPublico("/api/publico/resumen"),
        obtenerPublico("/api/publico/zonas.geojson"),
        obtenerPublico("/api/zonas"),
        obtenerPublico("/api/alertas"),
        window.TPMapa ? window.TPMapa.cargarEstilos() : Promise.resolve(null),
        obtenerPublico("/api/publico/calidad"),
        obtenerPublico("/api/publico/publicacion"),
      ]);
      if (resumen.status !== "fulfilled") throw resumen.reason;
      ESTADO.resumen = resumen.value;
      ESTADO.geo = geo.status === "fulfilled" ? geo.value : null;
      ESTADO.cauces = zonas.status === "fulfilled" ? (zonas.value.features || []).filter((f) => f.properties && f.properties.elemento === "cauce") : [];
      ESTADO.alertas = alertas.status === "fulfilled" ? alertas.value : null;
      ESTADO.estilos = estilos.status === "fulfilled" ? estilos.value : null;
      ESTADO.fechaLote = calidad.status === "fulfilled" && calidad.value ? fechaIsoLarga(calidad.value.fecha) : "";
      ESTADO.fechaPublicacion =
        publicacion.status === "fulfilled" && publicacion.value ? fechaIsoLarga(publicacion.value.publicado_en) : "";
    } catch (err) {
      pintarError(raiz, err instanceof TypeError ? "No hay conexión; intente de nuevo." : "No se pudo cargar la información. Intente de nuevo.");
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
      <div id="pub-aviso"></div>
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
      <div id="pub-resultado" class="space-y-6" aria-live="polite"></div>
      <p class="text-base border border-outline-variant rounded-lg p-3 bg-surface-container-lowest"><span class="material-symbols-outlined" style="font-size:22px" aria-hidden="true">shield</span> Esta página no muestra casas ni personas: solo totales por zona. Si son menos de 5, dice «menos de 5».</p>
      <p id="pub-fuente" class="text-base text-on-surface-variant">Fuente: datos sintéticos del reto · fecha del lote ${esc(ESTADO.fechaLote || "sin fecha")}${
        ESTADO.fechaPublicacion ? ` · actualizado por la alcaldía el ${esc(ESTADO.fechaPublicacion)}` : ""
      }</p>`;
    pintarAviso();
    if (TP.renderPie) TP.renderPie();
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
    pintarAviso();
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
    pintarAviso();
    const el = document.getElementById("pub-resultado");
    el.innerHTML = `<section class="bg-surface-container-lowest border border-outline-variant rounded-xl p-4 space-y-3">
      <h2 class="text-xl font-semibold">No encontramos ese barrio</h2>
      <p class="text-base text-on-surface-variant">No hay un barrio llamado «${esc(txt)}» en esta información. Revise cómo lo escribió o escoja de la lista:</p>
      ${botonesBarrios()}</section>`;
    enlazarBotonesBarrio(el);
  }

  /* --- Alerta de lluvia: arriba de todo --- */
  // Zonas con lluvia sobre el umbral (de /api/alertas), con el rango de fechas de los eventos
  function zonasConAlerta(ids) {
    const lista = ((ESTADO.alertas && ESTADO.alertas.alertas) || []).filter((a) => a.tiene_umbral && Number(a.horas_sobre_umbral || 0) > 0 && (!ids || ids.includes(a.id_zona)));
    return lista.map((a) => {
      const fechas = (a.eventos || []).map((e) => String(e.fecha_hora || "").slice(0, 10)).filter(Boolean).sort();
      return { a, desde: fechas[0] || "", hasta: fechas[fechas.length - 1] || "" };
    }).sort((x, y) => Number(y.a.horas_sobre_umbral) - Number(x.a.horas_sobre_umbral));
  }
  function rangoTexto(z) {
    const d = diaLargo(z.desde), h = diaLargo(z.hasta);
    if (!d) return "";
    return d === h ? ` (el ${d})` : ` (entre el ${d} y el ${h})`;
  }
  const QUE_HACER_LLUVIA = {
    inundacion: "Aléjese de quebradas y cauces, suba sus pertenencias a un lugar alto y esté pendiente de los avisos.",
    deslizamiento: "Evite las laderas, esté atento a grietas o ruidos en el terreno y prepárese para salir si se lo indican.",
  };
  function pintarAviso() {
    const el = document.getElementById("pub-aviso");
    if (!el) return;
    const ids = ESTADO.barrio ? ESTADO.barrio.zonas || [] : null;
    const zs = zonasConAlerta(ids);
    if (!zs.length) { el.innerHTML = ""; return; }
    const mostrar = zs.slice(0, 3);
    const resto = zs.length - mostrar.length;
    const lineas = mostrar.map((z) => {
      const n = Number(z.a.horas_sobre_umbral);
      return `<li>${TP.iconoAmenaza(z.a.tipo_amenaza, "", { tamano: 20 })} <strong class="tp-lugar">${esc(z.a.nombre)}</strong>: la lluvia superó el umbral ${TP.numEntero(n)} ${n === 1 ? "vez" : "veces"}${esc(rangoTexto(z))}. ${esc(QUE_HACER_LLUVIA[z.a.tipo_amenaza] || "Siga las recomendaciones de abajo.")}</li>`;
    }).join("");
    el.innerHTML = `<div role="alert" class="rounded-xl p-4 border-2" style="background:#FFF7ED;border-color:#EA580C;color:#7C2D12">
      <p class="text-xl font-bold"><span class="material-symbols-outlined" style="font-size:26px" aria-hidden="true">warning</span> ${ESTADO.barrio ? "Alerta de lluvia en su zona" : "Alerta de lluvia en algunas zonas"}</p>
      <ul class="mt-2 space-y-2 pl-5 list-disc text-base">${lineas}</ul>
      ${resto > 0 ? `<p class="mt-2 text-base">Y ${TP.numEntero(resto)} ${resto === 1 ? "zona más" : "zonas más"}.</p>` : ""}
      ${ESTADO.barrio ? `<p class="mt-2 text-base font-semibold">Si está en peligro, llame al 123. Vea «A quién llamar» más abajo.</p>` : `<p class="mt-2 text-base font-semibold">Si está en peligro, llame al 123. Escoja su barrio para saber si le afecta.</p>`}</div>`;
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
    pintarAviso();
    const el = document.getElementById("pub-resultado");
    el.innerHTML = `
      ${tarjetaResultado(b)}
      <section aria-labelledby="pub-h-hacer" class="space-y-3">
        <h2 id="pub-h-hacer" class="text-2xl font-bold">Qué hacer</h2>
        <div id="pub-lineas"></div>
        <div id="pub-hacer"></div>
      </section>
      <section aria-labelledby="pub-h-mapa" class="bg-surface-container-lowest border border-outline-variant rounded-xl p-4 space-y-3">
        <h2 id="pub-h-mapa" class="text-xl font-semibold">Mapa de su zona</h2>
        <div id="pub-mapa" class="pub-mapa rounded-lg overflow-hidden border border-outline-variant" role="region" aria-label="Mapa de las zonas de amenaza de su barrio"></div>
        <div id="pub-leyenda" class="flex flex-wrap gap-x-4 gap-y-2 text-base"></div>
        <p class="text-base text-on-surface-variant">Toque una zona del mapa para ver cuántos inmuebles hay en ella.</p>
      </section>
      ${tablaNiveles(b)}`;
    pintarLineas(b);
    pintarHacer();
    pintarMapa(b);
  }

  function tarjetaResultado(b) {
    const tipos = b.tipos_amenaza || [];
    const etiquetas = tipos.length ? tipos.map((t) => TP.nombreAmenaza(t)) : b.etiquetas_amenaza || [];
    const lista = etiquetas
      .map((e, i) => `<li class="flex items-center gap-3 text-lg">${iconoAmenaza(tipos[i])}<span>${esc(e)}</span></li>`)
      .join("");
    return `<section aria-labelledby="pub-h-barrio" class="bg-surface-container-lowest border border-outline-variant rounded-xl p-4 space-y-4">
      <h2 id="pub-h-barrio" class="text-2xl font-bold"><strong class="tp-lugar">${esc(b.barrio)}</strong> · <strong class="tp-lugar">${esc(b.localidad)}</strong></h2>
      <div>
        <p class="text-lg font-semibold mb-2">Amenaza: ${esc(etiquetas.join(" e ")) || "sin dato"}</p>
        <ul class="space-y-2 list-none p-0 m-0">${lista}</ul>
      </div>
      <div class="flex items-center justify-between gap-3 border-t border-outline-variant pt-3">
        <span class="text-lg font-semibold">Nivel predominante</span>
        ${TP.chipNivel(b.nivel_predominante)}
      </div>
      <p class="text-base">${FRASE_NIVEL[b.nivel_predominante] ? `<strong>${esc(({ critico: "Crítico", alto: "Alto", medio: "Medio", bajo: "Bajo" })[b.nivel_predominante])}</strong> quiere decir: ${esc(FRASE_NIVEL[b.nivel_predominante])}` : ""}</p>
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
        return `<p class="text-base rounded-lg p-3 bg-surface-container border border-outline-variant">${pref}Alerta por temporada seca / sin umbral de lluvia (amenaza de incendio). Si ve humo o llamas, llame al 119 o al 123.</p>`;
      }
      const n = Number(a.horas_sobre_umbral || 0);
      if (n > 0) {
        return `<p class="text-base rounded-lg p-3 border" style="background:#FFF7ED;border-color:#FDBA74;color:#7C2D12"><span class="material-symbols-outlined" style="font-size:22px" aria-hidden="true">warning</span> ${pref}La lluvia superó el umbral de su zona ${TP.numEntero(n)} ${n === 1 ? "vez" : "veces"}${esc(rangoTexto(zonasConAlerta([idz])[0] || {}))}</p>`;
      }
      return `<p class="text-base rounded-lg p-3 border" style="background:#ECFDF5;border-color:#A7F3D0;color:#065F46">${pref}✓ Sin alerta de lluvia registrada</p>`;
    }).filter(Boolean);
    return `<div class="space-y-2">${lineas.join("")}</div>`;
  }

  function telHref(numero) {
    return "tel:" + String(numero).replace(/[^\d+]/g, "");
  }

  /* --- A quién llamar, según las amenazas del barrio --- */
  function pintarLineas(b) {
    const el = document.getElementById("pub-lineas");
    if (!el) return;
    const catalogo = (ESTADO.resumen && ESTADO.resumen.lineas_atencion) || {};
    const tipos = b.tipos_amenaza || [];
    const etiquetas = tipos.map((t) => TP.nombreAmenaza(t));
    const bloques = tipos.map((tipo, i) => {
      const lineas = catalogo[tipo];
      if (!lineas || !lineas.length) return "";
      const items = lineas.map((L) => {
        const nums = (L.numeros || [])
          .map((n) => `<a class="pub-tel" href="${telHref(n)}">${esc(n)}</a>`)
          .join("");
        return `<li class="text-base"><span>${esc(L.cuando)}. <strong>${esc(L.nombre)}.</strong> ${esc(L.detalle || "")}</span><div class="mt-1">${nums}</div></li>`;
      }).join("");
      return `<div class="space-y-2"><h3 class="text-lg font-semibold">${esc(etiquetas[i] || tipo)}</h3><ul class="space-y-3 list-none p-0 m-0">${items}</ul></div>`;
    }).filter(Boolean).join("");
    if (!bloques) {
      el.innerHTML = "";
      return;
    }
    const canales = ESTADO.resumen && ESTADO.resumen.canales_alcaldia;
    const extra = canales
      ? `<p class="text-base">Canales de la Alcaldía, si no es una emergencia en curso: WhatsApp ${esc((canales.numeros || []).join(" o "))}. Correo ${esc(canales.correo || "")}. ${esc(canales.detalle || "")}</p>`
      : "";
    el.innerHTML = `<section aria-labelledby="pub-h-lineas" class="space-y-4 rounded-xl border border-outline-variant bg-surface-container-lowest p-4">
      <h3 id="pub-h-lineas" class="text-xl font-bold">A quién llamar en Barranquilla</h3>
      ${bloques}
      ${extra}
      <p class="text-base text-on-surface-variant">Fuente: líneas oficiales de la Alcaldía de Barranquilla.</p>
    </section>`;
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
    return `<div><strong class="tp-lugar">${esc(p.nombre_zona || p.id_zona)}</strong>
      <div>${TP.iconoAmenaza(p.tipo_amenaza, p.nivel_amenaza, { texto: true })}</div>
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
      window.TPMapa.capaIconosZonas(mapa, geo, { tamano: 28, popup: popupZona }).addTo(mapa);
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
        const e = (estilos.amenaza || {})[t] || {};
        const alta = e.alta ? `<span class="pub-sw" style="background:${esc(e.alta.fillColor)}"></span>alta` : "";
        const media = e.media ? `<span class="pub-sw" style="background:${esc(e.media.fillColor)}"></span>media` : "";
        return `<span class="inline-flex items-center gap-2 flex-wrap">${TP.iconoAmenaza(t, "", { texto: true })}<span class="inline-flex items-center gap-1 text-on-surface-variant">${alta}</span><span class="inline-flex items-center gap-1 text-on-surface-variant">${media}</span></span>`;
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
