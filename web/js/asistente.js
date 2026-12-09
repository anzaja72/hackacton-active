// Panel lateral P7 «Pregúntele al plan» alineado con diseno/stitch/P7.html y web/css/tokens.css.
// Solo rol funcionario (P0, P1 y P3). Cero CDN y cero llamadas externas: /api/ia/preguntar y /api/ia/estado.
(function () {
  const EJEMPLOS = [
    "¿Qué zona atiendo primero?",
    "¿Cuánto baja el riesgo con el plan?",
    "¿Por qué INM-00473 es crítico?",
  ];

  const estadoUI = {
    abierto: false,
    cargando: false,
    modelosCargados: false,
    estadoDisponible: true,
    infoMotor: null,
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
      return (
        localStorage.getItem("funcionario_token") ||
        localStorage.getItem("territorio_token") ||
        localStorage.getItem("token_funcionario") ||
        localStorage.getItem("token") ||
        sessionStorage.getItem("funcionario_token") ||
        ""
      );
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
    `;
    document.head.appendChild(st);
  }

  function modeloLegible(simbolo) {
    const s = String(simbolo || "Qwen3 4B");
    if (s.includes("QWEN3_4B")) return "Qwen3 4B";
    return s.replace(/_INST|_Q4_K_M|_Q4_0/g, "").replace(/_/g, " ");
  }

  function textoIndicador(est) {
    if (!est) return "IA local · Qwen3 4B · este equipo · 0 llamadas externas";
    if (!est.activo) return "IA local desactivada · respuestas automáticas";
    if (est.donde_corre === "servidor delegado") {
      return `Inferencia: servidor del evento · ${modeloLegible(est.modelo_texto)}`;
    }
    const vel = typeof est.velocidad_ultima_s === "number" ? ` · ${fmtTiempo(est.velocidad_ultima_s)}` : "";
    return `IA local · ${modeloLegible(est.modelo_texto)} · ${est.chip || "este equipo"}${vel} · 0 llamadas externas`;
  }

  function actualizarIndicadoresDOM() {
    const txt = textoIndicador(estadoUI.infoMotor);
    const activo = estadoUI.infoMotor ? Boolean(estadoUI.infoMotor.activo) : true;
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

  function renderSello(d) {
    if (d.modo === "ia_local") {
      return `<div class="p7-badge p7-badge-verde"><span class="material-symbols-outlined" style="font-size:16px" aria-hidden="true">check_circle</span><span>Redactado con IA local · cifras verificadas</span></div>`;
    }
    if (d.modo === "servidor_delegado") {
      return `<div class="p7-badge p7-badge-gris"><span class="material-symbols-outlined" style="font-size:16px" aria-hidden="true">dns</span><span>Inferencia: servidor del evento · cifras verificadas</span></div>`;
    }
    return `<div class="p7-badge p7-badge-gris"><span class="material-symbols-outlined" style="font-size:16px" aria-hidden="true">verified</span><span>Respuesta automática · cifras verificadas</span></div>`;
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
    const textoEspera = estadoUI.modelosCargados
      ? "Pensando…"
      : "Cargando el modelo…";
    filaIA.innerHTML = `<div class="p7-card-ia" style="color:var(--texto-2,#4B5563)">${escapar(textoEspera)}</div>`;
    cont.appendChild(filaIA);
    cont.scrollTop = cont.scrollHeight;

    estadoUI.cargando = true;
    if (btnEnviar) btnEnviar.disabled = true;

    try {
      const r = await fetch("/api/ia/preguntar", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: "Bearer " + obtenerToken(),
        },
        body: JSON.stringify({ pregunta }),
      });
      if (r.status === 401) {
        filaIA.innerHTML = `<div class="p7-adv">Se requiere sesión de funcionario para consultar al asistente.</div>`;
        return;
      }
      if (!r.ok) {
        filaIA.innerHTML = `<div class="p7-adv">La IA local no está disponible: no se pudo completar la consulta.</div>`;
        return;
      }
      const d = await r.json();
      const fuentesLista = Array.isArray(d.fuentes) && d.fuentes.length
        ? d.fuentes.map(escapar).join(" · ")
        : "Plan por zona · lote sample v1";
      const tiempoTxt = typeof d.tiempo_s === "number" ? ` · ${escapar(fmtTiempo(d.tiempo_s))}` : "";
      const enlaces = Array.isArray(d.enlaces) && d.enlaces.length
        ? d.enlaces
        : [
            { texto: "Ver en el plan →", ruta: "/plan.html" },
            { texto: "Ver en el mapa →", ruta: "/mapa.html" },
          ];
      const enlacesHTML = `<div class="p7-links">${enlaces
        .map(
          (e) =>
            `<a class="p7-link" href="${escapar(e.ruta)}" data-ruta-ia="${escapar(e.ruta)}">${escapar(e.texto)}</a>`
        )
        .join("")}</div>`;
      const advHTML = d.advertencia
        ? `<div class="p7-adv">${escapar(d.advertencia)}</div>`
        : "";

      filaIA.innerHTML = `
        <div class="p7-card-ia">${resaltarCodigos(d.respuesta)}</div>
        ${renderSello(d)}
        ${advHTML}
        <p class="p7-meta">Fuentes: ${fuentesLista}${tiempoTxt}</p>
        ${enlacesHTML}
      `;
      filaIA.querySelectorAll("[data-ruta-ia]").forEach((a) => {
        a.onclick = () => {
          const ruta = a.getAttribute("data-ruta-ia") || "";
          window.dispatchEvent(new CustomEvent("navegar-asistente", { detail: { ruta } }));
        };
      });
      await refrescarEstado();
    } catch (_) {
      filaIA.innerHTML = `<div class="p7-adv">La IA local no está disponible: se muestran respuestas automáticas cuando el servidor responda.</div>`;
    } finally {
      estadoUI.cargando = false;
      if (btnEnviar) btnEnviar.disabled = false;
      cont.scrollTop = cont.scrollHeight;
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
