// P6 · Alertas de lluvia (septiembre 2026): gráfica por estación, tarjetas por zona y alerta simulada.
// Función global: cargarAlertas(contenedor, desde, hasta). Requiere comun.js (window.TP).
(function () {
  "use strict";

  const esc = TP.escapar;
  const ESTADO = { datos: null, estacion: null, contenedor: null, confirmando: null, enviando: null, mensajes: {}, registro: [] };
  const MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];

  /* --- Estados de la vista --- */
  function pintarCarga(el, txt) {
    el.innerHTML = `<div class="tp-estado-carga" role="status" aria-live="polite"><div class="tp-spinner" aria-hidden="true"></div><p>${esc(txt || "Cargando…")}</p></div>`;
  }

  function pintarVacio(el, txt) {
    el.innerHTML = `<div class="tp-estado-vacio"><span class="material-symbols-outlined" style="font-size:32px" aria-hidden="true">cloud_off</span><p>${esc(txt)}</p></div>`;
  }

  function pintarError(el, err, reintentar) {
    const es401 = err && err.status === 401;
    el.innerHTML = `<div class="tp-estado-vacio" role="alert">
      <span class="material-symbols-outlined" style="font-size:32px" aria-hidden="true">${es401 ? "lock" : "error"}</span>
      <p>${es401 ? "Esta vista requiere rol funcionario" : "No se pudieron cargar los datos (ejecute make datos modelo plan)"}</p>
      <button type="button" class="btn-primario" data-reintento style="min-height:40px">${es401 ? "Entrar como funcionario" : "Reintentar"}</button></div>`;
    el.querySelector("[data-reintento]").addEventListener("click", () => {
      if (es401) { TP.establecerRol("funcionario"); location.reload(); } else reintentar();
    });
  }

  /* --- Fechas --- */
  // "2026-09-29 18:00" → "29 sep 2026 · 18:00"
  function fechaCorta(fh) {
    const m = /^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})/.exec(fh || "");
    if (!m) return String(fh || "");
    return `${Number(m[3])} ${MESES[Number(m[2]) - 1]} ${m[1]} · ${m[4]}:${m[5]}`;
  }
  function diaCorto(fh) {
    const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(fh || "");
    return m ? `${Number(m[3])} ${MESES[Number(m[2]) - 1]}` : "";
  }
  function fechaRegistro(iso) {
    const d = new Date(iso);
    if (isNaN(d)) return String(iso || "");
    return `${d.getDate()} ${MESES[d.getMonth()]} ${d.getFullYear()} · ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
  }

  /* --- Carga --- */
  async function cargarAlertas(contenedor, desde, hasta) {
    const el = typeof contenedor === "string" ? document.querySelector(contenedor) : contenedor;
    if (!el) return;
    ESTADO.contenedor = el;
    ESTADO.confirmando = null;
    pintarCarga(el, "Cargando alertas…");
    const q = new URLSearchParams();
    if (desde) q.set("desde", desde);
    if (hasta) q.set("hasta", hasta);
    try {
      const qs = q.toString();
      ESTADO.datos = await TP.apiFetch("/api/alertas" + (qs ? "?" + qs : ""));
    } catch (err) {
      pintarError(el, err, () => cargarAlertas(contenedor, desde, hasta));
      return;
    }
    const ests = ESTADO.datos.estaciones || [];
    if (!ests.some((e) => e.id_estacion === ESTADO.estacion)) ESTADO.estacion = ests.length ? ests[0].id_estacion : null;
    pintar();
  }

  /* --- Dibujo --- */
  function pintar() {
    const el = ESTADO.contenedor;
    const d = ESTADO.datos;
    if (!el || !d) return;
    if (!(d.serie || []).length && !(d.alertas || []).length) {
      pintarVacio(el, "No hay datos de lluvia para el rango elegido.");
      return;
    }
    el.innerHTML = `
      <section class="alertas-grafica bg-surface-container-lowest border border-outline-variant rounded-lg p-4 md:p-5" aria-labelledby="al-h-graf">
        <div class="flex flex-wrap items-center justify-between gap-3 mb-3">
          <h2 id="al-h-graf" class="text-headline-sm font-semibold">Lluvia por hora (mm/h)</h2>
          <div class="tp-segmentado" style="flex-wrap:wrap;max-width:100%" role="group" aria-label="Estación meteorológica" id="al-estaciones"></div>
        </div>
        <div id="al-grafica"></div>
      </section>
      <div class="grid gap-6 mt-6 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <section aria-labelledby="al-h-zonas">
          <div class="flex items-baseline justify-between gap-3 mb-3">
            <h2 id="al-h-zonas" class="text-headline-sm font-semibold">Zonas vigiladas</h2>
            <span id="al-n-zonas" class="text-on-surface-variant"></span>
          </div>
          <div id="al-zonas" class="grid gap-3 sm:grid-cols-2"></div>
          <p id="al-nota-rol" class="text-on-surface-variant mt-3"></p>
        </section>
        <section aria-labelledby="al-h-reg" class="bg-surface-container-lowest border border-outline-variant rounded-lg p-4 self-start">
          <div class="flex items-center justify-between gap-2 mb-2">
            <h2 id="al-h-reg" class="text-headline-sm font-semibold">Registro de alertas simuladas</h2>
            <span class="text-label-md bg-surface-container px-2 py-1 rounded">Modo prueba</span>
          </div>
          <div id="al-registro" aria-live="polite"></div>
        </section>
      </div>`;
    pintarEstaciones();
    pintarGrafica();
    pintarZonas();
    pintarRegistro();
  }

  function pintarEstaciones() {
    const cont = document.getElementById("al-estaciones");
    cont.innerHTML = (ESTADO.datos.estaciones || [])
      .map((e) => `<button type="button" data-est="${esc(e.id_estacion)}" aria-pressed="${e.id_estacion === ESTADO.estacion}" class="${e.id_estacion === ESTADO.estacion ? "activo" : ""}">${esc(e.nombre)}</button>`)
      .join("");
    cont.querySelectorAll("[data-est]").forEach((b) =>
      b.addEventListener("click", () => {
        ESTADO.estacion = b.dataset.est;
        pintarEstaciones();
        pintarGrafica();
      })
    );
  }

  function numEje(n) {
    return TP.numEntero(n);
  }

  // Línea SVG de la estación elegida con umbrales punteados y círculos en horas sobre el umbral
  function pintarGrafica() {
    const cont = document.getElementById("al-grafica");
    const d = ESTADO.datos;
    const est = (d.estaciones || []).find((e) => e.id_estacion === ESTADO.estacion);
    const serie = (d.serie || []).filter((s) => s.id_estacion === ESTADO.estacion);
    if (!est || !serie.length) {
      pintarVacio(cont, "No hay datos de lluvia de esta estación en el rango elegido.");
      return;
    }
    const zonasEst = (d.alertas || []).filter((a) => a.id_estacion === ESTADO.estacion && a.tiene_umbral);
    // Umbrales agrupados por valor: una línea punteada por valor
    const umbrales = {};
    zonasEst.forEach((a) => { (umbrales[a.umbral_lluvia_mm_h] = umbrales[a.umbral_lluvia_mm_h] || []).push(a.id_zona); });
    const valoresU = Object.keys(umbrales).map(Number).sort((a, b) => a - b);

    const W = 900, H = 320, mi = 52, md = 16, ms = 14, mb = 34;
    const iw = W - mi - md, ih = H - ms - mb;
    const maxMm = Math.max(1, ...serie.map((s) => Number(s.lluvia_mm) || 0), ...valoresU);
    const paso = maxMm <= 10 ? 2 : maxMm <= 25 ? 5 : maxMm <= 60 ? 10 : 20;
    const techo = Math.ceil((maxMm * 1.08) / paso) * paso;
    const x = (i) => mi + (serie.length <= 1 ? 0 : (i / (serie.length - 1)) * iw);
    const y = (v) => ms + ih - (v / techo) * ih;

    // Ejes y marcas por día
    let ejeY = "";
    for (let v = 0; v <= techo; v += paso) {
      ejeY += `<line x1="${mi}" x2="${W - md}" y1="${y(v).toFixed(1)}" y2="${y(v).toFixed(1)}" stroke="#E5E7EB" stroke-width="1"/>
        <text x="${mi - 8}" y="${(y(v) + 4).toFixed(1)}" text-anchor="end" font-size="13" fill="#4B5563">${numEje(v)}</text>`;
    }
    let ejeX = "";
    let ultimoDia = "";
    let diaN = 0;
    serie.forEach((s, i) => {
      const dia = String(s.fecha_hora).slice(0, 10);
      if (dia !== ultimoDia) {
        ultimoDia = dia;
        const etiqueta = diaN % 5 === 0;
        ejeX += `<line x1="${x(i).toFixed(1)}" x2="${x(i).toFixed(1)}" y1="${ms + ih}" y2="${ms + ih + (etiqueta ? 7 : 4)}" stroke="#6B7280" stroke-width="1"/>`;
        if (etiqueta) ejeX += `<text x="${x(i).toFixed(1)}" y="${H - 8}" text-anchor="${diaN === 0 ? "start" : "middle"}" font-size="13" fill="#4B5563">${esc(diaCorto(s.fecha_hora))}</text>`;
        diaN++;
      }
    });

    const puntos = serie.map((s, i) => `${x(i).toFixed(1)},${y(Number(s.lluvia_mm) || 0).toFixed(1)}`).join(" ");

    const lineasU = valoresU.map((u) => {
      const yy = y(u).toFixed(1);
      return `<line x1="${mi}" x2="${W - md}" y1="${yy}" y2="${yy}" stroke="#374151" stroke-width="1.6" stroke-dasharray="6 5"/>
        <text x="${W - md - 4}" y="${(y(u) - 5).toFixed(1)}" text-anchor="end" font-size="13" font-weight="600" fill="#374151">Umbral ${numEje(u)} mm/h</text>`;
    }).join("");

    // Círculos: horas sobre el umbral de las zonas de esta estación
    const indice = {};
    serie.forEach((s, i) => { indice[s.fecha_hora] = i; });
    const vistos = {};
    zonasEst.forEach((a) => (a.eventos || []).forEach((ev) => {
      if (indice[ev.fecha_hora] === undefined) return;
      const v = vistos[ev.fecha_hora] || (vistos[ev.fecha_hora] = { mm: ev.lluvia_mm, zonas: [] });
      v.zonas.push(a.id_zona);
    }));
    const claves = Object.keys(vistos);
    const circulos = claves.map((k) => {
      const v = vistos[k];
      return `<circle cx="${x(indice[k]).toFixed(1)}" cy="${y(Number(v.mm)).toFixed(1)}" r="5.5" fill="#B42318" stroke="#FFFFFF" stroke-width="1.5"><title>${esc(fechaCorta(k))} · ${esc(TP.numDec1(v.mm))} mm/h · ${esc(v.zonas.join(", "))}</title></circle>`;
    }).join("");

    const desc = `Lluvia por hora de ${est.nombre}: ${claves.length} horas sobre el umbral de alguna zona.`;
    cont.innerHTML = `
      <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(desc)}" style="width:100%;height:auto;display:block">
        ${ejeY}${ejeX}
        <polyline fill="none" stroke="#0F4C81" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round" points="${puntos}"/>
        ${lineasU}${circulos}
      </svg>
      <div class="flex flex-wrap gap-x-5 gap-y-1 mt-2 text-on-surface-variant">
        <span class="inline-flex items-center gap-2"><svg width="22" height="8" aria-hidden="true"><line x1="0" x2="22" y1="4" y2="4" stroke="#0F4C81" stroke-width="2"/></svg>Lluvia (mm/h)</span>
        <span class="inline-flex items-center gap-2"><svg width="22" height="8" aria-hidden="true"><line x1="0" x2="22" y1="4" y2="4" stroke="#374151" stroke-width="2" stroke-dasharray="5 3"/></svg>Umbral de las zonas de esta estación</span>
        <span class="inline-flex items-center gap-2"><svg width="12" height="12" aria-hidden="true"><circle cx="6" cy="6" r="5" fill="#B42318"/></svg>Horas sobre el umbral</span>
      </div>
      <p class="text-on-surface-variant mt-2">${esc(est.nombre)} · ${TP.numEntero(claves.length)} ${claves.length === 1 ? "hora" : "horas"} sobre el umbral en el rango. Zonas de esta estación: ${esc(((est.zonas || []).join(", ")) || "ninguna")}.</p>`;
  }

  /* --- Tarjetas por zona --- */
  function pintarZonas() {
    const alertas = (ESTADO.datos.alertas || []).slice().sort((a, b) => (b.horas_sobre_umbral || 0) - (a.horas_sobre_umbral || 0) || String(a.id_zona).localeCompare(String(b.id_zona)));
    const esFunc = TP.obtenerRol() === "funcionario";
    document.getElementById("al-n-zonas").textContent = `${TP.numEntero(alertas.length)} zonas`;
    const cont = document.getElementById("al-zonas");
    if (!alertas.length) { pintarVacio(cont, "No hay zonas con datos de alerta."); }
    else cont.innerHTML = alertas.map((a) => tarjetaZona(a, esFunc)).join("");
    document.getElementById("al-nota-rol").textContent = esFunc ? "" : "La simulación de alertas es solo para funcionarios. Cambie a la vista Funcionario para usarla.";
    cont.querySelectorAll("[data-accion]").forEach((b) => b.addEventListener("click", () => accionZona(b.dataset.accion, b.dataset.zona)));
  }

  function tarjetaZona(a, esFunc) {
    const info = TP.INFO_AMENAZA[a.tipo_amenaza] || { icono: "warning", color: "#4B5563" };
    const icono = `<span class="material-symbols-outlined" style="font-size:26px;color:${info.color}" aria-hidden="true">${info.icono}</span>`;
    let frase;
    const nombre = `${esc(a.nombre)} (${esc(a.id_zona)})`;
    if (!a.tiene_umbral) {
      frase = `${nombre}: <strong>Sin umbral de lluvia (amenaza de incendio)</strong>`;
    } else {
      const n = Number(a.horas_sobre_umbral || 0);
      const u = TP.numEntero(a.umbral_lluvia_mm_h);
      frase = n > 0
        ? `${nombre} superó su umbral de ${u} mm/h <strong>${TP.numEntero(n)} ${n === 1 ? "vez" : "veces"}</strong>`
        : `${nombre} no superó su umbral de ${u} mm/h`;
    }
    let accion = "";
    if (esFunc && a.tiene_umbral) {
      if (ESTADO.enviando === a.id_zona) {
        accion = `<p class="text-on-surface-variant" role="status">Enviando simulación…</p>`;
      } else if (ESTADO.confirmando === a.id_zona) {
        accion = `<div class="border border-outline-variant rounded-lg p-3 bg-surface-container-low" role="alertdialog" aria-label="Confirmar simulación">
          <p class="mb-2">¿Simular la alerta de ${esc(a.id_zona)}? Solo se registra en el log; no se envía ningún mensaje real.</p>
          <div class="flex gap-2"><button type="button" class="btn-primario" data-accion="confirmar" data-zona="${esc(a.id_zona)}" style="min-height:40px">Confirmar</button>
          <button type="button" class="tp-btn-secundario" data-accion="cancelar" data-zona="${esc(a.id_zona)}" style="min-height:40px">Cancelar</button></div></div>`;
      } else {
        accion = `<button type="button" class="btn-primario w-full" data-accion="pedir" data-zona="${esc(a.id_zona)}" style="min-height:44px">Simular alerta a la zona</button>`;
      }
    }
    const msg = ESTADO.mensajes[a.id_zona];
    const aviso = msg ? `<p class="${msg.error ? "text-error" : "text-on-surface-variant"}" role="status">${esc(msg.texto)}</p>` : "";
    return `<article class="tarjeta p-4 flex flex-col gap-3">
      <div class="flex items-start gap-3">${icono}<p class="flex-1 min-w-0 break-words">${frase}</p></div>
      ${aviso}${accion}</article>`;
  }

  function accionZona(accion, id) {
    if (accion === "pedir") { ESTADO.confirmando = id; delete ESTADO.mensajes[id]; }
    else if (accion === "cancelar") { ESTADO.confirmando = null; }
    else if (accion === "confirmar") { simular(id); return; }
    pintarZonas();
  }

  /* --- Simulación (POST con rol funcionario: envía Authorization vía apiFetch) --- */
  async function simular(id) {
    ESTADO.confirmando = null;
    ESTADO.enviando = id;
    pintarZonas();
    try {
      const r = await TP.apiFetch("/api/notificaciones/simular", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id_zona: id }),
      });
      ESTADO.registro.unshift(r);
      ESTADO.mensajes[id] = { texto: "Alerta simulada registrada. Vea el registro." };
    } catch (err) {
      ESTADO.mensajes[id] = { error: true, texto: err && err.status === 401 ? "Esta acción requiere rol funcionario." : "No se pudo simular la alerta. Intente de nuevo." };
    }
    ESTADO.enviando = null;
    pintarZonas();
    pintarRegistro();
  }

  function lineaRegistro(r) {
    const canales = Object.entries(r.por_canal || {})
      .map(([c, n]) => `${esc(c)}: ${TP.numEntero(n)}`)
      .join(" · ");
    return `<li class="border-t border-outline-variant py-3">
      <p>Alerta general registrada para <strong>${esc(r.id_zona)}</strong> + ${TP.numEntero(r.hogares_notificables)} mensajes a hogares con consentimiento (simulado); ${TP.numEntero(r.excluidos_sin_consentimiento)} sin consentimiento excluidos</p>
      ${canales ? `<p class="text-on-surface-variant">Por canal · ${canales}</p>` : ""}
      <p class="text-on-surface-variant">${esc(fechaRegistro(r.fecha))} · Estado: simulado</p></li>`;
  }

  function pintarRegistro() {
    const cont = document.getElementById("al-registro");
    if (!cont) return;
    cont.innerHTML = ESTADO.registro.length
      ? `<ul class="list-none p-0 m-0">${ESTADO.registro.map(lineaRegistro).join("")}</ul>`
      : `<p class="text-on-surface-variant">Aún no hay alertas simuladas en esta sesión.</p>`;
  }

  // Al cambiar de rol se redibujan las tarjetas (el botón solo existe para funcionarios)
  function alCambiarRol() {
    if (ESTADO.datos && document.getElementById("al-zonas")) { ESTADO.confirmando = null; pintarZonas(); }
  }
  window.addEventListener("cambio-rol", alCambiarRol);

  window.cargarAlertas = cargarAlertas;
})();
