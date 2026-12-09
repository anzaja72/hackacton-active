/* Utilidades compartidas — Territorio Previene
 * Formato es-CO, gestión de rol/token, barra superior común, estado IA local,
 * chips accesibles (§6.1) y traductor de variables a lenguaje claro (§6.4).
 */
(function () {
  "use strict";

  const TOKEN_DEMO = "demo-territorio-previene";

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
    if (n == null || n === "" || Number.isNaN(Number(n))) return "pendiente";
    return fmtEntero.format(Number(n));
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

  /* --- Rol y Token --- */
  function asegurarSesionInicial(esPaginaPublica) {
    try {
      if (esPaginaPublica) {
        return;
      }
      const rolGuardado = localStorage.getItem("tp_rol") || localStorage.getItem("rol_vista");
      if (!rolGuardado) {
        establecerRol("funcionario", { silencioso: true });
      } else if (rolGuardado === "funcionario") {
        const tok =
          localStorage.getItem("funcionario_token") ||
          localStorage.getItem("tp_token") ||
          localStorage.getItem("token") ||
          TOKEN_DEMO;
        guardarTokenEnStorage(tok);
      } else {
        window.TERRITORIO_ROL = "publico";
        window.TERRITORIO_TOKEN = "";
      }
    } catch (_) {
      window.TERRITORIO_ROL = esPaginaPublica ? "publico" : "funcionario";
      window.TERRITORIO_TOKEN = esPaginaPublica ? "" : TOKEN_DEMO;
    }
  }

  function guardarTokenEnStorage(tok) {
    try {
      localStorage.setItem("tp_rol", "funcionario");
      localStorage.setItem("rol_vista", "funcionario");
      localStorage.setItem("rol", "funcionario");
      localStorage.setItem("funcionario_token", tok);
      localStorage.setItem("tp_token", tok);
      localStorage.setItem("token", tok);
    } catch (_) {}
    window.TERRITORIO_ROL = "funcionario";
    window.TERRITORIO_TOKEN = tok;
  }

  function obtenerRol() {
    if (location.pathname.endsWith("/publico.html") || location.pathname === "/publico") {
      return "publico";
    }
    try {
      const r = localStorage.getItem("tp_rol") || localStorage.getItem("rol_vista") || window.TERRITORIO_ROL;
      return r === "publico" ? "publico" : "funcionario";
    } catch (_) {
      return window.TERRITORIO_ROL || "funcionario";
    }
  }

  function obtenerToken() {
    if (obtenerRol() !== "funcionario") return "";
    try {
      return (
        localStorage.getItem("funcionario_token") ||
        localStorage.getItem("tp_token") ||
        localStorage.getItem("token") ||
        window.TERRITORIO_TOKEN ||
        TOKEN_DEMO
      );
    } catch (_) {
      return window.TERRITORIO_TOKEN || TOKEN_DEMO;
    }
  }

  window.obtenerTokenFuncionario = obtenerToken;

  function establecerRol(nuevoRol, opciones) {
    const opts = opciones || {};
    if (nuevoRol === "funcionario") {
      guardarTokenEnStorage(opts.token || TOKEN_DEMO);
    } else {
      try {
        localStorage.setItem("tp_rol", "publico");
        localStorage.setItem("rol_vista", "publico");
        localStorage.setItem("rol", "publico");
        localStorage.removeItem("funcionario_token");
        localStorage.removeItem("tp_token");
        localStorage.removeItem("token");
      } catch (_) {}
      window.TERRITORIO_ROL = "publico";
      window.TERRITORIO_TOKEN = "";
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
    opts.headers = cabecerasAuth(opts.headers);
    const resp = await fetch(url, opts);
    if (!resp.ok) {
      const err = new Error("Error HTTP " + resp.status + " en " + url);
      err.status = resp.status;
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
      icono: "water",
      color: "#1E5AA8",
    },
    deslizamiento: {
      etiqueta: "Deslizamiento",
      etiquetaLarga: "Deslizamiento en ladera",
      icono: "landslide",
      color: "#7B4B2A",
    },
    incendio_forestal: {
      etiqueta: "Incendio de cobertura vegetal",
      etiquetaCorta: "Incendio vegetal",
      etiquetaLarga: "Incendio de cobertura vegetal",
      icono: "local_fire_department",
      color: "#8E24AA",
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
    return `<span class="inline-flex items-center gap-1"><span class="material-symbols-outlined" style="font-size:17px;color:${info.color}" aria-hidden="true">${info.icono}</span><span>${escapar(txt)}</span></span>`;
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
          return `Está en ladera con zona de amenaza ${nivAm} por deslizamiento`;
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

  /* --- Barra superior común --- */
  function renderBarraSuperior(paginaActiva, opciones) {
    const opts = opciones || {};
    const contenedor = document.getElementById("tp-header-root") || document.querySelector("header.tp-header");
    if (!contenedor) return;

    const rol = obtenerRol();
    const incluirPreguntar = Boolean(opts.incluirPreguntar);

    const items = [
      { id: "tablero", texto: "Tablero", href: "/index.html" },
      { id: "mapa", texto: "Mapa", href: "/mapa.html" },
      { id: "plan", texto: "Plan", href: "/plan.html" },
      { id: "alertas", texto: "Alertas", href: "/alertas.html" },
      { id: "datos", texto: "Datos", href: "/calidad.html" },
      { id: "visitas", texto: "Visitas", href: "/campo.html" },
    ];

    const navHtml = items
      .map((it) => {
        const act = it.id === paginaActiva;
        return `<a href="${it.href}" class="${act ? "activo" : ""}" ${act ? 'aria-current="page"' : ""}>${it.texto}</a>`;
      })
      .join("");

    const botonPreguntarHtml = incluirPreguntar
      ? `<button type="button" id="btn-preguntar" class="tp-btn-preguntar ia-no-disponible" data-abrir-asistente aria-label="Abrir asistente Pregúntele al plan">
           <span class="material-symbols-outlined" style="font-size:18px" aria-hidden="true">chat</span>
           <span>Preguntar</span>
         </button>`
      : "";

    contenedor.innerHTML = `
      <div class="tp-header-inner">
        <div class="tp-brand-nav">
          <a class="tp-brand" href="/index.html">Territorio Previene</a>
          <nav class="tp-nav" aria-label="Navegación principal">
            ${navHtml}
          </nav>
        </div>
        <div class="tp-header-actions" data-acciones-header>
          <label class="tp-rol-label" for="selector-rol">
            <span>Ver como:</span>
            <select id="selector-rol" class="tp-rol-select" aria-label="Ver como">
              <option value="funcionario" ${rol === "funcionario" ? "selected" : ""}>Funcionario</option>
              <option value="publico" ${rol === "publico" ? "selected" : ""}>Ciudadanía</option>
            </select>
          </label>
          <span id="tp-lote-badge" class="tp-lote-badge" aria-live="polite">
            <span class="tp-dot-ok" aria-hidden="true"></span>
            <span>Cargando lote…</span>
          </span>
          <span id="chip-estado-ia-header" class="tp-ia-chip ia-no-disponible" data-indicador-ia="1"></span>
          ${botonPreguntarHtml}
        </div>
      </div>
    `;

    const sel = document.getElementById("selector-rol");
    if (sel) {
      sel.addEventListener("change", () => {
        const nuevo = sel.value;
        establecerRol(nuevo);
        if (nuevo === "publico") {
          // Las vistas de funcionario redirigen a la vista ciudadana obligatoria C1
          if (["tablero", "mapa", "plan", "visitas"].includes(paginaActiva)) {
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
        const urlCalidad = rol === "funcionario" && token ? "/api/lotes/sample/calidad" : "/api/publico/calidad";
        const d = await apiFetch(urlCalidad);
        const lote = d.lote && typeof d.lote === "object" ? d.lote : {};
        const loteId = d.lote_id || lote.id || (typeof d.lote === "string" ? d.lote : "sample");
        const aprobado = (d.estado || lote.estado) === "aprobado";
        badgeLote.innerHTML = `
          <span class="${aprobado ? "tp-dot-ok" : "tp-dot-warn"}" aria-hidden="true"></span>
          <span>${aprobado ? "Datos aprobados" : "Lote en revisión"} · lote ${escapar(loteId)}</span>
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
        .replace("_INST_Q4_K_M", "")
        .replace(/_/g, " ");
      const chip = est.chip || "equipo local";
      const texto = est.activo
        ? `IA local · ${modeloCorto} · ${chip}`
        : `IA local apagada · ${chip}`;
      if (chipIA) {
        chipIA.classList.remove("ia-no-disponible");
        chipIA.title = `${texto} · 0 llamadas externas`;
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

  window.TP = {
    TOKEN_DEMO,
    escapar,
    numEntero,
    numDec1,
    numDec2,
    numPuntos,
    asegurarSesionInicial,
    obtenerRol,
    obtenerToken,
    establecerRol,
    cabecerasAuth,
    apiFetch,
    INFO_NIVEL,
    INFO_AMENAZA,
    INFO_MEDIDA,
    chipNivel,
    chipMedida,
    etiquetaAmenazaHtml,
    fraseExplicacion,
    descripcionHumanaMedida,
    limpiarTextoReglaSinCodigo,
    obtenerBanderas,
    renderBarraSuperior,
    actualizarEstadoHeader,
    aplicarConfigTailwind,
  };
})();
