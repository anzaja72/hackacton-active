// Panel lateral P7 «Pregúntele al plan» alineado con diseno/stitch/P7.html y web/css/tokens.css.
// Solo rol funcionario (P0, P1 y P3). Cero CDN y cero llamadas externas: /api/ia/preguntar y /api/ia/estado.
(function () {
  const EJEMPLOS = [
    "¿Cuáles son las zonas prioritarias?",
    "¿Cuánto baja el riesgo con el plan?",
    "¿Por qué INM-00473 es crítico?",
  ];

  const estadoUI = {
    abierto: false,
    cargando: false,
    modelosCargados: false,
    estadoDisponible: true,
    infoMotor: null,
    sinServidor: false, // versión publicada (Netlify): solo respuestas precalculadas
  };

  function escapar(s) {
    const div = document.createElement("div");
    div.textContent = s == null ? "" : String(s);
    return div.innerHTML;
  }

  function resaltarCodigos(textoPlano) {
    const seguro = escapar(textoPlano);
    return seguro.replace(
      /\b((?:Z[IDF]|INM|EVT|EST)-\d+)\b/g,
      '<strong style="font-weight:600">$1</strong>'
    );
  }

  function fmtTiempo(seg) {
    if (typeof seg !== "number" || Number.isNaN(seg)) return "";
    return seg.toFixed(1).replace(".", ",") + " s";
  }

  function obtenerToken() {
    if (typeof window.obtenerTokenFuncionario === "function") {
      const t = window.obtenerTokenFuncionario();
      if (t) return t;
    }
    if (window.TERRITORIO_TOKEN) return window.TERRITORIO_TOKEN;
    try {
      const rol =
        localStorage.getItem("rol_vista") ||
        localStorage.getItem("territorio_rol") ||
        localStorage.getItem("rol");
      if (rol === "publico" || rol === "ciudadania") return "";
      return sessionStorage.getItem("tp_token") || "";
    } catch (_) {
      return "";
    }
  }

  function esVistaPublica() {
    if (location.pathname.includes("publico")) return true;
    if (window.TERRITORIO_ROL && window.TERRITORIO_ROL !== "funcionario") return true;
    try {
      const rol =
        localStorage.getItem("rol_vista") ||
        localStorage.getItem("territorio_rol") ||
        localStorage.getItem("rol");
      if (rol === "publico" || rol === "ciudadania") return true;
    } catch (_) {}
    return !obtenerToken();
  }

  function inyectarEstilos() {
    if (document.getElementById("estilos-asistente-p7")) return;
    const st = document.createElement("style");
    st.id = "estilos-asistente-p7";
    st.textContent = `
      .p7-btn-trigger{display:inline-flex;align-items:center;gap:6px;padding:6px 12px;border-radius:8px;border:1px solid var(--borde,#E5E7EB);background:var(--superficie,#FFFFFF);color:var(--texto,#111827);font-family:var(--fuente,"Public Sans",sans-serif);font-size:14px;font-weight:600;line-height:20px;cursor:pointer;transition:background-color .15s,border-color .15s,color .15s}
      .p7-btn-trigger:hover{background:var(--fondo,#F7F8FA)}
      .p7-btn-trigger[aria-pressed="true"]{border-color:var(--marca,#0F4C81);background:#F0F5FA;color:var(--marca,#0F4C81)}
      .p7-chip-estado{display:inline-flex;align-items:center;gap:6px;padding:5px 10px;border-radius:8px;border:1px solid var(--borde,#E5E7EB);background:var(--fondo,#F7F8FA);color:var(--texto-2,#4B5563);font-family:var(--fuente,"Public Sans",sans-serif);font-size:12px;font-weight:600;line-height:16px}
      .p7-punto{width:8px;height:8px;border-radius:999px;background:#047857;display:inline-block;flex-shrink:0}
      .p7-punto.off{background:#6B7280}
      .p7-aside{position:fixed;top:64px;right:0;bottom:0;width:420px;max-width:100vw;background:var(--superficie,#FFFFFF);border-left:1px solid var(--borde,#E5E7EB);box-shadow:-4px 0 16px rgba(17,24,39,.06);z-index:1040;display:none;flex-direction:column;font-family:var(--fuente,"Public Sans",sans-serif);color:var(--texto,#111827)}
      @media (max-width:640px){.p7-aside{top:0;width:100vw}}
      .p7-aside.abierto{display:flex}
      .p7-head{display:flex;align-items:center;justify-content:space-between;padding:12px 16px;border-bottom:1px solid var(--borde,#E5E7EB);gap:8px}
      .p7-head-tit{margin:0;font-size:18px;line-height:24px;font-weight:600;color:var(--texto,#111827)}
      .p7-head-sub{font-size:11.5px;line-height:16px;color:var(--texto-2,#4B5563);margin-top:2px;display:flex;align-items:center;gap:5px}
      .p7-close{display:inline-flex;align-items:center;justify-content:center;padding:4px;border:0;border-radius:8px;background:transparent;color:var(--texto-2,#4B5563);cursor:pointer;transition:background-color .15s,color .15s}
      .p7-close:hover{background:var(--fondo,#F7F8FA);color:var(--texto,#111827)}
      .p7-chips{padding:12px 16px;border-bottom:1px solid var(--borde,#E5E7EB);display:flex;flex-wrap:wrap;gap:8px}
      .p7-chip{padding:4px 10px;border-radius:8px;border:1px solid var(--borde,#E5E7EB);background:var(--fondo,#F7F8FA);font-family:inherit;font-size:12px;line-height:16px;color:var(--texto,#111827);cursor:pointer;text-align:left;transition:background-color .15s}
      .p7-chip:hover{background:#EDEFF2}
      .p7-feed{flex:1;overflow-y:auto;padding:16px;display:flex;flex-direction:column;gap:16px}
      .p7-row-usr{display:flex;justify-content:flex-end}
      .p7-bubble-usr{max-width:85%;border-radius:8px;background:var(--marca,#0F4C81);color:var(--marca-texto,#FFFFFF);padding:10px 14px;font-size:14px;line-height:20px;word-break:break-word}
      .p7-row-ia{display:flex;flex-direction:column;align-items:flex-start;gap:10px}
      .p7-card-ia{width:100%;box-sizing:border-box;border-radius:8px;background:var(--fondo,#F7F8FA);border:1px solid var(--borde,#E5E7EB);padding:10px 14px;font-size:14px;line-height:20px;color:var(--texto,#111827)}
      .p7-badge{display:inline-flex;align-items:center;gap:6px;padding:4px 10px;border-radius:6px;font-size:12px;line-height:16px;font-weight:600}
      .p7-badge-verde{color:#047857;background:#ECFDF5;border:1px solid #A7F3D0}
      .p7-badge-gris{color:#4B5563;background:#F3F4F6;border:1px solid #D1D5DB}
      .p7-badge-ambar{color:#92400E;background:#FEF3C7;border:1px solid #FDE68A}
      .p7-adv{width:100%;box-sizing:border-box;border-radius:6px;padding:6px 10px;font-size:12px;line-height:16px;color:#92400E;background:#FEF3C7;border:1px solid #FDE68A}
      .p7-meta{margin:0;font-size:12px;line-height:16px;color:var(--texto-2,#4B5563)}
      .p7-links{display:flex;flex-wrap:wrap;align-items:center;gap:8px;padding-top:2px}
      .p7-link{display:inline-flex;align-items:center;padding:6px 12px;border-radius:8px;border:1px solid var(--borde,#E5E7EB);background:var(--superficie,#FFFFFF);font-size:12px;line-height:16px;font-weight:600;color:var(--texto,#111827);text-decoration:none;transition:background-color .15s}
      .p7-link:hover{background:var(--fondo,#F7F8FA)}
      .p7-foot{padding:16px;border-top:1px solid var(--borde,#E5E7EB);background:var(--superficie,#FFFFFF);display:flex;flex-direction:column;gap:8px}
      .p7-form{display:flex;align-items:center;gap:8px;margin:0}
      .p7-input{flex:1;min-width:0;border-radius:8px;border:1px solid var(--borde,#E5E7EB);background:var(--superficie,#FFFFFF);padding:8px 12px;font-family:inherit;font-size:14px;line-height:20px;color:var(--texto,#111827)}
      .p7-input:focus{border-color:var(--marca,#0F4C81);outline:none}
      .p7-submit{padding:8px 16px;border-radius:8px;border:0;background:var(--marca,#0F4C81);color:var(--marca-texto,#FFFFFF);font-family:inherit;font-size:14px;line-height:20px;font-weight:600;cursor:pointer;transition:background-color .15s}
      .p7-submit:hover{background:#00355F}
      .p7-submit:disabled{opacity:.55;cursor:not-allowed}
      .p7-priv{margin:0;font-size:12px;line-height:16px;color:var(--texto-2,#4B5563)}
      /* Respuesta completa y visible (punto 4 del cliente) */
      .p7-respuesta{white-space:pre-line;overflow-wrap:anywhere}
      .p7-pensando{display:flex;align-items:center;gap:10px;color:var(--texto-2,#4B5563)}
      .p7-spinner{width:16px;height:16px;border-radius:999px;border:2px solid #D1D5DB;border-top-color:var(--marca,#0F4C81);animation:p7-gira .8s linear infinite;flex-shrink:0}
      @keyframes p7-gira{to{transform:rotate(360deg)}}
      @media (prefers-reduced-motion:reduce){.p7-spinner{animation:none}}
      .p7-hechos{width:100%;box-sizing:border-box;border:1px solid var(--borde,#E5E7EB);border-radius:8px;background:var(--superficie,#FFFFFF);padding:0 12px}
      .p7-hechos>summary{cursor:pointer;min-height:44px;display:flex;align-items:center;font-size:13px;line-height:18px;font-weight:600;color:var(--texto,#111827)}
      .p7-hechos ul{list-style:none;margin:0;padding:0 0 10px;display:flex;flex-direction:column;gap:8px}
      .p7-hechos li{font-size:13px;line-height:18px;color:var(--texto,#111827);overflow-wrap:anywhere}
      .p7-h-dato{color:var(--texto-2,#4B5563)}
      .p7-h-fuente{display:block;font-size:11.5px;line-height:16px;color:var(--texto-2,#4B5563)}
      .p7-chips-lista{display:flex;flex-direction:column;gap:8px;align-items:stretch;padding:4px 0 10px}
      .p7-chips-lista .p7-chip{font-size:13px;line-height:18px;padding:8px 12px}
      .p7-chip,.p7-link,.p7-submit,.p7-input{min-height:44px;box-sizing:border-box}
      .p7-close{min-width:44px;min-height:44px}
      .p7-chip:focus-visible,.p7-link:focus-visible,.p7-submit:focus-visible,.p7-close:focus-visible,.p7-hechos>summary:focus-visible{outline:3px solid var(--marca,#0F4C81);outline-offset:2px}
      @media (max-width:640px){.p7-form{flex-wrap:wrap}.p7-input{flex:1 1 100%}.p7-submit{flex:1 1 100%}.p7-feed{padding:12px}.p7-foot{padding:12px}}
    `;
    document.head.appendChild(st);
  }

  function modeloLegible(simbolo) {
    const s = String(simbolo || "Qwen3 4B");
    if (s.includes("QWEN3_4B")) return "Qwen3 4B";
    if (s.includes("QWEN3_1_7B")) return "Qwen3 1.7B";
    return s.replace(/_INST|_Q4_K_M|_Q4_0/g, "").replace(/_/g, " ");
  }

  function textoIndicador(est) {
    if (estadoUI.sinServidor) return "Respuestas precalculadas · sin servidor de IA";
    if (!est) return "IA local · Qwen3 4B · este equipo · 0 llamadas externas";
    if (!est.activo) return "IA local desactivada · respuestas automáticas";
    if (est.donde_corre === "servidor delegado") {
      return `Inferencia: servidor del evento · ${modeloLegible(est.modelo_texto)}`;
    }
    const vel = typeof est.velocidad_ultima_s === "number" ? ` · ${fmtTiempo(est.velocidad_ultima_s)}` : "";
    const lora = est.adaptador_lora ? " con adaptador LoRA" : "";
    return `IA local · ${modeloLegible(est.modelo_texto)}${lora} · ${est.chip || "este equipo"}${vel} · 0 llamadas externas`;
  }

  function actualizarIndicadoresDOM() {
    const txt = textoIndicador(estadoUI.infoMotor);
    const activo = !estadoUI.sinServidor && (estadoUI.infoMotor ? Boolean(estadoUI.infoMotor.activo) : true);
    document.querySelectorAll(".p7-priv").forEach((el) => {
      el.textContent = estadoUI.sinServidor
        ? "Versión publicada: respuestas precalculadas con los mismos datos. La IA local (QVAC) corre en el equipo de la alcaldía."
        : "La IA corre en este equipo; nada sale a internet.";
    });
    // Las preguntas sobre un inmueble concreto solo se responden en el equipo local
    document.querySelectorAll(".p7-chips .p7-chip").forEach((b) => {
      const soloLocal = estadoUI.sinServidor && /\bINM-\d+/i.test(b.getAttribute("data-pregunta") || b.textContent || "");
      b.hidden = soloLocal;
      b.style.display = soloLocal ? "none" : "";
    });
    document.querySelectorAll("[data-indicador-ia]").forEach((el) => {
      el.innerHTML = `<span class="p7-punto ${activo ? "" : "off"}" aria-hidden="true"></span><span>${escapar(txt)}</span>`;
    });
  }

  function sincronizarAriaPressed() {
    document.querySelectorAll("[data-p7-trigger]").forEach((btn) => {
      btn.setAttribute("aria-pressed", estadoUI.abierto ? "true" : "false");
    });
  }

  async function refrescarEstado() {
    if (esVistaPublica()) return null;
    const token = obtenerToken();
    if (!token) return null;
    if (window.TP && typeof TP.servidorActivo === "function") {
      estadoUI.sinServidor = !(await TP.servidorActivo());
      if (estadoUI.sinServidor) {
        actualizarIndicadoresDOM();
        return null;
      }
    }
    try {
      const r = await fetch("/api/ia/estado", {
        headers: { Authorization: "Bearer " + token },
      });
      if (!r.ok) {
        estadoUI.estadoDisponible = false;
        return null;
      }
      const d = await r.json();
      estadoUI.estadoDisponible = true;
      estadoUI.infoMotor = d;
      estadoUI.modelosCargados = Array.isArray(d.modelos_cargados) && d.modelos_cargados.length > 0;
      actualizarIndicadoresDOM();
      return d;
    } catch (_) {
      estadoUI.estadoDisponible = false;
      return null;
    }
  }

  function conectarBotonesHeader() {
    const header = document.querySelector("header");
    if (!header) return;

    // Si @mapa ya puso un botón Preguntar en el header, reutilizarlo sin duplicar
    let btnExistente =
      document.getElementById("btn-abrir-asistente-ia") ||
      document.getElementById("btn-preguntar") ||
      header.querySelector("[data-abrir-asistente]");
    if (!btnExistente) {
      header.querySelectorAll("button, a").forEach((b) => {
        if (!btnExistente && (b.textContent || "").trim().toLowerCase().includes("preguntar")) {
          btnExistente = b;
        }
      });
    }

    if (btnExistente) {
      btnExistente.setAttribute("data-p7-trigger", "1");
      btnExistente.onclick = (ev) => {
        ev.preventDefault();
        alternarAsistente();
      };
    } else {
      const contenedor =
        header.querySelector("[data-acciones-header]") ||
        header.querySelector(".flex.items-center.gap-3") ||
        header;
      const chip = document.createElement("span");
      chip.id = "chip-estado-ia-header";
      chip.className = "p7-chip-estado";
      chip.setAttribute("data-indicador-ia", "1");

      const btn = document.createElement("button");
      btn.type = "button";
      btn.id = "btn-abrir-asistente-ia";
      btn.className = "p7-btn-trigger";
      btn.setAttribute("data-p7-trigger", "1");
      btn.setAttribute("aria-pressed", "false");
      btn.innerHTML = `<span class="material-symbols-outlined" style="font-size:18px" aria-hidden="true">chat_bubble_outline</span><span>Preguntar</span>`;
      btn.onclick = alternarAsistente;

      contenedor.appendChild(chip);
      contenedor.appendChild(btn);
    }

    document.querySelectorAll("[data-abrir-asistente]").forEach((el) => {
      if (el.hasAttribute("data-p7-trigger")) return;
      el.onclick = (ev) => {
        ev.preventDefault();
        const q = el.getAttribute("data-pregunta-inicial");
        abrirAsistente();
        if (q) enviarPregunta(q);
      };
    });
  }

  function asegurarDOM() {
    inyectarEstilos();
    if (!document.getElementById("p7-panel-asistente")) {
      const panel = document.createElement("aside");
      panel.id = "p7-panel-asistente";
      panel.className = "p7-aside";
      panel.setAttribute("aria-label", "Pregúntele al plan");
      panel.innerHTML = `
        <div class="p7-head">
          <div>
            <h2 class="p7-head-tit">Pregúntele al plan</h2>
            <div class="p7-head-sub" data-indicador-ia></div>
          </div>
          <button type="button" class="p7-close" id="p7-btn-cerrar" aria-label="Cerrar panel">
            <span class="material-symbols-outlined" style="font-size:20px" aria-hidden="true">close</span>
          </button>
        </div>
        <div class="p7-chips" aria-label="Ejemplos de consulta">
          ${EJEMPLOS.map((e) => `<button type="button" class="p7-chip" data-pregunta="${escapar(e)}">${escapar(e)}</button>`).join("")}
        </div>
        <div class="p7-feed" id="p7-mensajes" aria-live="polite">
          <p class="p7-meta" id="p7-bienvenida">Seleccione un ejemplo o pregunte en sus palabras sobre zonas prioritarias, metas del plan, inmuebles, población vulnerable, alertas de lluvia o calidad de datos.</p>
        </div>
        <div class="p7-foot">
          <form class="p7-form" id="p7-form">
            <input type="text" id="p7-input" class="p7-input" placeholder="Escriba su pregunta…" aria-label="Escriba su pregunta" maxlength="600" required>
            <button type="submit" class="p7-submit" id="p7-enviar">Enviar</button>
          </form>
          <p class="p7-priv">La IA corre en este equipo; nada sale a internet.</p>
        </div>
      `;
      document.body.appendChild(panel);

      panel.querySelector("#p7-btn-cerrar").onclick = cerrarAsistente;
      panel.querySelectorAll(".p7-chip").forEach((b) => {
        b.onclick = () => enviarPregunta(b.getAttribute("data-pregunta"));
      });
      panel.querySelector("#p7-form").onsubmit = (ev) => {
        ev.preventDefault();
        const inp = panel.querySelector("#p7-input");
        const q = inp.value.trim();
        if (!q) return;
        inp.value = "";
        enviarPregunta(q);
      };

      document.addEventListener("keydown", (ev) => {
        if (ev.key === "Escape" && estadoUI.abierto) cerrarAsistente();
      });
    }

    conectarBotonesHeader();
    actualizarIndicadoresDOM();
    actualizarVisibilidadRol();
  }

  function actualizarVisibilidadRol() {
    const publico = esVistaPublica();
    document.querySelectorAll("[data-p7-trigger]").forEach((btn) => {
      btn.style.display = publico ? "none" : "inline-flex";
    });
    const chip = document.getElementById("chip-estado-ia-header");
    if (chip) chip.style.display = publico ? "none" : "inline-flex";
    document.querySelectorAll("[data-solo-funcionario-ia]").forEach((el) => {
      el.style.display = publico ? "none" : "";
    });
    if (publico && estadoUI.abierto) cerrarAsistente();
    if (!publico) refrescarEstado();
  }

  function abrirAsistente() {
    if (esVistaPublica()) return;
    asegurarDOM();
    estadoUI.abierto = true;
    document.getElementById("p7-panel-asistente").classList.add("abierto");
    sincronizarAriaPressed();
    refrescarEstado();
    const inp = document.getElementById("p7-input");
    if (inp) inp.focus();
  }

  function cerrarAsistente() {
    estadoUI.abierto = false;
    const p = document.getElementById("p7-panel-asistente");
    if (p) p.classList.remove("abierto");
    sincronizarAriaPressed();
  }

  function alternarAsistente() {
    if (estadoUI.abierto) cerrarAsistente();
    else abrirAsistente();
  }

  // Origen de CADA respuesta: QVAC en este equipo, plantilla prevista, plantilla de respaldo o precalculada.
  function origenRespuesta(d, precalculada) {
    if (precalculada) return { clase: "p7-badge-gris", icono: "inventory_2", texto: "Respuesta precalculada · cifras verificadas" };
    if (d.modo === "ia_local") return { clase: "p7-badge-verde", icono: "memory", texto: "Respondió QVAC en este equipo · cifras verificadas" };
    if (d.modo === "servidor_delegado") return { clase: "p7-badge-gris", icono: "dns", texto: "Inferencia: servidor del evento · cifras verificadas" };
    if (d.advertencia) return { clase: "p7-badge-ambar", icono: "sync_problem", texto: "Plantilla de respaldo: QVAC no entregó una respuesta válida · cifras verificadas" };
    return { clase: "p7-badge-gris", icono: "verified", texto: "Plantilla verificada (sin modelo, prevista para esta pregunta)" };
  }

  function renderSello(d, precalculada) {
    const o = origenRespuesta(d, precalculada);
    return `<div class="p7-badge ${o.clase}" data-origen-respuesta><span class="material-symbols-outlined" style="font-size:16px" aria-hidden="true">${o.icono}</span><span>${escapar(o.texto)}</span></div>`;
  }

  /* ---------- Banco de respuestas precalculadas (versión sin servidor / respaldo) ---------- */
  const TIEMPO_MAX_MS = 30000;
  const STOP = new Set(
    "el la los las un una unos unas de del en a al y o u e que es son hay se si por con para cual cuales cuanto cuantos cuanta cuantas como me mi lo le su sus este esta estos estas donde qué quien".split(" ")
  );
  const CANON = [
    [/^(nino|nina|ninos|ninas|ninez|menor|menores|infante|infantes|bebe|bebes)$/, "menores"],
    [/^(abuelo|abuelos|mayor|mayores|anciano|ancianos|tercera|edad)$/, "mayores"],
    [/^(discapacidad|discapacitado|discapacitados|discapacitada|discapacitadas)$/, "discapacidad"],
    [/^(incendio|incendios|forestal|forestales|vegetal|cobertura|quema|quemas)$/, "incendio"],
    [/^(inundacion|inundaciones|desbordamiento|rio|cauce)$/, "inundacion"],
    [/^(deslizamiento|deslizamientos|ladera|masa|movimiento|remocion)$/, "deslizamiento"],
    [/^(prioridad|prioridades|prioritaria|prioritarias|prioritario|prioritarios|primero|atender|atiendo|atencion|intervenir)$/, "prioridad"],
    [/^(critico|criticos|criticas|critica)$/, "critico"],
    [/^(baja|bajan|bajar|reduce|reducen|disminuye|disminuyen|meta)$/, "baja"],
    [/^(inmueble|inmuebles|vivienda|viviendas|casa|casas)$/, "inmueble"],
    [/^(zona|zonas)$/, "zona"],
    [/^(lluvia|lluvias|umbral|alerta|alertas|precipitacion)$/, "lluvia"],
    [/^(calidad|limpieza|lote|datos)$/, "calidad"],
    [/^(construccion|construcciones|nueva|nuevas|visita|visitas|visitar)$/, "construccion"],
  ];
  let bancoEstatico = null;

  function normalizarTexto(s) {
    return String(s || "")
      .toLowerCase()
      .normalize("NFD")
      .replace(/[̀-ͯ]/g, "");
  }

  function fichas(texto) {
    const set = new Set();
    normalizarTexto(texto)
      .replace(/\b(?:inm|z[idf])-\d+\b/g, " ")
      .replace(/[^a-z0-9 ]+/g, " ")
      .split(/\s+/)
      .forEach((p) => {
        if (!p || p.length < 2 || STOP.has(p) || /^\d+$/.test(p)) return;
        const canon = CANON.find(([re]) => re.test(p));
        set.add(canon ? canon[1] : p);
      });
    return set;
  }

  function codigosDe(texto) {
    return (String(texto || "").match(/\b(?:INM|Z[IDF])-\d+\b/gi) || []).map((c) => {
      const [pref, num] = c.toUpperCase().split("-");
      return pref + "-" + num.padStart(pref === "INM" ? 5 : 2, "0");
    });
  }

  function tipoDeFichas(f) {
    const t = ["incendio", "inundacion", "deslizamiento"].filter((x) => f.has(x));
    return t.length === 1 ? t[0] : null;
  }

  function grupoDeFichas(f) {
    const g = ["menores", "mayores", "discapacidad"].filter((x) => f.has(x));
    return g.length === 1 ? g[0] : null;
  }

  const GRUPO_ENTRADA = { menores_5: "menores", adultos_mayores: "mayores", discapacidad: "discapacidad" };
  const TIPO_ENTRADA = { incendio_forestal: "incendio", inundacion: "inundacion", deslizamiento: "deslizamiento" };

  function puntuar(pregunta, entrada) {
    const fq = fichas(pregunta);
    const fe = fichas(entrada.pregunta);
    if (!fq.size || !fe.size) return 0;
    let comunes = 0;
    fq.forEach((x) => { if (fe.has(x)) comunes += 1; });
    let score = (2 * comunes) / (fq.size + fe.size);
    const cq = codigosDe(pregunta);
    const ce = codigosDe(entrada.pregunta);
    if (cq.length) {
      if (!cq.every((c) => ce.includes(c))) return 0;
      score = Math.max(score, 0.75);
    } else if (ce.length) {
      score *= 0.5;
    }
    if (tipoDeFichas(fq) !== (TIPO_ENTRADA[entrada.tipo] || null)) score *= 0.35;
    if (["menores", "mayores", "discapacidad"].some((x) => fq.has(x)) && entrada.intencion !== "vulnerables_critico") {
      score *= 0.4;
    }
    if (entrada.intencion === "vulnerables_critico" && grupoDeFichas(fq) !== (GRUPO_ENTRADA[entrada.grupo] || null)) {
      score *= 0.6;
    }
    return score;
  }

  async function cargarBanco() {
    if (bancoEstatico !== null) return bancoEstatico;
    try {
      const r = await fetch("/estatico/api/ia/respuestas.json");
      const d = r.ok ? await r.json() : null;
      bancoEstatico = d && Array.isArray(d.preguntas) ? d.preguntas : false;
    } catch (_) {
      bancoEstatico = false;
    }
    return bancoEstatico;
  }

  async function mejorCoincidencia(pregunta) {
    const banco = await cargarBanco();
    if (!banco) return { entrada: null, score: 0, banco: [] };
    let mejor = null;
    let mejorScore = 0;
    banco.forEach((e) => {
      const sc = puntuar(pregunta, e);
      if (sc > mejorScore) { mejorScore = sc; mejor = e; }
    });
    return { entrada: mejorScore >= 0.45 ? mejor : null, score: mejorScore, banco };
  }

  /* ---------- Pintado de respuestas ---------- */
  function fmtValor(v) {
    if (typeof v === "number" && Number.isFinite(v)) {
      if (Number.isInteger(v) && v >= 1990 && v <= 2035) return String(v);
      return v.toLocaleString("es-CO", { maximumFractionDigits: 1 });
    }
    return v == null ? "" : String(v);
  }

  function renderHechos(hechos) {
    if (!Array.isArray(hechos) || !hechos.length) return "";
    const items = hechos
      .map((h) => {
        const dato = String(h.dato || "");
        const cap = dato.charAt(0).toUpperCase() + dato.slice(1);
        return `<li><span class="p7-h-dato">${escapar(cap)}:</span> <strong>${escapar(fmtValor(h.valor))}</strong><span class="p7-h-fuente">Fuente: ${escapar(h.fuente || "")}</span></li>`;
      })
      .join("");
    return `<details class="p7-hechos" open><summary>Datos de esta respuesta (${hechos.length})</summary><ul>${items}</ul></details>`;
  }

  function resaltarRespuesta(texto) {
    return resaltarCodigos(texto).replace(/(Prioridades del plan|Prioridad \d+:)/g, '<strong style="font-weight:600">$1</strong>');
  }

  function pintarRespuesta(filaIA, d, opciones) {
    const op = opciones || {};
    const fuentesLista = Array.isArray(d.fuentes) && d.fuentes.length ? d.fuentes.map(escapar).join(" · ") : "Plan por zona";
    const tiempoTxt = typeof d.tiempo_s === "number" && !op.precalculada ? ` · ${escapar(fmtTiempo(d.tiempo_s))}` : "";
    const enlaces = Array.isArray(d.enlaces) && d.enlaces.length
      ? d.enlaces
      : [{ texto: "Ver en el plan →", ruta: "/plan.html" }, { texto: "Ver en el mapa →", ruta: "/mapa.html" }];
    const enlacesHTML = `<div class="p7-links">${enlaces
      .map((e) => `<a class="p7-link" href="${escapar(e.ruta)}" data-ruta-ia="${escapar(e.ruta)}">${escapar(e.texto)}</a>`)
      .join("")}</div>`;
    const avisos = [];
    if (op.aviso) avisos.push(op.aviso);
    if (d.advertencia) avisos.push(d.advertencia);
    const advHTML = avisos.map((a) => `<div class="p7-adv">${escapar(a)}</div>`).join("");
    const cercana = op.preguntaCercana
      ? `<p class="p7-meta">Pregunta más cercana disponible: «${escapar(op.preguntaCercana)}»</p>`
      : "";
    const sello = renderSello(d, Boolean(op.precalculada));

    filaIA.innerHTML = `
      ${advHTML}
      ${cercana}
      <div class="p7-card-ia p7-respuesta" tabindex="-1">${resaltarRespuesta(d.respuesta)}</div>
      ${renderHechos(d.hechos)}
      ${sello}
      <p class="p7-meta">Fuentes: ${fuentesLista}${tiempoTxt}</p>
      ${enlacesHTML}
    `;
    filaIA.querySelectorAll("[data-ruta-ia]").forEach((a) => {
      a.onclick = () => {
        const ruta = a.getAttribute("data-ruta-ia") || "";
        window.dispatchEvent(new CustomEvent("navegar-asistente", { detail: { ruta } }));
      };
    });
  }

  function pintarSinCoincidencia(filaIA, banco, aviso) {
    const lista = Array.isArray(banco) ? banco : [];
    const principales = lista.filter((e) => e.principal);
    const resto = lista.filter((e) => !e.principal);
    const boton = (e) => `<button type="button" class="p7-chip" data-pregunta="${escapar(e.pregunta)}">${escapar(e.pregunta)}</button>`;
    const intro = lista.length
      ? "En la versión publicada (sin servidor) solo están disponibles estas preguntas precalculadas. Las preguntas sobre un inmueble se responden en el equipo local:"
      : "No hay servidor de IA disponible en este momento y no hay respuestas precalculadas.";
    filaIA.innerHTML = `
      ${aviso ? `<div class="p7-adv">${escapar(aviso)}</div>` : ""}
      <div class="p7-card-ia"><p style="margin:0 0 8px">${escapar(intro)}</p>
        <div class="p7-chips-lista">${principales.map(boton).join("")}</div>
        ${resto.length ? `<details class="p7-hechos"><summary>Ver todas las preguntas disponibles (${lista.length})</summary><div class="p7-chips-lista">${resto.map(boton).join("")}</div></details>` : ""}
      </div>
    `;
    filaIA.querySelectorAll("[data-pregunta]").forEach((b) => {
      b.onclick = () => enviarPregunta(b.getAttribute("data-pregunta"));
    });
  }

  function desplazarA(cont, fila) {
    // Deja visible el inicio de la pregunta y su respuesta; si la respuesta es corta, queda al final.
    const objetivo = fila.offsetTop - cont.offsetTop - 8;
    cont.scrollTop = Math.max(0, objetivo);
  }

  async function enviarPregunta(pregunta) {
    if (!pregunta || estadoUI.cargando || esVistaPublica()) return;
    if (!estadoUI.abierto) abrirAsistente();
    else asegurarDOM();

    const cont = document.getElementById("p7-mensajes");
    const bienvenida = document.getElementById("p7-bienvenida");
    if (bienvenida) bienvenida.remove();
    const btnEnviar = document.getElementById("p7-enviar");

    const filaUsr = document.createElement("div");
    filaUsr.className = "p7-row-usr";
    filaUsr.innerHTML = `<div class="p7-bubble-usr">${escapar(pregunta)}</div>`;
    cont.appendChild(filaUsr);

    const filaIA = document.createElement("div");
    filaIA.className = "p7-row-ia";
    const textoEspera = estadoUI.modelosCargados ? "Pensando…" : "Pensando… (cargando el modelo, puede tardar)";
    filaIA.innerHTML = `<div class="p7-card-ia p7-pensando" role="status" aria-live="polite"><span class="p7-spinner" aria-hidden="true"></span><span>${escapar(textoEspera)}</span></div>`;
    cont.appendChild(filaIA);
    desplazarA(cont, filaUsr);

    estadoUI.cargando = true;
    if (btnEnviar) btnEnviar.disabled = true;

    let abortado = false;
    const ctrl = typeof AbortController === "function" ? new AbortController() : null;
    const temporizador = setTimeout(() => {
      abortado = true;
      if (ctrl) ctrl.abort();
    }, TIEMPO_MAX_MS);

    let datos = null;
    let motivo = "";
    try {
      const r = await fetch("/api/ia/preguntar", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: "Bearer " + obtenerToken(),
        },
        body: JSON.stringify({ pregunta }),
        signal: ctrl ? ctrl.signal : undefined,
      });
      if (abortado) {
        motivo = "La IA tardó más de 30 segundos en responder.";
      } else if (r.status === 401) {
        filaIA.innerHTML = `<div class="p7-adv">Se requiere sesión de funcionario para consultar al asistente. Ingrese de nuevo.</div>`;
        return;
      } else if (r.ok) {
        const cuerpo = await r.json();
        if (cuerpo && typeof cuerpo.respuesta === "string" && cuerpo.respuesta.trim()) datos = cuerpo;
        else motivo = "El servidor respondió sin texto.";
      } else {
        motivo = "El asistente no está conectado a un servidor en este momento.";
      }
    } catch (_) {
      motivo = abortado
        ? "La IA tardó más de 30 segundos en responder."
        : "No se pudo conectar con el asistente.";
    } finally {
      clearTimeout(temporizador);
    }

    try {
      if (datos) {
        pintarRespuesta(filaIA, datos, {});
        await refrescarEstado();
      } else {
        // Respaldo: respuesta automática precalculada más cercana, o la lista de preguntas disponibles.
        const { entrada, score, banco } = await mejorCoincidencia(pregunta);
        if (entrada) {
          pintarRespuesta(filaIA, entrada.respuesta, {
            precalculada: true,
            aviso: estadoUI.sinServidor ? "" : motivo + " Se muestra la respuesta precalculada.",
            preguntaCercana: score < 0.95 ? entrada.pregunta : "",
          });
        } else {
          pintarSinCoincidencia(filaIA, banco, motivo);
        }
      }
    } catch (_) {
      filaIA.innerHTML = `<div class="p7-adv">No se pudo mostrar la respuesta. Intente de nuevo en unos segundos.</div>`;
    } finally {
      estadoUI.cargando = false;
      if (btnEnviar) btnEnviar.disabled = false;
      desplazarA(cont, filaUsr);
    }
  }

  function inicializarAsistenteIA(opciones) {
    if (opciones && opciones.token) window.TERRITORIO_TOKEN = opciones.token;
    if (opciones && opciones.rol) window.TERRITORIO_ROL = opciones.rol;
    asegurarDOM();
    actualizarVisibilidadRol();
  }

  window.AsistenteIA = {
    inicializar: inicializarAsistenteIA,
    abrir: abrirAsistente,
    cerrar: cerrarAsistente,
    alternar: alternarAsistente,
    preguntar: enviarPregunta,
    actualizarRol: actualizarVisibilidadRol,
    refrescarEstado,
    coincidir: mejorCoincidencia,
  };

  window.addEventListener("cambio-rol", actualizarVisibilidadRol);
  window.addEventListener("rol-cambiado", actualizarVisibilidadRol);
  window.addEventListener("storage", actualizarVisibilidadRol);

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => inicializarAsistenteIA());
  } else {
    inicializarAsistenteIA();
  }
})();
