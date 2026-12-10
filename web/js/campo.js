/* M1 · Agenda de visitas en campo (celular, funcionario).
 * Visitas = grupos «vigilar y controlar ocupación» del plan, en el orden del plan.
 * Nota de visita: Grabar → Revisar transcripción → Editar → Guardar visita. QVAC transcribe en el
 * equipo del servidor; la persona corrige y confirma. La nota se guarda en el servidor local y
 * queda pendiente de revisión técnica: no cambia el puntaje.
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

  const E = {
    visitas: [], extras: [], detalle: {}, dirs: {}, localidad: "", filtro: "todas", hechas: new Set(), guardadaA: null,
    notas: {},      // notas guardadas en el servidor, por inmueble
    dictado: null,  // { disponible, motivo } del motor de voz local
    nota: null,     // nota en curso (una a la vez): { id, paso, texto, borrador, origen, info, error, aviso }
  };
  const NOTA_MAX = 2000;
  const GRABACION_MAX_S = 120;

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
    if (!E.guardadaA) { cargarDetalles(); cargarNotas(); }
    else E.dictado = { disponible: false, motivo: "No hay conexión con el servidor local." };
  }

  // Notas ya guardadas y si este equipo puede transcribir. Si falla, la agenda sigue y la nota se escribe a mano.
  async function cargarNotas() {
    const [notas, dictado] = await Promise.all([
      TP.apiFetch("/api/visitas").catch(() => null),
      TP.apiFetch("/api/visitas/dictado").catch(() => null),
    ]);
    E.dictado = dictado || { disponible: false, motivo: "No se pudo consultar el motor de voz local." };
    E.notas = {};
    ((notas && notas.notas) || []).forEach((n) => { (E.notas[n.id_inmueble] = E.notas[n.id_inmueble] || []).push(n); });
    document.querySelectorAll("article[data-id]").forEach((art) => pintarNotas(art, art.dataset.id));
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
      <div class="mt-2"><button type="button" class="campo-btn" data-accion="nota" aria-expanded="false"><span class="material-symbols-outlined" aria-hidden="true">mic</span>Dictar nota de visita</button></div>
      <div data-campo="nota"></div>
      <div class="mt-2"><button type="button" class="campo-btn ${hecha ? "hecho" : ""}" data-accion="hecha" aria-pressed="${hecha}">${hecha ? "✓ Visitada · deshacer" : "Marcar visitada"}</button></div>
      <p data-campo="msg" class="mt-2 text-on-surface-variant" role="status" hidden></p>
      <div data-campo="notas"></div>
    </article>`;
  }

  function enlazar(cont) {
    cont.querySelectorAll("article[data-id]").forEach((art) => {
      const id = art.dataset.id;
      art.querySelector('[data-accion="ficha"]').addEventListener("click", (ev) => abrirFicha(art, id, ev.currentTarget));
      art.querySelector('[data-accion="hecha"]').addEventListener("click", () => alternarHecha(id));
      art.querySelector('[data-accion="nota"]').addEventListener("click", () => abrirNota(id));
      pintarNotas(art, id);
      if (E.nota && E.nota.id === id) pintarPanelNota(); // la lista se redibujó: la nota en curso sigue abierta
    });
  }

  /* --- Nota de visita: Grabar → Revisar transcripción → Editar → Guardar visita --- */
  const artDe = (id) => document.querySelector(`article[data-id="${CSS.escape(id)}"]`);
  const num1 = (x) => Number(x).toLocaleString("es-CO", { maximumFractionDigits: 1 });
  function fechaLarga(iso) {
    const d = new Date(iso);
    return isNaN(d) ? "" : d.toLocaleString("es-CO", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
  }
  function reloj(s) { return Math.floor(s / 60) + ":" + String(Math.floor(s % 60)).padStart(2, "0"); }
  function textoLote(n) { return "lote " + n.id_lote + (n.version_lote != null ? " v" + n.version_lote : ""); }
  function motivoSinDictado() {
    const mic = window.TPDictado ? TPDictado.motivoSinMicrofono() : "Este navegador no permite grabar audio.";
    if (mic) return mic;
    if (!E.dictado) return null; // aún no se sabe: se intenta y el servidor responde si no puede
    return E.dictado.disponible ? null : (E.dictado.motivo || "El motor de voz local no está disponible.");
  }

  function pintarNotas(art, id) {
    const cont = art.querySelector('[data-campo="notas"]');
    const notas = E.notas[id] || [];
    if (!cont) return;
    if (!notas.length) { cont.innerHTML = ""; return; }
    const abierta = cont.querySelector("details") ? cont.querySelector("details").open : false;
    const comoSeHizo = (n) => n.origen === "dictado_qvac" ? (n.transcripcion_editada ? "Dictada con QVAC y corregida" : "Dictada con QVAC") : "Escrita a mano";
    cont.innerHTML = `<details class="nota-guardadas" ${abierta || (E.nota && E.nota.id === id && E.nota.paso === "guardada") ? "open" : ""}>
      <summary><span class="material-symbols-outlined" aria-hidden="true">sticky_note_2</span>Notas guardadas (${TP.numEntero(notas.length)})</summary>
      <ul>${notas.map((n) => `<li><p class="txt">${esc(n.texto)}</p>
        <p class="meta">${esc(fechaLarga(n.fecha))} · ${esc(n.nombre_funcionario || n.funcionario)} · ${esc(comoSeHizo(n))} · ${esc(textoLote(n))} · Pendiente de revisión técnica</p></li>`).join("")}</ul>
    </details>`;
  }

  function abrirNota(id) {
    if (E.nota && E.nota.id === id && E.nota.paso !== "guardada") { cerrarNota(); return; }
    if (E.nota && E.nota.id !== id && !cerrarNota()) return;
    const motivo = motivoSinDictado();
    // Sin micrófono o sin motor: se pasa directo a escribir (la entrada manual siempre queda)
    E.nota = motivo
      ? { id, paso: "revisar", texto: "", borrador: "", origen: "manual", aviso: "Dictado no disponible: " + motivo + " Escriba la nota; se guarda igual." }
      : { id, paso: "inicio", texto: "", borrador: "", origen: "manual" };
    pintarPanelNota(true);
  }

  // Cierra la nota en curso. Devuelve false si la persona decide conservar lo que escribió.
  function cerrarNota() {
    const n = E.nota;
    if (!n) return true;
    const sinGuardar = n.paso === "revisar" && n.texto.trim();
    if (sinGuardar && !window.confirm("La nota no se ha guardado. ¿Descartarla?")) return false;
    if (n.grab) n.grab.cancelar();
    clearInterval(n.reloj);
    E.nota = null;
    const art = artDe(n.id);
    if (art) {
      art.querySelector('[data-campo="nota"]').innerHTML = "";
      const b = art.querySelector('[data-accion="nota"]');
      b.setAttribute("aria-expanded", "false");
      b.focus();
    }
    return true;
  }

  // Dictada: Grabar → Revisar transcripción → Editar → Guardar visita. Escrita a mano: Escribir → Guardar visita.
  function htmlPasos(n) {
    const dictando = ["inicio", "grabando", "transcribiendo"].includes(n.paso);
    const manual = !dictando && !n.borrador;
    const nombres = manual ? ["Escribir", "Guardar visita"] : ["Grabar", "Revisar transcripción", "Editar", "Guardar visita"];
    const hecho = n.paso === "guardada";
    let actual = 0;
    if (hecho || n.paso === "guardando") actual = nombres.length - 1;
    else if (!manual && n.paso === "revisar") actual = n.texto.trim() !== n.borrador.trim() ? 2 : 1;
    return `<ol class="nota-pasos" aria-label="Pasos de la nota">${nombres.map((t, k) =>
      `<li class="${k < actual || hecho ? "hecho" : ""}" ${k === actual && !hecho ? 'aria-current="step"' : ""}>${k + 1}. ${esc(t)}</li>`).join("")}</ol>`;
  }

  function htmlPanelNota(n) {
    const error = n.error ? `<p class="nota-error" role="alert">${esc(n.error)}</p>` : "";
    const aviso = n.aviso ? `<p class="campo-aviso" role="status">${esc(n.aviso)}</p>` : "";
    if (n.paso === "inicio") {
      return `${htmlPasos(n)}${error}
        <p class="nota-ayuda">Dicte lo que observó. QVAC lo convierte en texto en este equipo; el audio no se guarda ni sale a internet. Después usted revisa y corrige.</p>
        <div class="nota-acciones">
          <button type="button" class="campo-btn primario" data-nota="grabar"><span class="material-symbols-outlined" aria-hidden="true">mic</span>Grabar</button>
          <button type="button" class="campo-btn" data-nota="manual"><span class="material-symbols-outlined" aria-hidden="true">edit</span>Escribir la nota</button>
          <button type="button" class="campo-btn" data-nota="cerrar">Cancelar</button>
        </div>`;
    }
    if (n.paso === "grabando") {
      return `${htmlPasos(n)}
        <p class="nota-grabando" role="timer"><span class="nota-punto" aria-hidden="true"></span><span>Grabando <span data-nota-reloj>0:00</span> / ${reloj(GRABACION_MAX_S)}</span></p>
        <div class="nota-acciones">
          <button type="button" class="campo-btn primario" data-nota="detener"><span class="material-symbols-outlined" aria-hidden="true">stop_circle</span>Detener y transcribir</button>
          <button type="button" class="campo-btn" data-nota="cancelar-grabacion">Cancelar grabación</button>
        </div>`;
    }
    if (n.paso === "transcribiendo") {
      return `${htmlPasos(n)}
        <div class="tp-estado-carga" role="status" aria-live="polite" style="padding:12px 0"><div class="tp-spinner" aria-hidden="true"></div><p>Transcribiendo en este equipo con QVAC…</p></div>`;
    }
    if (n.paso === "guardada") {
      const g = n.guardada;
      return `${htmlPasos(n)}
        <p class="nota-sello" role="status"><span class="material-symbols-outlined" aria-hidden="true">check_circle</span><span>Nota guardada en el servidor local · ${esc(fechaLarga(g.fecha))} · ${esc(textoLote(g))} · ${esc(g.nombre_funcionario || g.funcionario)}. Queda pendiente de revisión técnica: no cambia el puntaje ni la medida.</span></p>
        <div class="nota-acciones">
          <button type="button" class="campo-btn primario" data-nota="preguntar"><span class="material-symbols-outlined" aria-hidden="true">chat_bubble_outline</span>Preguntar por qué tiene esta prioridad</button>
          <button type="button" class="campo-btn" data-nota="listo">Listo</button>
        </div>`;
    }
    // revisar / guardando: el texto siempre es editable
    const dictada = Boolean(n.borrador);
    const guardando = n.paso === "guardando";
    const idCampo = "nota-texto-" + n.id;
    const puedeDictar = !motivoSinDictado();
    return `${htmlPasos(n)}${aviso}${error}
      ${dictada && n.info ? `<p class="nota-sello"><span class="material-symbols-outlined" aria-hidden="true">memory</span><span>Transcrito por QVAC en este equipo · ${esc(num1(n.info.duracion_audio_s))} s de audio en ${esc(num1(n.info.tiempo_s))} s. Es un borrador y puede tener errores: el texto final lo decide usted.</span></p>` : ""}
      <label class="font-semibold" for="${esc(idCampo)}">${dictada ? "Revise y corrija la transcripción" : "Nota de la visita"}</label>
      <textarea id="${esc(idCampo)}" class="nota-texto" data-nota-texto maxlength="${NOTA_MAX}" ${guardando ? "disabled" : ""} placeholder="Qué observó, qué le dijeron, qué recomienda.">${esc(n.texto)}</textarea>
      <p class="nota-ayuda"><span data-nota-conteo>${TP.numEntero(n.texto.length)}</span> de ${TP.numEntero(NOTA_MAX)} caracteres. Se guarda con su usuario, la fecha y el lote activo. No cambia el puntaje: la revisión técnica del lote decide si lleva a corregir un dato.</p>
      <div class="nota-acciones">
        <button type="button" class="campo-btn primario" data-nota="guardar" ${guardando ? "disabled" : ""}><span class="material-symbols-outlined" aria-hidden="true">save</span>${guardando ? "Guardando…" : "Guardar visita"}</button>
        ${puedeDictar ? `<button type="button" class="campo-btn" data-nota="grabar" ${guardando ? "disabled" : ""}><span class="material-symbols-outlined" aria-hidden="true">mic</span>${n.texto.trim() ? "Dictar más (se agrega al final)" : "Dictar"}</button>` : ""}
        <button type="button" class="campo-btn" data-nota="cerrar" ${guardando ? "disabled" : ""}>Descartar</button>
      </div>`;
  }

  function pintarPanelNota(enfocar) {
    const n = E.nota;
    const art = n && artDe(n.id);
    if (!art) return;
    const cont = art.querySelector('[data-campo="nota"]');
    art.querySelector('[data-accion="nota"]').setAttribute("aria-expanded", "true");
    cont.innerHTML = `<section class="nota-panel" aria-label="Nota de visita">${htmlPanelNota(n)}</section>`;
    const acciones = {
      grabar: empezarGrabacion,
      manual: () => { n.paso = "revisar"; n.error = ""; pintarPanelNota(true); },
      cerrar: cerrarNota,
      detener: detenerYTranscribir,
      "cancelar-grabacion": () => { if (n.grab) n.grab.cancelar(); clearInterval(n.reloj); n.grab = null; n.paso = n.texto.trim() ? "revisar" : "inicio"; pintarPanelNota(true); },
      guardar: guardarNota,
      preguntar: preguntarPrioridad,
      listo: () => { E.nota = null; cont.innerHTML = ""; const b = art.querySelector('[data-accion="nota"]'); b.setAttribute("aria-expanded", "false"); b.focus(); },
    };
    cont.querySelectorAll("[data-nota]").forEach((b) => b.addEventListener("click", () => acciones[b.dataset.nota]()));
    const campo = cont.querySelector("[data-nota-texto]");
    if (campo) {
      campo.addEventListener("input", () => {
        n.texto = campo.value;
        cont.querySelector("[data-nota-conteo]").textContent = TP.numEntero(n.texto.length);
        const pasos = cont.querySelector(".nota-pasos"); // «Revisar» pasa a «Editar» al cambiar el texto
        if (pasos) pasos.outerHTML = htmlPasos(n);
      });
    }
    if (enfocar) {
      const foco = campo || cont.querySelector(".campo-btn.primario");
      if (foco) foco.focus({ preventScroll: true });
      cont.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  }

  async function empezarGrabacion() {
    const n = E.nota;
    n.error = "";
    try {
      n.grab = await TPDictado.iniciar();
    } catch (err) {
      // Sin micrófono: la nota se escribe a mano
      n.paso = "revisar";
      n.aviso = (err && err.message ? err.message : "No se pudo abrir el micrófono.") + " Escriba la nota; se guarda igual.";
      pintarPanelNota(true);
      return;
    }
    if (E.nota !== n) { n.grab.cancelar(); return; } // la persona cerró la nota mientras el navegador pedía permiso
    n.paso = "grabando";
    n.t0 = Date.now();
    pintarPanelNota(true);
    n.reloj = setInterval(() => {
      const s = (Date.now() - n.t0) / 1000;
      const el = document.querySelector("[data-nota-reloj]");
      if (el) el.textContent = reloj(s);
      if (s >= GRABACION_MAX_S) detenerYTranscribir();
    }, 250);
  }

  async function detenerYTranscribir() {
    const n = E.nota;
    if (!n || n.paso !== "grabando") return;
    clearInterval(n.reloj);
    n.paso = "transcribiendo";
    pintarPanelNota();
    const ctrl = new AbortController();
    const limite = setTimeout(() => ctrl.abort(), 60000);
    try {
      const audio = await n.grab.detener();
      n.grab = null;
      const cuerpo = new FormData();
      cuerpo.append("audio", audio, "nota.wav");
      const r = await TP.apiFetch("/api/visitas/transcribir", { method: "POST", body: cuerpo, signal: ctrl.signal });
      if (E.nota !== n) return;
      const previo = n.texto.trim();
      n.texto = (previo ? previo + " " : "") + r.borrador;
      n.borrador = n.texto; // lo que propuso QVAC (más lo ya escrito): sirve para saber si la persona corrigió
      n.origen = "dictado_qvac";
      n.info = r;
      n.error = "";
    } catch (err) {
      if (E.nota !== n) return;
      n.grab = null;
      n.error = (err && err.name === "AbortError" ? "La transcripción tardó demasiado." : raizMsg(err)) + " Puede dictar de nuevo o escribir la nota.";
    } finally {
      clearTimeout(limite);
    }
    n.paso = "revisar";
    pintarPanelNota(true);
  }

  async function guardarNota() {
    const n = E.nota;
    const texto = n.texto.trim();
    if (texto.length < 3) { n.error = "Escriba la nota antes de guardar."; pintarPanelNota(true); return; }
    n.paso = "guardando";
    n.error = "";
    pintarPanelNota();
    try {
      const g = await TP.apiFetch("/api/visitas", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id_inmueble: n.id, texto, origen: n.origen, borrador: n.origen === "dictado_qvac" ? n.borrador : null }),
      });
      (E.notas[n.id] = E.notas[n.id] || []).unshift(g);
      n.guardada = g;
      n.paso = "guardada";
    } catch (err) {
      n.paso = "revisar"; // el texto sigue en pantalla: no se pierde lo escrito
      n.error = "No se pudo guardar: " + raizMsg(err) + " Su texto sigue aquí; intente de nuevo.";
    }
    pintarPanelNota(true);
    const art = artDe(n.id);
    if (art) pintarNotas(art, n.id);
  }

  // Segundo uso de QVAC en la visita: explicar la prioridad del inmueble, con los datos que la respaldan a la vista
  function preguntarPrioridad() {
    const n = E.nota;
    if (!n || !window.AsistenteIA) return;
    window.AsistenteIA.preguntar("¿Por qué " + n.id + " tiene ese puntaje?");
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
