/* Utilidades compartidas — Territorio Previene
 * Formato es-CO, gestión de rol/token, barra superior común, estado IA local,
 * chips accesibles (§6.1) y traductor de variables a lenguaje claro (§6.4).
 */
(function () {
  "use strict";

  /* En Netlify no hay servidor Python: si /api responde 404 o no hay red,
     se sirven las respuestas ya calculadas en /estatico (datos sintéticos).
     En el sitio ciudadano publicado (<html data-sitio="publico">) se leen directo de /estatico. */
  const fetchNativo = window.fetch.bind(window);
  const cacheEstatico = {};
  const SITIO_PUBLICO = document.documentElement.dataset.sitio === "publico";

  function respuestaJson(obj, status) {
    return new Response(JSON.stringify(obj), {
      status: status || 200,
      headers: { "content-type": "application/json; charset=utf-8" },
    });
  }

  async function leerEstatico(ruta) {
    if (Object.prototype.hasOwnProperty.call(cacheEstatico, ruta)) return cacheEstatico[ruta];
    const r = await fetchNativo(ruta);
    if (!r.ok) {
      cacheEstatico[ruta] = null;
      return null;
    }
    const tipo = r.headers.get("content-type") || "";
    const dato = tipo.includes("text/html") || ruta.endsWith(".html") || ruta.endsWith(".csv")
      ? await r.text()
      : await r.json();
    cacheEstatico[ruta] = dato;
    return dato;
  }

  function coincideFiltro(valor, filtro) {
    if (!filtro) return true;
    const partes = String(filtro).split(",").map((s) => s.trim().toLowerCase()).filter(Boolean);
    return partes.includes(String(valor == null ? "" : valor).trim().toLowerCase());
  }

  function filtrarColeccion(lista, params, esPlan) {
    const soloVuln = params.get("solo_vulnerables") === "true" || params.get("solo_vulnerables") === "1";
    const soloNuevas = params.get("solo_nuevas") === "true" || params.get("solo_nuevas") === "1";
    return lista.filter((x) => {
      if (!coincideFiltro(x.id_zona, params.get("zona"))) return false;
      if (!esPlan && !coincideFiltro(x.barrio, params.get("barrio"))) return false;
      if (!esPlan && !coincideFiltro(x.localidad, params.get("localidad"))) return false;
      if (!coincideFiltro(esPlan ? x.tipo_amenaza : x.tipo_amenaza, params.get("tipo"))) return false;
      if (!esPlan && !coincideFiltro(x.nivel, params.get("nivel"))) return false;
      if (!coincideFiltro(x.medida, params.get("medida"))) return false;
      if (!esPlan && soloVuln) {
        const n = Number(x.menores_5 || 0) + Number(x.adultos_mayores || 0) + Number(x.discapacidad || 0);
        if (n <= 0) return false;
      }
      if (!esPlan && soloNuevas && !(x.banderas && x.banderas.construccion_nueva_2026)) return false;
      return true;
    });
  }

  function filtrarAlertas(datos, params) {
    const desde = params.get("desde");
    const hasta = params.get("hasta");
    if (!desde && !hasta) return datos;
    const enRango = (fecha) => {
      const d = String(fecha || "").slice(0, 10);
      if (desde && d < desde) return false;
      if (hasta && d > hasta) return false;
      return true;
    };
    const serie = (datos.serie || []).filter((s) => enRango(s.fecha_hora));
    const alertas = (datos.alertas || []).map((a) => {
      const eventos = (a.eventos || []).filter((e) => enRango(e.fecha_hora));
      return Object.assign({}, a, {
        horas_sobre_umbral: a.tiene_umbral ? eventos.length : 0,
        eventos: a.tiene_umbral ? eventos : [],
      });
    });
    return Object.assign({}, datos, { serie, alertas });
  }

  /* El paquete publicado solo trae agregados, polígonos y alertas (lista de permitidos del exportador).
     Los puntos de inmuebles, sus fichas y los datos de hogares se sirven solo desde la API local con sesión. */
  const SOLO_LOCAL = "Este dato es por inmueble y no se publica. Se consulta en el equipo local de la alcaldía, con sesión de funcionario.";

  async function noPublicado() {
    if (await servidorActivo()) return null; // con servidor propio manda su respuesta (404, etc.)
    return respuestaJson({ detail: SOLO_LOCAL, solo_local: true }, 403);
  }

  async function responderEstatico(url, opciones) {
    let abs;
    try {
      abs = new URL(url, location.origin);
    } catch (_) {
      return null;
    }
    if (!abs.pathname.startsWith("/api/") || abs.pathname === "/api/salud") return null;
    const method = String((opciones && opciones.method) || "GET").toUpperCase();
    const params = abs.searchParams;

    if (method === "POST" && abs.pathname === "/api/notificaciones/simular") {
      const mapa = await leerEstatico("/estatico/api/notificaciones/simular.json");
      let cuerpo = {};
      try {
        cuerpo = JSON.parse((opciones && opciones.body) || "{}");
      } catch (_) {}
      const id = String(cuerpo.id_zona || "").trim();
      const item = mapa && (mapa[id] || mapa[id.toUpperCase()]);
      if (item) return respuestaJson(item, 200);
    }
    if (method !== "GET") {
      return respuestaJson(
        { detail: "En la versión publicada el lote de ejemplo ya está cargado. Para modificar archivos, ábralo en el equipo local." },
        400
      );
    }

    if (/\/informe$/.test(abs.pathname) && params.get("formato") === "csv") {
      const csv = await leerEstatico("/estatico" + abs.pathname + ".csv");
      if (csv == null) return noPublicado();
      return new Response(csv, { status: 200, headers: { "content-type": "text/csv; charset=utf-8" } });
    }

    let ruta;
    if (abs.pathname.endsWith(".geojson")) ruta = "/estatico" + abs.pathname;
    else if (abs.pathname.indexOf("/api/ficha/") === 0) ruta = "/estatico" + abs.pathname + ".html";
    else ruta = "/estatico" + abs.pathname + ".json";

    const dato = await leerEstatico(ruta);
    if (dato == null) return noPublicado();

    if (typeof dato === "string") {
      const tipo = ruta.endsWith(".html") ? "text/html; charset=utf-8" : "text/plain; charset=utf-8";
      return new Response(dato, { status: 200, headers: { "content-type": tipo } });
    }

    if (abs.pathname === "/api/inmuebles" && abs.search) {
      return respuestaJson(filtrarColeccion(dato, params, false), 200);
    }
    if (abs.pathname === "/api/inmuebles.geojson" && abs.search) {
      const feats = filtrarColeccion((dato.features || []).map((f) => f.properties), params, false);
      const ids = new Set(feats.map((x) => x.id_inmueble));
      return respuestaJson(
        {
          type: "FeatureCollection",
          features: (dato.features || []).filter((f) => ids.has(f.properties && f.properties.id_inmueble)),
        },
        200
      );
    }
    if (abs.pathname === "/api/plan" && abs.search) {
      return respuestaJson(filtrarColeccion(dato, params, true), 200);
    }
    if (abs.pathname === "/api/alertas" && abs.search) {
      return respuestaJson(filtrarAlertas(dato, params), 200);
    }
    return respuestaJson(dato, 200);
  }

  window.fetch = async function (entrada, opciones) {
    const url = typeof entrada === "string" ? entrada : entrada && entrada.url;
    const esApi = typeof url === "string" && (url.startsWith("/api/") || url.indexOf("/api/") > 0 && url.indexOf(location.origin) === 0);
    if (!esApi) return fetchNativo(entrada, opciones);
    if (SITIO_PUBLICO) {
      const alt = await responderEstatico(url, opciones);
      if (alt) return alt;
      return respuestaJson({ detail: "No disponible en el sitio público." }, 404);
    }
    try {
      const resp = await fetchNativo(entrada, opciones);
      if (resp.ok || resp.status === 400 || resp.status === 401 || resp.status === 403 || resp.status === 422) return resp;
      const alt = await responderEstatico(url, opciones);
      return alt || resp;
    } catch (err) {
      const alt = await responderEstatico(url, opciones);
      if (alt) return alt;
      throw err;
    }
  };

  const fmtEntero = new Intl.NumberFormat("es-CO", { maximumFractionDigits: 0 });
  const fmtDec1 = new Intl.NumberFormat("es-CO", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  const fmtDec2 = new Intl.NumberFormat("es-CO", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

  function escapar(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function numEntero(n) {
    if (typeof n === "string" && /^<\s*\d+$/.test(n.trim())) return n.trim(); // conteo suprimido («<5»)
    if (n == null || n === "" || Number.isNaN(Number(n))) return "pendiente";
    return fmtEntero.format(Number(n));
  }

  // Suma conteos que pueden venir suprimidos («<5»): cada suprimido vale al menos 1 y la suma deja de ser exacta
  function sumaConteos(valores) {
    let minimo = 0;
    let exacto = true;
    (valores || []).forEach((v) => {
      if (v == null || v === "") return;
      if (Number.isFinite(Number(v))) minimo += Number(v);
      else {
        minimo += 1;
        exacto = false;
      }
    });
    return { minimo, exacto, texto: (exacto ? "" : "al menos ") + numEntero(minimo) };
  }

  // Totales del plan por medida. Si el plan trae conteos suprimidos, usa los totales del resumen público.
  async function totalesPorMedida(plan) {
    const tot = {};
    let exacto = true;
    (plan || []).forEach((g) => {
      const t = (tot[g.medida] = tot[g.medida] || { grupos: 0, inmuebles: [], personas: [] });
      t.grupos += 1;
      t.inmuebles.push(g.inmuebles);
      t.personas.push(g.personas);
    });
    Object.keys(tot).forEach((m) => {
      const i = sumaConteos(tot[m].inmuebles);
      const p = sumaConteos(tot[m].personas);
      exacto = exacto && i.exacto && p.exacto;
      tot[m] = { grupos: tot[m].grupos, inmuebles: i.minimo, personas: p.minimo };
    });
    if (exacto) return tot;
    const res = await apiFetch("/api/plan/resumen");
    return (res && res.por_medida) || tot;
  }

  function numDec1(n) {
    if (n == null || n === "" || Number.isNaN(Number(n))) return "pendiente";
    return fmtDec1.format(Number(n));
  }

  function numDec2(n) {
    if (n == null || n === "" || Number.isNaN(Number(n))) return "pendiente";
    return fmtDec2.format(Number(n));
  }

  function numPuntos(n) {
    if (n == null || Number.isNaN(Number(n))) return "+0";
    const v = Number(n);
    const redondeado = Math.abs(v - Math.round(v)) < 0.05 ? fmtEntero.format(Math.round(v)) : fmtDec1.format(v);
    return (v >= 0 ? "+" : "") + redondeado;
  }

  /* --- Rol y sesión (usuario y clave; token en sessionStorage `tp_token`) --- */
  const CLAVE_TOKEN = "tp_token";
  const CLAVE_NOMBRE = "tp_nombre";

  function leerTokenCrudo() {
    try {
      return sessionStorage.getItem(CLAVE_TOKEN) || "";
    } catch (_) {
      return window.TERRITORIO_TOKEN || "";
    }
  }

  function limpiarTokensViejos() {
    // Versiones anteriores guardaban un token fijo de demostración en localStorage.
    try {
      ["funcionario_token", "token", "tp_token", "token_funcionario", "territorio_token"].forEach((k) => localStorage.removeItem(k));
    } catch (_) {}
  }

  function asegurarSesionInicial(esPaginaPublica) {
    limpiarTokensViejos();
    if (esPaginaPublica) {
      window.TERRITORIO_ROL = "publico";
      window.TERRITORIO_TOKEN = "";
      return;
    }
    const tok = leerTokenCrudo();
    window.TERRITORIO_ROL = obtenerRol();
    window.TERRITORIO_TOKEN = window.TERRITORIO_ROL === "funcionario" ? tok : "";
  }

  function obtenerRol() {
    if (location.pathname.endsWith("/publico.html") || location.pathname === "/publico") {
      return "publico";
    }
    try {
      const r = localStorage.getItem("tp_rol") || localStorage.getItem("rol_vista");
      if (r === "publico") return "publico";
    } catch (_) {}
    return leerTokenCrudo() ? "funcionario" : "publico";
  }

  function obtenerToken() {
    if (obtenerRol() !== "funcionario") return "";
    return leerTokenCrudo();
  }

  window.obtenerTokenFuncionario = obtenerToken;

  function obtenerNombreUsuario() {
    try {
      return sessionStorage.getItem(CLAVE_NOMBRE) || "";
    } catch (_) {
      return "";
    }
  }

  function guardarSesion(token, nombre) {
    try {
      sessionStorage.setItem(CLAVE_TOKEN, token);
      sessionStorage.setItem(CLAVE_NOMBRE, nombre || "");
    } catch (_) {}
    marcarRol("funcionario");
  }

  function borrarSesionLocal() {
    try {
      sessionStorage.removeItem(CLAVE_TOKEN);
      sessionStorage.removeItem(CLAVE_NOMBRE);
    } catch (_) {}
    window.TERRITORIO_TOKEN = "";
  }

  function marcarRol(rol) {
    try {
      localStorage.setItem("tp_rol", rol);
      localStorage.setItem("rol_vista", rol);
      localStorage.setItem("rol", rol);
    } catch (_) {}
    window.TERRITORIO_ROL = rol;
    window.TERRITORIO_TOKEN = rol === "funcionario" ? leerTokenCrudo() : "";
  }

  function irAIngresar() {
    const volver = location.pathname + location.search;
    location.replace("/ingresar.html?volver=" + encodeURIComponent(volver));
  }

  // true si hay un servidor propio que responde (en la versión publicada sin servidor no lo hay)
  let _servidorActivo = null;
  async function servidorActivo() {
    if (SITIO_PUBLICO) return false; // el sitio ciudadano publicado no tiene servidor
    if (_servidorActivo !== null) return _servidorActivo;
    try {
      const r = await fetch("/api/salud");
      const j = r.ok ? await r.json() : null;
      _servidorActivo = Boolean(j && j.estado === "ok");
    } catch (_) {
      _servidorActivo = false;
    }
    return _servidorActivo;
  }

  // Las páginas de funcionario hacen: await TP.requiereSesion(). Si no hay sesión válida,
  // lleva a /ingresar.html?volver=… y la promesa no se resuelve (la página no sigue pintando).
  async function requiereSesion() {
    const tok = leerTokenCrudo();
    if (tok) {
      if (tok.indexOf("estatico-") === 0 && !(await servidorActivo())) {
        marcarRol("funcionario");
        return true;
      }
      try {
        const r = await fetch("/api/sesion", { headers: { Authorization: "Bearer " + tok } });
        if (r.ok) {
          const j = await r.json();
          if (j && j.rol === "funcionario") {
            if (j.nombre) {
              try { sessionStorage.setItem(CLAVE_NOMBRE, j.nombre); } catch (_) {}
            }
            marcarRol("funcionario");
            return true;
          }
        }
      } catch (_) {}
    }
    borrarSesionLocal();
    irAIngresar();
    return new Promise(() => {});
  }

  async function cerrarSesion() {
    const tok = leerTokenCrudo();
    if (tok && tok.indexOf("estatico-") !== 0) {
      try {
        await fetch("/api/sesion", { method: "DELETE", headers: { Authorization: "Bearer " + tok } });
      } catch (_) {}
    }
    borrarSesionLocal();
    marcarRol("publico");
    location.href = "/publico.html";
  }

  function establecerRol(nuevoRol, opciones) {
    const opts = opciones || {};
    if (nuevoRol === "funcionario") {
      if (!leerTokenCrudo()) {
        // Sin sesión no hay vista de funcionario: se pide usuario y clave.
        if (!opts.silencioso) irAIngresar();
        return;
      }
      marcarRol("funcionario");
    } else {
      // La sesión se conserva (para volver sin pedir la clave); solo se deja de enviar el token.
      marcarRol("publico");
    }
    if (!opts.silencioso) {
      window.dispatchEvent(new CustomEvent("cambio-rol", { detail: { rol: nuevoRol } }));
      window.dispatchEvent(new CustomEvent("rol-cambiado", { detail: { rol: nuevoRol } }));
    }
  }

  function cabecerasAuth(extra) {
    const h = Object.assign({}, extra || {});
    const tok = obtenerToken();
    if (tok) {
      h["Authorization"] = "Bearer " + tok;
    }
    return h;
  }

  async function apiFetch(url, opciones) {
    const opts = Object.assign({}, opciones || {});
    const llevabaSesion = Boolean(obtenerToken());
    opts.headers = cabecerasAuth(opts.headers);
    const resp = await fetch(url, opts);
    if (!resp.ok) {
      if (resp.status === 401 && llevabaSesion && !String(url).startsWith("/api/sesion")) {
        // La sesión venció o se cerró: se borra y se vuelve a pedir usuario y clave.
        borrarSesionLocal();
        irAIngresar();
      }
      let detail = "";
      try {
        const j = await resp.clone().json(); // incluye el aviso de «solo en el equipo local»
        if (j && typeof j.detail === "string") detail = j.detail;
      } catch (_) {}
      const err = new Error(detail || "Error HTTP " + resp.status + " en " + url);
      err.status = resp.status;
      err.detail = detail;
      err.soloLocal = detail === SOLO_LOCAL; // versión publicada: dato por inmueble, no viaja en el paquete
      throw err;
    }
    const ct = resp.headers.get("content-type") || "";
    if (ct.includes("application/json")) {
      return resp.json();
    }
    return resp.text();
  }

  /* --- Etiquetas, colores e íconos canónicos (§6) --- */
  const INFO_NIVEL = {
    critico: { etiqueta: "Crítico", clase: "nivel-critico", simbolo: "▲", color: "#B42318", texto: "#FFFFFF" },
    alto: { etiqueta: "Alto", clase: "nivel-alto", simbolo: "◆", color: "#E86A12", texto: "#1A1A1A" },
    medio: { etiqueta: "Medio", clase: "nivel-medio", simbolo: "●", color: "#F4C430", texto: "#1A1A1A" },
    bajo: { etiqueta: "Bajo", clase: "nivel-bajo", simbolo: "○", color: "#5B7A99", texto: "#FFFFFF" },
  };

  const INFO_AMENAZA = {
    inundacion: {
      etiqueta: "Inundación",
      etiquetaLarga: "Inundación por desbordamiento",
      icono: "water_drop",
      color: "#1D4ED8",
    },
    deslizamiento: {
      etiqueta: "Deslizamiento (remoción en masa)",
      etiquetaCorta: "Deslizamiento (rem. en masa)",
      etiquetaLarga: "Deslizamiento (remoción en masa) en ladera",
      icono: "landslide",
      color: "#7C2D12",
    },
    incendio_forestal: {
      etiqueta: "Incendio de cobertura vegetal",
      etiquetaCorta: "Incendio",
      etiquetaLarga: "Incendio de cobertura vegetal",
      icono: "local_fire_department",
      color: "#B91C1C",
    },
  };

  const INFO_MEDIDA = {
    mitigar: {
      etiqueta: "Mitigar",
      clase: "medida-mitigar",
      icono: "construction",
      color: "#1D4ED8",
      resumen: "Obra de mitigación en la zona y mejoramiento estructural de vivienda",
    },
    reubicar: {
      etiqueta: "Reubicar",
      clase: "medida-reubicar",
      icono: "home_work",
      color: "#6D28D9",
      resumen: "Última opción: solo riesgo crítico no mitigable con hogares habitados",
    },
    vigilar_controlar_ocupacion: {
      etiqueta: "Vigilar",
      etiquetaLarga: "Vigilar y controlar ocupación",
      clase: "medida-vigilar",
      icono: "visibility",
      color: "#B45309",
      resumen: "Visita técnica prioritaria y control de ocupación en zona de amenaza",
    },
    vigilar: {
      etiqueta: "Vigilar",
      etiquetaLarga: "Vigilar y controlar ocupación",
      clase: "medida-vigilar",
      icono: "visibility",
      color: "#B45309",
      resumen: "Visita técnica prioritaria y control de ocupación en zona de amenaza",
    },
    comunicar: {
      etiqueta: "Comunicar",
      clase: "medida-comunicar",
      icono: "campaign",
      color: "#047857",
      resumen: "Plan familiar de emergencia, rutas de evacuación y alertas tempranas",
    },
  };

  function chipNivel(nivel) {
    const info = INFO_NIVEL[nivel];
    if (!info) return `<span class="nivel">${escapar(nivel || "pendiente")}</span>`;
    return `<span class="nivel ${info.clase}">${escapar(info.etiqueta)}</span>`;
  }

  function chipMedida(medida, usarLarga) {
    const info = INFO_MEDIDA[medida];
    if (!info) return `<span class="medida">${escapar(medida || "pendiente")}</span>`;
    const txt = usarLarga && info.etiquetaLarga ? info.etiquetaLarga : info.etiqueta;
    return `<span class="medida ${info.clase}">${escapar(txt)}</span>`;
  }

  function etiquetaAmenazaHtml(tipo, corta) {
    const info = INFO_AMENAZA[tipo] || { etiqueta: tipo || "Amenaza", icono: "warning", color: "#4B5563" };
    const txt = corta && info.etiquetaCorta ? info.etiquetaCorta : info.etiqueta;
    return `<span class="inline-flex items-center gap-1 tp-amz-et"><span class="material-symbols-outlined" style="font-size:17px;color:${info.color}" aria-hidden="true">${info.icono}</span><span>${escapar(txt)}</span></span>`;
  }

  /* --- Traductor de variables del modelo a frases claras (ref/PLAN_UX_STITCH.md §6.4) ---
   * Ningún nombre técnico (nivel_amenaza_sitio, R3, Q40...) sale en la vista principal.
   */
  function fraseExplicacion(variable, inmueble, esFuncionario) {
    const r = inmueble || {};
    const nivAm = (r.nivel_amenaza || "alta").toLowerCase();
    const tipo = r.tipo_amenaza || "";

    switch (variable) {
      case "nivel_amenaza_sitio": {
        if (tipo === "inundacion") {
          if (r.distancia_cauce_m != null && r.distancia_cauce_m !== "") {
            return `Está a ${numEntero(Math.round(Number(r.distancia_cauce_m)))} m del río, en zona de amenaza ${nivAm}`;
          }
          return `Está en zona de amenaza ${nivAm} por inundación`;
        }
        if (tipo === "deslizamiento") {
          if (r.pendiente_terreno_pct != null && r.pendiente_terreno_pct !== "") {
            return `Está en una ladera con pendiente de ${numDec1(r.pendiente_terreno_pct)} %, en zona de amenaza ${nivAm}`;
          }
          return `Está en ladera con zona de amenaza ${nivAm} por deslizamiento (remoción en masa)`;
        }
        if (r.distancia_vegetacion_m != null && r.distancia_vegetacion_m !== "") {
          return `Está a ${numEntero(Math.round(Number(r.distancia_vegetacion_m)))} m de vegetación que puede incendiarse`;
        }
        return `Está en zona de amenaza ${nivAm} por incendio de cobertura vegetal`;
      }
      case "estado": {
        const est = (r.estado_estructural || "").toLowerCase();
        if (est === "malo") return "La estructura está en mal estado";
        if (est === "regular") return "La estructura está en estado regular";
        return "La estructura presenta deterioro físico";
      }
      case "material": {
        const mat = (r.material_predominante || "").toLowerCase();
        if (mat) return `La casa es de ${mat}`;
        return "El material de la vivienda es vulnerable";
      }
      case "informal":
        return "Es una ocupación informal";
      case "eventos":
      case "eventos_previos": {
        const n = r.eventos_previos != null ? Number(r.eventos_previos) : null;
        if (n === 1) return "Ha tenido 1 emergencia antes";
        if (n != null && n > 1) return `Ha tenido ${numEntero(n)} emergencias antes`;
        return "Registra emergencias previas en el sector";
      }
      case "alcantarillado":
      case "sin_alcantarillado":
        return "No tiene alcantarillado";
      case "un_piso":
        return "Tiene un solo piso (no hay a dónde subir en una inundación)";
      case "sin_muro":
        return "No tiene muro de contención";
      case "personas": {
        const p = r.personas != null ? r.personas : r.num_personas;
        if (p != null) return `Viven ${numEntero(p)} personas`;
        return "Alta ocupación de personas en la vivienda";
      }
      case "menores_5": {
        const m = r.menores_5;
        if (m === 1) return "Hay 1 niño menor de 5 años";
        if (m != null) return `Hay ${numEntero(m)} niños menores de 5 años`;
        return "Hay niños menores de 5 años";
      }
      case "adultos_mayores": {
        const a = r.adultos_mayores;
        if (a === 1) return "Hay 1 adulto mayor";
        if (a != null) return `Hay ${numEntero(a)} adultos mayores`;
        return "Hay adultos mayores en el hogar";
      }
      case "discapacidad": {
        const d = r.discapacidad != null ? r.discapacidad : r.personas_discapacidad;
        if (d === 1) return "Hay 1 persona con discapacidad";
        if (d != null) return `Hay ${numEntero(d)} personas con discapacidad`;
        return "Hay personas con discapacidad en el hogar";
      }
      case "sisben": {
        if (!esFuncionario) return "Condición socioeconómica prioritaria";
        const hogares = Array.isArray(r.hogares) ? r.hogares : [];
        const grupos = hogares.map((h) => h.grupo_sisben).filter(Boolean);
        if (grupos.includes("A")) return "El hogar está en el grupo A de SISBÉN";
        if (grupos.includes("B")) return "El hogar está en el grupo B de SISBÉN";
        if (grupos.includes("Sin encuesta")) return "El hogar no cuenta con encuesta SISBÉN";
        return "El hogar pertenece a un grupo priorizado de SISBÉN";
      }
      case "tenencia": {
        if (!esFuncionario) return "Vulnerabilidad social del hogar";
        return "La familia no tiene título de la vivienda";
      }
      default:
        return "Condición acumulada de exposición y vulnerabilidad";
    }
  }

  function descripcionHumanaMedida(inmueble) {
    const med = inmueble.medida;
    const tipo = inmueble.tipo_amenaza;
    if (med === "mitigar") {
      if (tipo === "inundacion") return "Obra de control del cauce y mejoramiento estructural de vivienda";
      if (tipo === "deslizamiento") return "Muro de contención, drenaje pluvial y mejoramiento de vivienda";
      return "Franja cortafuego, manejo vegetal y mejoramiento de vivienda";
    }
    if (med === "reubicar") {
      return "Reubicación concertada por riesgo crítico no mitigable (última opción)";
    }
    if (med === "vigilar_controlar_ocupacion" || med === "vigilar") {
      const b = obtenerBanderas(inmueble);
      if (b.construccion_nueva_2026 && !b.visita_vigente) {
        return "Construcción de 2026 sin visita técnica: inspección prioritaria y control";
      }
      return "Amenaza alta sin visita técnica vigente: inspección en terreno";
    }
    return "Comunicación preventiva, plan familiar de emergencia y alertas tempranas";
  }

  function limpiarTextoReglaSinCodigo(texto) {
    if (!texto) return "";
    return String(texto).replace(/^R[1-5]\s*:\s*/i, "").replace(/->/g, "→");
  }

  function obtenerBanderas(inm) {
    const b = inm && inm.banderas ? inm.banderas : inm || {};
    return {
      incierto: Boolean(b.incierto ?? inm?.incierto),
      construccion_nueva_2026: Boolean(b.construccion_nueva_2026 ?? inm?.construccion_nueva_2026),
      visita_vigente: Boolean(b.visita_vigente ?? inm?.visita_vigente),
      incoherencia_nivel: Boolean(b.incoherencia_nivel ?? inm?.incoherencia_nivel),
      multiamenaza: Boolean(b.multiamenaza ?? inm?.multiamenaza),
    };
  }

  /* --- Perfil de tarea (localStorage tp_perfil) --- */
  const PERFILES = {
    planear: { texto: "Planear", entrada: "/index.html" },
    datos: { texto: "Datos", entrada: "/calidad.html" },
    decidir: { texto: "Decidir", entrada: "/resumen.html" },
    campo: { texto: "Campo", entrada: "/campo.html" },
  };

  function obtenerPerfil() {
    try {
      const p = localStorage.getItem("tp_perfil");
      return PERFILES[p] ? p : null;
    } catch (_) {
      return null;
    }
  }

  function establecerPerfil(p) {
    if (!PERFILES[p]) return;
    try {
      localStorage.setItem("tp_perfil", p);
    } catch (_) {}
    establecerRol("funcionario");
  }

  /* --- Bandas del puntaje, ayudas y avisos comunes --- */
  const BANDAS = [
    { nivel: "critico", texto: "Crítico", desde: 70 },
    { nivel: "alto", texto: "Alto", desde: 55 },
    { nivel: "medio", texto: "Medio", desde: 40 },
    { nivel: "bajo", texto: "Bajo", desde: 0 },
  ];

  const RANGO_BANDA = {
    critico: "70 o más",
    alto: "55 a 69,9",
    medio: "40 a 54,9",
    bajo: "menos de 40",
  };

  function puntajeConBanda(puntaje, nivel) {
    const info = INFO_NIVEL[nivel];
    const etiqueta = info ? info.etiqueta : nivel || "";
    const rango = RANGO_BANDA[nivel];
    return `${numDec1(puntaje)} de 100 · ${etiqueta}${rango ? " (" + rango + ")" : ""}`;
  }

  function ayudaBandasHtml() {
    return `<details class="tp-ayuda"><summary>¿Qué significa cada nivel?</summary><p>Crítico: 70 o más de 100 · Alto: 55 a 69,9 · Medio: 40 a 54,9 · Bajo: menos de 40. El puntaje combina amenaza y vulnerabilidad del inmueble.</p></details>`;
  }

  // Redacción de los supuestos por confirmar con Ángel (DISENO §3.4 y §12).
  function supuestosMetaHtml() {
    return `<details class="tp-ayuda tp-supuestos"><summary>Supuestos de esta meta</summary><ul>
      <li>Efecto completo: cada medida cambia las condiciones del inmueble como está previsto (por ejemplo, limpiar o canalizar el cauce baja la amenaza un escalón; el mejoramiento deja la vivienda en buen estado).</li>
      <li>Mitad del efecto: la mitad de ese cambio (medio escalón; la vivienda queda en estado regular).</li>
      <li>Las construcciones 2026 sin visita no bajan de nivel hasta que se visiten.</li>
      <li>Reubicar es la última opción y se cuenta aparte: son personas que salen de la zona, no riesgo cero.</li>
      <li>Estos efectos son supuestos declarados y se pueden ajustar en la configuración.</li>
    </ul></details>`;
  }

  function chipIncendioPendiente() {
    return `<span class="tp-chip-pendiente" title="Solo incendio de cobertura vegetal. Factor 1,00: es la amenaza con más viviendas destruidas por cada 100 inmuebles (24,44). Material, estado y distancia a la vegetación no recogen esa intensidad, así que su amenaza parte del máximo. Inundación y deslizamiento (remoción en masa) no usan este factor.">Incendio: factor de severidad aplicado (decisión 9 dic 2026)</span>`;
  }

  function mensajeError(err) {
    const st = err && err.status;
    const detail = err && typeof err.detail === "string" ? err.detail : "";
    if (detail && !/failed to fetch|error http/i.test(detail)) return detail;
    const msg = String((err && err.message) || err || "");
    if (st === 401 || st === 403) {
      return "Esta pantalla es para funcionarios. Si es ciudadano, vea cómo está su barrio.";
    }
    if (st === 404) {
      return "Todavía no hay resultados calculados. Pida al equipo de datos que apruebe un lote.";
    }
    if ((err && err.name === "TypeError") || /failed to fetch|networkerror|load failed/i.test(msg)) {
      return "No hay conexión con el servidor. Revise la red e intente de nuevo.";
    }
    return "Algo falló al cargar los datos. Intente de nuevo.";
  }

  function renderPie() {
    if (document.querySelector("footer.tp-pie") || !document.body) return;
    const f = document.createElement("footer");
    f.className = "tp-pie no-print";
    f.textContent = "Datos sintéticos de demostración · Incendio: factor de severidad aplicado (decisión 9 dic 2026). No aplica a inundación ni a deslizamiento (remoción en masa).";
    document.body.appendChild(f);
    cargarDemoSiActiva();
  }

  /* --- Recorrido de demo: se carga solo si está activo (?demo=1 o sessionStorage) --- */
  function cargarDemoSiActiva() {
    try {
      if (/[?&]demo=1(&|$)/.test(location.search)) sessionStorage.setItem("tp_demo", "1");
      if (sessionStorage.getItem("tp_demo") !== "1") return;
    } catch (_) {
      return;
    }
    if (window.__tpDemo || document.querySelector('script[data-tp-demo], script[src*="/js/demo.js"]')) return;
    const s = document.createElement("script");
    s.src = "/js/demo.js";
    s.defer = true;
    s.setAttribute("data-tp-demo", "1");
    document.head.appendChild(s);
  }

  /* --- Barra superior común --- */
  const MENUS = {
    planear: [
      { id: "tablero", texto: "Tablero", href: "/index.html", icono: "dashboard" },
      { id: "mapa", texto: "Mapa", href: "/mapa.html", icono: "map" },
      { id: "plan", texto: "Plan", href: "/plan.html", icono: "assignment" },
      { id: "alertas", texto: "Alertas", href: "/alertas.html", icono: "notifications_active" },
      { id: "datos", texto: "Datos", href: "/calidad.html", icono: "fact_check" },
      { id: "publicar", texto: "Publicar", href: "/publicar.html", icono: "public" },
    ],
    datos: [
      { id: "datos", texto: "Datos", href: "/calidad.html", icono: "fact_check" },
      { id: "versiones", texto: "Versiones", href: "/calidad.html#versiones", icono: "history" },
      { id: "publicar", texto: "Publicar", href: "/publicar.html", icono: "public" },
      { id: "mapa", texto: "Mapa", href: "/mapa.html", icono: "map" },
      { id: "tablero", texto: "Tablero", href: "/index.html", icono: "dashboard" },
    ],
    decidir: [
      { id: "resumen", texto: "Resumen", href: "/resumen.html", icono: "insights" },
      { id: "plan", texto: "Plan", href: "/plan.html", icono: "assignment" },
      { id: "mapa", texto: "Mapa", href: "/mapa.html", icono: "map" },
    ],
    campo: [
      { id: "visitas", texto: "Agenda", href: "/campo.html", icono: "directions_walk" },
      { id: "mapa", texto: "Mapa", href: "/mapa.html", icono: "map" },
      { id: "alertas", texto: "Alertas", href: "/alertas.html", icono: "notifications_active" },
    ],
  };

  /* Cabecera de la vista ciudadana (la que se publica en internet): logo, «Mi barrio» y «Terreno 3D».
     No enlaza pantallas de funcionario: ese acceso existe solo en el equipo local de la alcaldía. */
  function renderCabeceraPublica(paginaActiva) {
    const contenedor = document.getElementById("tp-header-root") || document.querySelector("header.tp-header");
    if (!contenedor) return;
    contenedor.classList.add("tp-header");
    if (!document.querySelector("a.tp-skip") && document.body) {
      const skip = document.createElement("a");
      skip.className = "tp-skip";
      skip.href = "#contenido";
      skip.textContent = "Saltar al contenido";
      document.body.insertBefore(skip, document.body.firstChild);
    }
    const items = [
      { id: "barrio", texto: "Mi barrio", href: "/publico.html", icono: "home" },
      { id: "terreno", texto: "Terreno 3D", href: "/terreno3d.html?vista=publica", icono: "landscape" },
    ];
    const navHtml = items
      .map((it) => {
        const act = it.id === paginaActiva;
        return `<a href="${it.href}" class="${act ? "activo" : ""}" ${act ? 'aria-current="page"' : ""}><span class="material-symbols-outlined" aria-hidden="true">${it.icono}</span><span>${it.texto}</span></a>`;
      })
      .join("");
    contenedor.innerHTML = `
      <div class="tp-header-inner">
        <div class="tp-brand-nav">
          <a class="tp-brand" href="/publico.html">
            <img class="tp-logo" src="/img/alcaldia.png" alt="Alcaldía de Barranquilla">
            <span class="tp-brand-text">
              <span class="tp-brand-nombre">Territorio Previene</span>
              <span class="tp-brand-sub">Prototipo · datos sintéticos</span>
            </span>
          </a>
          <nav class="tp-nav" aria-label="Navegación de la vista ciudadana">${navHtml}</nav>
        </div>
        <div class="tp-header-actions">
          <span class="tp-chip-vista tp-chip-vista--publica" id="tp-chip-vista"><span aria-hidden="true">○</span> Vista pública · datos por zona</span>
        </div>
      </div>`;
  }

  function renderBarraSuperior(paginaActiva, opciones) {
    const opts = opciones || {};
    const contenedor = document.getElementById("tp-header-root") || document.querySelector("header.tp-header");
    if (!contenedor) return;

    const rol = obtenerRol();
    const perfil = obtenerPerfil();
    const incluirPreguntar = Boolean(opts.incluirPreguntar);

    // Enlace «Saltar al contenido» (una sola vez, antes del encabezado)
    if (!document.querySelector("a.tp-skip") && document.body) {
      const skip = document.createElement("a");
      skip.className = "tp-skip";
      skip.href = "#contenido";
      skip.textContent = "Saltar al contenido";
      document.body.insertBefore(skip, document.body.firstChild);
    }

    const items = (MENUS[perfil] || MENUS.planear).concat([
      { id: "terreno", texto: "Terreno 3D", href: "/terreno3d.html", icono: "landscape" },
    ]);

    const navHtml = items
      .map((it) => {
        const act = it.id === paginaActiva;
        const icono = it.icono
          ? `<span class="material-symbols-outlined" aria-hidden="true">${it.icono}</span>`
          : "";
        return `<a href="${it.href}" class="${act ? "activo" : ""}" ${act ? 'aria-current="page"' : ""}>${icono}<span>${it.texto}</span></a>`;
      })
      .join("");

    const chipVistaHtml =
      rol === "publico"
        ? `<span class="tp-chip-vista tp-chip-vista--publica" id="tp-chip-vista"><span aria-hidden="true">○</span> Vista pública · datos agregados</span>`
        : `<span class="tp-chip-vista tp-chip-vista--funcionario" id="tp-chip-vista"><span aria-hidden="true">●</span> Vista funcionario${perfil ? " · " + PERFILES[perfil].texto : ""}</span>`;

    const botonPreguntarHtml = incluirPreguntar
      ? `<button type="button" id="btn-preguntar" class="tp-btn-preguntar ia-no-disponible" data-abrir-asistente aria-label="Abrir asistente Pregúntele al plan">
           <span class="material-symbols-outlined" style="font-size:18px" aria-hidden="true">chat</span>
           <span>Preguntar</span>
         </button>`
      : "";

    contenedor.innerHTML = `
      <div class="tp-header-inner">
        <div class="tp-brand-nav">
          <a class="tp-brand" href="/inicio.html">
            <img class="tp-logo" src="/img/alcaldia.png" alt="Alcaldía de Barranquilla">
            <span class="tp-brand-text">
              <span class="tp-brand-nombre">Territorio Previene</span>
              <span class="tp-brand-sub">Gestión del Riesgo · Barranquilla</span>
            </span>
          </a>
          <nav class="tp-nav" aria-label="Navegación principal">
            ${navHtml}
          </nav>
        </div>
        <div class="tp-header-actions" data-acciones-header>
          ${chipVistaHtml}
          <a class="tp-btn-cambiar" href="/inicio.html"><span class="material-symbols-outlined" aria-hidden="true">swap_horiz</span> Cambiar tarea</a>
          ${rol === "funcionario" && obtenerToken() ? `<span class="tp-usuario" id="tp-usuario-nombre" style="font-size:.875rem;font-weight:600;color:#374151">${escapar(obtenerNombreUsuario())}</span><button type="button" id="tp-btn-salir" class="tp-btn-cambiar" style="min-height:44px"><span class="material-symbols-outlined" aria-hidden="true">logout</span> Salir</button>` : ""}
          ${botonPreguntarHtml}
        </div>
      </div>
      <div class="tp-contexto">
        <span id="tp-lote-badge" class="tp-lote-badge" aria-live="polite">
          <span class="tp-dot-ok" aria-hidden="true"></span>
          <span>Cargando lote…</span>
        </span>
        <span id="chip-estado-ia-header" class="tp-ia-chip ia-no-disponible" data-indicador-ia="1"></span>
        <label class="tp-rol-label" for="selector-rol">
          <span>Ver como</span>
          <select id="selector-rol" class="tp-rol-select" aria-label="Ver como">
            <option value="funcionario" ${rol === "funcionario" ? "selected" : ""}>Funcionario</option>
            <option value="publico" ${rol === "publico" ? "selected" : ""}>Ciudadanía</option>
          </select>
        </label>
      </div>
    `;

    const btnSalir = document.getElementById("tp-btn-salir");
    if (btnSalir) btnSalir.addEventListener("click", () => cerrarSesion());

    const sel = document.getElementById("selector-rol");
    if (sel) {
      sel.addEventListener("change", () => {
        const nuevo = sel.value;
        establecerRol(nuevo);
        if (nuevo === "funcionario" && !obtenerToken()) return; // va a ingresar.html
        if (nuevo === "publico") {
          // Las vistas de funcionario redirigen a la vista ciudadana obligatoria C1
          if (["tablero", "mapa", "plan", "visitas", "resumen", "inicio"].includes(paginaActiva)) {
            location.href = "/publico.html";
            return;
          }
        }
        actualizarEstadoHeader();
        if (typeof opts.onCambioRol === "function") {
          opts.onCambioRol(nuevo);
        }
      });
    }

    // Escuchar navegación desde los botones del panel P7 Asistente IA
    window.addEventListener("navegar-asistente", (ev) => {
      const ruta = ev?.detail?.ruta;
      if (ruta && !ruta.startsWith("#")) {
        location.href = ruta;
      }
    });

    actualizarEstadoHeader();
    renderPie();
    cargarDemoSiActiva();
    // Con la sesión validada la barra se pinta tras un await: el asistente la conecta de nuevo
    if (window.AsistenteIA && document.readyState !== "loading") {
      try { window.AsistenteIA.inicializar(); } catch (_) {}
    }
  }

  async function actualizarEstadoHeader() {
    const badgeLote = document.getElementById("tp-lote-badge");
    const chipIA = document.getElementById("chip-estado-ia-header");
    const btnPreg = document.getElementById("btn-preguntar") || document.getElementById("btn-abrir-asistente-ia");
    const rol = obtenerRol();
    const token = obtenerToken();

    // 1. Estado del lote desde la API
    if (badgeLote) {
      try {
        let d;
        if (rol === "funcionario" && token) {
          let idLote = "sample";
          try {
            const l = await apiFetch("/api/lotes");
            const lista = (l && l.lotes) || [];
            const aprob = lista.filter((x) => x.estado === "aprobado").pop();
            const elegido = aprob || lista[lista.length - 1];
            if (elegido && elegido.id) idLote = elegido.id;
          } catch (_) {}
          d = await apiFetch("/api/lotes/" + encodeURIComponent(idLote) + "/calidad");
        } else {
          d = await apiFetch("/api/publico/calidad");
        }
        const lote = d.lote && typeof d.lote === "object" ? d.lote : {};
        const loteId = d.lote_id || lote.id || (typeof d.lote === "string" ? d.lote : "sample");
        const aprobado = (d.estado || lote.estado) === "aprobado";
        const nombre = loteId === "sample" ? "lote de ejemplo" : "lote " + loteId;
        badgeLote.innerHTML = `
          <span class="${aprobado ? "tp-dot-ok" : "tp-dot-warn"}" aria-hidden="true"></span>
          <span>${aprobado ? "Datos aprobados" : "Datos en revisión"} · ${escapar(nombre)}</span>
        `;
      } catch (_) {
        badgeLote.innerHTML = `<span class="tp-dot-ok" aria-hidden="true"></span><span>Datos locales activos</span>`;
      }
    }

    // 2. Estado de IA local desde GET /api/ia/estado (solo funcionario con token)
    if (rol !== "funcionario" || !token) {
      if (chipIA) chipIA.classList.add("ia-no-disponible");
      if (btnPreg) btnPreg.classList.add("ia-no-disponible");
      return;
    }

    try {
      const est = await apiFetch("/api/ia/estado");
      const modeloCorto = String(est.modelo_texto || "Qwen3 4B")
        .replace(/_INST|_Q4_K_M|_Q4_0|_Q4$/g, "")
        .replace(/_/g, " ") + (est.adaptador_lora ? " con adaptador LoRA" : "");
      const chip = est.chip || "equipo local";
      const texto = est.activo
        ? "IA local en este equipo · 0 envíos a internet"
        : "IA local apagada en este equipo";
      if (chipIA) {
        chipIA.classList.remove("ia-no-disponible");
        chipIA.title = `${modeloCorto} · ${chip}`;
        chipIA.innerHTML = `<span class="tp-dot-ok" style="${est.activo ? "" : "background:#6B7280"}" aria-hidden="true"></span><span>${escapar(texto)}</span>`;
      }
      if (btnPreg) {
        btnPreg.classList.remove("ia-no-disponible");
      }
    } catch (_) {
      // Si /api/ia/estado falla, ocultar indicador y botón Preguntar (Regla 5)
      if (chipIA) chipIA.classList.add("ia-no-disponible");
      if (btnPreg) btnPreg.classList.add("ia-no-disponible");
    }
  }

  /* Configuración común de Tailwind para las pantallas basadas en Stitch */
  function aplicarConfigTailwind() {
    if (typeof window.tailwind === "undefined") return;
    window.tailwind.config = {
      darkMode: "class",
      theme: {
        extend: {
          colors: {
            primary: "#0F4C81",
            "primary-container": "#0F4C81",
            "on-primary": "#FFFFFF",
            "primary-fixed": "#D2E4FF",
            surface: "#F7F8FA",
            background: "#F7F8FA",
            "surface-bright": "#F7F8FA",
            "surface-container-lowest": "#FFFFFF",
            "surface-container-low": "#F2F4F6",
            "surface-container": "#EDEEF0",
            "surface-container-high": "#E7E8EA",
            "on-surface": "#111827",
            "on-background": "#111827",
            "on-surface-variant": "#4B5563",
            "outline-variant": "#E5E7EB",
            outline: "#6B7280",
            "error-container": "#FEF2F2",
            "on-error-container": "#B42318",
          },
          fontFamily: {
            sans: ["Public Sans", "system-ui", "-apple-system", "sans-serif"],
          },
        },
      },
    };
  }


  /* ===== Bloque VISUAL (ajustes v2): nombres, colores e íconos de amenaza ===== */
  const AMENAZA_VISUAL = {
    inundacion: { nombre: "Inundación", corto: "Inundación", icono: "water_drop", alta: "#1D4ED8", media: "#93C5FD", borde: "#1E3A8A" },
    deslizamiento: { nombre: "Deslizamiento (remoción en masa)", corto: "Deslizamiento (rem. en masa)", icono: "landslide", alta: "#7C2D12", media: "#D6A77A", borde: "#7C2D12" },
    incendio_forestal: { nombre: "Incendio de cobertura vegetal", corto: "Incendio", icono: "local_fire_department", alta: "#B91C1C", media: "#F87171", borde: "#B91C1C" },
  };

  function claveAmenaza(tipo) {
    const t = String(tipo || "").toLowerCase();
    if (t === "incendio") return "incendio_forestal";
    return t;
  }

  function nombreAmenaza(tipo, corto) {
    const v = AMENAZA_VISUAL[claveAmenaza(tipo)];
    if (!v) return tipo ? String(tipo) : "Amenaza";
    return corto ? v.corto : v.nombre;
  }

  // Color por tipo e intensidad: alta = tono intenso; media/baja = tono claro de la misma familia
  function colorAmenaza(tipo, intensidad) {
    const v = AMENAZA_VISUAL[claveAmenaza(tipo)];
    if (!v) return "#4B5563";
    return String(intensidad || "alta").toLowerCase() === "alta" ? v.alta : v.media;
  }

  // Color del borde/trazo del ícono (siempre con contraste sobre blanco)
  function colorTrazoAmenaza(tipo, intensidad) {
    const v = AMENAZA_VISUAL[claveAmenaza(tipo)];
    if (!v) return "#4B5563";
    return String(intensidad || "alta").toLowerCase() === "alta" ? v.alta : v.borde === v.alta ? v.alta : v.borde;
  }

  /* HTML del ícono de amenaza. opciones: { tamano (px), texto (true muestra el nombre), corto, soloIcono }
   * Siempre lleva texto accesible («Incendio, amenaza alta»). */
  function iconoAmenaza(tipo, intensidad, opciones) {
    const o = opciones || {};
    const v = AMENAZA_VISUAL[claveAmenaza(tipo)] || { icono: "warning" };
    const int = intensidad ? String(intensidad).toLowerCase() : "";
    const color = colorAmenaza(tipo, int || "alta");
    const tam = o.tamano || 18;
    const nombre = nombreAmenaza(tipo, o.corto);
    const acc = `${nombreAmenaza(tipo)}${int ? ", amenaza " + int : ""}`;
    const glifo = `<span class="material-symbols-outlined tp-amz-ico" style="font-size:${tam}px;color:${color}" aria-hidden="true">${v.icono}</span>`;
    if (o.texto) {
      return `<span class="tp-amz" style="--amz:${color}">${glifo}<span class="tp-amz-txt">${escapar(nombre)}${int ? ` <span class="tp-amz-int">· amenaza ${escapar(int)}</span>` : ""}</span></span>`;
    }
    return `<span class="tp-amz" style="--amz:${color}" title="${escapar(acc)}">${glifo}<span class="tp-sr">${escapar(acc)}</span></span>`;
  }

  // Marcador circular (fondo blanco, borde del color de intensidad) para los mapas
  function htmlMarcadorAmenaza(tipo, intensidad, etiqueta) {
    const v = AMENAZA_VISUAL[claveAmenaza(tipo)] || { icono: "warning" };
    const col = colorAmenaza(tipo, intensidad);
    const acc = `${nombreAmenaza(tipo)}, amenaza ${intensidad || "alta"}`;
    return `<span class="tp-amz-pin" style="border-color:${col};color:${col}" title="${escapar(acc)}"><span class="material-symbols-outlined" aria-hidden="true">${v.icono}</span><span class="tp-sr">${escapar(acc)}</span></span>${etiqueta ? `<span class="tp-amz-pin-et">${etiqueta}</span>` : ""}`;
  }

  // Chip/opción de filtro por tipo de amenaza (ícono + color + nombre)
  function chipAmenazaFiltro(tipo) {
    return iconoAmenaza(tipo, "alta", { texto: true });
  }

  // Grupo de botones-filtro por tipo de amenaza: cada uno con su ícono y su color (incendio en rojo)
  function chipsAmenazaHtml(tipos, actual, rotulo) {
    const una = (valor, inner, col) => {
      const on = (actual || "") === valor;
      return `<button type="button" class="tp-chip-amz${on ? " activo" : ""}" data-tipo="${escapar(valor)}" aria-pressed="${on}" style="--amz:${col}">${inner}</button>`;
    };
    return `<div class="tp-chips-amz" role="group" aria-label="${escapar(rotulo || "Tipo de amenaza")}">` +
      una("", `<span>Todas</span>`, "#374151") +
      tipos.map((t) => una(t, iconoAmenaza(t, "alta", { texto: true }), colorAmenaza(t, "alta"))).join("") + `</div>`;
  }

  // Reemplaza un <select> de tipo de amenaza por botones con ícono y color. El select sigue siendo la fuente
  // del valor (se mantiene en el DOM, oculto) para no tocar la lógica de filtros de cada pantalla.
  function chipsAmenazaDesdeSelect(sel, rotulo) {
    if (!sel) return;
    const previo = sel.parentNode.querySelector(".tp-chips-amz");
    if (previo) previo.remove();
    const tipos = Array.from(sel.options).map((o) => o.value).filter(Boolean);
    sel.insertAdjacentHTML("afterend", chipsAmenazaHtml(tipos, sel.value, rotulo));
    sel.hidden = true; // el valor sigue en el select; los botones lo manejan
    const grupo = sel.parentNode.querySelector(".tp-chips-amz");
    const sync = () => grupo.querySelectorAll("[data-tipo]").forEach((b) => {
      const on = b.dataset.tipo === sel.value;
      b.classList.toggle("activo", on);
      b.setAttribute("aria-pressed", on ? "true" : "false");
    });
    sel._tpSync = sync;
    grupo.addEventListener("click", (ev) => {
      const b = ev.target.closest("[data-tipo]");
      if (!b) return;
      sel.value = b.dataset.tipo;
      sel.dispatchEvent(new Event("change", { bubbles: true }));
      sync();
    });
    sel.addEventListener("change", sync);
  }
  /* ===== Fin bloque VISUAL ===== */

  window.TP = {
    escapar,
    numEntero,
    numDec1,
    numDec2,
    numPuntos,
    asegurarSesionInicial,
    obtenerRol,
    obtenerToken,
    requiereSesion,
    cerrarSesion,
    guardarSesion,
    obtenerNombreUsuario,
    servidorActivo,
    establecerRol,
    obtenerPerfil,
    establecerPerfil,
    renderPie,
    mensajeError,
    sumaConteos,
    totalesPorMedida,
    SOLO_LOCAL,
    BANDAS,
    puntajeConBanda,
    ayudaBandasHtml,
    supuestosMetaHtml,
    chipIncendioPendiente,
    cabecerasAuth,
    apiFetch,
    INFO_NIVEL,
    INFO_AMENAZA,
    INFO_MEDIDA,
    chipNivel,
    chipMedida,
    etiquetaAmenazaHtml,
    nombreAmenaza,
    iconoAmenaza,
    colorAmenaza,
    colorTrazoAmenaza,
    htmlMarcadorAmenaza,
    chipAmenazaFiltro,
    chipsAmenazaHtml,
    chipsAmenazaDesdeSelect,
    AMENAZA_VISUAL,
    fraseExplicacion,
    descripcionHumanaMedida,
    limpiarTextoReglaSinCodigo,
    obtenerBanderas,
    renderBarraSuperior,
    renderCabeceraPublica,
    actualizarEstadoHeader,
    aplicarConfigTailwind,
  };
})();
