/* S0 · ¿Qué va a hacer hoy? Elige el perfil de tarea y lleva a su pantalla de entrada. */
(async function () {
  "use strict";

  TP.asegurarSesionInicial(false);
  await TP.requiereSesion(); // sin sesión válida va a /ingresar.html
  if (TP.obtenerRol() !== "funcionario") {
    // Quien venga en vista pública puede volver a funcionario eligiendo una tarea
    TP.establecerRol("funcionario");
  }
  TP.renderBarraSuperior("inicio");

  const E = TP.escapar;
  const grid = document.getElementById("ini-grid");

  const TAREAS = [
    { perfil: "planear", rol: "Analista de riesgo (P1)", icono: "map", fondo: "#DBE1FF", color: "#002E87", titulo: "Planear la prevención", desc: "Zonas, medida y orden de atención.", href: "/index.html" },
    { perfil: "datos", rol: "Gestor de datos (P2)", icono: "upload_file", fondo: "#FFF7ED", color: "#B45309", titulo: "Cargar y revisar datos", desc: "Subir archivos, revisar errores y aprobar el lote.", href: "/calidad.html" },
    { perfil: "decidir", rol: "Tomador de decisiones (P3)", icono: "insights", fondo: "#FEF3C7", color: "#92400E", titulo: "Resumen para decidir", desc: "Personas en riesgo y efecto del plan.", href: "/resumen.html" },
    { perfil: "campo", rol: "Equipo de campo (P4)", icono: "directions_walk", fondo: "#DCFCE7", color: "#14532D", titulo: "Salir a campo", desc: "Agenda de visitas en el orden del plan.", href: "/campo.html" },
  ];

  function pintar(pend) {
    grid.innerHTML = TAREAS.map(
      (t) => `<button type="button" class="ini-card" data-perfil="${t.perfil}" data-href="${t.href}">
        <span class="ini-card-top">
          <span class="ini-icono" style="background:${t.fondo};color:${t.color}"><span class="material-symbols-outlined" aria-hidden="true">${t.icono}</span></span>
          <span>
            <span class="ini-rol" style="color:${t.color}">${E(t.rol)}</span>
            <h2>${E(t.titulo)}</h2>
            <p>${E(t.desc)}</p>
          </span>
        </span>
        <span class="ini-card-pie">
          <span class="ini-pend" id="pend-${t.perfil}" aria-live="polite">${E(pend[t.perfil] || "Cargando pendientes…")}</span>
          <span class="material-symbols-outlined" aria-hidden="true">arrow_forward</span>
        </span>
      </button>`
    ).join("");
    grid.querySelectorAll(".ini-card").forEach((b) => {
      b.addEventListener("click", () => {
        TP.establecerPerfil(b.dataset.perfil);
        location.href = b.dataset.href;
      });
    });
  }

  function fijar(perfil, texto) {
    const el = document.getElementById("pend-" + perfil);
    if (el) el.textContent = texto;
  }

  const rango = (a, b) => (a === b ? TP.numEntero(a) : `${TP.numEntero(a)}–${TP.numEntero(b)}`);

  async function cargarPendientes() {
    // Lote activo: el último aprobado o, si no hay, el más reciente
    const pLote = TP.apiFetch("/api/lotes")
      .then((l) => {
        const lista = (l && l.lotes) || [];
        const ap = lista.filter((x) => x.estado === "aprobado").pop();
        return (ap || lista[lista.length - 1] || {}).id || "sample";
      })
      .catch(() => "sample");

    const pDatos = pLote
      .then((id) => TP.apiFetch("/api/lotes/" + encodeURIComponent(id) + "/calidad"))
      .then((d) => {
        const n = d && d.totales ? d.totales.registros_en_cuarentena : null;
        if (n == null) return fijar("datos", "[dato de la API]");
        fijar("datos", n > 0 ? `${TP.numEntero(n)} ${n === 1 ? "registro por revisar" : "registros por revisar"}` : "Todo revisado");
      })
      .catch(() => fijar("datos", "Sin conexión con los datos"));

    const pInd = TP.apiFetch("/api/indicadores")
      .then((ind) => {
        const m = ind.meta || {};
        const c = m.efecto_completo || {};
        const h = m.efecto_mitad || {};
        fijar("planear", `Meta: ${rango(h.criticos_que_bajan, c.criticos_que_bajan)} críticos bajan de nivel`);
        fijar("decidir", `Meta: ${rango(h.personas_que_salen, c.personas_que_salen)} personas salen de crítico`);
      })
      .catch(() => {
        fijar("planear", "Meta no disponible");
        fijar("decidir", "Meta no disponible");
      });

    // Visitas: inmuebles con medida «vigilar y controlar ocupación» (igual que campo.js)
    const pCampo = TP.apiFetch("/api/inmuebles?medida=vigilar_controlar_ocupacion")
      .then((r) => {
        const lista = Array.isArray(r) ? r : (r && r.inmuebles) || [];
        fijar("campo", `${TP.numEntero(lista.length)} ${lista.length === 1 ? "visita pendiente" : "visitas pendientes"}`);
      })
      .catch((e) => fijar("campo", e && e.soloLocal ? "Agenda solo en el equipo local" : "Agenda no disponible"));

    await Promise.all([pDatos, pInd, pCampo]);
  }

  pintar({});
  cargarPendientes();
})();
