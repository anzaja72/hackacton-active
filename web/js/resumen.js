/* D1 · Resumen para decidir (P3). Solo agregados: sin ids de inmuebles ni de hogares. */
(async function () {
  "use strict";

  TP.asegurarSesionInicial(false);
  await TP.requiereSesion(); // sin sesión válida va a /ingresar.html
  if (TP.obtenerRol() !== "funcionario") {
    location.replace("/publico.html");
    return;
  }
  TP.renderBarraSuperior("resumen");

  const E = TP.escapar;
  const raiz = document.getElementById("contenido");

  function pintarError(err) {
    const sinPermiso = err && (err.status === 401 || err.status === 403);
    raiz.innerHTML = `<div class="tp-estado-vacio" role="alert"><span class="material-symbols-outlined" aria-hidden="true">${sinPermiso ? "lock" : "error"}</span><p>${E(TP.mensajeError(err))}</p>${
      sinPermiso
        ? `<a class="btn-primario" href="/publico.html" style="display:inline-flex;align-items:center;text-decoration:none">Ver cómo está mi barrio</a>`
        : `<button type="button" class="btn-primario" id="res-reintentar">Reintentar</button>`
    }</div>`;
    const b = document.getElementById("res-reintentar");
    if (b) b.addEventListener("click", iniciar);
  }

  function unir(lista) {
    if (lista.length <= 1) return lista.join("");
    return lista.slice(0, -1).join(", ") + " y " + lista[lista.length - 1];
  }

  const rango = (a, b) => (a === b ? TP.numEntero(a) : `${TP.numEntero(a)}–${TP.numEntero(b)}`);
  const pct = (parte, todo) => (todo > 0 ? Math.max(0, Math.min(100, (Number(parte) / Number(todo)) * 100)) : 0);

  // Misma lógica del titular del tablero, pero con los críticos por grupo del plan (sin listar inmuebles)
  function htmlPrioridad(plan, crit, criticosPorZona) {
    const ids = [];
    const tipos = [];
    plan.forEach((g) => {
      if (ids.length < 3 && !ids.includes(g.id_zona)) {
        ids.push(g.id_zona);
        if (!tipos.includes(g.tipo_amenaza)) tipos.push(g.tipo_amenaza);
      }
    });
    if (!ids.length) return `<p class="tarjeta res-prioridad">Aún no hay grupos en el plan.</p>`;
    // Con el plan publicado (conteos suprimidos por grupo) se usan los críticos por zona del resumen público
    const enZonas = criticosPorZona
      ? TP.sumaConteos(ids.map((z) => criticosPorZona[z] || 0)).texto
      : TP.sumaConteos(plan.filter((g) => ids.includes(g.id_zona)).map((g) => g.criticos)).texto;
    const tiposHtml = unir(tipos.map((t) => TP.iconoAmenaza(t, "", { texto: true })));
    const zonasHtml = unir(ids.map((z) => `<span class="z">${E(z)}</span>`));
    return `<p class="tarjeta res-prioridad">Zonas prioritarias ${zonasHtml} (${tiposHtml}): concentran <b>${enZonas}</b> de los <b>${TP.numEntero(crit.inmuebles)}</b> inmuebles críticos.</p>`;
  }

  function bloquePersonas(crit, vul) {
    const fila = (icono, n, txt) =>
      `<li><div class="fila"><span class="material-symbols-outlined" aria-hidden="true">${icono}</span><b class="num">${TP.numEntero(n)}</b> ${E(txt)}</div>
        <div class="res-barra" role="img" aria-label="${E(txt)}: ${TP.numEntero(n)} de ${TP.numEntero(crit.personas)}"><span style="width:${pct(n, crit.personas).toFixed(1)}%"></span></div></li>`;
    return `<section class="tarjeta res-bloque" aria-labelledby="res-h-pers">
        <h2 id="res-h-pers">Personas en riesgo crítico</h2>
        <div class="kpi num">${TP.numEntero(crit.personas)}</div>
        <p>en <b>${TP.numEntero(crit.inmuebles)}</b> viviendas <span class="nivel nivel-critico">Crítico</span></p>
      </section>
      <section class="tarjeta res-bloque" aria-labelledby="res-h-vul">
        <h2 id="res-h-vul">De ellas</h2>
        <ul class="res-lista">
          ${fila("child_care", vul.menores_5, "menores de 5 años")}
          ${fila("elderly", vul.adultos_mayores, "adultos mayores")}
          ${fila("accessible", vul.discapacidad, "personas con discapacidad")}
        </ul>
      </section>`;
  }

  function bloquePlan(meta, crit) {
    const c = meta.efecto_completo || {};
    const h = meta.efecto_mitad || {};
    const barra = (mitad, completo, total, etiqueta) =>
      `<div class="res-barra rango" role="img" aria-label="${E(etiqueta)}: de ${TP.numEntero(mitad)} a ${TP.numEntero(completo)} de ${TP.numEntero(total)}">
         <span class="completo" style="width:${pct(completo, total).toFixed(1)}%"></span>
         <span class="mitad" style="width:${pct(mitad, total).toFixed(1)}%"></span>
       </div>`;
    return `<section class="tarjeta res-bloque" aria-labelledby="res-h-plan">
      <h2 id="res-h-plan">Si se ejecuta el plan</h2>
      <p><b class="num" style="font-size:28px">${rango(h.criticos_que_bajan, c.criticos_que_bajan)}</b> inmuebles críticos bajan de nivel</p>
      ${barra(h.criticos_que_bajan, c.criticos_que_bajan, crit.inmuebles, "Inmuebles críticos que bajan de nivel")}
      <p style="margin-top:12px"><b class="num" style="font-size:28px">${rango(h.personas_que_salen, c.personas_que_salen)}</b> personas salen de riesgo crítico</p>
      ${barra(h.personas_que_salen, c.personas_que_salen, crit.personas, "Personas que salen de crítico")}
      <p class="texto-2" style="font-size:13px">Rango: de la mitad del efecto (tono claro) al efecto completo.</p>
      ${TP.supuestosMetaHtml()}
    </section>`;
  }

  function htmlMedidas(totales, meta) {
    const orden = ["mitigar", "reubicar", "vigilar", "comunicar"];
    const acum = {};
    orden.forEach((m) => {
      const t = totales[m === "vigilar" ? "vigilar_controlar_ocupacion" : m] || {};
      acum[m] = { inmuebles: Number(t.inmuebles) || 0, texto: TP.numEntero(t.inmuebles == null ? 0 : t.inmuebles) };
    });
    const max = Math.max(1, ...orden.map((m) => acum[m].inmuebles));
    const filas = orden
      .map((m) => {
        const info = TP.INFO_MEDIDA[m];
        return `<div class="res-med-fila">
          <div>${TP.chipMedida(m)}</div>
          <div class="num">${acum[m].texto}</div>
          <div class="res-barra" role="img" aria-label="${E(info.etiqueta)}: ${acum[m].texto} inmuebles"><span style="width:${pct(acum[m].inmuebles, max).toFixed(1)}%;background:${info.color}"></span></div>
        </div>`;
      })
      .join("");
    const reub = (meta.efecto_completo || {}).reubicados;
    return `<section class="tarjeta res-medidas" aria-labelledby="res-h-med">
        <h2 id="res-h-med">Por medida <span class="texto-2" style="font-weight:400;font-size:13px">(inmuebles en el plan)</span></h2>
        ${filas}
      </section>
      <p class="res-aparte">Reubicar (<b>${TP.numEntero(reub)}</b> viviendas) es la última opción y se cuenta aparte: son personas que salen de la zona, no riesgo cero.</p>`;
  }

  async function iniciar() {
    raiz.innerHTML = `<div class="tp-estado-carga" role="status" aria-live="polite"><div class="tp-spinner" aria-hidden="true"></div><p>Cargando resumen…</p></div>`;
    let ind, plan;
    try {
      [ind, plan] = await Promise.all([TP.apiFetch("/api/indicadores"), TP.apiFetch("/api/plan")]);
    } catch (err) {
      pintarError(err);
      return;
    }
    if (!Array.isArray(plan) || !plan.length || !ind || !ind.por_nivel) {
      pintarError({ status: 404 });
      return;
    }
    plan.sort((a, b) => a.orden - b.orden);
    const crit = (ind.por_nivel || {}).critico || {};
    const vul = ind.vulnerables_en_critico || {};
    const meta = ind.meta || {};

    const totalesMedida = await TP.totalesPorMedida(plan).catch(() => ({}));
    let criticosPorZona = null;
    if (!TP.sumaConteos(plan.map((g) => g.criticos)).exacto) {
      const pub = await TP.apiFetch("/api/publico/resumen").catch(() => null);
      if (pub && pub.por_zona) {
        criticosPorZona = {};
        pub.por_zona.forEach((z) => { criticosPorZona[z.id_zona] = (z.por_nivel || {}).critico; });
      }
    }

    // Lote: etiqueta corta junto al título
    let lote = "";
    try {
      const l = await TP.apiFetch("/api/lotes");
      const lista = (l && l.lotes) || [];
      const ap = lista.filter((x) => x.estado === "aprobado").pop() || lista[lista.length - 1];
      if (ap) lote = ap.id === "sample" ? "lote de ejemplo" : "lote " + ap.id;
    } catch (_) {}

    raiz.innerHTML = `
      <div class="res-top">
        <h1>Resumen para decidir<small>${E(lote)}${lote ? " · " : ""}Datos sintéticos de demostración</small></h1>
        <div class="res-acciones no-proyectar no-print">
          <button type="button" class="tp-btn-secundario" id="res-proyectar" aria-pressed="false"><span class="material-symbols-outlined" aria-hidden="true">slideshow</span> Proyectar</button>
          <button type="button" class="tp-btn-secundario" id="res-imprimir"><span class="material-symbols-outlined" aria-hidden="true">print</span> Imprimir</button>
        </div>
      </div>
      ${htmlPrioridad(plan, crit, criticosPorZona)}
      <div class="res-bloques">${bloquePersonas(crit, vul)}${bloquePlan(meta, crit)}</div>
      ${htmlMedidas(totalesMedida, meta)}`;

    const bP = document.getElementById("res-proyectar");
    const alternar = (forzar) => {
      const on = typeof forzar === "boolean" ? forzar : !document.body.classList.contains("tp-proyectar");
      document.body.classList.toggle("tp-proyectar", on);
      bP.setAttribute("aria-pressed", on ? "true" : "false");
      // En modo proyectar los controles se ocultan: Esc (o doble clic) devuelve la vista normal
      if (!on) bP.focus();
    };
    bP.addEventListener("click", () => alternar());
    document.getElementById("res-imprimir").addEventListener("click", () => window.print());
    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape" && document.body.classList.contains("tp-proyectar")) alternar(false);
    });
  }

  iniciar();
})();
