// P6 · Alertas de lluvia: gráfica por estación, tarjetas por zona y alerta simulada.
// Función global: cargarAlertas(contenedor, desde, hasta). Requiere comun.js (window.TP).
(function () {
  "use strict";

  const esc = TP.escapar;
  const ESTADO = { tipo: "", datos: null, estacion: null, contenedor: null, confirmando: null, enviando: null, mensajes: {}, registro: [] };
  const MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];

  /* --- Estados de la vista --- */
  function pintarCarga(el, txt) {
    el.innerHTML = `<div class="tp-estado-carga" role="status" aria-live="polite"><div class="tp-spinner" aria-hidden="true"></div><p>${esc(txt || "Cargando…")}</p></div>`;
  }

  function pintarVacio(el, txt) {
    el.innerHTML = `<div class="tp-estado-vacio"><span class="material-symbols-outlined" style="font-size:32px" aria-hidden="true">cloud_off</span><p>${esc(txt)}</p></div>`;
  }

  function pintarError(el, err, reintentar) {
    const sinPermiso = err && (err.status === 401 || err.status === 403);
    const msg = TP.mensajeError ? TP.mensajeError(err) : "Algo falló al cargar los datos. Intente de nuevo.";
    el.innerHTML = `<div class="tp-estado-vacio" role="alert">
      <span class="material-symbols-outlined" style="font-size:32px" aria-hidden="true">${sinPermiso ? "lock" : "error"}</span>
      <p>${esc(msg)}</p>
      ${sinPermiso
        ? `<a class="btn-primario" href="/inicio.html" style="min-height:44px;display:inline-flex;align-items:center;text-decoration:none">Elegir tarea</a>`
        : `<button type="button" class="btn-primario" data-reintento style="min-height:44px">Reintentar</button>`}</div>`;
    const b = el.querySelector("[data-reintento]");
    if (b) b.addEventListener("click", reintentar);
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

  const MESES_LARGOS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"];
  // Título derivado del rango realmente consultado (primera y última hora de la serie)
  function actualizarTitulo(datos) {
    const h1 = document.getElementById("alertas-titulo");
    if (!h1) return;
    const horas = ((datos && datos.serie) || []).map((s) => String(s.fecha_hora || "").slice(0, 10)).filter(Boolean).sort();
    let txt = "Alertas de lluvia";
    if (horas.length) {
      const p = horas[0].split("-").map(Number), u = horas[horas.length - 1].split("-").map(Number);
      if (p[0] === u[0] && p[1] === u[1]) txt += ` · ${MESES_LARGOS[p[1] - 1]} de ${p[0]}`;
      else txt += ` · del ${p[2]} de ${MESES_LARGOS[p[1] - 1]} de ${p[0]} al ${u[2]} de ${MESES_LARGOS[u[1] - 1]} de ${u[0]}`;
    }
    h1.textContent = txt;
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
    actualizarTitulo(ESTADO.datos);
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
          <div id="al-filtro-tipo" class="mb-3"></div>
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
    const tiposAl = [...new Set((ESTADO.datos.alertas || []).map((a) => a.tipo_amenaza))];
    const ft = document.getElementById("al-filtro-tipo");
    if (ft && !ft.dataset.listo) {
      ft.dataset.listo = "1";
      ft.innerHTML = `<span class="text-label-lg font-semibold block">Tipo de amenaza</span>${TP.chipsAmenazaHtml(tiposAl, ESTADO.tipo, "Tipo de amenaza")}`;
      ft.addEventListener("click", (ev) => {
        const b = ev.target.closest("[data-tipo]");
        if (!b) return;
        ESTADO.tipo = b.dataset.tipo;
        ft.querySelectorAll("[data-tipo]").forEach((x) => {
          const on = x.dataset.tipo === ESTADO.tipo;
          x.classList.toggle("activo", on);
          x.setAttribute("aria-pressed", on ? "true" : "false");
        });
        pintarZonas();
      });
    }
    const alertas = (ESTADO.datos.alertas || []).filter((a) => !ESTADO.tipo || a.tipo_amenaza === ESTADO.tipo).slice().sort((a, b) => (b.horas_sobre_umbral || 0) - (a.horas_sobre_umbral || 0) || String(a.id_zona).localeCompare(String(b.id_zona)));
    const esFunc = TP.obtenerRol() === "funcionario";
    document.getElementById("al-n-zonas").textContent = `${TP.numEntero(alertas.length)} zonas`;
    const cont = document.getElementById("al-zonas");
    if (!alertas.length) { pintarVacio(cont, "No hay zonas con datos de alerta."); }
    else cont.innerHTML = alertas.map((a) => tarjetaZona(a, esFunc)).join("");
    document.getElementById("al-nota-rol").textContent = esFunc ? "" : "La simulación de alertas es solo para funcionarios. Cambie a la vista Funcionario para usarla.";
    cont.querySelectorAll("[data-accion]").forEach((b) => b.addEventListener("click", () => accionZona(b.dataset.accion, b.dataset.zona)));
    // Diálogo de confirmación: foco inicial en Cancelar, Esc cancela, Tab no sale del diálogo
    const dlg = cont.querySelector("[data-dialogo]");
    if (dlg) {
      const id = dlg.dataset.dialogo;
      const botones = [...dlg.querySelectorAll("button")];
      dlg.addEventListener("keydown", (ev) => {
        if (ev.key === "Escape") { ev.preventDefault(); accionZona("cancelar", id); return; }
        if (ev.key === "Tab" && botones.length) {
          const i = botones.indexOf(document.activeElement);
          const sig = ev.shiftKey ? (i <= 0 ? botones.length - 1 : i - 1) : (i === botones.length - 1 ? 0 : i + 1);
          ev.preventDefault();
          botones[sig].focus();
        }
      });
      const cancelar = dlg.querySelector('[data-accion="cancelar"]');
      if (cancelar) cancelar.focus();
    }
  }

  // Devuelve el foco al botón «Simular alerta» de la zona (el que abrió el diálogo)
  function enfocarBotonSimular(id) {
    const b = document.querySelector(`#al-zonas [data-accion="pedir"][data-zona="${CSS.escape(id)}"]`);
    if (b) b.focus();
  }

  function tarjetaZona(a, esFunc) {
    const tipo = TP.iconoAmenaza(a.tipo_amenaza, "", { texto: true, tamano: 22 });
    const nombre = `<strong class="tp-lugar">${esc(a.nombre)}</strong> (${esc(a.id_zona)})`;
    let frase;
    if (!a.tiene_umbral) {
      frase = `${nombre}<br><strong>Alerta por temporada seca / sin umbral de lluvia</strong><span class="block text-on-surface-variant">El incendio de cobertura vegetal no depende de la lluvia: no hay un umbral en mm/h. Se avisa por temporada seca y por el criterio del equipo de gestión del riesgo, no por un valor medido.</span>`;
    } else {
      const n = Number(a.horas_sobre_umbral || 0);
      const u = TP.numEntero(a.umbral_lluvia_mm_h);
      frase = n > 0
        ? `${nombre} superó su umbral de ${u} mm/h <strong>${TP.numEntero(n)} ${n === 1 ? "vez" : "veces"}</strong>`
        : `${nombre} no superó su umbral de ${u} mm/h`;
    }
    let accion = "";
    if (esFunc) {
      if (ESTADO.enviando === a.id_zona) {
        accion = `<p class="text-on-surface-variant" role="status">Enviando simulación…</p>`;
      } else if (ESTADO.confirmando === a.id_zona) {
        accion = `<div class="border border-outline-variant rounded-lg p-3 bg-surface-container-low" role="alertdialog" aria-modal="true" aria-labelledby="al-dlg-t-${esc(a.id_zona)}" data-dialogo="${esc(a.id_zona)}">
          <p class="mb-2" id="al-dlg-t-${esc(a.id_zona)}">¿Simular la alerta de ${esc(a.id_zona)}? Solo se registra en el registro de pruebas; no se envía ningún mensaje real.</p>
          <div class="flex gap-2"><button type="button" class="btn-primario" data-accion="confirmar" data-zona="${esc(a.id_zona)}" style="min-height:44px">Confirmar</button>
          <button type="button" class="tp-btn-secundario" data-accion="cancelar" data-zona="${esc(a.id_zona)}" style="min-height:44px">Cancelar</button></div></div>`;
      } else {
        accion = `<button type="button" class="btn-primario w-full" data-accion="pedir" data-zona="${esc(a.id_zona)}" style="min-height:44px">Simular alerta a la zona</button>`;
      }
    }
    const msg = ESTADO.mensajes[a.id_zona];
    const aviso = msg ? `<p class="${msg.error ? "text-error" : "text-on-surface-variant"}" role="status">${esc(msg.texto)}</p>` : "";
    return `<article class="tarjeta p-4 flex flex-col gap-3">
      <div>${tipo}</div>
      <p class="min-w-0 break-words">${frase}</p>
      ${aviso}${accion}</article>`;
  }

  function accionZona(accion, id) {
    if (accion === "pedir") { ESTADO.confirmando = id; delete ESTADO.mensajes[id]; }
    else if (accion === "cancelar") { ESTADO.confirmando = null; pintarZonas(); enfocarBotonSimular(id); return; }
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
      ESTADO.mensajes[id] = { error: true, texto: TP.mensajeError ? TP.mensajeError(err) : "No se pudo simular la alerta. Intente de nuevo." };
    }
    ESTADO.enviando = null;
    pintarZonas();
    pintarRegistro();
    enfocarBotonSimular(id);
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
