/* P0 Tablero — Territorio Previene. Todas las cifras salen de la API. */
(async function () {
  "use strict";

  TP.asegurarSesionInicial(false);
  await TP.requiereSesion(); // sin sesión válida va a /ingresar.html
  if (TP.obtenerRol() !== "funcionario") {
    location.replace("/publico.html");
    return;
  }
  // Síncrono, antes de cualquier await (asistente.js busca el header al cargar)
  TP.renderBarraSuperior("tablero", { incluirPreguntar: true });

  const E = TP.escapar;
  const raiz = document.getElementById("contenido");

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
    const tecnico = err && err.status === 404 ? `<details class="p0-detalle"><summary>Detalle técnico</summary><p>Para generar resultados: <code>make datos modelo plan</code>.</p></details>` : "";
    el.innerHTML = `<div class="tp-estado-vacio"><span class="material-symbols-outlined" aria-hidden="true">${sinPermiso ? "lock" : "error"}</span><p role="alert">${E(msg)}</p>${sinPermiso ? `<a class="btn-primario" href="/publico.html">Ver cómo está mi barrio</a>` : `<button type="button" class="btn-primario" id="btn-reintentar">Reintentar</button>`}${tecnico}</div>`;
    const b = document.getElementById("btn-reintentar");
    if (b) b.addEventListener("click", iniciar);
  }

  /* --- Utilidades --- */
  function unir(lista, conj) {
    if (lista.length <= 1) return lista.join("");
    return lista.slice(0, -1).join(", ") + " " + (conj || "y") + " " + lista[lista.length - 1];
  }

  function sumaNiveles(porNivel) {
    return Object.values(porNivel || {}).reduce((a, n) => a + (n.inmuebles || 0), 0);
  }

  // Nombres de zona desde /api/zonas (FeatureCollection con zonas y cauces)
  function indexarZonas(geo) {
    const nombres = {};
    const info = {};
    const ids = new Set();
    ((geo && geo.features) || []).forEach((f) => {
      const p = f.properties || {};
      if (p.elemento === "cauce" || !p.id_zona) return;
      nombres[p.id_zona] = p.nombre_zona || "";
      const previo = info[p.id_zona];
      if (!previo || (p.nivel_amenaza === "alta" && previo.nivel !== "alta")) {
        info[p.id_zona] = { tipo: p.tipo_amenaza, nivel: p.nivel_amenaza, nombre: p.nombre_zona || "" };
      }
      ids.add(p.id_zona);
    });
    return { nombres, info, total: ids.size };
  }

  /* --- Secciones --- */
  function htmlTitular(plan, criticosPorZona, totalCriticos) {
    const ids = [];
    const tipos = [];
    plan.forEach((g) => {
      if (ids.length < 3 && !ids.includes(g.id_zona)) {
        ids.push(g.id_zona);
        if (!tipos.includes(g.tipo_amenaza)) tipos.push(g.tipo_amenaza);
      }
    });
    const enZonas = TP.sumaConteos(ids.map((z) => criticosPorZona[z] || 0)).texto;
    const nombresTipo = tipos.map((t) => TP.nombreAmenaza(t).toLowerCase());
    const zonasHtml = unir(ids.map((z) => `<span class="z">${E(z)}</span>`));
    return `<h1 class="tarjeta p0-h1">Zonas prioritarias ${zonasHtml} (${E(unir(nombresTipo))}): concentran <b>${enZonas}</b> de los <b>${TP.numEntero(totalCriticos)}</b> inmuebles críticos.</h1>`;
  }

  function htmlKpis(ind, esc) {
    const crit = (ind.por_nivel || {}).critico || {};
    const vul = ind.vulnerables_en_critico || {};
    const mc = (ind.meta || {}).efecto_completo || {};
    const mm = (ind.meta || {}).efecto_mitad || {};
    const total = sumaNiveles(ind.por_nivel);
    const rango = (a, b) => `${TP.numEntero(a)}–${TP.numEntero(b)}`;
    // Población vulnerable que saldría de riesgo crítico (efecto a la mitad – efecto completo), del motor del plan
    const em = (esc && esc.efecto_mitad) || null;
    const ec = (esc && esc.efecto_completo) || null;
    const filaVul = (icono, campo, txt) =>
      `<li><span class="material-symbols-outlined" aria-hidden="true">${icono}</span><b class="num">${rango(em[campo], ec[campo])}</b> ${txt}</li>`;
    const vulMeta = em && ec
      ? `<ul class="p0-meta-vul" aria-label="Población vulnerable que saldría de riesgo crítico">
          ${filaVul("child_care", "menores_5", "menores de 5 años")}
          ${filaVul("elderly", "adultos_mayores", "adultos mayores")}
          ${filaVul("accessible", "discapacidad", "personas con discapacidad")}
        </ul>
        <p class="p0-meta-nota">Son proyecciones (efecto a la mitad – completo). Los subgrupos pueden solaparse.</p>`
      : "";
    return `<section class="p0-kpis" aria-label="Indicadores principales">
      <div class="tarjeta p0-kpi">
        <div class="kpi num">${TP.numEntero(crit.inmuebles)}</div>
        <span class="chip-pos">${TP.chipNivel("critico")}</span>
        <p class="texto-2">inmuebles críticos de <b>${TP.numEntero(total)}</b></p>
      </div>
      <div class="tarjeta p0-kpi">
        <div class="kpi num">${TP.numEntero(crit.personas)}</div>
        <p class="texto-2">personas en riesgo crítico</p>
      </div>
      <div class="tarjeta p0-kpi">
        <p><b>Vulnerables en riesgo crítico</b></p>
        <ul>
          <li><span class="material-symbols-outlined" aria-hidden="true">child_care</span><b>${TP.numEntero(vul.menores_5)}</b> menores de 5</li>
          <li><span class="material-symbols-outlined" aria-hidden="true">elderly</span><b>${TP.numEntero(vul.adultos_mayores)}</b> adultos mayores</li>
          <li><span class="material-symbols-outlined" aria-hidden="true">accessible</span><b>${TP.numEntero(vul.discapacidad)}</b> personas con discapacidad</li>
        </ul>
      </div>
      <div class="tarjeta p0-kpi">
        <p><b>Meta del plan</b></p>
        <p><b class="num">${rango(mm.criticos_que_bajan, mc.criticos_que_bajan)}</b> de <b>${TP.numEntero(crit.inmuebles)}</b> críticos bajan de nivel</p>
        <p><b class="num">${rango(mm.personas_que_salen, mc.personas_que_salen)}</b> personas salen de crítico</p>
        ${vulMeta}
      </div>
    </section>`;
  }

  function htmlFilas(plan, nombres, infoZ) {
    const primeros = plan.filter((g) => g.orden >= 1 && g.orden <= 5).sort((a, b) => a.orden - b.orden);
    if (!primeros.length) return `<div class="tp-estado-vacio"><p>Aún no hay grupos en el plan.</p></div>`;
    return primeros
      .map((g) => {
        const nom = nombres[g.id_zona] || "";
        const niv = (infoZ[g.id_zona] || {}).nivel || "alta";
        return `<div class="tarjeta p0-fila" role="link" tabindex="0" data-href="/mapa.html?grupo=${encodeURIComponent(g.orden)}" aria-label="Prioridad ${E(g.orden)}: ver en el mapa la zona ${E(g.id_zona)}">
          <div class="p0-zona"><span class="p0-orden">Prioridad ${TP.numEntero(g.orden)}</span><b>${E(g.id_zona)}</b> · ${TP.iconoAmenaza(g.tipo_amenaza, niv, { texto: true, corto: true })}<strong class="nom tp-lugar" title="${E(nom)}">${E(nom)}</strong></div>
          <div>${TP.chipMedida(g.medida)}</div>
          <div class="p0-num"><b>${TP.numEntero(g.inmuebles)}</b><span>inmuebles</span></div>
          <div class="p0-num"><b>${TP.numEntero(g.personas)}</b><span>personas</span></div>
          <div class="p0-num"><b>${TP.numEntero(g.menores_5)}</b><span>menores de 5</span></div>
          <div class="p0-num"><b>${TP.numEntero(g.criticos)}</b><span>críticos</span></div>
          <a class="p0-ver" href="/plan.html?zona=${encodeURIComponent(g.id_zona)}">Ver plan →</a>
        </div>`;
      })
      .join("");
  }

  function htmlFranja(ind, inm, plan, calidad) {
    const orden = ["critico", "alto", "medio", "bajo"];
    const porNivel = ind.por_nivel || {};
    const total = sumaNiveles(porNivel);
    const segs = orden
      .filter((n) => porNivel[n])
      .map((n) => {
        const i = TP.INFO_NIVEL[n];
        return `<div style="flex:${porNivel[n].inmuebles} 1 0;background:${i.color};color:${i.texto}" title="${E(i.etiqueta)}: ${TP.numEntero(porNivel[n].inmuebles)}">${i.simbolo} ${TP.numEntero(porNivel[n].inmuebles)}</div>`;
      })
      .join("");
    const leyenda = orden
      .filter((n) => porNivel[n])
      .map((n) => {
        const i = TP.INFO_NIVEL[n];
        return `<span><span style="color:${i.color}" aria-hidden="true">${i.simbolo}</span> ${E(i.etiqueta)}: <b class="num">${TP.numEntero(porNivel[n].inmuebles)}</b></span>`;
      })
      .join("");

    // inm === null: versión publicada, sin registros por inmueble (ese pendiente solo se ve en el equipo local)
    const nuevas = inm
      ? inm.filter((i) => {
          const b = TP.obtenerBanderas(i);
          return b.construccion_nueva_2026 && !b.visita_vigente;
        }).length
      : null;
    const hogares = TP.sumaConteos(plan.map((g) => g.hogares_notificables)).texto;
    const cuar = calidad && calidad.totales ? calidad.totales.registros_en_cuarentena : null;
    let pendCuar = "";
    let nPend = nuevas == null ? 1 : 2;
    if (cuar != null) {
      nPend += 1;
      pendCuar = cuar > 0
        ? `<span class="i"><span class="material-symbols-outlined" aria-hidden="true">fact_check</span><b class="num">${TP.numEntero(cuar)}</b> ${cuar === 1 ? "registro en cuarentena" : "registros en cuarentena"} · <a href="/calidad.html">Revisar datos</a></span>`
        : `<span class="i"><span class="material-symbols-outlined" aria-hidden="true">fact_check</span>Sin registros en cuarentena · <a href="/calidad.html">Ver datos</a></span>`;
    }
    const ayuda = TP.ayudaBandasHtml ? TP.ayudaBandasHtml() : "";
    return `<section class="tarjeta p0-franja" aria-label="Inmuebles por nivel y pendientes">
      <h2>Inmuebles por nivel <small>Total: ${TP.numEntero(total)} inmuebles</small></h2>
      <div class="p0-barra" role="img" aria-label="Distribución de inmuebles por nivel de riesgo">${segs}</div>
      <div class="p0-fila-ayudas">
        <div class="p0-leyenda">${leyenda}</div>
        ${ayuda}
        <details class="p0-pendientes">
          <summary aria-label="Pendientes: ${nPend}. Mostrar u ocultar la lista">Pendientes: ${nPend} <span aria-hidden="true">▾</span></summary>
          <div class="p0-pend">
            ${nuevas == null ? "" : `<span class="i"><span class="material-symbols-outlined" aria-hidden="true">pending_actions</span><b class="num">${TP.numEntero(nuevas)}</b> construcciones 2026 sin visita vigente</span>`}
            <span class="i"><span class="material-symbols-outlined" aria-hidden="true">notifications_active</span><b class="num">${hogares}</b> hogares notificables (aceptan avisos)</span>
            ${pendCuar}
          </div>
        </details>
      </div>
    </section>`;
  }

  /* --- Minimapa (usa solo el contrato window.TPMapa) --- */
  const NIVEL_AM = { alta: "Alta", media: "Media", baja: "Baja" };

  function htmlListaZonas(infoZ, criticosPorZona) {
    const peso = (v) => (typeof v === "number" ? v : v ? 1 : 0); // «<5» ordena como 1
    const ids = Object.keys(infoZ).sort((a, b) => peso(criticosPorZona[b]) - peso(criticosPorZona[a]) || a.localeCompare(b));
    const filas = ids
      .map((id) => {
        const z = infoZ[id];
        return `<li><a href="/mapa.html?zona=${encodeURIComponent(id)}" title="${E(z.nombre)}">
          <b class="p0-lz-cod">${E(id)}</b>
          <span class="p0-lz-am">${TP.iconoAmenaza(z.tipo, z.nivel, { texto: true, corto: true })}</span>
          <span class="p0-lz-niv">${E(NIVEL_AM[z.nivel] || z.nivel || "")}</span>
          <span class="p0-lz-crit"><b class="num">${TP.numEntero(criticosPorZona[id] || 0)}</b></span>
        </a></li>`;
      })
      .join("");
    return `<div class="p0-lz-cab" aria-hidden="true"><span>Zona</span><span>Amenaza</span><span>Nivel</span><span>Críticos</span></div><ul class="p0-lz">${filas}</ul>`;
  }

  function pintarMinimapa(cont, geo, estilos, criticosPorZona) {
    if (!window.TPMapa || !window.L || !geo || !estilos) {
      cont.innerHTML = `<div class="p0-mapa-msg">Mapa no disponible</div>`;
      return;
    }
    try {
      cont.innerHTML = `<div class="mapa-el" id="p0-mapa-el"></div>`;
      const el = document.getElementById("p0-mapa-el");
      const mapa = TPMapa.crearMapa(el, estilos, { teselas: true, zoomControl: false });
      const capa = TPMapa.capaZonas(geo, estilos, {
        factor: 1.6,
        tooltip: true,
        alClic: (f) => {
          const id = f && f.properties && f.properties.id_zona;
          if (id) location.href = "/mapa.html?zona=" + encodeURIComponent(id);
        },
      }).addTo(mapa);
      capa.eachLayer((l) => { if (l.setStyle && l.feature && l.feature.properties.elemento !== "cauce") l.setStyle({ weight: 3 }); });
      const iconos = TPMapa.capaIconosZonas(mapa, geo, {
        tamano: 28,
        etiqueta: (p) => `${E(p.id_zona)} · ${TP.numEntero(criticosPorZona[p.id_zona] || 0)}`,
        alClic: (p) => { location.href = "/mapa.html?zona=" + encodeURIComponent(p.id_zona); },
      }).addTo(mapa);
      mapa.fitBounds(capa.getBounds(), { padding: [30, 30] });
      setTimeout(() => {
        mapa.invalidateSize();
        mapa.fitBounds(capa.getBounds(), { padding: [30, 30] });
        if (iconos.tpColocar) iconos.tpColocar();
      }, 160);
    } catch (e) {
      cont.innerHTML = `<div class="p0-mapa-msg">Mapa no disponible</div>`;
    }
  }

  /* --- Carga principal --- */
  async function iniciar() {
    pintarCarga(raiz, "Cargando tablero…");
    let ind, plan, inm;
    try {
      [ind, plan, inm] = await Promise.all([
        TP.apiFetch("/api/indicadores"),
        TP.apiFetch("/api/plan"),
        // En la versión publicada no viajan registros por inmueble: se usan los agregados por zona
        TP.apiFetch("/api/inmuebles").catch((e) => {
          if (e && e.soloLocal) return null;
          throw e;
        }),
      ]);
    } catch (err) {
      pintarError(raiz, err);
      return;
    }
    if (!Array.isArray(plan) || (inm !== null && (!Array.isArray(inm) || !inm.length))) {
      pintarVacio(raiz, TP.mensajeError ? TP.mensajeError({ status: 404 }) : "Todavía no hay resultados calculados. Pida al equipo de datos que apruebe un lote.", "");
      return;
    }
    // Complementos: si fallan, el tablero igual se muestra
    const [geo, estilos, calidad, esc] = await Promise.all([
      TP.apiFetch("/api/zonas").catch(() => null),
      (window.TPMapa ? TPMapa.cargarEstilos() : TP.apiFetch("/api/estilos-mapa")).catch(() => null),
      TP.apiFetch("/api/lotes/sample/calidad").catch(() => null),
      TP.apiFetch("/api/plan/escenarios").catch(() => null),
    ]);
    const { nombres, info: infoZ, total: nZonas } = indexarZonas(geo);
    const criticosPorZona = {};
    if (inm) {
      inm.forEach((i) => { if (i.nivel === "critico") criticosPorZona[i.id_zona] = (criticosPorZona[i.id_zona] || 0) + 1; });
    } else {
      const pub = await TP.apiFetch("/api/publico/resumen").catch(() => null);
      ((pub && pub.por_zona) || []).forEach((z) => { criticosPorZona[z.id_zona] = (z.por_nivel || {}).critico; });
    }
    const totalCriticos = ((ind.por_nivel || {}).critico || {}).inmuebles;

    plan.sort((a, b) => a.orden - b.orden);
    raiz.innerHTML = `<div class="p0-grid">
      ${htmlTitular(plan, criticosPorZona, totalCriticos)}
      ${htmlKpis(ind, esc)}
      <div class="p0-medio">
        <section class="p0-col" aria-label="Prioridades por zona">
          <h2>Prioridades por zona <small>Ordenadas por impacto del plan</small></h2>
          <div class="p0-filas">${htmlFilas(plan, nombres, infoZ)}</div>
        </section>
        <section class="p0-col" aria-label="Mapa de zonas">
          <h2>Distribución territorial <small>${nZonas ? TP.numEntero(nZonas) + " zonas" : ""}</small></h2>
          <div class="p0-ley">
            ${window.TPMapa && estilos ? TPMapa.htmlLeyendaAmenaza(estilos, { horizontal: true }) : ""}
            <span class="p0-ley-t">Color fuerte: alta · claro: media · el número es la cantidad de inmuebles críticos</span>
          </div>
          <div class="p0-terr">
            <div class="tp-mapa-wrap p0-mapa" id="p0-mapa"></div>
            <div class="p0-lado">
              ${infoZ && Object.keys(infoZ).length ? htmlListaZonas(infoZ, criticosPorZona) : ""}
            </div>
          </div>
        </section>
      </div>
      ${htmlFranja(ind, inm, plan, calidad)}
    </div>`;

    // Filas: clic o Enter llevan al mapa del grupo (el enlace «Ver plan» conserva el suyo)
    raiz.querySelectorAll(".p0-fila").forEach((f) => {
      const ir = () => { location.href = f.dataset.href; };
      f.addEventListener("click", (ev) => { if (!ev.target.closest("a")) ir(); });
      f.addEventListener("keydown", (ev) => { if (ev.key === "Enter" && !ev.target.closest("a")) ir(); });
    });
    pintarMinimapa(document.getElementById("p0-mapa"), geo, estilos, criticosPorZona);
  }

  iniciar();
})();
