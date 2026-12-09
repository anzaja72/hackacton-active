/* M1 · Agenda de visitas en campo (celular, funcionario).
 * Visitas = grupos «vigilar y controlar ocupación» del plan, en el orden del plan.
 */
(async function () {
  "use strict";

  TP.asegurarSesionInicial(false);
  await TP.requiereSesion(); // sin sesión válida va a /ingresar.html
  if (TP.obtenerRol() !== "funcionario") { location.replace("/publico.html"); return; }
  if (TP.obtenerPerfil && TP.establecerPerfil && !TP.obtenerPerfil()) TP.establecerPerfil("campo");
  TP.renderBarraSuperior("visitas"); // síncrono, antes de cualquier await

  const MEDIDA = "vigilar_controlar_ocupacion";
  const raiz = document.getElementById("raiz-campo");
  const esc = TP.escapar;
  const CLAVE_LOC = "tp_campo_localidad";
  const CLAVE_EXTRA = "tp_visitas_extra";
  const CLAVE_HECHAS = "tp_visitas_hechas";
  const CLAVE_CACHE = "tp_campo_agenda"; // última agenda cargada (sin teléfonos ni datos de hogares)
  const raizMsg = (err) => (TP.mensajeError ? TP.mensajeError(err) : "Algo falló al cargar los datos. Intente de nuevo.");

  const E = { visitas: [], extras: [], detalle: {}, dirs: {}, localidad: "", filtro: "todas", hechas: new Set(), guardadaA: null };

  /* --- Almacenamiento local --- */
  function leerLista(clave) {
    try {
      const v = JSON.parse(localStorage.getItem(clave) || "[]");
      return Array.isArray(v) ? v.filter((x) => typeof x === "string") : [];
    } catch (_) { return []; }
  }
  function guardarLista(clave, arr) {
    try { localStorage.setItem(clave, JSON.stringify(arr)); } catch (_) {}
  }
  function horaCorta(iso) {
    const d = new Date(iso);
    if (isNaN(d)) return "";
    return String(d.getHours()).padStart(2, "0") + ":" + String(d.getMinutes()).padStart(2, "0");
  }

  // Solo lo necesario para la agenda: ubicación aproximada, nivel, motivo. Sin teléfonos ni datos de hogares.
  function guardarCache() {
    const visitas = E.visitas.map((i) => ({
      id_inmueble: i.id_inmueble, barrio: i.barrio, localidad: i.localidad, lat: i.lat, lon: i.lon,
      nivel: i.nivel, medida: i.medida, tipo_amenaza: i.tipo_amenaza,
      banderas: {
        construccion_nueva_2026: Boolean(i.banderas && i.banderas.construccion_nueva_2026),
        visita_vigente: Boolean(i.banderas && i.banderas.visita_vigente),
        incierto: Boolean(i.banderas && i.banderas.incierto),
      },
    }));
    try { localStorage.setItem(CLAVE_CACHE, JSON.stringify({ hora: new Date().toISOString(), visitas, dirs: E.dirs })); } catch (_) {}
  }
  function leerCache() {
    try {
      const c = JSON.parse(localStorage.getItem(CLAVE_CACHE) || "null");
      return c && Array.isArray(c.visitas) && c.visitas.length ? c : null;
    } catch (_) { return null; }
  }

  /* --- Reglas de la agenda --- */
  // «2026 sin visita»: construcción de 2026 (banderas.construccion_nueva_2026) sin visita técnica vigente
  // (banderas.visita_vigente = falsa). Es la regla R1 del plan; los datos vienen de /api/inmuebles.
  function es2026SinVisita(i) {
    const b = i.banderas || {};
    return Boolean(b.construccion_nueva_2026) && !b.visita_vigente;
  }

  /* --- Estados --- */
  function pintarCarga(el, txt) {
    el.innerHTML = `<div class="tp-estado-carga" role="status" aria-live="polite"><div class="tp-spinner" aria-hidden="true"></div><p>${esc(txt || "Cargando…")}</p></div>`;
  }
  function pintarVacio(el, txt, botonHtml) {
    el.innerHTML = `<div class="tp-estado-vacio"><span class="material-symbols-outlined" style="font-size:32px" aria-hidden="true">event_available</span><p>${esc(txt)}</p>${botonHtml || ""}</div>`;
  }
  function pintarError(el, err) {
    const sinPermiso = err && (err.status === 401 || err.status === 403);
    el.innerHTML = `<div class="tp-estado-vacio" role="alert"><span class="material-symbols-outlined" style="font-size:32px" aria-hidden="true">${sinPermiso ? "lock" : "error"}</span><p>${esc(raizMsg(err))}</p>${sinPermiso
      ? `<a class="campo-btn primario" href="/inicio.html" style="max-width:320px">Elegir tarea</a><a class="campo-btn" href="/publico.html" style="max-width:320px;margin-top:8px">Ver cómo está mi barrio</a>`
      : `<button type="button" class="campo-btn primario" id="campo-reintentar" style="max-width:320px">Reintentar</button>`}</div>`;
    const b = el.querySelector("#campo-reintentar");
    if (b) b.addEventListener("click", iniciar);
  }

  /* --- Carga --- */
  async function iniciar() {
    pintarCarga(raiz, "Cargando agenda de visitas…");
    E.guardadaA = null;
    try { E.localidad = localStorage.getItem(CLAVE_LOC) || ""; } catch (_) { E.localidad = ""; }
    E.hechas = new Set(leerLista(CLAVE_HECHAS));
    let vistos = new Set();
    try {
      const q = "?medida=" + MEDIDA;
      const [plan, inmuebles] = await Promise.all([TP.apiFetch("/api/plan" + q), TP.apiFetch("/api/inmuebles" + q)]);
      const grupos = (Array.isArray(plan) ? plan : plan.grupos || [])
        .filter((g) => g.medida === MEDIDA)
        .sort((a, b) => a.orden - b.orden);
      const porId = {};
      (inmuebles.inmuebles || inmuebles).forEach((i) => { porId[i.id_inmueble] = i; });
      E.visitas = [];
      grupos.forEach((g) => (g.ids_inmuebles || []).forEach((id) => {
        if (vistos.has(id) || !porId[id]) return;
        vistos.add(id);
        E.visitas.push(porId[id]);
      }));
      const previa = leerCache();
      E.dirs = previa && previa.dirs ? previa.dirs : {};
      guardarCache();
    } catch (err) {
      const cache = !(err && err.status) ? leerCache() : null; // solo si falló la red
      if (!cache) { pintarError(raiz, err); return; }
      E.visitas = cache.visitas;
      E.dirs = cache.dirs || {};
      E.guardadaA = cache.hora;
      vistos = new Set(E.visitas.map((v) => v.id_inmueble));
    }
    E.extras = leerLista(CLAVE_EXTRA).filter((id) => !vistos.has(id));
    if (E.localidad && !E.visitas.some((v) => v.localidad === E.localidad)) E.localidad = "";
    pintarPagina();
    if (!E.guardadaA) cargarDetalles();
  }

  // Detalle por inmueble (dirección aproximada) con concurrencia 6
  async function cargarDetalles() {
    const ids = E.visitas.map((v) => v.id_inmueble).concat(E.extras);
    let sig = 0;
    async function trabajador() {
      while (sig < ids.length) {
        const id = ids[sig++];
        try {
          E.detalle[id] = await TP.apiFetch("/api/inmuebles/" + encodeURIComponent(id));
          const dir = E.detalle[id] && E.detalle[id].atributos && E.detalle[id].atributos.direccion_aprox;
          if (dir) E.dirs[id] = dir;
        } catch (_) {
          E.detalle[id] = null;
        }
        actualizarTarjeta(id);
      }
    }
    await Promise.all(Array.from({ length: 6 }, trabajador));
    if (E.visitas.length && !E.guardadaA) guardarCache();
  }

  async function detalleDe(id) {
    if (E.detalle[id] === undefined || E.detalle[id] === null) {
      try { E.detalle[id] = await TP.apiFetch("/api/inmuebles/" + encodeURIComponent(id)); } catch (_) { E.detalle[id] = null; }
    }
    return E.detalle[id];
  }

  /* --- Página --- */
  function visitasFiltradas() {
    return E.visitas.filter((v) => (!E.localidad || v.localidad === E.localidad) && (E.filtro !== "2026" || es2026SinVisita(v)));
  }

  function pintarPagina() {
    const locs = [...new Set(E.visitas.map((v) => v.localidad).filter(Boolean))].sort((a, b) => a.localeCompare(b, "es"));
    const n2026 = E.visitas.filter(es2026SinVisita).length;
    raiz.innerHTML = `
      <h1 id="campo-titulo" class="text-2xl font-bold">Mis visitas de hoy</h1>
      <p class="text-on-surface-variant mt-1" id="campo-conteo"></p>
      <div id="campo-offline" class="campo-aviso mt-3" role="status" ${E.guardadaA ? "" : "hidden"}>${E.guardadaA ? esc("Sin conexión: mostrando la agenda guardada a las " + horaCorta(E.guardadaA)) : ""}</div>
      <div class="campo-seg mt-4" role="group" aria-label="Qué visitas ver">
        <button type="button" data-filtro="todas" aria-pressed="${E.filtro === "todas"}">Todas (${TP.numEntero(E.visitas.length)})</button>
        <button type="button" data-filtro="2026" aria-pressed="${E.filtro === "2026"}">2026 sin visita (${TP.numEntero(n2026)})</button>
      </div>
      <label class="block mt-4 font-semibold" for="campo-loc">Localidad</label>
      <select id="campo-loc" class="w-full mt-1 bg-surface-container-lowest border border-outline rounded-lg px-3" style="min-height:48px;font-size:16px">
        <option value="">Todas las localidades</option>
        ${locs.map((l) => `<option value="${esc(l)}" ${l === E.localidad ? "selected" : ""}>${esc(l)}</option>`).join("")}
      </select>
      <section id="campo-extras" class="mt-6" aria-labelledby="campo-h-extras"></section>
      <section id="campo-lista" class="mt-6 space-y-4" aria-label="Visitas del plan"></section>
      <p class="text-on-surface-variant mt-4">${E.guardadaA ? "Agenda guardada a las " + esc(horaCorta(E.guardadaA)) + "." : "Agenda guardada en este equipo a las " + esc(horaCorta(new Date().toISOString())) + ": sin conexión se ve igual."}</p>`;
    raiz.querySelectorAll("[data-filtro]").forEach((b) => b.addEventListener("click", () => {
      E.filtro = b.dataset.filtro;
      raiz.querySelectorAll("[data-filtro]").forEach((x) => x.setAttribute("aria-pressed", String(x.dataset.filtro === E.filtro)));
      pintarLista();
    }));
    document.getElementById("campo-loc").addEventListener("change", (ev) => {
      E.localidad = ev.target.value;
      try { localStorage.setItem(CLAVE_LOC, E.localidad); } catch (_) {}
      pintarLista();
    });
    pintarExtras();
    pintarLista();
  }

  function pintarLista() {
    const v = visitasFiltradas();
    const conteo = document.getElementById("campo-conteo");
    if (conteo) conteo.textContent = `${TP.numEntero(v.length)} ${v.length === 1 ? "visita" : "visitas"} en este orden. Las primeras tarjetas son las más urgentes del plan.`;
    const cont = document.getElementById("campo-lista");
    if (!v.length) {
      pintarVacio(cont, "Ningún inmueble cumple estos filtros.", `<button type="button" class="campo-btn primario" id="campo-quitar" style="max-width:320px">Quitar filtros</button>`);
      cont.querySelector("#campo-quitar").addEventListener("click", () => {
        E.filtro = "todas"; E.localidad = "";
        try { localStorage.setItem(CLAVE_LOC, ""); } catch (_) {}
        pintarPagina();
      });
      return;
    }
    cont.innerHTML = v.map((i, k) => tarjeta(i, k + 1, i)).join("");
    enlazar(cont);
  }

  function pintarExtras() {
    const sec = document.getElementById("campo-extras");
    if (!E.extras.length) { sec.innerHTML = ""; return; }
    sec.innerHTML = `<h2 id="campo-h-extras" class="text-xl font-bold mb-3">Agregadas desde el mapa · ${TP.numEntero(E.extras.length)}</h2>
      <div class="space-y-4" id="campo-extras-lista">${E.extras.map((id, k) => tarjeta({ id_inmueble: id }, "+" + (k + 1), null)).join("")}</div>`;
    enlazar(sec);
  }

  // Tarjeta de visita: nivel y motivo arriba; los campos que faltan se completan con el detalle cuando llega
  function tarjeta(base, numero) {
    const id = base.id_inmueble;
    const d = E.detalle[id];
    const i = Object.assign({}, base, d || {});
    const hecha = E.hechas.has(id);
    const hayCoord = i.lat != null && i.lon != null;
    const motivo = i.medida ? TP.descripcionHumanaMedida(i) : "Visita agregada desde el mapa";
    const dirD = d && d.atributos && d.atributos.direccion_aprox;
    const dir = dirD || E.dirs[id] || (d === null || E.guardadaA ? "Dirección no disponible" : "Cargando dirección…");
    const enlaceMapa = hayCoord
      ? `<a class="campo-btn" target="_blank" rel="noopener" href="https://www.openstreetmap.org/?mlat=${encodeURIComponent(i.lat)}&mlon=${encodeURIComponent(i.lon)}#map=18/${encodeURIComponent(i.lat)}/${encodeURIComponent(i.lon)}"><span class="material-symbols-outlined" aria-hidden="true">directions</span>Cómo llegar</a>`
      : `<span class="campo-btn" role="link" aria-disabled="true" style="opacity:.5">Cómo llegar</span>`;
    return `<article class="campo-tarjeta tarjeta p-4 ${hecha ? "visitada" : ""}" data-id="${esc(id)}" tabindex="-1" aria-label="Visita ${esc(numero)}">
      <div class="flex items-start gap-3">
        <span class="campo-num" aria-hidden="true">${esc(numero)}</span>
        <div class="min-w-0 flex-1">
          <div data-campo="nivel">${i.nivel ? TP.chipNivel(i.nivel) : ""}</div>
          ${i.tipo_amenaza ? `<div class="mt-1" data-campo="amenaza">${TP.iconoAmenaza(i.tipo_amenaza, "", { texto: true })}</div>` : ""}
          <p class="mt-2 font-semibold break-words" data-campo="motivo">${esc(motivo)}</p>
        </div>
      </div>
      <h3 class="text-lg font-bold break-words mt-3" data-campo="titulo">${i.barrio ? esc(i.barrio) + " · " + esc(i.localidad || "") : "Inmueble " + esc(id)}</h3>
      <p class="text-on-surface-variant break-words" data-campo="dir">${esc(dir)}</p>
      <div class="mt-3 grid grid-cols-2 gap-2">
        ${enlaceMapa}
        <button type="button" class="campo-btn" data-accion="ficha"><span class="material-symbols-outlined" aria-hidden="true">description</span>Ficha familiar</button>
      </div>
      <div class="mt-2"><button type="button" class="campo-btn ${hecha ? "hecho" : ""}" data-accion="hecha" aria-pressed="${hecha}">${hecha ? "✓ Visitada · deshacer" : "Marcar visitada"}</button></div>
      <p data-campo="msg" class="mt-2 text-on-surface-variant" role="status" hidden></p>
    </article>`;
  }

  function enlazar(cont) {
    cont.querySelectorAll("article[data-id]").forEach((art) => {
      const id = art.dataset.id;
      art.querySelector('[data-accion="ficha"]').addEventListener("click", (ev) => abrirFicha(art, id, ev.currentTarget));
      art.querySelector('[data-accion="hecha"]').addEventListener("click", () => alternarHecha(id));
    });
  }

  // Refresca solo los textos que dependen del detalle
  function actualizarTarjeta(id) {
    const d = E.detalle[id];
    let redibujarExtras = false;
    document.querySelectorAll(`article[data-id="${CSS.escape(id)}"]`).forEach((art) => {
      const dir = art.querySelector('[data-campo="dir"]');
      if (dir) dir.textContent = d && d.atributos && d.atributos.direccion_aprox ? d.atributos.direccion_aprox : "Dirección no disponible";
      if (d && E.extras.includes(id) && art.closest("#campo-extras")) redibujarExtras = true;
    });
    if (redibujarExtras) pintarExtras();
  }

  // La ficha exige token: se pide con apiFetch y se escribe en una ventana nueva (igual que el mapa)
  async function abrirFicha(art, id, boton) {
    const msg = art.querySelector('[data-campo="msg"]');
    const w = window.open("", "_blank"); // se abre en el toque para evitar el bloqueo de ventanas
    boton.disabled = true;
    msg.hidden = false;
    msg.textContent = "Generando ficha…";
    try {
      let html = await TP.apiFetch("/api/ficha/" + encodeURIComponent(id));
      if (typeof html !== "string") html = String(html && html.html ? html.html : "");
      if (!w) throw new Error("ventana bloqueada");
      w.document.open();
      w.document.write(html.replace("<head>", '<head><base href="/">'));
      w.document.close();
      msg.textContent = "Ficha abierta en una ventana nueva.";
    } catch (err) {
      if (w) w.close();
      msg.textContent = err && err.message === "ventana bloqueada"
        ? "El navegador bloqueó la ventana: permita ventanas emergentes e intente de nuevo."
        : raizMsg(err);
    } finally {
      boton.disabled = false;
    }
  }

  function alternarHecha(id) {
    if (E.hechas.has(id)) E.hechas.delete(id); else E.hechas.add(id);
    guardarLista(CLAVE_HECHAS, [...E.hechas]);
    pintarExtras();
    pintarLista();
    const art = document.querySelector(`article[data-id="${CSS.escape(id)}"] [data-accion="hecha"]`);
    if (art) art.focus();
  }

  // «Siguiente visita →»: lleva a la primera tarjeta visible no visitada
  function siguienteVisita() {
    const lista = [...document.querySelectorAll("#campo-lista article[data-id]")];
    const sig = lista.find((a) => !E.hechas.has(a.dataset.id)) || [...document.querySelectorAll("#campo-extras article[data-id]")].find((a) => !E.hechas.has(a.dataset.id));
    if (!sig) {
      const t = document.getElementById("campo-titulo");
      if (t) { t.setAttribute("tabindex", "-1"); t.scrollIntoView({ behavior: "smooth", block: "start" }); t.focus({ preventScroll: true }); }
      return;
    }
    sig.scrollIntoView({ behavior: "smooth", block: "center" });
    sig.focus({ preventScroll: true });
  }
  const bSig = document.getElementById("campo-siguiente");
  if (bSig) bSig.addEventListener("click", siguienteVisita);

  iniciar();
})();
