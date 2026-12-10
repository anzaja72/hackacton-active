/* P1 Mapa + P2 Panel de inmueble — Territorio Previene
 * Datos de /api/estilos-mapa, /api/zonas, /api/inmuebles (una vez; se filtra en el navegador),
 * /api/plan (solo con ?grupo), /api/inmuebles/{id}, /api/ficha/{id} y /api/publico/zonas.geojson.
 * Contrato de URL: ?zona=ZI-01 | ?grupo=<orden> | ?medida=… | ?inmueble=INM-xxxxx
 */
(async function () {
  "use strict";

  TP.asegurarSesionInicial(false);
  await TP.requiereSesion(); // sin sesión válida va a /ingresar.html
  if (TP.obtenerRol() !== "funcionario") {
    location.replace("/publico.html");
    return;
  }
  TP.renderBarraSuperior("mapa", { incluirPreguntar: true }); // síncrono, antes de cualquier await

  const esc = TP.escapar;
  const $ = (id) => document.getElementById(id);
  const PAGINA = 200; // filas de la lista por tanda
  const NIVELES = ["critico", "alto", "medio", "bajo"];
  const PESO_NIVEL = { bajo: 0, medio: 1000, alto: 2000, critico: 3000 };

  /* Estado único de la página */
  const est = {
    estilos: null,
    zonas: null, // GeoJSON de /api/zonas (zonas + cauces)
    zonasPublico: null, // GeoJSON de /api/publico/zonas.geojson (carga perezosa)
    nombresZona: {},
    todos: [],
    filtrados: [],
    mapa: null,
    modo: "riesgo",
    capaZonas: null,
    capaPuntos: null,
    leyenda: null,
    marcadores: new Map(),
    filtros: { localidad: "", barrio: "", zona: "", tipo: "", nivel: "", medida: "", vulnerables: false, nuevas: false },
    grupo: null, // {orden, ids:Set, zona, medida}
    orden: "posicion",
    visibles: PAGINA,
    hover: null,
    seleccion: null,
    foco: null,
  };

  /* ---------- Ayudantes de estado ---------- */
  function pintarCarga(el, txt) {
    el.innerHTML = `<div class="tp-estado-carga" role="status" aria-live="polite"><div class="tp-spinner" aria-hidden="true"></div><p>${esc(txt || "Cargando…")}</p></div>`;
  }

  function pintarVacio(el, txt, botonHtml) {
    el.innerHTML = `<div class="tp-estado-vacio"><span class="material-symbols-outlined" aria-hidden="true">search_off</span><p>${esc(txt)}</p>${botonHtml || ""}</div>`;
  }

  function pintarError(el, err) {
    const msg = TP.mensajeError ? TP.mensajeError(err) : "Algo falló al cargar los datos. Intente de nuevo.";
    if (err && (err.status === 401 || err.status === 403)) {
      el.innerHTML = `<div class="tp-estado-vacio" role="alert"><span class="material-symbols-outlined" aria-hidden="true">lock</span><p>${esc(msg)}</p><a class="tp-btn-secundario" href="/publico.html">Ver cómo está mi barrio</a></div>`;
    } else {
      const tecnico = err && err.status === 404 ? '<details class="tp-p2-detalle"><summary>Detalle técnico</summary><p>Para generar resultados: <code>make datos modelo plan</code>.</p></details>' : "";
      el.innerHTML = `<div class="tp-estado-vacio" role="alert"><span class="material-symbols-outlined" aria-hidden="true">error</span><p>${esc(msg)}</p><button type="button" class="tp-btn-secundario" id="btn-reintentar">Reintentar</button>${tecnico}</div>`;
      const b = el.querySelector("#btn-reintentar");
      if (b) b.addEventListener("click", () => location.reload());
    }
  }

  /* ---------- Utilidades ---------- */
  const vulnerables = (i) => (i.menores_5 || 0) + (i.adultos_mayores || 0) + (i.discapacidad || 0);
  const nombreZona = (id) => est.nombresZona[id] || "";
  const etiquetaNivel = (n) => (TP.INFO_NIVEL[n] ? `${TP.INFO_NIVEL[n].simbolo} ${TP.INFO_NIVEL[n].etiqueta}` : n);
  const etiquetaTipo = (t) => TP.nombreAmenaza(t);
  const etiquetaMedida = (m) => (TP.INFO_MEDIDA[m] ? TP.INFO_MEDIDA[m].etiqueta : m);
  const unicos = (arr) => Array.from(new Set(arr.filter(Boolean))).sort((a, b) => String(a).localeCompare(String(b), "es"));

  function leerParametros() {
    return new URLSearchParams(location.search);
  }

  /* ---------- Filtros ---------- */
  function llenarSelect(sel, valores, etiqueta, actual) {
    const primera = sel.options[0].outerHTML;
    sel.innerHTML =
      primera +
      valores.map((v) => `<option value="${esc(v)}">${esc(etiqueta ? etiqueta(v) : v)}</option>`).join("");
    sel.value = valores.includes(actual) ? actual : "";
  }

  function poblarFiltros() {
    const f = est.filtros;
    llenarSelect($("f-localidad"), unicos(est.todos.map((i) => i.localidad)), null, f.localidad);
    poblarBarrios();
    llenarSelect($("f-zona"), unicos(est.todos.map((i) => i.id_zona)), (z) => (nombreZona(z) ? `${z} · ${nombreZona(z)}` : z), f.zona);
    llenarSelect($("f-tipo"), unicos(est.todos.map((i) => i.tipo_amenaza)), etiquetaTipo, f.tipo);
    TP.chipsAmenazaDesdeSelect($("f-tipo"), "Tipo de amenaza");
    llenarSelect($("f-nivel"), NIVELES.filter((n) => est.todos.some((i) => i.nivel === n)), etiquetaNivel, f.nivel);
    llenarSelect($("f-medida"), unicos(est.todos.map((i) => i.medida)), etiquetaMedida, f.medida);
    $("f-vulnerables").checked = f.vulnerables;
    $("f-nuevas").checked = f.nuevas;
  }

  // Los barrios ofrecidos dependen de la localidad elegida
  function poblarBarrios() {
    const loc = est.filtros.localidad;
    const base = loc ? est.todos.filter((i) => i.localidad === loc) : est.todos;
    llenarSelect($("f-barrio"), unicos(base.map((i) => i.barrio)), null, est.filtros.barrio);
    est.filtros.barrio = $("f-barrio").value;
  }

  function cumple(i) {
    const f = est.filtros;
    if (est.grupo && !est.grupo.ids.has(i.id_inmueble)) return false;
    if (f.localidad && i.localidad !== f.localidad) return false;
    if (f.barrio && i.barrio !== f.barrio) return false;
    if (f.zona && i.id_zona !== f.zona) return false;
    if (f.tipo && i.tipo_amenaza !== f.tipo) return false;
    if (f.nivel && i.nivel !== f.nivel) return false;
    if (f.medida && i.medida !== f.medida) return false;
    if (f.vulnerables && vulnerables(i) === 0) return false;
    // R1: construcción de 2026 sin visita técnica vigente
    if (f.nuevas && !(i.banderas && i.banderas.construccion_nueva_2026 && !i.banderas.visita_vigente)) return false;
    return true;
  }

  function hayFiltros() {
    const f = est.filtros;
    return Boolean(est.grupo || f.localidad || f.barrio || f.zona || f.tipo || f.nivel || f.medida || f.vulnerables || f.nuevas);
  }

  function quitarFiltro(clave) {
    if (clave === "grupo") est.grupo = null;
    else if (clave === "vulnerables" || clave === "nuevas") est.filtros[clave] = false;
    else est.filtros[clave] = "";
    if (clave === "localidad") poblarBarrios();
    sincronizarControles();
    aplicarFiltros(true);
  }

  function quitarTodos() {
    Object.keys(est.filtros).forEach((k) => (est.filtros[k] = typeof est.filtros[k] === "boolean" ? false : ""));
    est.grupo = null;
    poblarBarrios();
    sincronizarControles();
    aplicarFiltros(true);
  }

  function sincronizarControles() {
    const f = est.filtros;
    ["localidad", "barrio", "zona", "tipo", "nivel", "medida"].forEach((k) => ($("f-" + k).value = f[k]));
    if ($("f-tipo")._tpSync) $("f-tipo")._tpSync();
    $("f-vulnerables").checked = f.vulnerables;
    $("f-nuevas").checked = f.nuevas;
  }

  function pintarChipsFiltro() {
    const f = est.filtros;
    const chips = [];
    if (est.grupo) chips.push(["grupo", `Grupo ${est.grupo.orden} del plan`]);
    if (f.localidad) chips.push(["localidad", f.localidad]);
    if (f.barrio) chips.push(["barrio", f.barrio]);
    if (f.zona) chips.push(["zona", "Zona " + f.zona]);
    if (f.tipo) chips.push(["tipo", etiquetaTipo(f.tipo)]);
    if (f.nivel) chips.push(["nivel", "Nivel " + (TP.INFO_NIVEL[f.nivel] ? TP.INFO_NIVEL[f.nivel].etiqueta : f.nivel)]);
    if (f.medida) chips.push(["medida", "Medida: " + etiquetaMedida(f.medida)]);
    if (f.vulnerables) chips.push(["vulnerables", "Con población vulnerable"]);
    if (f.nuevas) chips.push(["nuevas", "Construcciones 2026 sin visita vigente"]);
    $("filtros-activos").innerHTML = chips
      .map(
        ([k, t]) =>
          `<button type="button" class="tp-chip-filtro" data-quitar="${esc(k)}" aria-label="Quitar filtro: ${esc(t)}"><span>${esc(t)}</span><span class="material-symbols-outlined" aria-hidden="true">close</span></button>`
      )
      .join("");
    $("btn-quitar-filtros").hidden = chips.length === 0;
  }

  /* Recalcula la lista y las capas; si pide encuadre, acerca el mapa a lo filtrado */
  function aplicarFiltros(encuadrar) {
    est.filtrados = est.todos.filter(cumple);
    est.visibles = PAGINA;
    pintarChipsFiltro();
    pintarLista();
    pintarPuntos();
    if (encuadrar) encuadrarFiltrados();
  }

  function encuadrarFiltrados() {
    if (!est.mapa) return;
    if (est.filtrados.length && est.filtrados.length < est.todos.length) {
      const b = L.latLngBounds(est.filtrados.map((i) => [i.lat, i.lon]));
      est.mapa.flyToBounds(b, { duration: 0.3, padding: [40, 40], maxZoom: 16 });
    } else {
      encuadrarTodo();
    }
  }

  function encuadrarTodo() {
    const b = L.geoJSON(est.zonas).getBounds();
    if (b.isValid()) est.mapa.fitBounds(b, { padding: [20, 20] });
  }

  /* ---------- Lista priorizada ---------- */
  function ordenar(arr) {
    const o = est.orden;
    const c = arr.slice();
    if (o === "personas") c.sort((a, b) => (b.personas || 0) - (a.personas || 0) || a.posicion - b.posicion);
    else if (o === "vulnerables") c.sort((a, b) => vulnerables(b) - vulnerables(a) || a.posicion - b.posicion);
    else c.sort((a, b) => a.posicion - b.posicion);
    return c;
  }

  function filaHtml(i) {
    const vul = [
      ["child_care", i.menores_5, "menores de 5 años"],
      ["elderly", i.adultos_mayores, "adultos mayores"],
      ["accessible", i.discapacidad, "personas con discapacidad"],
    ]
      .filter((v) => v[1] > 0)
      .map(
        (v) =>
          `<span class="tp-vul" title="${esc(TP.numEntero(v[1]))} ${esc(v[2])}"><span class="material-symbols-outlined" aria-hidden="true">${v[0]}</span>${esc(TP.numEntero(v[1]))}<span class="sr-only"> ${esc(v[2])}</span></span>`
      )
      .join("");
    const pct = Math.max(0, Math.min(100, Number(i.puntaje) || 0));
    const sel = i.id_inmueble === est.seleccion ? " seleccionada" : "";
    return `<li><button type="button" class="tp-fila-inmueble${sel}" data-id="${esc(i.id_inmueble)}" aria-label="Inmueble ${esc(i.id_inmueble)}, posición ${esc(i.posicion)}">
      <span class="tp-fila-pos">${esc(TP.numEntero(i.posicion))}</span>
      <span class="tp-fila-centro">
        <span class="tp-fila-linea"><span class="tp-puntaje"><strong>${esc(TP.numDec1(i.puntaje))}</strong><span class="tp-barra" aria-hidden="true"><span style="width:${pct}%"></span></span></span>${TP.chipNivel(i.nivel)}</span>
        <span class="tp-fila-lugar">${TP.iconoAmenaza(i.tipo_amenaza, "", { tamano: 16 })} <strong class="tp-lugar">${esc(i.barrio)}</strong> · ${esc(i.id_zona)}</span>
        <span class="tp-fila-linea">${TP.chipMedida(i.medida)}${vul}</span>
      </span></button></li>`;
  }

  function pintarLista() {
    const cont = $("lista-cuerpo");
    $("lista-titulo").textContent = `Lista priorizada · ${TP.numEntero(est.filtrados.length)} inmuebles`;
    if (!est.filtrados.length) {
      pintarVacio(cont, "Ningún inmueble cumple estos filtros.", '<button type="button" class="tp-btn-secundario" data-accion="quitar-todos">Quitar filtros</button>');
      return;
    }
    const ord = ordenar(est.filtrados);
    if (est.seleccion) {
      const idx = ord.findIndex((i) => i.id_inmueble === est.seleccion);
      if (idx >= est.visibles) est.visibles = idx + 1;
    }
    const mostrar = ord.slice(0, est.visibles);
    let h = `<ul class="tp-lista-filas">${mostrar.map(filaHtml).join("")}</ul>`;
    if (ord.length > mostrar.length) {
      h += `<div class="tp-mas"><button type="button" class="tp-btn-secundario" data-accion="mas">Mostrar más (${esc(TP.numEntero(ord.length - mostrar.length))} restantes)</button></div>`;
    }
    cont.innerHTML = h;
  }

  const filaDe = (id) => $("lista-cuerpo").querySelector(`.tp-fila-inmueble[data-id="${CSS.escape(id)}"]`);

  /* Resalte sincronizado entre fila y marcador */
  function resaltar(id, activo, desdeMapa) {
    est.hover = activo ? id : null;
    const fila = filaDe(id);
    if (fila) {
      fila.classList.toggle("resaltada", activo);
      if (activo && desdeMapa) fila.scrollIntoView({ block: "nearest" });
    }
    pintarResalteMarcador(id);
  }

  function pintarResalteMarcador(id) {
    const m = est.marcadores.get(id);
    if (!m) return;
    const i = m._tpInm;
    const on = est.hover === id || est.seleccion === id;
    if (m.setIcon) {
      m.setIcon(TPMapa.iconoNivel(i.nivel, est.estilos, on));
      m.setZIndexOffset(PESO_NIVEL[i.nivel] + (on ? 10000 : 0));
    } else {
      m.setStyle(on ? { radius: 6, color: "#0F4C81", weight: 2, fillOpacity: 0.95 } : estiloPuntoGris());
      if (on) m.bringToFront();
    }
  }

  const estiloPuntoGris = () => ({ radius: 2, color: "#6B7280", weight: 0.5, fillColor: "#9CA3AF", fillOpacity: 0.55 });

  /* ---------- Mapa ---------- */
  function crearMapaBase() {
    est.mapa = TPMapa.crearMapa($("mapa"), est.estilos, { teselas: true });
    pintarLeyenda();
  }

  // La leyenda de riesgo no aplica en la vista pública (no hay puntos)
  function pintarLeyenda() {
    if (est.leyenda) est.mapa.removeControl(est.leyenda);
    est.leyenda = TPMapa.controlLeyenda(est.estilos, { riesgo: est.modo !== "publico" }).addTo(est.mapa);
  }

  function limpiarCapas() {
    if (est.capaZonas) est.mapa.removeLayer(est.capaZonas);
    if (est.capaIconos) est.mapa.removeLayer(est.capaIconos);
    if (est.capaPuntos) est.mapa.removeLayer(est.capaPuntos);
    est.capaZonas = est.capaPuntos = est.capaIconos = null;
    est.marcadores.clear();
  }

  function popupPublico(p) {
    const por = p.por_nivel_texto || {};
    const filas = NIVELES.filter((n) => por[n] != null)
      .map((n) => `<li>${TP.chipNivel(n)} <span>${esc(por[n])}</span></li>`)
      .join("");
    return `<div class="tp-popup">
      <strong class="tp-lugar">${esc(p.nombre_zona || p.id_zona)}</strong>
      <p>${TP.iconoAmenaza(p.tipo_amenaza, p.nivel_amenaza, { texto: true })}</p>
      <p>Inmuebles: <strong>${esc(p.inmuebles_texto)}</strong> · Personas: <strong>${esc(p.personas_texto)}</strong></p>
      ${p.nivel_predominante ? `<p>Nivel predominante: ${TP.chipNivel(p.nivel_predominante)}</p>` : ""}
      ${filas ? `<ul class="tp-popup-niveles">${filas}</ul>` : ""}
    </div>`;
  }

  async function dibujarZonas() {
    const m = est.estilos.modos[est.modo] || {};
    const factor = m.factor_opacidad_poligonos != null ? m.factor_opacidad_poligonos : 1;
    if (est.capaZonas) est.mapa.removeLayer(est.capaZonas);
    if (est.capaIconos) est.mapa.removeLayer(est.capaIconos);
    est.capaZonas = est.capaIconos = null;
    if (est.modo === "publico") {
      try {
        if (!est.zonasPublico) {
          const r = await fetch("/api/publico/zonas.geojson");
          if (!r.ok) throw new Error("HTTP " + r.status);
          est.zonasPublico = await r.json();
        }
      } catch (_) {
        avisar("No se pudo cargar la vista pública.");
        return;
      }
      if (est.modo !== "publico") return; // el usuario cambió de modo mientras cargaba
      // El GeoJSON público no trae cauces: se agregan desde /api/zonas
      const cauces = est.zonas.features.filter((f) => f.properties.elemento === "cauce");
      const datos = { type: "FeatureCollection", features: est.zonasPublico.features.concat(cauces) };
      est.capaZonas = TPMapa.capaZonas(datos, est.estilos, { factor, tooltip: true });
      est.capaZonas.eachLayer((l) => {
        if (l.feature.properties.elemento === "zona") l.bindPopup(popupPublico(l.feature.properties), { maxWidth: 280 });
      });
      est.capaIconos = TPMapa.capaIconosZonas(est.mapa, datos, { popup: popupPublico });
    } else {
      est.capaZonas = TPMapa.capaZonas(est.zonas, est.estilos, {
        factor,
        alClic: (f) => {
          if (f.properties.elemento !== "zona") return;
          est.filtros.zona = f.properties.id_zona;
          sincronizarControles();
          aplicarFiltros(false);
          TPMapa.encuadrarZona(est.mapa, est.zonas, f.properties.id_zona);
        },
      });
    }
    est.capaZonas.addTo(est.mapa);
    est.capaZonas.bringToBack();
    if (!est.capaIconos) {
      est.capaIconos = TPMapa.capaIconosZonas(est.mapa, est.zonas, {
        alClic: (p) => {
          est.filtros.zona = p.id_zona;
          sincronizarControles();
          aplicarFiltros(false);
          TPMapa.encuadrarZona(est.mapa, est.zonas, p.id_zona);
        },
      });
    }
    est.capaIconos.addTo(est.mapa);
  }

  /* Puntos de inmuebles según el modo (nunca en vista pública) */
  function pintarPuntos() {
    if (!est.mapa) return;
    if (est.capaPuntos) est.mapa.removeLayer(est.capaPuntos);
    est.capaPuntos = null;
    est.marcadores.clear();
    if (est.modo === "publico") return;
    const grupo = L.layerGroup();
    const ordenados = est.filtrados.slice().sort((a, b) => PESO_NIVEL[a.nivel] - PESO_NIVEL[b.nivel]);
    ordenados.forEach((i) => {
      let m;
      if (est.modo === "amenaza") {
        m = L.circleMarker([i.lat, i.lon], estiloPuntoGris());
      } else {
        m = L.marker([i.lat, i.lon], {
          icon: TPMapa.iconoNivel(i.nivel, est.estilos, false),
          zIndexOffset: PESO_NIVEL[i.nivel],
          keyboard: false, // el teclado usa la lista
        });
      }
      m._tpInm = i;
      m.bindTooltip(`${esc(i.id_inmueble)} · ${esc(i.barrio)} · ${esc(TP.numDec1(i.puntaje))} · ${esc(TP.INFO_NIVEL[i.nivel] ? TP.INFO_NIVEL[i.nivel].etiqueta : i.nivel)}`);
      m.on("mouseover", () => resaltar(i.id_inmueble, true, true));
      m.on("mouseout", () => resaltar(i.id_inmueble, false, false));
      m.on("click", () => abrirPanel(i.id_inmueble));
      est.marcadores.set(i.id_inmueble, m);
      grupo.addLayer(m);
    });
    est.capaPuntos = grupo.addTo(est.mapa);
    if (est.seleccion) pintarResalteMarcador(est.seleccion);
  }

  async function cambiarModo(modo) {
    est.modo = modo;
    document.querySelectorAll("#mapa-modos button").forEach((b) => {
      const on = b.dataset.modo === modo;
      b.classList.toggle("activo", on);
      b.setAttribute("aria-pressed", on ? "true" : "false");
    });
    est.mapa.closePopup();
    pintarLeyenda();
    await dibujarZonas();
    pintarPuntos();
  }

  // Aviso fijo de la versión publicada (sin puntos de inmuebles); vacío en el equipo local
  function avisoBase() {
    const e = $("mapa-estado");
    e.innerHTML = est.soloLocal
      ? `<div class="tp-aviso-offline" role="status">Versión publicada: se muestran las zonas de amenaza. Los puntos y las fichas de inmuebles se consultan en el equipo local de la alcaldía, con sesión de funcionario.</div>`
      : "";
    e.classList.toggle("aviso", Boolean(est.soloLocal));
  }

  function avisar(txt) {
    const e = $("mapa-estado");
    e.innerHTML = `<div class="tp-aviso-offline" role="status">${esc(txt)}</div>`;
    e.classList.add("aviso");
    setTimeout(avisoBase, 3500);
  }

  /* ---------- Panel P2 ---------- */
  function barraHtml(rotulo, valor, color) {
    const pct = Math.max(0, Math.min(100, Math.round(Number(valor) * 100)));
    return `<div class="tp-p2-barra"><span class="tp-p2-barra-rot">${esc(rotulo)}</span><span class="tp-barra tp-barra-grande" aria-hidden="true"><span style="width:${pct}%;background:${color || "var(--marca)"}"></span></span><strong>${esc(TP.numDec2(valor))}</strong></div>`;
  }

  function avisosHtml(inm) {
    const b = TP.obtenerBanderas(inm);
    const lista = [];
    if (!b.visita_vigente) lista.push(["Sin visita técnica vigente", "La última visita técnica no está vigente o no existe registro de ella."]);
    if (b.construccion_nueva_2026) lista.push(["Construcción nueva de 2026", "Se construyó después de la última actualización del censo; requiere verificación en terreno."]);
    if (b.incierto) lista.push(["Dato incierto", "Falta información reportada; el puntaje asume el peor caso."]);
    if (b.incoherencia_nivel) lista.push(["Nivel distinto del polígono", "El nivel de amenaza del inmueble no coincide con el del polígono donde cae."]);
    if (b.multiamenaza) lista.push(["Varias amenazas", "El inmueble está expuesto a más de un tipo de amenaza."]);
    if (!lista.length) return '<p class="tp-p2-nota">Sin avisos para este inmueble.</p>';
    return `<ul class="tp-avisos">${lista
      .map((a) => `<li><span class="tp-aviso-chip" tabindex="0" title="${esc(a[1])}"><span class="material-symbols-outlined" aria-hidden="true">info</span>${esc(a[0])}</span></li>`)
      .join("")}</ul>`;
  }

  function planHtml(inm) {
    let resultado = "";
    if (inm.nivel_post_plan === "reubicado") {
      resultado = '<p class="tp-p2-plan"><span class="material-symbols-outlined" aria-hidden="true">home_work</span> Se reubica: la familia sale de la zona</p>';
    } else if (inm.puntaje_post_plan != null) {
      resultado = `<p class="tp-p2-plan">Con el plan: <strong>${esc(TP.numDec1(inm.puntaje))}</strong> → <strong>${esc(TP.numDec1(inm.puntaje_post_plan))}</strong> (${TP.chipNivel(inm.nivel_post_plan)})</p>`;
    }
    return `<div class="tp-p2-medida">${TP.chipMedida(inm.medida, true)}<p>${esc(TP.descripcionHumanaMedida(inm))}</p></div>
      ${resultado}
      ${inm.justificacion_plan ? `<p class="tp-p2-nota">${esc(inm.justificacion_plan)}</p>` : ""}
      <details class="tp-p2-detalle"><summary>Ver por qué se recomienda esta medida</summary><p>${esc(inm.regla || "Sin regla registrada")}</p></details>`;
  }

  function hogaresHtml(inm) {
    const hogares = Array.isArray(inm.hogares) ? inm.hogares : [];
    const resumen = inm.hogares_resumen || null; // versión estática: solo totales, sin filas por hogar
    const n = hogares.length || (resumen && resumen.num_hogares) || (inm.atributos && inm.atributos.num_hogares) || 0;
    const stats = [
      ["Hogares", n, "home"],
      ["Personas", inm.personas, "groups"],
      ["Menores de 5", inm.menores_5, "child_care"],
      ["Adultos mayores", inm.adultos_mayores, "elderly"],
      ["Con discapacidad", inm.discapacidad, "accessible"],
    ]
      .map((s) => `<div class="tp-p2-dato"><span class="material-symbols-outlined" aria-hidden="true">${s[2]}</span><strong>${esc(TP.numEntero(s[1]))}</strong><span>${esc(s[0])}</span></div>`)
      .join("");
    const contactos = hogares
      .map(
        (h, k) =>
          `<li>Hogar ${esc(k + 1)}: ${esc(h.canal_contacto_preferido || "sin canal registrado")}${h.telefono_enmascarado ? " · " + esc(h.telefono_enmascarado) : ""}</li>`
      )
      .join("");
    const notaEstatica = resumen && resumen.nota ? `<p class="tp-p2-nota">${esc(resumen.nota)}</p>` : "";
    return `<div class="tp-p2-datos">${stats}</div>${notaEstatica}${contactos ? `<p class="tp-p2-rot">Contacto preferido</p><ul class="tp-p2-contacto">${contactos}</ul>` : ""}`;
  }

  function razonesHtml(inm) {
    const razones = Array.isArray(inm.razones) ? inm.razones : [];
    const max = Math.max(1, ...razones.map((r) => Number(r.puntos) || 0));
    const filas = razones
      .map(
        (r) =>
          `<li><div class="tp-razon-txt"><span>${esc(r.frase)}</span><strong>${esc(TP.numPuntos(r.puntos))}</strong></div><span class="tp-barra tp-barra-grande" aria-hidden="true"><span style="width:${Math.round(((Number(r.puntos) || 0) / max) * 100)}%"></span></span></li>`
      )
      .join("");
    const incierto = TP.obtenerBanderas(inm).incierto ? '<p class="tp-p2-aviso-incierto">Dato no reportado: se asumió el peor caso</p>' : "";
    return `<ul class="tp-razones">${filas || '<li class="tp-p2-nota">Sin razones registradas.</li>'}</ul>${incierto}`;
  }

  function leerVisitasExtra() {
    try {
      const v = JSON.parse(localStorage.getItem("tp_visitas_extra") || "[]");
      return Array.isArray(v) ? v : [];
    } catch (_) {
      return [];
    }
  }

  function panelHtml(inm) {
    const a = inm.atributos || {};
    const yaEsta = leerVisitasExtra().includes(inm.id_inmueble);
    return `
      <div class="tp-p2-cab">
        <div>
          <h2 id="p2-titulo">${esc(inm.id_inmueble)} · <strong class="tp-lugar">${esc(inm.barrio)}</strong> · ${esc(inm.id_zona)}</h2>
          <p class="tp-p2-sub">${TP.iconoAmenaza(inm.tipo_amenaza, a.nivel_amenaza || "", { texto: true })}</p>
        </div>
        <button type="button" class="tp-p2-cerrar" id="p2-cerrar" aria-label="Cerrar detalle del inmueble"><span class="material-symbols-outlined" aria-hidden="true">close</span></button>
      </div>
      <div class="tp-p2-cuerpo">
        <section class="tp-p2-sec tp-p2-puntaje">
          <span class="tp-p2-kpi">${esc(TP.numDec1(inm.puntaje))}</span>${TP.chipNivel(inm.nivel)}
          <p class="tp-p2-nota">${esc(TP.puntajeConBanda ? TP.puntajeConBanda(inm.puntaje, inm.nivel) : "")}</p>
          <p class="tp-p2-nota">Posición ${esc(TP.numEntero(inm.posicion))} de ${esc(TP.numEntero(inm.total_inmuebles))}</p>
        </section>
        <section class="tp-p2-sec"><h3>Por qué tiene este puntaje</h3>${razonesHtml(inm)}</section>
        <section class="tp-p2-sec"><h3>Componentes del puntaje</h3>
          ${barraHtml("Amenaza", inm.A, "#1E5AA8")}${barraHtml("Vulnerabilidad física", inm.VF, "#7B4B2A")}${barraHtml("Vulnerabilidad social", inm.VS, "#8E24AA")}
        </section>
        <section class="tp-p2-sec"><h3>Quiénes viven aquí</h3>${hogaresHtml(inm)}</section>
        <section class="tp-p2-sec"><h3>Medida del plan</h3>${planHtml(inm)}</section>
        <section class="tp-p2-sec"><h3>Avisos</h3>${avisosHtml(inm)}</section>
      </div>
      <div class="tp-p2-pie">
        <p id="p2-msg" class="tp-p2-msg" role="status" aria-live="polite"></p>
        <div class="tp-p2-botones">
          <button type="button" class="btn-primario" id="p2-ficha">Generar ficha familiar</button>
          <a class="tp-btn-secundario" href="/terreno3d.html?inmueble=${encodeURIComponent(inm.id_inmueble)}">Ver en 3D</a>
          <button type="button" class="tp-btn-secundario" id="p2-visita"${yaEsta ? " disabled" : ""}>${yaEsta ? "Ya está en visitas" : "Agregar a visitas"}</button>
        </div>
      </div>`;
  }

  async function abrirPanel(id, opciones) {
    const opts = opciones || {};
    const p = $("panel-p2");
    if (!p.classList.contains("abierto")) est.foco = document.activeElement;
    // Marca la selección en fila y marcador
    const previo = est.seleccion;
    est.seleccion = id;
    if (previo) {
      pintarResalteMarcador(previo);
      const fp = filaDe(previo);
      if (fp) fp.classList.remove("seleccionada");
    }
    pintarResalteMarcador(id);
    const f = filaDe(id);
    if (f) {
      f.classList.add("seleccionada");
      f.scrollIntoView({ block: "nearest" });
    }
    p.classList.add("abierto");
    p.setAttribute("aria-hidden", "false");
    p.innerHTML = '<div class="tp-p2-cab"><h2 id="p2-titulo">Detalle del inmueble</h2><button type="button" class="tp-p2-cerrar" id="p2-cerrar" aria-label="Cerrar detalle del inmueble"><span class="material-symbols-outlined" aria-hidden="true">close</span></button></div><div class="tp-p2-cuerpo"></div>';
    pintarCarga(p.querySelector(".tp-p2-cuerpo"), "Cargando detalle…");
    $("p2-cerrar").focus();
    try {
      const inm = await TP.apiFetch("/api/inmuebles/" + encodeURIComponent(id));
      if (est.seleccion !== id) return; // se abrió otro mientras cargaba
      p.innerHTML = panelHtml(inm);
      $("p2-cerrar").focus();
      if (opts.centrar !== false && est.mapa && inm.lat != null) {
        est.mapa.setView([inm.lat, inm.lon], Math.max(est.mapa.getZoom(), 16), { animate: true });
      }
      $("p2-ficha").addEventListener("click", () => generarFicha(inm.id_inmueble));
      $("p2-visita").addEventListener("click", () => agregarVisita(inm.id_inmueble));
    } catch (err) {
      pintarError(p.querySelector(".tp-p2-cuerpo"), err);
    }
  }

  function cerrarPanel() {
    const p = $("panel-p2");
    if (!p.classList.contains("abierto")) return;
    p.classList.remove("abierto");
    p.setAttribute("aria-hidden", "true");
    const previo = est.seleccion;
    est.seleccion = null;
    if (previo) {
      pintarResalteMarcador(previo);
      const fp = filaDe(previo);
      if (fp) fp.classList.remove("seleccionada");
    }
    if (est.foco && document.contains(est.foco)) est.foco.focus();
    est.foco = null;
  }

  function mensajePanel(txt, error) {
    const m = $("p2-msg");
    if (!m) return;
    m.textContent = txt;
    m.classList.toggle("error", Boolean(error));
  }

  // La ficha exige Bearer: se pide con apiFetch y se escribe en una pestaña nueva
  async function generarFicha(id) {
    const boton = $("p2-ficha");
    const w = window.open("", "_blank"); // se abre en el clic para evitar el bloqueo de ventanas
    boton.disabled = true;
    mensajePanel("Generando ficha…");
    try {
      let html = await TP.apiFetch("/api/ficha/" + encodeURIComponent(id));
      if (typeof html !== "string") html = String(html && html.html ? html.html : "");
      if (!w) throw new Error("ventana bloqueada");
      w.document.open();
      w.document.write(html.replace("<head>", '<head><base href="/">'));
      w.document.close();
      mensajePanel("Ficha abierta en una pestaña nueva.");
    } catch (err) {
      if (w) w.close();
      mensajePanel(err && err.message === "ventana bloqueada" ? "El navegador bloqueó la ventana: permita ventanas emergentes e intente de nuevo." : "No se pudo generar la ficha. Intente de nuevo.", true);
    } finally {
      boton.disabled = false;
    }
  }

  function agregarVisita(id) {
    const lista = leerVisitasExtra();
    if (!lista.includes(id)) lista.push(id);
    try {
      localStorage.setItem("tp_visitas_extra", JSON.stringify(lista));
      const b = $("p2-visita");
      b.disabled = true;
      b.textContent = "Ya está en visitas";
      mensajePanel(`Agregado a la agenda de visitas (${TP.numEntero(lista.length)} agregadas desde el mapa).`);
    } catch (_) {
      mensajePanel("No se pudo guardar en este navegador.", true);
    }
  }

  /* ---------- Eventos ---------- */
  function conectarEventos() {
    const ids = { localidad: "f-localidad", barrio: "f-barrio", zona: "f-zona", tipo: "f-tipo", nivel: "f-nivel", medida: "f-medida" };
    Object.keys(ids).forEach((k) =>
      $(ids[k]).addEventListener("change", (e) => {
        est.filtros[k] = e.target.value;
        if (k === "localidad") poblarBarrios();
        aplicarFiltros(true);
        if (k === "zona" && e.target.value) TPMapa.encuadrarZona(est.mapa, est.zonas, e.target.value);
      })
    );
    $("f-vulnerables").addEventListener("change", (e) => { est.filtros.vulnerables = e.target.checked; aplicarFiltros(true); });
    $("f-nuevas").addEventListener("change", (e) => { est.filtros.nuevas = e.target.checked; aplicarFiltros(true); });
    $("btn-quitar-filtros").addEventListener("click", quitarTodos);
    $("filtros-activos").addEventListener("click", (e) => {
      const b = e.target.closest("[data-quitar]");
      if (b) quitarFiltro(b.dataset.quitar);
    });
    $("lista-orden").addEventListener("change", (e) => { est.orden = e.target.value; est.visibles = PAGINA; pintarLista(); });

    const cuerpo = $("lista-cuerpo");
    cuerpo.addEventListener("click", (e) => {
      const acc = e.target.closest("[data-accion]");
      if (acc) {
        if (acc.dataset.accion === "quitar-todos") quitarTodos();
        if (acc.dataset.accion === "mas") { est.visibles += PAGINA; pintarLista(); }
        return;
      }
      const fila = e.target.closest(".tp-fila-inmueble");
      if (fila) abrirPanel(fila.dataset.id);
    });
    cuerpo.addEventListener("mouseover", (e) => {
      const fila = e.target.closest(".tp-fila-inmueble");
      if (fila) resaltar(fila.dataset.id, true, false);
    });
    cuerpo.addEventListener("mouseout", (e) => {
      const fila = e.target.closest(".tp-fila-inmueble");
      if (fila) resaltar(fila.dataset.id, false, false);
    });
    cuerpo.addEventListener("focusin", (e) => {
      const fila = e.target.closest(".tp-fila-inmueble");
      if (fila) resaltar(fila.dataset.id, true, false);
    });
    cuerpo.addEventListener("focusout", (e) => {
      const fila = e.target.closest(".tp-fila-inmueble");
      if (fila) resaltar(fila.dataset.id, false, false);
    });

    $("panel-p2").addEventListener("click", (e) => {
      if (e.target.closest("#p2-cerrar")) cerrarPanel();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") cerrarPanel();
    });

    // Pestañas Mapa | Lista bajo 1024 px y filtros plegables
    $("mapa-vistas").addEventListener("click", (e) => {
      const b = e.target.closest("button[data-vista]");
      if (!b) return;
      $("contenido").dataset.vista = b.dataset.vista;
      document.querySelectorAll("#mapa-vistas button").forEach((x) => {
        const on = x === b;
        x.classList.toggle("activo", on);
        x.setAttribute("aria-pressed", on ? "true" : "false");
      });
      if (b.dataset.vista === "mapa" && est.mapa) setTimeout(() => est.mapa.invalidateSize(), 0);
    });
    $("btn-filtros-movil").addEventListener("click", () => {
      const abierto = $("mapa-filtros").classList.toggle("abierto");
      $("btn-filtros-movil").setAttribute("aria-expanded", abierto ? "true" : "false");
      $("btn-filtros-movil").querySelector("span:last-child").textContent = abierto ? "Ocultar filtros" : "Mostrar filtros";
      if (est.mapa) setTimeout(() => est.mapa.invalidateSize(), 0);
    });

    // La altura de la cabecera puede cambiar (menú que se envuelve)
    ajustarAltura();
    window.addEventListener("resize", () => { ajustarAltura(); if (est.mapa) est.mapa.invalidateSize(); });
  }

  function ajustarAltura() {
    const h = document.getElementById("tp-header-root");
    if (h) document.documentElement.style.setProperty("--tp-header-h", h.offsetHeight + "px");
  }

  function construirModos() {
    const modos = est.estilos.modos || {};
    const claves = Object.keys(modos);
    $("mapa-modos").innerHTML = claves
      .map((k) => `<button type="button" data-modo="${esc(k)}" aria-pressed="${k === est.modo ? "true" : "false"}" class="${k === est.modo ? "activo" : ""}" title="${esc(modos[k].descripcion || "")}">${esc(modos[k].etiqueta)}</button>`)
      .join("");
    $("mapa-modos").addEventListener("click", (e) => {
      const b = e.target.closest("button[data-modo]");
      if (b && b.dataset.modo !== est.modo) cambiarModo(b.dataset.modo);
    });
  }

  /* ---------- Arranque ---------- */
  async function iniciar() {
    const raiz = $("contenido");
    if (!window.L || !window.TPMapa) {
      pintarError(raiz, new Error("sin mapa"));
      return;
    }
    ajustarAltura();
    const q = leerParametros();
    try {
      // En la versión publicada no viajan los puntos de inmuebles: quedan las zonas y sus agregados
      const pInmuebles = TP.apiFetch("/api/inmuebles").catch((e) => {
        if (!(e && e.soloLocal)) throw e;
        est.soloLocal = true;
        return [];
      });
      const pedidos = [TPMapa.cargarEstilos(), TP.apiFetch("/api/zonas"), pInmuebles];
      if (q.get("grupo")) pedidos.push(TP.apiFetch("/api/plan"));
      const [estilos, zonas, inmuebles, plan] = await Promise.all(pedidos);
      est.estilos = estilos;
      est.zonas = zonas;
      est.todos = Array.isArray(inmuebles) ? inmuebles : [];
      zonas.features.forEach((f) => {
        if (f.properties.nombre_zona) est.nombresZona[f.properties.id_zona] = f.properties.nombre_zona;
      });
      // Modo inicial: el definido como por defecto (riesgo)
      if (!estilos.modos[est.modo]) est.modo = Object.keys(estilos.modos)[0];

      // Parámetros de URL
      if (q.get("zona")) est.filtros.zona = q.get("zona");
      if (q.get("medida")) est.filtros.medida = q.get("medida");
      let encuadrarGrupo = false;
      if (q.get("grupo") && Array.isArray(plan)) {
        const g = plan.find((x) => String(x.orden) === q.get("grupo"));
        if (g) {
          est.grupo = { orden: g.orden, ids: new Set(g.ids_inmuebles || []), zona: g.id_zona, medida: g.medida };
          encuadrarGrupo = true;
        }
      }

      poblarFiltros();
      construirModos();
      conectarEventos();
      avisoBase();
      crearMapaBase();
      encuadrarTodo();
      await dibujarZonas();
      aplicarFiltros(false);

      if (q.get("inmueble") && est.todos.some((i) => i.id_inmueble === q.get("inmueble"))) {
        abrirPanel(q.get("inmueble"));
      } else if (encuadrarGrupo || est.filtros.zona || est.filtros.medida) {
        if (est.filtros.zona && !encuadrarGrupo) TPMapa.encuadrarZona(est.mapa, est.zonas, est.filtros.zona);
        else encuadrarFiltrados();
      }
    } catch (err) {
      pintarError(raiz, err);
    }
  }

  iniciar();
})();
