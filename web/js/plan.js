/* P3 Plan de prevención — Territorio Previene. Todas las cifras salen de la API. */
(async function () {
  "use strict";

  TP.asegurarSesionInicial(false);
  await TP.requiereSesion(); // sin sesión válida va a /ingresar.html
  if (TP.obtenerRol() !== "funcionario") {
    location.replace("/publico.html");
    return;
  }
  // Síncrono, antes de cualquier await
  TP.renderBarraSuperior("plan", { incluirPreguntar: true });

  const E = TP.escapar;
  const raiz = document.getElementById("contenido");
  const ORDEN_MEDIDAS = ["mitigar", "reubicar", "vigilar_controlar_ocupacion", "comunicar"];

  const estado = {
    ind: null,
    plan: [],
    esc: {}, // detalle por escenario (/api/plan/escenarios): desglose vulnerable y niveles después del plan
    porMedida: {},
    nombres: {},
    efecto: "completo",
    filtro: { zona: "", tipo: "", medida: "" },
    abiertas: new Set(),
  };

  /* --- Estados --- */
  function pintarCarga(el, txt) {
    el.innerHTML = `<div class="tp-estado-carga" role="status" aria-live="polite"><div class="tp-spinner" aria-hidden="true"></div><p>${E(txt || "Cargando…")}</p></div>`;
  }

  function pintarVacio(el, txt, botonHtml) {
    el.innerHTML = `<div class="tp-estado-vacio"><span class="material-symbols-outlined" aria-hidden="true">inbox</span><p>${E(txt)}</p>${botonHtml || ""}</div>`;
  }

  function pintarError(el, err) {
    const msg = TP.mensajeError ? TP.mensajeError(err) : "Algo falló al cargar los datos. Intente de nuevo.";
    const sinPermiso = err && (err.status === 401 || err.status === 403);
    const tecnico = err && err.status === 404 ? `<details><summary>Detalle técnico</summary><p>Para generar resultados: <code>make datos modelo plan</code>.</p></details>` : "";
    el.innerHTML = `<div class="tp-estado-vacio"><span class="material-symbols-outlined" aria-hidden="true">${sinPermiso ? "lock" : "error"}</span><p role="alert">${E(msg)}</p>${sinPermiso ? `<a class="btn-primario" href="/publico.html">Ver cómo está mi barrio</a>` : `<button type="button" class="btn-primario" id="btn-reintentar">Reintentar</button>`}${tecnico}</div>`;
    const b = document.getElementById("btn-reintentar");
    if (b) b.addEventListener("click", iniciar);
  }

  /* --- Utilidades --- */
  const num = TP.numEntero;
  const nombreMedida = (m) => {
    const i = TP.INFO_MEDIDA[m];
    return i ? i.etiquetaLarga || i.etiqueta : m;
  };
  const nombreAmenaza = (t) => TP.nombreAmenaza(t);

  function indexarZonas(geo) {
    const nombres = {};
    ((geo && geo.features) || []).forEach((f) => {
      const p = f.properties || {};
      if (p.elemento !== "cauce" && p.id_zona) nombres[p.id_zona] = p.nombre_zona || "";
    });
    return nombres;
  }

  // El número va dentro del tramo solo si cabe completo; si el tramo es corto, el número se lee en la leyenda de abajo
  function segmentosBarra(items) {
    const total = items.reduce((a, s) => a + s.n, 0) || 1;
    return items
      .filter((s) => s.n > 0)
      .map((s) => {
        const txt = num(s.n);
        const cabe = (s.n / total) * 100 >= 6 + 2.4 * txt.length;
        return `<div style="flex:${s.n} 1 0;background:${s.color};color:${s.texto}" title="${E(s.titulo)}: ${txt}">${cabe ? txt : ""}</div>`;
      })
      .join("");
  }

  function leyendaBarra(items) {
    return items
      .map((s) => `<span class="pl-ley-item"><span style="color:${s.color}" aria-hidden="true">${s.simbolo}</span> ${E(s.titulo)}: <b class="num">${num(s.n)}</b></span>`)
      .join("");
  }

  /* --- Meta y barras antes/después --- */
  function htmlMeta() {
    // Encabezado, barras y desglose salen del MISMO escenario elegido (Mitad o Completo)
    const mitad = estado.efecto === "mitad";
    const meta = estado.ind.meta || {};
    const mc = Object.assign({}, meta.efecto_completo, estado.esc.efecto_completo);
    const mm = Object.assign({}, meta.efecto_mitad, estado.esc.efecto_mitad);
    const sel = mitad ? mm : mc;
    const post = sel.por_nivel_despues || null;
    const porNivel = estado.ind.por_nivel || {};
    const criticos = (porNivel.critico || {}).inmuebles;

    const niveles = ["critico", "alto", "medio", "bajo"];
    const antes = niveles.map((n) => {
      const i = TP.INFO_NIVEL[n];
      return { n: (porNivel[n] || {}).inmuebles || 0, color: i.color, texto: i.texto, titulo: i.etiqueta, simbolo: i.simbolo };
    });
    const cuentaPost = post || {};
    const despues = niveles.map((n) => {
      const i = TP.INFO_NIVEL[n];
      return { n: cuentaPost[n] || 0, color: i.color, texto: i.texto, titulo: i.etiqueta, simbolo: i.simbolo };
    });
    despues.push({ n: cuentaPost.reubicado || 0, color: TP.INFO_MEDIDA.reubicar.color, texto: "#FFFFFF", titulo: "Reubicados (salen de la zona)", simbolo: "■" });
    const totA = antes.reduce((a, s) => a + s.n, 0);
    const totD = despues.reduce((a, s) => a + s.n, 0);
    const nombreEfecto = mitad ? "a la mitad" : "completo";
    const vul = (icono, n, txt) =>
      `<li><span class="material-symbols-outlined" aria-hidden="true">${icono}</span><b class="num">${num(n)}</b> ${E(txt)}</li>`;
    const desglose = `<div class="pl-desglose">
          <h3>De las personas que salen de riesgo crítico</h3>
          <ul>
            ${vul("child_care", sel.menores_5, "menores de 5 años")}
            ${vul("elderly", sel.adultos_mayores, "adultos mayores")}
            ${vul("accessible", sel.discapacidad, "personas con discapacidad")}
          </ul>
          <p class="pl-nota-barra">Proyección del plan con efecto ${nombreEfecto}. Los subgrupos pueden solaparse: una misma persona puede contarse en más de uno.</p>
        </div>`;

    return `<section class="tarjeta pl-meta" aria-label="Meta del plan">
      <div>
        <h2>Con efecto ${nombreEfecto}, <b>${num(sel.criticos_que_bajan)}</b> de los <b>${num(criticos)}</b> inmuebles críticos bajan de nivel, y <b>${num(sel.personas_que_salen)}</b> personas salen de riesgo crítico.</h2>
        <p class="pl-reub">De ese total, <b>${num(sel.reubicados)}</b> corresponden a reubicación.</p>
        <p class="pl-rango">Rango del plan: entre <b>${num(mm.criticos_que_bajan)}–${num(mc.criticos_que_bajan)}</b> críticos que bajan y <b>${num(mm.personas_que_salen)}–${num(mc.personas_que_salen)}</b> personas que salen.</p>
        ${desglose}
        ${TP.supuestosMetaHtml ? TP.supuestosMetaHtml() : ""}
        <div class="pl-efecto no-print"><span id="lbl-efecto">Efecto:</span>
          <div class="tp-segmentado" role="group" aria-labelledby="lbl-efecto">
            <button type="button" data-efecto="completo" aria-pressed="${!mitad}" class="${!mitad ? "activo" : ""}">Completo</button>
            <button type="button" data-efecto="mitad" aria-pressed="${mitad}" class="${mitad ? "activo" : ""}">Mitad</button>
          </div>
        </div>
      </div>
      <div class="pl-barras">
        <h3>Antes <small>${num(totA)} inmuebles</small></h3>
        <div class="pl-barra" role="img" aria-label="Inmuebles por nivel antes del plan">${segmentosBarra(antes)}</div>
        <div class="pl-leyenda pl-leyenda-antes">${leyendaBarra(antes)}</div>
        ${post
          ? `<h3>Después (efecto ${nombreEfecto}) <small>${num(totD)} inmuebles</small></h3>
        <div class="pl-barra" role="img" aria-label="Inmuebles por nivel después del plan con efecto ${nombreEfecto}">${segmentosBarra(despues)}</div>
        <div class="pl-leyenda">${leyendaBarra(despues)}</div>`
          : `<h3>Después (efecto ${nombreEfecto})</h3><p class="pl-nota-barra">Distribución por nivel después del plan: pendiente. Vuelva a generar el plan (<code>make plan</code>).</p>`}
      </div>
    </section>`;
  }

  /* --- Cuatro columnas por medida --- */
  function htmlMedidas() {
    const tot = estado.porMedida;
    return `<section class="pl-medidas" aria-label="Totales por medida">${ORDEN_MEDIDAS.map((m) => {
      const t = tot[m] || { grupos: 0, inmuebles: 0, personas: 0 };
      const info = TP.INFO_MEDIDA[m];
      const nota = m === "reubicar"
        ? `<div class="pl-ultima">Última opción: solo riesgo no mitigable. ${num(t.inmuebles)} viviendas. <b>Personas que salen de la zona: ${num(t.personas)}</b> (se cuentan aparte, no son riesgo cero)</div>`
        : "";
      return `<div class="tarjeta pl-medida" style="color:${info.color}">
        <div>${TP.chipMedida(m, true)}</div>
        <div class="kpi num">${num(t.inmuebles)}</div>
        <div class="sub">inmuebles · ${num(t.personas)} personas · ${num(t.grupos)} grupos</div>
        ${nota}
        <div class="resumen">${E(info.resumen)}</div>
      </div>`;
    }).join("")}</section>`;
  }

  /* --- Filtros y tabla --- */
  function gruposFiltrados() {
    const f = estado.filtro;
    return estado.plan.filter((g) => (!f.zona || g.id_zona === f.zona) && (!f.tipo || g.tipo_amenaza === f.tipo) && (!f.medida || g.medida === f.medida));
  }

  function htmlFiltros() {
    const zonas = [...new Set(estado.plan.map((g) => g.id_zona))].sort();
    const tipos = [...new Set(estado.plan.map((g) => g.tipo_amenaza))];
    const f = estado.filtro;
    const opt = (v, txt, sel) => `<option value="${E(v)}" ${sel ? "selected" : ""}>${E(txt)}</option>`;
    return `<section class="tarjeta pl-filtros no-print" aria-label="Filtros">
      <label>Zona<select id="f-zona">${opt("", "Todas las zonas", !f.zona)}${zonas.map((z) => opt(z, z + (estado.nombres[z] ? " · " + estado.nombres[z] : ""), f.zona === z)).join("")}</select></label>
      <label>Tipo de amenaza<select id="f-tipo">${opt("", "Todas", !f.tipo)}${tipos.map((t) => opt(t, nombreAmenaza(t), f.tipo === t)).join("")}</select></label>
      <label>Medida<select id="f-medida">${opt("", "Todas", !f.medida)}${ORDEN_MEDIDAS.map((m) => opt(m, nombreMedida(m), f.medida === m)).join("")}</select></label>
      <button type="button" class="tp-btn-secundario" id="f-quitar">Quitar filtros</button>
      <span class="cuenta" id="f-cuenta" aria-live="polite"></span>
    </section>`;
  }

  function htmlFilaGrupo(g) {
    const abierta = estado.abiertas.has(g.orden);
    const nom = estado.nombres[g.id_zona] || "";
    const ids = (g.ids_inmuebles || [])
      .map((id) => `<a href="/mapa.html?inmueble=${encodeURIComponent(id)}">${E(id)}</a>`)
      .join("");
    // En la versión publicada el plan llega sin la lista de inmuebles (dato por inmueble: solo en el equipo local)
    const bloqueIds = Array.isArray(g.ids_inmuebles)
      ? `<div><b>Inmuebles del grupo (${num(g.ids_inmuebles.length)})</b></div><div class="pl-ids">${ids}</div>`
      : `<p class="pl-nota-barra">La lista de inmuebles del grupo se consulta en el equipo local de la alcaldía, con sesión de funcionario.</p>`;
    const fila = `<tr class="fila">
      <td><button type="button" class="pl-exp-btn" data-orden="${E(g.orden)}" aria-expanded="${abierta}" aria-label="${abierta ? "Ocultar" : "Ver"} detalle del grupo ${E(g.orden)}"><span class="material-symbols-outlined" aria-hidden="true">${abierta ? "expand_more" : "chevron_right"}</span></button></td>
      <td class="n"><b>${num(g.orden)}</b></td>
      <td><b>${E(g.id_zona)}</b><div style="font-size:12px"><strong class="tp-lugar">${E(nom)}</strong></div></td>
      <td>${TP.iconoAmenaza(g.tipo_amenaza, "", { texto: true, corto: true })}</td>
      <td>${TP.chipMedida(g.medida)}</td>
      <td class="n">${num(g.inmuebles)}</td>
      <td class="n">${num(g.personas)}</td>
      <td class="n">${num(g.menores_5)}</td>
      <td class="n">${num(g.adultos_mayores)}</td>
      <td class="n">${num(g.discapacidad)}</td>
      <td class="n ${g.criticos && g.criticos !== "0" ? "crit" : ""}">${num(g.criticos)}</td>
      <td class="just">${E(TP.limpiarTextoReglaSinCodigo(g.justificacion))}</td>
      <td><a class="pl-link no-print" href="/mapa.html?grupo=${encodeURIComponent(g.orden)}">Ver en el mapa</a> <a class="pl-link no-print" href="/terreno3d.html?grupo=${encodeURIComponent(g.orden)}">Ver en 3D</a></td>
    </tr>`;
    const exp = abierta
      ? `<tr class="exp"><td></td><td colspan="12">
          ${bloqueIds}
          <details><summary>Detalle técnico</summary><p>${E(g.regla)}</p></details>
        </td></tr>`
      : "";
    return fila + exp;
  }

  function pintarTabla() {
    const lista = gruposFiltrados();
    const cuerpo = document.getElementById("pl-cuerpo");
    document.getElementById("f-cuenta").textContent = `${num(lista.length)} de ${num(estado.plan.length)} grupos`;
    if (!lista.length) {
      cuerpo.innerHTML = `<tr><td colspan="13"><div class="tp-estado-vacio"><p>Ningún grupo cumple estos filtros.</p><button type="button" class="tp-btn-secundario" id="f-quitar-vacio">Quitar filtros</button></div></td></tr>`;
      document.getElementById("f-quitar-vacio").addEventListener("click", quitarFiltros);
      return;
    }
    cuerpo.innerHTML = lista.map(htmlFilaGrupo).join("");
  }

  function htmlTabla() {
    return `<section class="tarjeta" aria-label="Orden de intervención">
      <div style="padding:14px 18px;display:flex;justify-content:space-between;align-items:baseline;gap:10px;flex-wrap:wrap">
        <h2 style="margin:0;font-size:20px;font-weight:600">Orden de intervención</h2>
        <span class="texto-2 no-print" style="font-size:13px">Abra una fila para ver los inmuebles y el detalle técnico</span>
      </div>
      <div class="pl-tabla-wrap">
        <table class="pl-tabla">
          <thead><tr>
            <th scope="col"><span class="sr-only" style="position:absolute;left:-9999px">Detalle</span></th>
            <th scope="col" class="n">Prioridad</th><th scope="col">Zona</th><th scope="col">Amenaza</th><th scope="col">Medida</th>
            <th scope="col" class="n">Inmuebles</th><th scope="col" class="n">Personas</th>
            <th scope="col" class="n"><span class="material-symbols-outlined" style="font-size:16px" aria-hidden="true">child_care</span> Menores de 5</th>
            <th scope="col" class="n"><span class="material-symbols-outlined" style="font-size:16px" aria-hidden="true">elderly</span> Adultos mayores</th>
            <th scope="col" class="n"><span class="material-symbols-outlined" style="font-size:16px" aria-hidden="true">accessible</span> Discapacidad</th>
            <th scope="col" class="n">Críticos</th><th scope="col">Justificación</th><th scope="col"><span class="sr-only" style="position:absolute;left:-9999px">Mapa</span></th>
          </tr></thead>
          <tbody id="pl-cuerpo"></tbody>
        </table>
      </div>
    </section>`;
  }

  /* --- Exportar --- */
  function exportarCsv() {
    const enc = ["Orden", "Zona", "Nombre de la zona", "Amenaza", "Medida", "Inmuebles", "Personas", "Menores de 5", "Adultos mayores", "Discapacidad", "Críticos", "Justificación", "Inmuebles del grupo"];
    const cel = (v) => '"' + String(v == null ? "" : v).replace(/"/g, '""') + '"';
    const filas = gruposFiltrados().map((g) =>
      [g.orden, g.id_zona, estado.nombres[g.id_zona] || "", nombreAmenaza(g.tipo_amenaza), nombreMedida(g.medida), g.inmuebles, g.personas, g.menores_5, g.adultos_mayores, g.discapacidad, g.criticos, TP.limpiarTextoReglaSinCodigo(g.justificacion), (g.ids_inmuebles || []).join(" ")]
        .map(cel)
        .join(";")
    );
    const texto = "﻿" + [enc.map(cel).join(";")].concat(filas).join("\r\n");
    const url = URL.createObjectURL(new Blob([texto], { type: "text/csv;charset=utf-8" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = "plan_de_prevencion.csv";
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function quitarFiltros() {
    estado.filtro = { zona: "", tipo: "", medida: "" };
    ["f-zona", "f-tipo", "f-medida"].forEach((id) => {
      document.getElementById(id).value = "";
    });
    const st = document.getElementById("f-tipo");
    if (st._tpSync) st._tpSync();
    pintarTabla();
  }

  /* --- Montaje --- */
  function pintarMetaYMedidas() {
    document.getElementById("pl-meta").innerHTML = htmlMeta();
    document.querySelectorAll("[data-efecto]").forEach((b) =>
      b.addEventListener("click", () => {
        estado.efecto = b.dataset.efecto;
        pintarMetaYMedidas();
      })
    );
  }

  function montar() {
    raiz.innerHTML = `<div class="pl-titulo">
        <h1>Plan de prevención por zona y grupo</h1>
        <div class="pl-acciones no-print">
          <a class="tp-btn-secundario" href="/simulador.html"><span class="material-symbols-outlined" aria-hidden="true">savings</span>Simular inversión</a>
          <button type="button" class="tp-btn-secundario" id="btn-csv"><span class="material-symbols-outlined" aria-hidden="true">download</span>Exportar CSV</button>
          <button type="button" class="tp-btn-secundario" id="btn-imprimir"><span class="material-symbols-outlined" aria-hidden="true">print</span>Imprimir</button>
        </div>
      </div>
      <div id="pl-meta"></div>
      ${htmlMedidas()}
      ${htmlFiltros()}
      ${htmlTabla()}`;
    pintarMetaYMedidas();
    pintarTabla();
    TP.chipsAmenazaDesdeSelect(document.getElementById("f-tipo"), "Tipo de amenaza");

    document.getElementById("btn-csv").addEventListener("click", exportarCsv);
    document.getElementById("btn-imprimir").addEventListener("click", () => window.print());
    document.getElementById("f-zona").addEventListener("change", (e) => { estado.filtro.zona = e.target.value; pintarTabla(); });
    document.getElementById("f-tipo").addEventListener("change", (e) => { estado.filtro.tipo = e.target.value; pintarTabla(); });
    document.getElementById("f-medida").addEventListener("change", (e) => { estado.filtro.medida = e.target.value; pintarTabla(); });
    document.getElementById("f-quitar").addEventListener("click", quitarFiltros);
    document.getElementById("pl-cuerpo").addEventListener("click", (ev) => {
      const b = ev.target.closest(".pl-exp-btn");
      if (!b) return;
      const o = Number(b.dataset.orden);
      if (estado.abiertas.has(o)) estado.abiertas.delete(o);
      else estado.abiertas.add(o);
      pintarTabla();
    });
  }

  async function iniciar() {
    pintarCarga(raiz, "Cargando plan…");
    let ind, plan, esc;
    try {
      [ind, plan, esc] = await Promise.all([
        TP.apiFetch("/api/indicadores"),
        TP.apiFetch("/api/plan"),
        TP.apiFetch("/api/plan/escenarios").catch(() => ({})), // sin detalle: la meta sigue saliendo de indicadores
      ]);
    } catch (err) {
      pintarError(raiz, err);
      return;
    }
    if (!Array.isArray(plan) || !plan.length) {
      pintarVacio(raiz, TP.mensajeError ? TP.mensajeError({ status: 404 }) : "Todavía no hay resultados calculados. Pida al equipo de datos que apruebe un lote.", "");
      return;
    }
    const geo = await TP.apiFetch("/api/zonas").catch(() => null);
    estado.ind = ind;
    estado.plan = plan.sort((a, b) => a.orden - b.orden);
    estado.esc = esc && typeof esc === "object" ? esc : {};
    estado.porMedida = await TP.totalesPorMedida(estado.plan).catch(() => ({}));
    estado.nombres = indexarZonas(geo);
    const zq = new URLSearchParams(location.search).get("zona");
    if (zq && estado.plan.some((g) => g.id_zona === zq)) estado.filtro.zona = zq;
    montar();
  }

  iniciar();
})();
