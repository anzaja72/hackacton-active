/* Simulador de inversión por zona — Territorio Previene.
 * «Con este presupuesto, ¿qué intervenciones puedo ejecutar y cuántas personas saldrían de riesgo crítico?»
 * Todas las cifras salen de POST /api/plan/simular (mismo motor del plan). Aquí solo se muestran.
 */
(async function () {
  "use strict";

  TP.asegurarSesionInicial(false);
  await TP.requiereSesion();
  if (TP.obtenerRol() !== "funcionario") { location.replace("/publico.html"); return; }
  TP.renderBarraSuperior("plan", { incluirPreguntar: true });

  const E = TP.escapar;
  const raiz = document.getElementById("contenido");
  const MILLON = 1e6;
  const fmtPesos = new Intl.NumberFormat("es-CO", { style: "currency", currency: "COP", maximumFractionDigits: 0 });
  const fmtCant = new Intl.NumberFormat("es-CO", { maximumFractionDigits: 2 });
  const pesos = (n) => (n == null ? "pendiente" : fmtPesos.format(n));
  const DECISIONES = {
    entra: { texto: "Entra", icono: "check_circle" },
    no_cabe: { texto: "No cabe", icono: "savings" },
    pendiente_levantamiento: { texto: "Pendiente de levantamiento", icono: "straighten" },
    sin_costo_referencia: { texto: "Sin costo de referencia", icono: "remove" },
  };
  const CLAVE = "tp_simulador"; // último escenario de esta pestaña (presupuesto, zona y cantidades digitadas)

  const S = { presupuesto: null, zona: "", cantidades: {}, filtro: "todos", d: null, abiertas: new Set(), cargando: false, turno: 0 };
  try {
    const g = JSON.parse(sessionStorage.getItem(CLAVE) || "null");
    if (g) { S.presupuesto = g.presupuesto; S.zona = g.zona || ""; S.cantidades = g.cantidades || {}; }
  } catch (_) {}
  const zq = new URLSearchParams(location.search).get("zona");
  if (zq) S.zona = zq;

  function recordar() {
    try { sessionStorage.setItem(CLAVE, JSON.stringify({ presupuesto: S.presupuesto, zona: S.zona, cantidades: S.cantidades })); } catch (_) {}
  }

  // Rango «a–b» (mitad del efecto – efecto completo); un solo número si coinciden
  function rango(campo) {
    const a = S.d.efecto.efecto_mitad[campo], b = S.d.efecto.efecto_completo[campo];
    return a === b ? TP.numEntero(a) : TP.numEntero(a) + "–" + TP.numEntero(b);
  }
  // «1 persona con discapacidad», «2–3 personas con discapacidad»
  const SUBGRUPOS = {
    menores_5: ["menor de 5 años", "menores de 5 años"],
    adultos_mayores: ["adulto mayor", "adultos mayores"],
    discapacidad: ["persona con discapacidad", "personas con discapacidad"],
  };
  function conNombre(campo) {
    const r = rango(campo);
    return r + " " + SUBGRUPOS[campo][r === "1" ? 0 : 1];
  }
  const hayRango = () => S.d.efecto.efecto_mitad.personas_que_salen !== S.d.efecto.efecto_completo.personas_que_salen;

  async function calcular() {
    const turno = ++S.turno;
    S.cargando = true;
    const cuerpo = { presupuesto_cop: Math.round((S.presupuesto || 0) * MILLON), id_zona: S.zona || null, cantidades: S.cantidades };
    try {
      const d = await TP.apiFetch("/api/plan/simular", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(cuerpo) });
      if (turno !== S.turno) return; // llegó una respuesta vieja
      S.d = d;
      if (S.presupuesto == null) { // primera vez: se propone lo que cuesta todo lo que hoy se puede costear
        S.presupuesto = Math.ceil(d.costo_total_costeable_cop / MILLON);
        return calcular();
      }
      recordar();
      pintar();
    } catch (err) {
      if (turno !== S.turno) return;
      if (err && err.status === 404 && S.zona) { S.zona = ""; return calcular(); }
      const soloLocal = (err && err.soloLocal) || !(await TP.servidorActivo());
      raiz.innerHTML = `<div class="tp-estado-vacio"><span class="material-symbols-outlined" aria-hidden="true">${soloLocal ? "computer" : "error"}</span>
        <p role="alert">${E(soloLocal ? "El simulador calcula con datos por inmueble, que no se publican. Funciona en el equipo local de la entidad." : TP.mensajeError(err))}</p>
        ${soloLocal ? `<a class="btn-primario" href="/plan.html">Ver el plan</a>` : `<button type="button" class="btn-primario" id="si-reintentar">Reintentar</button>`}</div>`;
      const b = document.getElementById("si-reintentar");
      if (b) b.addEventListener("click", calcular);
    } finally {
      if (turno === S.turno) S.cargando = false;
    }
  }

  /* --- Piezas --- */
  function topePresupuesto() {
    const base = Math.max(S.d.costo_total_costeable_cop / MILLON, S.presupuesto || 0, 100);
    return Math.ceil(base / 100) * 100;
  }

  function htmlControles() {
    const d = S.d;
    const total = d.costo_total_costeable_cop;
    return `<section class="tarjeta si-controles no-print" aria-label="Presupuesto y zona">
      <div>
        <label for="si-monto">Presupuesto disponible</label>
        <div class="si-monto">
          <input type="number" id="si-monto" inputmode="numeric" min="0" step="10" value="${E(S.presupuesto)}">
          <span class="unidad">millones de pesos · <b id="si-monto-largo">${E(pesos(d.presupuesto_cop))}</b></span>
        </div>
        <input type="range" id="si-rango" min="0" max="${topePresupuesto()}" step="10" value="${E(S.presupuesto)}" aria-label="Presupuesto en millones de pesos">
        <div class="si-atajos" role="group" aria-label="Atajos de presupuesto">
          ${[25, 50, 100].map((p) => `<button type="button" data-atajo="${p}">${p === 100 ? "Todo lo costeable" : p + " % de lo costeable"}</button>`).join("")}
        </div>
        <p class="si-ayuda">Lo que hoy se puede costear en ${S.zona ? "esta zona" : "la ciudad"} suma ${E(pesos(total))}. Las obras que faltan por medir no están en esa suma.</p>
      </div>
      <div>
        <label for="si-zona">Zona</label>
        <select id="si-zona">
          <option value="">Toda la ciudad</option>
          ${d.zonas.map((z) => `<option value="${E(z.id_zona)}" ${z.id_zona === S.zona ? "selected" : ""}>${E(z.id_zona)} · ${E(z.nombre_zona)}</option>`).join("")}
        </select>
        <p class="si-ayuda">Se sigue el orden técnico del plan. Un grupo entra completo o no entra; si no cabe, queda pendiente y se sigue con el siguiente.</p>
      </div>
    </section>`;
  }

  function htmlKpis() {
    const d = S.d, c = d.cobertura, ec = d.efecto.efecto_completo;
    const uso = d.presupuesto_cop ? Math.min(100, (d.costo_seleccionado_cop / d.presupuesto_cop) * 100) : 0;
    const porPersona = d.costo_por_persona_que_sale_cop;
    const costoPersona = porPersona.efecto_completo == null ? ""
      : porPersona.efecto_mitad === porPersona.efecto_completo ? pesos(porPersona.efecto_completo)
      : pesos(porPersona.efecto_completo) + " – " + pesos(porPersona.efecto_mitad);
    return `<section class="si-kpis no-print" aria-label="Resultado del escenario" aria-live="polite">
      <article class="tarjeta si-kpi">
        <h2>Se ejecuta con este presupuesto</h2>
        <div class="cifra">${TP.numEntero(d.resumen.entra)} ${d.resumen.entra === 1 ? "grupo" : "grupos"}</div>
        <div class="sub">${E(pesos(d.costo_seleccionado_cop))} · queda un saldo de ${E(pesos(d.saldo_cop))}</div>
        <div class="si-uso" role="img" aria-label="Se usa el ${TP.numEntero(uso)} % del presupuesto"><div style="width:${uso.toFixed(1)}%"></div></div>
      </article>
      <article class="tarjeta si-kpi">
        <h2>Personas que saldrían de riesgo crítico</h2>
        <div class="cifra">${rango("personas_que_salen")}</div>
        <ul>
          ${Object.keys(SUBGRUPOS).map((c) => `<li>${conNombre(c)}</li>`).join("")}
        </ul>
        <div class="sub">${hayRango() ? "Proyección: mitad del efecto – efecto completo. " : "Proyección del plan. "}Los subgrupos pueden solaparse.</div>
      </article>
      <article class="tarjeta si-kpi">
        <h2>Inmuebles que saldrían de riesgo crítico</h2>
        <div class="cifra">${rango("criticos_que_bajan")}</div>
        <div class="sub">De ese total, ${TP.numEntero(ec.reubicados)} corresponden a reubicación.</div>
        <div class="sub">Hoy hay ${TP.numEntero(d.antes.por_nivel.critico)} en riesgo crítico${S.zona ? " en esta zona" : ""}.</div>
      </article>
      <article class="tarjeta si-kpi">
        <h2>Personas cubiertas por lo que entra</h2>
        <div class="cifra">${TP.numEntero(c.personas)}</div>
        <div class="sub">en ${TP.numEntero(c.inmuebles)} inmuebles; cada uno se cuenta una vez.</div>
        ${costoPersona ? `<div class="sub">Costo por persona que sale de crítico: ${E(costoPersona)}</div>` : ""}
      </article>
    </section>`;
  }

  function motivo(g) {
    if (g.decision === "entra") return `Saldo después: ${pesos(g.saldo_despues_cop)}`;
    if (g.decision === "no_cabe") return `Cuesta ${pesos(g.costo_cop)} y quedaban ${pesos(g.costo_cop - g.falta_cop)}: faltan ${pesos(g.falta_cop)}.`;
    if (g.decision === "pendiente_levantamiento") {
      const unidades = [...new Set(g.pendientes.map((p) => (p.unidad.startsWith("hect") ? "hectáreas" : "metros")))];
      return `Falta medir en terreno (${unidades.join(" y ")}). Sin esa cantidad no hay costo: digítela en «Ver costo» cuando se levante.`;
    }
    return "El archivo de costos no trae un renglón para comunicar a las familias.";
  }

  function htmlLineas(g) {
    if (!g.lineas.length) return `<p class="si-motivo">Sin renglón en ${E(S.d.fuente_costos)}.</p>`;
    return `<table class="si-lineas">
      <thead><tr><th>Medida</th><th>Unidad</th><th class="n">Cantidad</th><th class="n">Costo unitario</th><th class="n">Subtotal</th></tr></thead>
      <tbody>${g.lineas.map((l) => {
        const digitable = l.cantidad == null || l.digitada;
        const valor = (S.cantidades[g.clave] || {})[l.intervencion];
        const celda = digitable
          ? `<label class="sr-only" for="q-${E(g.orden)}-${E(l.intervencion)}">Cantidad medida de ${E(l.intervencion)} (${E(l.unidad)})</label>
             <input class="no-print" type="number" min="0" step="any" inputmode="decimal" id="q-${E(g.orden)}-${E(l.intervencion)}" data-clave="${E(g.clave)}" data-intervencion="${E(l.intervencion)}" value="${valor == null ? "" : E(valor)}" placeholder="medir">
             <span class="si-solo-impresion">${l.cantidad == null ? "" : E(fmtCant.format(l.cantidad))}</span>`
          : E(fmtCant.format(l.cantidad));
        const subtotal = l.subtotal_cop != null ? E(pesos(l.subtotal_cop))
          : l.estado === "no incluida" ? `<span class="si-origen">no incluida (se eligió la otra opción)</span>`
          : `<span class="pend">pendiente de levantamiento</span>`;
        return `<tr><td>${E(l.intervencion)}${l.alternativa && l.cantidad == null && l.estado !== "no incluida" ? ` <span class="si-origen">opción: basta una de las dos obras en el cauce</span>` : ""}
            <span class="si-origen">Cantidad: ${E(l.origen_cantidad)} · Precio: ${E(l.fuente)}</span></td>
          <td>${E(l.unidad)}</td><td class="n">${celda}</td><td class="n">${E(pesos(l.costo_unitario_cop))}</td><td class="n">${subtotal}</td></tr>`;
      }).join("")}</tbody></table>`;
  }

  function htmlFila(g) {
    const dec = DECISIONES[g.decision];
    const costo = g.estado_costo === "completo" ? pesos(g.costo_cop)
      : g.estado_costo === "pendiente" ? `<span class="si-dec pendiente_levantamiento" style="border:0;padding:0;background:none">pendiente de levantamiento</span>${g.costo_conocido_cop ? `<span class="si-origen">conocido hasta ahora: ${E(pesos(g.costo_conocido_cop))}</span>` : ""}`
      : "sin costo de referencia";
    return `<tr class="${E(g.decision)}">
      <td class="n">${E(g.orden)}</td>
      <td><b>${E(g.id_zona)}</b> · ${E(g.nombre_zona)}<div class="mt-1">${TP.iconoAmenaza(g.tipo_amenaza, "", { texto: true })}</div></td>
      <td>${TP.chipMedida(g.medida)}
        <details data-clave="${E(g.clave)}" ${S.abiertas.has(g.clave) ? "open" : ""}><summary>Ver costo</summary>${htmlLineas(g)}
          <p class="si-motivo">${E(g.justificacion)} <a class="si-link no-print" href="/mapa.html?grupo=${encodeURIComponent(g.orden)}">Ver los inmuebles en el mapa</a></p></details></td>
      <td class="n">${g.estado_costo === "completo" ? E(costo) : costo}</td>
      <td><span class="si-dec ${E(g.decision)}"><span class="material-symbols-outlined" aria-hidden="true">${dec.icono}</span>${E(dec.texto)}</span><div class="si-motivo">${E(motivo(g))}</div></td>
      <td class="n">${TP.numEntero(g.inmuebles)}</td><td class="n">${TP.numEntero(g.personas)}</td><td class="n">${TP.numEntero(g.criticos)}</td>
    </tr>`;
  }

  function htmlTabla() {
    const d = S.d;
    const lista = d.grupos.filter((g) => S.filtro === "todos" || g.decision === S.filtro);
    const boton = (id, texto, n) => `<button type="button" data-filtro="${id}" aria-pressed="${S.filtro === id}">${E(texto)} (${TP.numEntero(n)})</button>`;
    return `<section class="tarjeta si-filtros no-print" role="group" aria-label="Qué grupos ver">
        ${boton("todos", "Todos", d.grupos.length)}
        ${Object.keys(DECISIONES).map((k) => boton(k, k === "entra" ? "Entran" : k === "no_cabe" ? "No caben" : DECISIONES[k].texto, d.resumen[k])).join("")}
      </section>
      <section class="tarjeta si-tabla-wrap no-print" aria-label="Grupos del plan en su orden técnico">
        <table class="si-tabla">
          <thead><tr><th class="n">Orden</th><th>Zona y amenaza</th><th>Medida y costo</th><th class="n">Costo del grupo</th><th>¿Entra?</th><th class="n">Inmuebles</th><th class="n">Personas</th><th class="n">Críticos</th></tr></thead>
          <tbody>${lista.length ? lista.map(htmlFila).join("") : `<tr><td colspan="8"><div class="tp-estado-vacio"><p>Ningún grupo en esta condición.</p></div></td></tr>`}</tbody>
        </table>
      </section>`;
  }

  function htmlFicha() {
    const d = S.d, f = d.factor_incendio;
    const entran = d.grupos.filter((g) => g.decision === "entra");
    const fuera = d.grupos.filter((g) => g.decision === "no_cabe" || g.decision === "pendiente_levantamiento");
    const zona = S.zona ? (d.zonas.find((z) => z.id_zona === S.zona) || {}) : null;
    const ahora = new Date().toLocaleString("es-CO", { dateStyle: "long", timeStyle: "short" });
    const lineasTexto = (g) => g.lineas.filter((l) => l.subtotal_cop != null).map((l) => `${E(l.intervencion)}: ${E(fmtCant.format(l.cantidad))} × ${E(pesos(l.costo_unitario_cop))} por ${E(l.unidad)}${l.digitada ? " (cantidad digitada)" : ""}`).join("<br>");
    return `<section class="tarjeta si-ficha" id="si-ficha" aria-labelledby="si-ficha-tit">
      <h2 id="si-ficha-tit">Ficha del escenario de inversión</h2>
      <p class="meta">Territorio Previene · generada el ${E(ahora)} · lote ${E(d.lote)} (${E(d.fecha_lote)})</p>
      <h3>Escenario</h3>
      <dl>
        <dt>Ámbito</dt><dd>${zona ? E(zona.id_zona) + " · " + E(zona.nombre_zona) : "Toda la ciudad"}</dd>
        <dt>Presupuesto</dt><dd>${E(pesos(d.presupuesto_cop))}</dd>
        <dt>Costo de lo que entra</dt><dd>${E(pesos(d.costo_seleccionado_cop))} (${TP.numEntero(d.resumen.entra)} grupos) · saldo ${E(pesos(d.saldo_cop))}</dd>
        <dt>Inmuebles que salen de riesgo crítico</dt><dd>${rango("criticos_que_bajan")} (${TP.numEntero(d.efecto.efecto_completo.reubicados)} por reubicación) de ${TP.numEntero(d.antes.por_nivel.critico)} críticos hoy</dd>
        <dt>Personas que salen de riesgo crítico</dt><dd>${rango("personas_que_salen")} · ${Object.keys(SUBGRUPOS).map(conNombre).join(" · ")}</dd>
        <dt>Personas cubiertas</dt><dd>${TP.numEntero(d.cobertura.personas)} en ${TP.numEntero(d.cobertura.inmuebles)} inmuebles</dd>
      </dl>
      <p class="meta" style="margin-top:6px">Las cifras de efecto son proyecciones del motor del plan${hayRango() ? " (mitad del efecto – efecto completo)" : ""}. Los subgrupos pueden solaparse.</p>

      <h3>Medidas que entran (orden técnico)</h3>
      ${entran.length ? `<table><thead><tr><th class="n">Orden</th><th>Zona</th><th>Medida</th><th>Cantidad × costo unitario</th><th class="n">Costo</th><th class="n">Personas</th></tr></thead>
        <tbody>${entran.map((g) => `<tr><td class="n">${E(g.orden)}</td><td>${E(g.id_zona)} · ${E(g.nombre_zona)}</td><td>${E(TP.INFO_MEDIDA[g.medida].etiqueta)}</td><td>${lineasTexto(g)}</td><td class="n">${E(pesos(g.costo_cop))}</td><td class="n">${TP.numEntero(g.personas)}</td></tr>`).join("")}</tbody></table>`
        : `<p class="meta">Con este presupuesto no entra ningún grupo.</p>`}

      <h3>Quedan pendientes y por qué</h3>
      ${fuera.length ? `<ul>${fuera.map((g) => `<li><b>${E(g.id_zona)}</b> · orden ${E(g.orden)} · ${E(TP.INFO_MEDIDA[g.medida].etiqueta)}: ${E(motivo(g).replace(" Sin esa cantidad no hay costo: digítela en «Ver costo» cuando se levante.", ""))}</li>`).join("")}</ul>` : `<p class="meta">Ningún grupo con costo queda por fuera.</p>`}
      ${d.resumen.sin_costo_referencia ? `<p class="meta" style="margin-top:6px">${TP.numEntero(d.resumen.sin_costo_referencia)} grupos de comunicación a las familias no tienen costo de referencia y no se simulan.</p>` : ""}

      <h3>Reglas del plan que aplican</h3>
      ${d.reglas.length ? `<ul>${d.reglas.map((r) => `<li>${E(r)}</li>`).join("")}</ul>` : `<p class="meta">Sin grupos seleccionados.</p>`}

      <h3>Supuestos</h3>
      <ul>${d.supuestos.map((s) => `<li>${E(s)}</li>`).join("")}</ul>

      <h3>Verificaciones pendientes</h3>
      ${d.verificaciones_pendientes.length ? `<ul>${d.verificaciones_pendientes.map((v) => `<li>${E(v)}</li>`).join("")}</ul>` : `<p class="meta">Ninguna.</p>`}

      <h3>Factor de severidad de incendio</h3>
      <div class="si-factor">
        <b>Valor: ${E(TP.numDec1(f.valor))}</b> · ${E(f.decision)} ${E(f.alcance)}<br>
        Fórmula: ${E(f.formula)}. Se lee de ${E(f.donde)}. Este simulador lo usa tal como está y no lo modifica.
      </div>

      <h3>Fuente de los costos</h3>
      <p class="meta">${E(d.fuente_costos)} · ${E(d.nota_costos)}</p>
      <table><thead><tr><th>Intervención</th><th>Unidad</th><th class="n">Costo de referencia</th></tr></thead>
        <tbody>${d.costos_referencia.map((c) => `<tr><td>${E(c.intervencion)}</td><td>${E(c.unidad)}</td><td class="n">${E(pesos(c.costo_unitario_cop))}</td></tr>`).join("")}</tbody></table>
    </section>`;
  }

  /* --- Página --- */
  function pintar() {
    const activo = document.activeElement;
    const foco = activo && activo.id ? { id: activo.id, ini: activo.selectionStart, fin: activo.selectionEnd } : null;
    raiz.innerHTML = `<div class="si-titulo no-print">
        <div><h1>Simulador de inversión</h1>
          <p>Con este presupuesto, ¿qué intervenciones puedo ejecutar y cuántas personas saldrían de riesgo crítico?</p></div>
        <div class="si-acciones">
          <a class="tp-btn-secundario" href="/plan.html"><span class="material-symbols-outlined" aria-hidden="true">assignment</span>Ver el plan</a>
          <button type="button" class="tp-btn-secundario" id="si-imprimir"><span class="material-symbols-outlined" aria-hidden="true">print</span>Imprimir ficha del escenario</button>
        </div>
      </div>
      ${htmlControles()}
      ${htmlKpis()}
      ${htmlTabla()}
      ${htmlFicha()}`;
    enlazar();
    if (foco) {
      const el = document.getElementById(foco.id);
      if (el) {
        el.focus({ preventScroll: true });
        try { if (foco.ini != null && el.type !== "range") el.setSelectionRange(foco.ini, foco.fin); } catch (_) {}
      }
    }
  }

  let espera = null;
  function programar(ms) {
    clearTimeout(espera);
    espera = setTimeout(calcular, ms);
  }

  function fijarPresupuesto(millones, origen) {
    S.presupuesto = Math.max(0, Math.round(Number(millones) || 0));
    const monto = document.getElementById("si-monto"), barra = document.getElementById("si-rango");
    if (origen !== "monto" && monto) monto.value = S.presupuesto;
    if (origen !== "rango" && barra) { if (S.presupuesto > Number(barra.max)) barra.max = Math.ceil(S.presupuesto / 100) * 100; barra.value = S.presupuesto; }
    const largo = document.getElementById("si-monto-largo");
    if (largo) largo.textContent = pesos(S.presupuesto * MILLON);
    programar(origen === "atajo" ? 0 : 250);
  }

  function enlazar() {
    document.getElementById("si-imprimir").addEventListener("click", () => window.print());
    document.getElementById("si-monto").addEventListener("input", (e) => fijarPresupuesto(e.target.value, "monto"));
    document.getElementById("si-rango").addEventListener("input", (e) => fijarPresupuesto(e.target.value, "rango"));
    raiz.querySelectorAll("[data-atajo]").forEach((b) => b.addEventListener("click", () =>
      fijarPresupuesto(Math.ceil((S.d.costo_total_costeable_cop * Number(b.dataset.atajo)) / 100 / MILLON), "atajo")));
    document.getElementById("si-zona").addEventListener("change", (e) => { S.zona = e.target.value; S.abiertas.clear(); programar(0); });
    raiz.querySelectorAll("[data-filtro]").forEach((b) => b.addEventListener("click", () => { S.filtro = b.dataset.filtro; pintar(); }));
    raiz.querySelectorAll("details[data-clave]").forEach((det) => det.addEventListener("toggle", () => {
      if (det.open) S.abiertas.add(det.dataset.clave); else S.abiertas.delete(det.dataset.clave);
    }));
    // Cantidad medida en terreno: se aplica al salir del campo o con Enter (no en cada tecla)
    raiz.querySelectorAll("input[data-intervencion]").forEach((inp) => inp.addEventListener("change", () => {
      const clave = inp.dataset.clave, cual = inp.dataset.intervencion, v = Number(inp.value);
      const grupo = (S.cantidades[clave] = S.cantidades[clave] || {});
      if (inp.value !== "" && Number.isFinite(v) && v > 0) grupo[cual] = v; else delete grupo[cual];
      if (!Object.keys(grupo).length) delete S.cantidades[clave];
      S.abiertas.add(clave);
      programar(0);
    }));
  }

  calcular();
})();
