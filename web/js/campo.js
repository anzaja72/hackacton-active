/* M1 · Agenda de visitas en campo (celular, funcionario).
 * Visitas = grupos «vigilar y controlar ocupación» del plan, en el orden del plan.
 */
(function () {
  "use strict";

  TP.asegurarSesionInicial(false);
  if (TP.obtenerRol() !== "funcionario") { location.replace("/publico.html"); return; }
  TP.renderBarraSuperior("visitas"); // síncrono, antes de cualquier await

  const MEDIDA = "vigilar_controlar_ocupacion";
  const raiz = document.getElementById("raiz-campo");
  const esc = TP.escapar;
  const CLAVE_LOC = "tp_campo_localidad";
  const CLAVE_EXTRA = "tp_visitas_extra";
  const CLAVE_HECHAS = "tp_visitas_hechas";

  const E = { visitas: [], extras: [], detalle: {}, localidad: "", hechas: new Set() };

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

  /* --- Estados --- */
  function pintarCarga(el, txt) {
    el.innerHTML = `<div class="tp-estado-carga" role="status" aria-live="polite"><div class="tp-spinner" aria-hidden="true"></div><p>${esc(txt || "Cargando…")}</p></div>`;
  }
  function pintarVacio(el, txt, botonHtml) {
    el.innerHTML = `<div class="tp-estado-vacio"><span class="material-symbols-outlined" style="font-size:32px" aria-hidden="true">event_available</span><p>${esc(txt)}</p>${botonHtml || ""}</div>`;
  }
  function pintarError(el, err) {
    if (err && err.status === 401) {
      el.innerHTML = `<div class="tp-estado-vacio" role="alert"><span class="material-symbols-outlined" style="font-size:32px" aria-hidden="true">lock</span><p>Esta vista requiere rol funcionario</p><button type="button" class="btn-primario" id="campo-rol" style="min-height:44px">Entrar como funcionario</button></div>`;
      el.querySelector("#campo-rol").addEventListener("click", () => { TP.establecerRol("funcionario"); location.reload(); });
      return;
    }
    el.innerHTML = `<div class="tp-estado-vacio" role="alert"><span class="material-symbols-outlined" style="font-size:32px" aria-hidden="true">error</span><p>No se pudieron cargar los datos (ejecute make datos modelo plan)</p><button type="button" class="btn-primario" id="campo-reintentar" style="min-height:44px">Reintentar</button></div>`;
    el.querySelector("#campo-reintentar").addEventListener("click", iniciar);
  }

  /* --- Carga --- */
  async function iniciar() {
    pintarCarga(raiz, "Cargando agenda de visitas…");
    try {
      const q = "?medida=" + MEDIDA;
      const [plan, inmuebles] = await Promise.all([TP.apiFetch("/api/plan" + q), TP.apiFetch("/api/inmuebles" + q)]);
      const grupos = (Array.isArray(plan) ? plan : plan.grupos || [])
        .filter((g) => g.medida === MEDIDA)
        .sort((a, b) => a.orden - b.orden);
      const porId = {};
      (inmuebles.inmuebles || inmuebles).forEach((i) => { porId[i.id_inmueble] = i; });
      const vistos = new Set();
      E.visitas = [];
      grupos.forEach((g) => (g.ids_inmuebles || []).forEach((id) => {
        if (vistos.has(id) || !porId[id]) return;
        vistos.add(id);
        E.visitas.push(porId[id]);
      }));
      E.extras = leerLista(CLAVE_EXTRA).filter((id) => !vistos.has(id));
      E.hechas = new Set(leerLista(CLAVE_HECHAS));
      try { E.localidad = localStorage.getItem(CLAVE_LOC) || ""; } catch (_) { E.localidad = ""; }
      if (E.localidad && !E.visitas.some((v) => v.localidad === E.localidad)) E.localidad = "";
    } catch (err) {
      pintarError(raiz, err);
      return;
    }
    pintarPagina();
    cargarDetalles();
  }

  // Detalle por inmueble (dirección aproximada, razones, hogares) con concurrencia 6
  async function cargarDetalles() {
    const ids = E.visitas.map((v) => v.id_inmueble).concat(E.extras);
    let sig = 0;
    async function trabajador() {
      while (sig < ids.length) {
        const id = ids[sig++];
        try {
          E.detalle[id] = await TP.apiFetch("/api/inmuebles/" + encodeURIComponent(id));
        } catch (_) {
          E.detalle[id] = null;
        }
        actualizarTarjeta(id);
      }
    }
    await Promise.all(Array.from({ length: 6 }, trabajador));
  }

  async function detalleDe(id) {
    if (E.detalle[id] === undefined || E.detalle[id] === null) {
      try { E.detalle[id] = await TP.apiFetch("/api/inmuebles/" + encodeURIComponent(id)); } catch (_) { E.detalle[id] = null; }
    }
    return E.detalle[id];
  }

  /* --- Página --- */
  function visitasFiltradas() {
    return E.localidad ? E.visitas.filter((v) => v.localidad === E.localidad) : E.visitas;
  }

  function pintarPagina() {
    const locs = [...new Set(E.visitas.map((v) => v.localidad).filter(Boolean))].sort((a, b) => a.localeCompare(b, "es"));
    raiz.innerHTML = `
      <h1 id="campo-titulo" class="text-2xl font-bold"></h1>
      <p class="text-on-surface-variant mt-1">Siga este orden: las primeras tarjetas son las más urgentes del plan.</p>
      <label class="block mt-4 font-semibold" for="campo-loc">Localidad</label>
      <select id="campo-loc" class="w-full mt-1 bg-surface-container-lowest border border-outline rounded-lg px-3" style="min-height:48px;font-size:16px">
        <option value="">Todas las localidades</option>
        ${locs.map((l) => `<option value="${esc(l)}" ${l === E.localidad ? "selected" : ""}>${esc(l)}</option>`).join("")}
      </select>
      <section id="campo-extras" class="mt-6" aria-labelledby="campo-h-extras"></section>
      <section id="campo-lista" class="mt-6 space-y-4" aria-label="Visitas del plan"></section>`;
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
    document.getElementById("campo-titulo").textContent = `Agenda de visitas · ${TP.numEntero(v.length)} visitas en el orden del plan`;
    const cont = document.getElementById("campo-lista");
    if (!v.length) {
      pintarVacio(cont, "No hay visitas pendientes en esta localidad.");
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

  // Tarjeta de visita; los campos que faltan se completan con el detalle cuando llega
  function tarjeta(base, numero, lista) {
    const id = base.id_inmueble;
    const d = E.detalle[id];
    const i = Object.assign({}, base, d || {});
    const hecha = E.hechas.has(id);
    const hayCoord = i.lat != null && i.lon != null;
    const motivo = i.medida ? TP.descripcionHumanaMedida(i) : "Visita agregada desde el mapa";
    const dir = d && d.atributos && d.atributos.direccion_aprox ? d.atributos.direccion_aprox : d === null ? "Dirección no disponible" : "Cargando dirección…";
    const enlaceMapa = hayCoord
      ? `<a class="campo-btn" target="_blank" rel="noopener" href="https://www.openstreetmap.org/?mlat=${encodeURIComponent(i.lat)}&mlon=${encodeURIComponent(i.lon)}#map=18/${encodeURIComponent(i.lat)}/${encodeURIComponent(i.lon)}"><span class="material-symbols-outlined" aria-hidden="true">directions</span>Cómo llegar</a>`
      : `<span class="campo-btn" aria-disabled="true" style="opacity:.5">Cómo llegar</span>`;
    return `<article class="campo-tarjeta tarjeta p-4 ${hecha ? "visitada" : ""}" data-id="${esc(id)}">
      <div class="flex items-start gap-3">
        <span class="campo-num" aria-label="Visita ${esc(numero)}">${esc(numero)}</span>
        <div class="min-w-0 flex-1">
          <h3 class="text-lg font-bold break-words" data-campo="titulo">${i.barrio ? esc(i.barrio) + " · " + esc(i.localidad || "") : "Inmueble " + esc(id)}</h3>
          <p class="text-on-surface-variant break-words" data-campo="dir">${esc(dir)}</p>
        </div>
        <div data-campo="nivel">${i.nivel ? TP.chipNivel(i.nivel) : ""}</div>
      </div>
      <p class="mt-3 bg-surface-container-low rounded-lg px-3 py-2 break-words" data-campo="motivo"><span class="material-symbols-outlined" style="font-size:20px" aria-hidden="true">visibility</span> ${esc(motivo)}</p>
      <div class="mt-3 grid gap-2">
        ${enlaceMapa}
        <button type="button" class="campo-btn primario" data-accion="ficha" aria-expanded="false">Ver ficha</button>
        <button type="button" class="campo-btn ${hecha ? "hecho" : ""}" data-accion="hecha" aria-pressed="${hecha}">${hecha ? "✓ Visitada (simulado) · deshacer" : "Marcar como visitada (simulado)"}</button>
      </div>
      <div data-campo="ficha" class="mt-3" hidden></div>
    </article>`;
  }

  function enlazar(cont) {
    cont.querySelectorAll("article[data-id]").forEach((art) => {
      const id = art.dataset.id;
      art.querySelector('[data-accion="ficha"]').addEventListener("click", (ev) => alternarFicha(art, id, ev.currentTarget));
      art.querySelector('[data-accion="hecha"]').addEventListener("click", () => alternarHecha(id));
    });
  }

  // Refresca solo los textos que dependen del detalle (sin cerrar fichas abiertas)
  function actualizarTarjeta(id) {
    const d = E.detalle[id];
    let redibujarExtras = false;
    document.querySelectorAll(`article[data-id="${CSS.escape(id)}"]`).forEach((art) => {
      const dir = art.querySelector('[data-campo="dir"]');
      if (dir) dir.textContent = d && d.atributos && d.atributos.direccion_aprox ? d.atributos.direccion_aprox : "Dirección no disponible";
      if (d && E.extras.includes(id) && art.closest("#campo-extras")) {
        // Con el detalle ya hay título, nivel y coordenadas: se redibujan las extras
        redibujarExtras = true;
      }
    });
    if (redibujarExtras) pintarExtras();
  }

  async function alternarFicha(art, id, boton) {
    const caja = art.querySelector('[data-campo="ficha"]');
    if (!caja.hidden) { caja.hidden = true; boton.setAttribute("aria-expanded", "false"); boton.textContent = "Ver ficha"; return; }
    caja.hidden = false;
    boton.setAttribute("aria-expanded", "true");
    boton.textContent = "Ocultar ficha";
    pintarCarga(caja, "Cargando ficha…");
    const d = await detalleDe(id);
    if (!d) {
      caja.innerHTML = `<p class="text-on-surface-variant">No se pudo cargar la ficha de este inmueble.</p>`;
      return;
    }
    const razones = (d.razones || []).slice(0, 3);
    const hogares = d.hogares || [];
    const suma = (k) => hogares.reduce((s, h) => s + Number(h[k] || 0), 0);
    const personas = d.personas != null ? d.personas : suma("num_personas");
    const chips = [
      ["child_care", "menores de 5 años", d.menores_5 != null ? d.menores_5 : suma("menores_5")],
      ["elderly", "adultos mayores", d.adultos_mayores != null ? d.adultos_mayores : suma("adultos_mayores")],
      ["accessible", "con discapacidad", d.discapacidad != null ? d.discapacidad : suma("personas_discapacidad")],
    ].map(([ic, tx, n]) => `<li class="flex items-center gap-2"><span class="material-symbols-outlined" aria-hidden="true">${ic}</span><span><strong>${TP.numEntero(n)}</strong> ${tx}</span></li>`).join("");
    caja.innerHTML = `<div class="border-t border-outline-variant pt-3 space-y-3">
      <div><p class="font-semibold mb-1">Por qué está en la agenda</p>
        ${razones.length ? `<ul class="list-disc pl-5 space-y-1">${razones.map((r) => `<li>${esc(r.frase)}</li>`).join("")}</ul>` : `<p class="text-on-surface-variant">Sin razones registradas.</p>`}
        ${d.banderas && d.banderas.incierto ? `<p class="text-on-surface-variant mt-1">Dato no reportado: se asumió el peor caso.</p>` : ""}
      </div>
      <div><p class="font-semibold mb-1">Quiénes viven aquí</p>
        <p>${TP.numEntero(hogares.length || (d.atributos && d.atributos.num_hogares) || 0)} ${(hogares.length || 1) === 1 ? "hogar" : "hogares"} · ${TP.numEntero(personas)} personas</p>
        <ul class="list-none p-0 mt-1 space-y-1">${chips}</ul>
      </div></div>`;
  }

  function alternarHecha(id) {
    if (E.hechas.has(id)) E.hechas.delete(id); else E.hechas.add(id);
    guardarLista(CLAVE_HECHAS, [...E.hechas]);
    // Redibuja las tarjetas conservando el orden actual
    pintarExtras();
    pintarLista();
  }

  iniciar();
})();
