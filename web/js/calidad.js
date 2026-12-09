/* Pantalla P5 — Calidad de datos (alineada con diseno/stitch/P5.html + web/css/tokens.css).
 * Pasos: 1 Cargar -> 2 Revisar -> 3 Aprobar -> 4 Qué cambió.
 * Cero CDN externas, cero cifras fijas en HTML, formato es-CO y sugerencias de IA local bajo decisión del funcionario.
 */
(function () {
  "use strict";

  const TOKEN_DEMO = "demo-territorio-previene";
  const fmtEntero = new Intl.NumberFormat("es-CO");
  const fmtPuntaje = new Intl.NumberFormat("es-CO", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

  const DESCRIPCION_REGLA = {
    Q01: "Columnas faltantes o con nombre alternativo",
    Q02: "Valores con tipo, rango o categoría fuera del esquema",
    Q10: "Filas duplicadas eliminadas (se conserva una copia)",
    Q11: "Registros casi duplicados (mismo código o a menos de 2 m)",
    Q20: "Coordenadas latitud/longitud invertidas y corregidas",
    Q21: "Coordenadas fuera del área del municipio",
    Q30: "Nombres de barrio normalizados contra el catálogo oficial",
    Q31: "Barrio no encontrado en el catálogo oficial",
    Q40: "Material vacío completado con el peor caso (marcado incierto)",
    Q41: "Estado estructural vacío completado con el peor caso (marcado incierto)",
    Q50: "Visitas con fecha anterior al año de construcción",
    Q51: "Evento histórico con fecha futura",
    Q52: "Construcciones de 2026 sin visita técnica vigente",
    Q60: "Nivel de amenaza distinto al polígono del mapa",
    Q61: "Inmuebles ubicados dentro de dos zonas de amenaza",
    Q70: "Hogar cuyo inmueble no existe",
    Q71: "Inmuebles sin hogares registrados (p. ej. uso comercial)",
    Q72: "Zona de amenaza inexistente en la cartografía",
    Q73: "Eventos ubicados fuera del polígono de su zona",
    Q80: "Códigos prediales preservados como texto de 17 dígitos",
    Q81: "Diferencia entre personas/hogares del inmueble y la suma de sus hogares",
  };

  function escapar(texto) {
    return String(texto == null ? "" : texto)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function inicializarRol() {
    const guardado = localStorage.getItem("rol") || localStorage.getItem("tp_rol") || "funcionario";
    const sel = document.getElementById("selector-rol");
    if (sel) sel.value = guardado === "publico" ? "publico" : "funcionario";
    if (guardado !== "publico" && !localStorage.getItem("funcionario_token") && !localStorage.getItem("token")) {
      localStorage.setItem("funcionario_token", TOKEN_DEMO);
      localStorage.setItem("token", TOKEN_DEMO);
      localStorage.setItem("tp_token", TOKEN_DEMO);
    }
    window.TERRITORIO_ROL = guardado === "publico" ? "publico" : "funcionario";
  }

  function obtenerRolActual() {
    const sel = document.getElementById("selector-rol");
    if (sel) return sel.value;
    return window.TERRITORIO_ROL || localStorage.getItem("rol") || localStorage.getItem("tp_rol") || "funcionario";
  }

  function obtenerToken() {
    if (obtenerRolActual() !== "funcionario") return null;
    return (
      localStorage.getItem("funcionario_token") ||
      localStorage.getItem("token_funcionario") ||
      localStorage.getItem("token") ||
      localStorage.getItem("tp_token") ||
      TOKEN_DEMO
    );
  }

  function cabecerasAuth(extra) {
    const h = Object.assign({}, extra || {});
    const tok = obtenerToken();
    if (tok) h["Authorization"] = "Bearer " + tok;
    return h;
  }

  function etiquetaEstadoLote(est) {
    if (est === "aprobado") return "Aprobado";
    if (est === "bloqueado") return "Bloqueado";
    return "En revisión";
  }

  function chipNivelHtml(nivel) {
    const mapa = {
      critico: ["nivel-critico", "Crítico"],
      alto: ["nivel-alto", "Alto"],
      medio: ["nivel-medio", "Medio"],
      bajo: ["nivel-bajo", "Bajo"],
    };
    const par = mapa[nivel];
    if (!par) return `<span class="px-2 py-0.5 rounded border border-outline-variant text-label-md">${escapar(nivel)}</span>`;
    return `<span class="nivel ${par[0]}">${par[1]}</span>`;
  }

  function tituloFilaCuarentena(item) {
    if (item.regla === "Q31") {
      return `Barrio <span class="font-semibold">"${escapar(item.valor_anterior)}"</span> no está en el catálogo <span class="text-on-surface-variant text-body-sm">(${escapar(item.registro)})</span>`;
    }
    if (item.regla === "Q51") {
      return `<span class="font-semibold">${escapar(item.registro)}</span> · evento con fecha futura (${escapar(item.valor_anterior)})`;
    }
    if (item.regla === "Q01") {
      return `Columna obligatoria <span class="font-semibold">"${escapar(item.campo)}"</span> falta en ${escapar(item.archivo)}`;
    }
    if (item.regla === "Q02") {
      return `<span class="font-semibold">${escapar(item.registro)}</span> · valor "${escapar(item.valor_anterior)}" inválido en <span class="font-semibold">${escapar(item.campo)}</span>`;
    }
    return `<span class="font-semibold">${escapar(item.registro)}</span> · ${escapar(DESCRIPCION_REGLA[item.regla] || item.detalle)}`;
  }

  async function actualizarIndicadorIAHeader() {
    const el = document.getElementById("indicador-ia-header");
    if (!el) return;
    if (obtenerRolActual() !== "funcionario") {
      el.classList.add("hidden");
      el.classList.remove("lg:inline-flex");
      return;
    }
    try {
      const r = await fetch("/api/ia/estado", { headers: cabecerasAuth() });
      if (!r.ok) {
        el.classList.add("hidden");
        return;
      }
      const d = await r.json();
      if (!d.activo) {
        el.textContent = "IA local apagada · modo plantilla";
      } else {
        const mod = d.modelo_texto || (Array.isArray(d.modelos_cargados) && d.modelos_cargados[0]) || "QVAC";
        const chip = d.chip || d.donde_corre || "este equipo";
        el.textContent = `IA local · ${mod} · ${chip} · 0 llamadas externas`;
      }
      el.classList.remove("hidden");
      el.classList.add("lg:inline-flex");
    } catch (_) {
      el.classList.add("hidden");
    }
  }

  async function inicializarPantallaCalidad(contenedor, opciones) {
    const raiz = typeof contenedor === "string" ? document.querySelector(contenedor) : contenedor;
    if (!raiz) return;

    inicializarRol();

    const estado = {
      paso: 2,
      loteId: (opciones && opciones.loteId) || "sample",
      lotes: [],
      informe: null,
      cuarentena: [],
      bitacora: null,
      filtroBitacoraDestino: "",
      filtroBitacoraTexto: "",
      mostrarDetalleTecnico: false,
      resultadoAprobacion: null,
      cargando: false,
      mensajeError: "",
      mensajeOk: "",
    };

    function actualizarSelloHeader() {
      const selloTxt = document.getElementById("sello-lote-texto");
      if (!selloTxt || !estado.informe) return;
      if (obtenerRolActual() !== "funcionario") {
        const t = estado.informe.totales || {};
        selloTxt.textContent = `Vista pública · ${fmtEntero.format(t.inmuebles_limpios || 0)} inmuebles validados`;
        return;
      }
      const l = estado.informe.lote || {};
      const t = estado.informe.totales || {};
      const prefijo = l.estado === "aprobado" ? "Datos aprobados" : etiquetaEstadoLote(l.estado);
      selloTxt.textContent =
        `${prefijo} · lote ${l.id} · ${fmtEntero.format(t.correcciones_automaticas || 0)} correcciones`;
    }

    async function cargarDatos() {
      estado.cargando = true;
      estado.mensajeError = "";
      render();
      actualizarIndicadorIAHeader();
      try {
        if (obtenerRolActual() !== "funcionario") {
          const rPub = await fetch("/api/publico/calidad");
          if (!rPub.ok) throw new Error("No se pudo cargar el resumen público de calidad.");
          estado.informe = await rPub.json();
          estado.cuarentena = [];
          estado.cargando = false;
          actualizarSelloHeader();
          render();
          return;
        }

        const rLista = await fetch("/api/lotes", { headers: cabecerasAuth() });
        if (rLista.status === 401) {
          throw new Error("Acceso restringido: se requiere sesión de funcionario para ver el detalle de lotes.");
        }
        if (rLista.ok) {
          const dLista = await rLista.json();
          estado.lotes = dLista.lotes || [];
          if (estado.lotes.length > 0 && !estado.lotes.some((x) => x.id === estado.loteId)) {
            estado.loteId = estado.lotes[0].id;
          }
        }

        let rCal = await fetch(`/api/lotes/${encodeURIComponent(estado.loteId)}/calidad`, {
          headers: cabecerasAuth(),
        });
        if (rCal.status === 404 && estado.loteId === "sample") {
          rCal = await fetch("/api/lotes?origen=sample", { method: "POST", headers: cabecerasAuth() });
        }
        if (!rCal.ok) {
          const err = await rCal.json().catch(() => ({}));
          throw new Error(err.detail || "No se pudo consultar el informe de calidad del lote.");
        }
        estado.informe = await rCal.json();

        const rCuar = await fetch(`/api/lotes/${encodeURIComponent(estado.loteId)}/cuarentena`, {
          headers: cabecerasAuth(),
        });
        estado.cuarentena = rCuar.ok ? await rCuar.json() : [];

        if (estado.mostrarDetalleTecnico) {
          await cargarBitacora();
        }
      } catch (e) {
        estado.mensajeError = e.message || "Error inesperado al cargar datos de calidad.";
      } finally {
        estado.cargando = false;
        actualizarSelloHeader();
        render();
      }
    }

    async function cargarBitacora() {
      const rBit = await fetch(`/api/lotes/${encodeURIComponent(estado.loteId)}/bitacora`, {
        headers: cabecerasAuth(),
      });
      if (rBit.ok) estado.bitacora = await rBit.json();
    }

    async function subirLoteNuevo(formEl) {
      estado.cargando = true;
      estado.mensajeError = "";
      estado.mensajeOk = "";
      render();
      try {
        const fd = new FormData(formEl);
        const r = await fetch("/api/lotes", {
          method: "POST",
          headers: cabecerasAuth(),
          body: fd,
        });
        const body = await r.json().catch(() => ({}));
        if (!r.ok) throw new Error(body.detail || "No fue posible procesar el lote cargado.");
        estado.loteId = body.lote.id;
        estado.resultadoAprobacion = null;
        estado.bitacora = null;
        estado.paso = 2;
        estado.mensajeOk = `Lote «${body.lote.id}» validado. Originales guardados sin cambios con huella SHA-256.`;
        await cargarDatos();
      } catch (e) {
        estado.cargando = false;
        estado.mensajeError = e.message;
        render();
      }
    }

    async function recargarSample() {
      estado.cargando = true;
      estado.mensajeError = "";
      estado.mensajeOk = "";
      render();
      try {
        const r = await fetch("/api/lotes?origen=sample&id_lote=sample", {
          method: "POST",
          headers: cabecerasAuth(),
        });
        const body = await r.json().catch(() => ({}));
        if (!r.ok) throw new Error(body.detail || "No se pudo recargar el lote de ejemplo.");
        estado.loteId = "sample";
        estado.resultadoAprobacion = null;
        estado.bitacora = null;
        estado.paso = 2;
        estado.mensajeOk = "Lote «sample» procesado desde data/raw/.";
        await cargarDatos();
      } catch (e) {
        estado.cargando = false;
        estado.mensajeError = e.message;
        render();
      }
    }

    async function decidirCuarentena(item, accion, valor, puntajeSugerencia) {
      estado.mensajeError = "";
      estado.mensajeOk = "";
      try {
        const payload = {
          accion: accion,
          valor: valor != null ? String(valor) : null,
          regla: item.regla,
          campo: item.campo || null,
          puntaje_sugerencia: puntajeSugerencia != null ? Number(puntajeSugerencia) : null,
        };
        const r = await fetch(
          `/api/lotes/${encodeURIComponent(estado.loteId)}/cuarentena/${encodeURIComponent(item.registro)}`,
          {
            method: "POST",
            headers: cabecerasAuth({ "Content-Type": "application/json" }),
            body: JSON.stringify(payload),
          }
        );
        const body = await r.json().catch(() => ({}));
        if (!r.ok) throw new Error(body.detail || "No se pudo registrar la decisión en cuarentena.");
        estado.mensajeOk = `Decisión registrada en bitácora para ${item.registro}.`;
        estado.bitacora = null;
        await cargarDatos();
      } catch (e) {
        estado.mensajeError = e.message;
        render();
      }
    }

    async function ejecutarAprobacion() {
      estado.cargando = true;
      estado.mensajeError = "";
      estado.mensajeOk = "";
      render();
      try {
        const r = await fetch(`/api/lotes/${encodeURIComponent(estado.loteId)}/aprobar`, {
          method: "POST",
          headers: cabecerasAuth({ "Content-Type": "application/json" }),
          body: JSON.stringify({ usuario: "funcionario" }),
        });
        const body = await r.json().catch(() => ({}));
        if (!r.ok) throw new Error(body.detail || "No se pudo aprobar el lote.");
        estado.resultadoAprobacion = body;
        estado.paso = 4;
        estado.mensajeOk = `Lote «${estado.loteId}» aprobado (versión ${body.version.version}) y modelo recalculado.`;
        await cargarDatos();
      } catch (e) {
        estado.cargando = false;
        estado.mensajeError = e.message;
        render();
      }
    }

    async function descargarInforme(formato) {
      try {
        const r = await fetch(
          `/api/lotes/${encodeURIComponent(estado.loteId)}/informe?formato=${encodeURIComponent(formato)}`,
          { headers: cabecerasAuth() }
        );
        if (!r.ok) throw new Error("No se pudo descargar el informe.");
        const blob = await r.blob();
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `informe_calidad_${estado.loteId}.${formato}`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        URL.revokeObjectURL(url);
      } catch (e) {
        estado.mensajeError = e.message;
        render();
      }
    }

    function renderVistaPublica() {
      const inf = estado.informe || { totales: {}, por_regla: {} };
      const t = inf.totales || {};
      const reglasConConteo = Object.entries(inf.por_regla || {}).filter(([, v]) => v.registros > 0);
      raiz.innerHTML = `
        <section class="flex flex-col md:flex-row md:items-end justify-between gap-4">
          <div>
            <h1 class="font-headline-lg text-headline-lg text-on-surface">Calidad de datos (resumen público)</h1>
            <p class="font-body-md text-body-md text-on-surface-variant mt-1">
              Conteos agregados del lote validado (${escapar(inf.lote || "sample")}). Sin códigos individuales ni datos de hogares (Ley 1581 de 2012).
            </p>
          </div>
          <a href="/publico.html" class="bg-primary-container text-on-primary font-label-lg text-label-lg px-4 py-2 rounded-lg hover:bg-primary transition-colors self-start">
            Consultar mi barrio →
          </a>
        </section>

        <section class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-space-md">
          <div class="bg-surface-container-lowest border border-outline-variant rounded-lg p-space-lg">
            <div class="font-kpi-lg text-kpi-lg tabular-nums text-primary-container">${fmtEntero.format(t.inmuebles_limpios || 0)}</div>
            <div class="text-body-md text-on-surface-variant mt-1">inmuebles validados de ${fmtEntero.format(t.inmuebles_entrada || 0)} recibidos</div>
          </div>
          <div class="bg-surface-container-lowest border border-outline-variant rounded-lg p-space-lg">
            <div class="font-kpi-lg text-kpi-lg tabular-nums" style="color:#047857">${fmtEntero.format(t.correcciones_automaticas || 0)}</div>
            <div class="text-body-md text-on-surface-variant mt-1">correcciones automáticas auditadas</div>
          </div>
          <div class="bg-surface-container-lowest border border-outline-variant rounded-lg p-space-lg">
            <div class="font-kpi-lg text-kpi-lg tabular-nums" style="color:#B45309">${fmtEntero.format(t.marcas || 0)}</div>
            <div class="text-body-md text-on-surface-variant mt-1">advertencias marcadas para visita</div>
          </div>
          <div class="bg-surface-container-lowest border border-outline-variant rounded-lg p-space-lg">
            <div class="font-kpi-lg text-kpi-lg tabular-nums" style="color:#B42318">${fmtEntero.format(t.registros_en_cuarentena || 0)}</div>
            <div class="text-body-md text-on-surface-variant mt-1">registros apartados en cuarentena</div>
          </div>
        </section>

        <section class="bg-surface-container-lowest border border-outline-variant rounded-lg overflow-hidden">
          <div class="px-space-lg py-space-md border-b border-outline-variant bg-surface-container-low">
            <h2 class="font-headline-sm text-headline-sm text-on-surface">Controles de calidad aplicados</h2>
          </div>
          <div class="divide-y divide-outline-variant">
            ${
              reglasConConteo.length
                ? reglasConConteo
                    .map(
                      ([id, r]) => `
                      <div class="px-space-lg py-3 flex items-center justify-between gap-4">
                        <span class="text-body-md text-on-surface">${escapar(DESCRIPCION_REGLA[id] || r.nombre)}</span>
                        <span class="font-label-lg text-label-lg tabular-nums text-on-surface">${fmtEntero.format(r.registros)}</span>
                      </div>`
                    )
                    .join("")
                : `<div class="p-space-lg text-body-md text-on-surface-variant">Sin hallazgos registrados.</div>`
            }
          </div>
        </section>
      `;
    }

    function renderPasoStepper(num, etiqueta) {
      const activo = estado.paso === num;
      const completado = estado.paso > num;
      if (activo) {
        return `
          <button type="button" data-paso="${num}" class="flex items-center gap-1.5 text-primary-container cursor-pointer focus:outline-none">
            <span class="w-5 h-5 rounded-full bg-primary-container text-on-primary font-label-sm text-label-sm flex items-center justify-center tabular-nums">${num}</span>
            <span class="font-label-lg text-label-lg">${escapar(etiqueta)}</span>
          </button>`;
      }
      if (completado) {
        return `
          <button type="button" data-paso="${num}" class="flex items-center gap-1.5 text-on-surface-variant hover:text-on-surface cursor-pointer focus:outline-none">
            <span class="material-symbols-outlined text-[18px]" style="color: #047857;">check_circle</span>
            <span class="font-label-md text-label-md">${num} ${escapar(etiqueta)}</span>
          </button>`;
      }
      return `
        <button type="button" data-paso="${num}" class="flex items-center gap-1.5 text-on-surface-variant hover:text-on-surface cursor-pointer focus:outline-none">
          <span class="w-5 h-5 rounded-full bg-surface-container-high text-on-surface-variant font-label-sm text-label-sm flex items-center justify-center tabular-nums">${num}</span>
          <span class="font-label-md text-label-md">${escapar(etiqueta)}</span>
        </button>`;
    }

    function renderFilaDecisionStitch(item, idx) {
      const esPendiente = item.estado === "pendiente";
      const esBloquea = item.severidad === "bloquea";
      const sugs = Array.isArray(item.sugerencias) ? item.sugerencias : [];
      const topSug = sugs.length > 0 ? sugs[0] : null;

      let estadoTexto = esBloquea
        ? "Bloqueante · Pendiente de decisión del funcionario"
        : "Pendiente de decisión del funcionario";
      let colorEstado = esBloquea ? "color:#B42318;font-weight:600" : "";
      if (!esPendiente) {
        estadoTexto = `Resuelto: ${item.estado}${item.valor_nuevo ? " (" + item.valor_nuevo + ")" : ""}`;
        colorEstado = "color:#047857;font-weight:600";
      }

      let lineaSugerencia = "";
      if (topSug && esPendiente) {
        const otrasChips = sugs
          .slice(1)
          .map(
            (s, j) =>
              `<button type="button" data-acc="sug-alt" data-idx="${idx}" data-sidx="${j + 1}" class="font-label-sm text-label-sm text-primary-container bg-surface-container-low hover:bg-surface-container border border-outline-variant px-2 py-0.5 rounded cursor-pointer tabular-nums">"${escapar(
                s.candidato
              )}" ${fmtPuntaje.format(s.puntaje)}</button>`
          )
          .join(" ");

        lineaSugerencia = `
          <div class="flex flex-wrap items-center gap-2">
            <span class="font-body-md text-body-md text-on-surface tabular-nums">
              ¿Quiso decir <span class="font-semibold text-primary-container">"${escapar(topSug.candidato)}"</span>? ${fmtPuntaje.format(topSug.puntaje)}
            </span>
            <span class="font-label-sm text-label-sm text-on-surface-variant bg-surface-container-low border border-outline-variant px-2 py-0.5 rounded">
              Sugerencia de IA local · usted decide
            </span>
            ${otrasChips}
          </div>`;
      }

      let botonesHtml = "";
      if (esPendiente) {
        if (topSug) {
          botonesHtml = `
            <div class="flex flex-wrap items-center gap-2.5 shrink-0">
              <button type="button" data-acc="aplicar-sug" data-idx="${idx}" class="bg-primary-container text-on-primary font-label-lg text-label-lg px-4 py-2 rounded-lg hover:bg-primary transition-colors duration-150 cursor-pointer">
                Aplicar
              </button>
              <button type="button" data-acc="otra" data-idx="${idx}" class="bg-surface-container-lowest border border-outline-variant text-on-surface font-label-lg text-label-lg px-4 py-2 rounded-lg hover:bg-surface-container-low transition-colors duration-150 cursor-pointer">
                Otra
              </button>
              ${
                item.registro === "(archivo)"
                  ? ""
                  : `<button type="button" data-acc="excluir" data-idx="${idx}" class="bg-surface-container-lowest border border-outline-variant text-on-surface font-label-lg text-label-lg px-4 py-2 rounded-lg hover:bg-surface-container-low transition-colors duration-150 cursor-pointer">
                      Excluir
                    </button>`
              }
            </div>`;
        } else {
          botonesHtml = `
            <div class="flex flex-wrap items-center gap-2.5 shrink-0">
              <button type="button" data-acc="aprobar-item" data-idx="${idx}" ${
            esBloquea
              ? 'disabled title="Regla bloqueante: debe corregir el valor o excluir el registro"'
              : ""
          } class="bg-surface-container-lowest border border-outline-variant text-on-surface font-label-lg text-label-lg px-4 py-2 rounded-lg hover:bg-surface-container-low transition-colors duration-150 ${
            esBloquea ? "opacity-45 cursor-not-allowed" : "cursor-pointer"
          }">
                Aprobar tal cual
              </button>
              <button type="button" data-acc="otra" data-idx="${idx}" class="bg-surface-container-lowest border border-outline-variant text-on-surface font-label-lg text-label-lg px-4 py-2 rounded-lg hover:bg-surface-container-low transition-colors duration-150 cursor-pointer">
                Corregir
              </button>
              ${
                item.registro === "(archivo)"
                  ? ""
                  : `<button type="button" data-acc="excluir" data-idx="${idx}" class="bg-surface-container-lowest border border-outline-variant text-on-surface font-label-lg text-label-lg px-4 py-2 rounded-lg hover:bg-surface-container-low transition-colors duration-150 cursor-pointer">
                      Excluir
                    </button>`
              }
            </div>`;
        }
      }

      return `
        <div class="p-space-lg flex flex-col md:flex-row md:items-center justify-between gap-4 transition-colors duration-150 ${
          !esPendiente ? "bg-surface-container-low" : ""
        }" data-registro="${escapar(item.registro)}">
          <div class="space-y-1.5">
            <p class="font-body-lg text-body-lg text-on-surface tabular-nums">
              ${tituloFilaCuarentena(item)}
            </p>
            ${lineaSugerencia}
            <p class="font-body-sm text-body-sm text-on-surface-variant" style="${colorEstado}">
              ${escapar(estadoTexto)}
            </p>
          </div>
          ${botonesHtml}
        </div>`;
    }

    function render() {
      if (obtenerRolActual() !== "funcionario") {
        if (estado.cargando && !estado.informe) {
          raiz.innerHTML = `<section class="bg-surface-container-lowest border border-outline-variant rounded-lg p-space-lg text-body-md text-on-surface-variant">Cargando resumen público…</section>`;
          return;
        }
        renderVistaPublica();
        return;
      }

      const titulosPaso = {
        1: ["Carga de lote de datos", "Suba archivos CSV, Excel (.xlsx) o GeoJSON para validarlos con las reglas del municipio."],
        2: ["Revisión de datos", "Verifique las correcciones automáticas y resuelva las inconsistencias pendientes antes de aprobar el lote."],
        3: ["Aprobación del lote", "Confirme que no queden bloqueantes pendientes para publicar los datos limpios y recalcular el riesgo y el plan."],
        4: ["Qué cambió", "Comparación de indicadores críticos entre la versión anterior y el lote recién aprobado."],
      };
      const [tituloH1, subtituloH1] = titulosPaso[estado.paso] || titulosPaso[2];

      const encabezadoStepper = `
        <section class="flex flex-col md:flex-row md:items-end justify-between gap-4">
          <div>
            <h1 class="font-headline-lg text-headline-lg text-on-surface">${escapar(tituloH1)}</h1>
            <p class="font-body-md text-body-md text-on-surface-variant mt-1">${escapar(subtituloH1)}</p>
          </div>
          <nav aria-label="Progreso de carga de datos" class="flex items-center gap-2 sm:gap-3 bg-surface-container-lowest border border-outline-variant rounded-lg px-4 py-2.5 self-start md:self-auto">
            ${renderPasoStepper(1, "Cargar")}
            <span class="text-outline-variant font-body-sm text-body-sm">/</span>
            ${renderPasoStepper(2, "Revisar")}
            <span class="text-outline-variant font-body-sm text-body-sm">/</span>
            ${renderPasoStepper(3, "Aprobar")}
            <span class="text-outline-variant font-body-sm text-body-sm">/</span>
            ${renderPasoStepper(4, "Qué cambió")}
          </nav>
        </section>`;

      const avisos = `
        ${
          estado.mensajeError
            ? `<div role="alert" class="rounded-lg border px-4 py-3 text-body-md" style="background:#FEF2F2;border-color:#B42318;color:#B42318">
                <strong>Atención:</strong> ${escapar(estado.mensajeError)}
              </div>`
            : ""
        }
        ${
          estado.mensajeOk
            ? `<div role="status" class="rounded-lg border px-4 py-3 text-body-md" style="background:#ECFDF5;border-color:#047857;color:#047857">
                ${escapar(estado.mensajeOk)}
              </div>`
            : ""
        }`;

      if (estado.cargando && !estado.informe) {
        raiz.innerHTML =
          encabezadoStepper +
          avisos +
          `<section class="bg-surface-container-lowest border border-outline-variant rounded-lg p-space-lg text-body-md text-on-surface-variant">Validando lote con las reglas de calidad…</section>`;
        enlazarEventos();
        return;
      }

      const seccionCargar = `
        <section class="bg-surface-container-lowest border border-outline-variant rounded-lg p-space-lg space-y-4 ${
          estado.paso === 1 ? "" : "hidden"
        }">
          <div class="flex items-center justify-between flex-wrap gap-2">
            <h2 class="font-headline-sm text-headline-sm text-on-surface">Subir archivos del lote</h2>
            <span class="text-body-sm text-on-surface-variant">Los códigos prediales de 17 dígitos se leen siempre como texto.</span>
          </div>
          <form id="form-subir-lote" class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 items-end">
            <label class="block space-y-1">
              <span class="font-label-md text-label-md text-on-surface">Nombre del lote</span>
              <input type="text" name="id_lote" placeholder="ej. corte-dic-2026" class="w-full px-3 py-2 border border-outline-variant rounded-lg text-body-md bg-surface-container-lowest"/>
            </label>
            <label class="block space-y-1">
              <span class="font-label-md text-label-md text-on-surface">Inmuebles (CSV o XLSX)</span>
              <input type="file" name="inmuebles" accept=".csv,.xlsx,.xls" class="w-full px-3 py-1.5 border border-outline-variant rounded-lg text-body-sm bg-surface-container-lowest"/>
            </label>
            <label class="block space-y-1">
              <span class="font-label-md text-label-md text-on-surface">Hogares (CSV o XLSX, opcional)</span>
              <input type="file" name="hogares" accept=".csv,.xlsx,.xls" class="w-full px-3 py-1.5 border border-outline-variant rounded-lg text-body-sm bg-surface-container-lowest"/>
            </label>
            <label class="block space-y-1">
              <span class="font-label-md text-label-md text-on-surface">Eventos históricos (CSV o XLSX, opcional)</span>
              <input type="file" name="eventos" accept=".csv,.xlsx,.xls" class="w-full px-3 py-1.5 border border-outline-variant rounded-lg text-body-sm bg-surface-container-lowest"/>
            </label>
            <label class="block space-y-1">
              <span class="font-label-md text-label-md text-on-surface">Zonas de amenaza (GeoJSON, opcional)</span>
              <input type="file" name="zonas" accept=".geojson,.json" class="w-full px-3 py-1.5 border border-outline-variant rounded-lg text-body-sm bg-surface-container-lowest"/>
            </label>
            <div class="flex flex-wrap gap-2.5">
              <button type="submit" ${estado.cargando ? "disabled" : ""} class="bg-primary-container text-on-primary font-label-lg text-label-lg px-4 py-2 rounded-lg hover:bg-primary transition-colors cursor-pointer">
                Cargar y validar
              </button>
              <button type="button" id="btn-recargar-sample" ${estado.cargando ? "disabled" : ""} class="bg-surface-container-lowest border border-outline-variant text-on-surface font-label-lg text-label-lg px-4 py-2 rounded-lg hover:bg-surface-container-low transition-colors cursor-pointer">
                Recargar sample
              </button>
            </div>
          </form>
        </section>`;

      const inf = estado.informe;
      if (!inf) {
        raiz.innerHTML = encabezadoStepper + avisos + seccionCargar;
        enlazarEventos();
        return;
      }

      const t = inf.totales || {};
      const pr = inf.por_regla || {};
      const c26 = inf.construcciones_2026 || {};
      const bloq = inf.bloqueantes_pendientes || 0;
      const itemsPend = estado.cuarentena.filter((x) => x.estado === "pendiente");

      const tarjetaResumenLote = `
        <section class="bg-surface-container-lowest border border-outline-variant rounded-lg px-space-lg py-space-md flex flex-col lg:flex-row lg:items-center justify-between gap-3">
          <div class="flex items-center gap-3 flex-wrap">
            <span class="material-symbols-outlined text-[22px] text-primary-container">folder_open</span>
            <p class="font-body-lg text-body-lg text-on-surface tabular-nums">
              <span class="font-semibold">Lote ${escapar(inf.lote.id)}</span> ·
              ${fmtEntero.format((inf.lote.archivos || []).length)} archivos ·
              ${fmtEntero.format(t.inmuebles_entrada)} inmuebles recibidos →
              <span class="font-semibold">${fmtEntero.format(t.inmuebles_limpios)} limpios</span>
            </p>
          </div>
          <div class="flex items-center gap-2.5 flex-wrap">
            ${
              estado.lotes.length > 1
                ? `<select id="selector-lote" aria-label="Seleccionar lote" class="bg-surface-container-low border border-outline-variant rounded px-2.5 py-1 font-label-md text-label-md text-on-surface">
                    ${estado.lotes
                      .map(
                        (l) =>
                          `<option value="${escapar(l.id)}" ${l.id === estado.loteId ? "selected" : ""}>Lote ${escapar(
                            l.id
                          )}</option>`
                      )
                      .join("")}
                   </select>`
                : ""
            }
            <button type="button" id="btn-ir-cargar" class="font-label-md text-label-md text-primary-container hover:underline px-2 py-1 cursor-pointer">
              + Cargar nuevo lote
            </button>
            <span class="font-label-md text-label-md px-2.5 py-1 rounded border ${
              inf.lote.estado === "bloqueado"
                ? "border-[#B42318] text-[#B42318] bg-[#FEF2F2]"
                : inf.lote.estado === "aprobado"
                ? "border-[#047857] text-[#047857] bg-[#ECFDF5]"
                : "text-on-surface-variant bg-surface-container-low border-outline-variant"
            }">
              ${etiquetaEstadoLote(inf.lote.estado)}
            </span>
          </div>
        </section>`;

      const listaCorregidos = [
        [pr.Q10 && pr.Q10.corregidos, "duplicados eliminados (se conserva uno)"],
        [pr.Q20 && pr.Q20.corregidos, "coordenadas invertidas"],
        [pr.Q30 && pr.Q30.corregidos, "nombres de barrio normalizados"],
        [
          ((pr.Q40 && pr.Q40.corregidos) || 0) + ((pr.Q41 && pr.Q41.corregidos) || 0),
          "datos vacíos completados con el peor caso y marcados como inciertos",
        ],
        [
          ((pr.Q02 && pr.Q02.corregidos) || 0) + ((pr.Q80 && pr.Q80.corregidos) || 0),
          "categorías o códigos prediales normalizados como texto",
        ],
      ].filter(([n]) => n > 0);

      const listaMarcas = [
        [
          pr.Q52 && pr.Q52.marcados,
          `construcciones de 2026 sin visita vigente (${fmtEntero.format(c26.nunca_visitadas || 0)} nunca visitadas de ${fmtEntero.format(c26.total || 0)})`,
        ],
        [pr.Q50 && pr.Q50.marcados, "visitas anteriores a la construcción"],
        [pr.Q61 && pr.Q61.marcados, "inmuebles en dos zonas"],
        [pr.Q71 && pr.Q71.marcados, "inmuebles sin hogares"],
        [pr.Q73 && pr.Q73.marcados, "eventos fuera de su zona"],
        [pr.Q60 && pr.Q60.marcados, "niveles que no coinciden con el mapa"],
        [pr.Q01 && pr.Q01.marcados, "columnas con nombre alternativo mapeadas"],
        [pr.Q80 && pr.Q80.marcados, "códigos prediales con largo distinto de 17 dígitos"],
      ].filter(([n]) => n > 0);

      // Tres tarjetas principales en grilla Stitch (2 arriba lg:col-span-6, 1 ancha abajo lg:col-span-12)
      const grillaTresTarjetas = `
        <section class="grid grid-cols-1 lg:grid-cols-12 gap-space-lg ${
          estado.paso === 2 || estado.paso === 3 ? "" : "hidden"
        }">
          <!-- Tarjeta 1: Verde (Corregido automáticamente) -->
          <article class="lg:col-span-6 bg-surface-container-lowest border border-outline-variant rounded-lg overflow-hidden flex flex-col justify-between" style="border-top: 3px solid #047857;">
            <div>
              <div class="px-space-lg py-space-md border-b border-outline-variant flex items-center justify-between" style="background-color: #ECFDF5;">
                <div class="flex items-center gap-2.5">
                  <span class="material-symbols-outlined text-[22px]" style="color: #047857;">check_circle</span>
                  <h2 class="font-headline-sm text-headline-sm text-on-surface">Corregido automáticamente</h2>
                </div>
                <span class="font-kpi-lg text-kpi-lg tabular-nums" style="color: #047857;">${fmtEntero.format(t.correcciones_automaticas)}</span>
              </div>
              <div class="p-space-lg">
                ${
                  listaCorregidos.length
                    ? `<ul class="space-y-2.5 font-body-md text-body-md text-on-surface tabular-nums">
                        ${listaCorregidos
                          .map(
                            ([n, txt]) => `
                            <li class="flex items-start gap-2.5">
                              <span class="mt-1.5 w-1.5 h-1.5 rounded-full shrink-0" style="background-color: #047857;"></span>
                              <span><strong class="font-semibold">${fmtEntero.format(n)}</strong> ${escapar(txt)}</span>
                            </li>`
                          )
                          .join("")}
                       </ul>`
                    : `<p class="text-body-md text-on-surface-variant">Sin correcciones automáticas en este lote.</p>`
                }
              </div>
            </div>
            <div class="px-space-lg py-3 border-t border-outline-variant bg-surface-container-low">
              <button type="button" data-ver-bitacora="bitacora" class="font-label-lg text-label-lg text-primary-container hover:underline inline-flex items-center gap-1 cursor-pointer">
                <span>Ver cambios</span>
                <span class="material-symbols-outlined text-[18px]">arrow_forward</span>
              </button>
            </div>
          </article>

          <!-- Tarjeta 2: Ámbar (Marcado para tener en cuenta) -->
          <article class="lg:col-span-6 bg-surface-container-lowest border border-outline-variant rounded-lg overflow-hidden flex flex-col justify-between" style="border-top: 3px solid #B45309;">
            <div>
              <div class="px-space-lg py-space-md border-b border-outline-variant flex items-center justify-between" style="background-color: #FFFBEB;">
                <div class="flex items-center gap-2.5">
                  <span class="material-symbols-outlined text-[22px]" style="color: #B45309;">flag</span>
                  <h2 class="font-headline-sm text-headline-sm text-on-surface">Marcado para tener en cuenta</h2>
                </div>
                <span class="font-kpi-lg text-kpi-lg tabular-nums" style="color: #B45309;">${fmtEntero.format(t.marcas)}</span>
              </div>
              <div class="p-space-lg">
                ${
                  listaMarcas.length
                    ? `<ul class="space-y-2.5 font-body-md text-body-md text-on-surface tabular-nums">
                        ${listaMarcas
                          .map(
                            ([n, txt]) => `
                            <li class="flex items-start gap-2.5">
                              <span class="mt-1.5 w-1.5 h-1.5 rounded-full shrink-0" style="background-color: #B45309;"></span>
                              <span><strong class="font-semibold">${fmtEntero.format(n)}</strong> ${escapar(txt)}</span>
                            </li>`
                          )
                          .join("")}
                       </ul>`
                    : `<p class="text-body-md text-on-surface-variant">Sin advertencias marcadas en este lote.</p>`
                }
              </div>
            </div>
            <div class="px-space-lg py-3 border-t border-outline-variant bg-surface-container-low">
              <button type="button" data-ver-bitacora="marca" class="font-label-lg text-label-lg text-primary-container hover:underline inline-flex items-center gap-1 cursor-pointer">
                <span>Ver</span>
                <span class="material-symbols-outlined text-[18px]">arrow_forward</span>
              </button>
            </div>
          </article>

          <!-- Tarjeta 3: Roja ancha (Necesita su decisión) -->
          <article class="lg:col-span-12 bg-surface-container-lowest border border-outline-variant rounded-lg overflow-hidden" style="border-top: 3px solid #B42318;">
            <div class="px-space-lg py-space-md border-b border-outline-variant flex items-center justify-between" style="background-color: #FEF2F2;">
              <div class="flex items-center gap-2.5">
                <span class="material-symbols-outlined text-[22px]" style="color: #B42318;">front_hand</span>
                <h2 class="font-headline-sm text-headline-sm text-on-surface">Necesita su decisión</h2>
              </div>
              <span class="font-kpi-lg text-kpi-lg tabular-nums" style="color: #B42318;">${fmtEntero.format(itemsPend.length)}</span>
            </div>
            <div class="divide-y divide-outline-variant">
              ${
                estado.cuarentena.length
                  ? estado.cuarentena.map((it, idx) => renderFilaDecisionStitch(it, idx)).join("")
                  : `<div class="p-space-lg text-body-md text-on-surface-variant">No hay registros en cuarentena en este lote.</div>`
              }
            </div>
          </article>
        </section>`;

      const textoAyudaAprobar =
        bloq > 0
          ? `Bloqueado: resuelva ${fmtEntero.format(bloq)} inconsistencia(s) bloqueante(s) para habilitar la aprobación`
          : itemsPend.length > 0
          ? `Sin bloqueantes pendientes (${fmtEntero.format(itemsPend.length)} advertencia(s) en cuarentena quedarán fuera si no se aprueban)`
          : "Todas las decisiones han sido resueltas. Listo para aprobar y recalcular.";

      const barraInferiorAprobar = `
        <section class="bg-surface-container-lowest border border-outline-variant rounded-lg p-space-lg space-y-4 ${
          estado.paso === 2 || estado.paso === 3 ? "" : "hidden"
        }">
          <div class="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
            <div class="flex flex-col sm:flex-row sm:items-center gap-3">
              <button type="button" id="btn-aprobar-lote" ${bloq > 0 || estado.cargando ? "disabled" : ""} class="${
        bloq > 0 || estado.cargando
          ? "bg-surface-container-high text-on-surface-variant cursor-not-allowed"
          : "bg-primary-container text-on-primary hover:bg-primary cursor-pointer"
      } font-label-lg text-label-lg px-5 py-2.5 rounded-lg transition-colors duration-150">
                Aprobar y recalcular
              </button>
              <span class="font-body-md text-body-md text-on-surface-variant">
                ${escapar(textoAyudaAprobar)}
              </span>
            </div>
            <div class="flex flex-wrap items-center gap-5">
              <button type="button" id="btn-toggle-detalle" class="font-label-lg text-label-lg text-primary-container hover:underline inline-flex items-center gap-1.5 cursor-pointer">
                <span class="material-symbols-outlined text-[18px]">receipt_long</span>
                <span>${estado.mostrarDetalleTecnico ? "Ocultar detalle técnico y bitácora" : "Detalle técnico y bitácora"}</span>
              </button>
              <div class="inline-flex items-center gap-2">
                <span class="material-symbols-outlined text-[18px] text-primary-container">download</span>
                <button type="button" id="btn-descargar-csv" class="font-label-lg text-label-lg text-primary-container hover:underline cursor-pointer">Informe CSV</button>
                <span class="text-outline-variant">/</span>
                <button type="button" id="btn-descargar-json" class="font-label-lg text-label-lg text-primary-container hover:underline cursor-pointer">JSON</button>
              </div>
            </div>
          </div>
          <div class="pt-3 border-t border-outline-variant flex flex-wrap justify-between gap-2">
            <p class="font-body-sm text-body-sm text-on-surface-variant">
              Nada se borra: el archivo original se guarda sin cambios en <code>lotes/${escapar(inf.lote.id)}/originales/</code>.
            </p>
            <p class="font-body-sm text-body-sm text-on-surface-variant tabular-nums">
              Huella SHA-256: <code title="${escapar(inf.lote.huella)}">${escapar(String(inf.lote.huella).slice(0, 16))}…</code>
            </p>
          </div>
        </section>`;

      const qc = estado.resultadoAprobacion && estado.resultadoAprobacion.que_cambio;
      const seccionQueCambio = `
        <section class="bg-surface-container-lowest border border-outline-variant rounded-lg p-space-lg space-y-5 ${
          estado.paso === 4 ? "" : "hidden"
        }">
          ${
            qc
              ? `
                <div class="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <h2 class="font-headline-sm text-headline-sm text-on-surface">
                      Versión ${qc.version_anterior ? fmtEntero.format(qc.version_anterior) : "inicial"} → Versión ${fmtEntero.format(qc.version_nueva)}
                    </h2>
                    <p class="text-body-sm text-on-surface-variant mt-0.5">
                      Aprobado por ${escapar(estado.resultadoAprobacion.lote.aprobado_por || "funcionario")} · Huella SHA-256 verificada.
                    </p>
                  </div>
                  <div class="flex gap-2.5">
                    <a href="/" class="bg-primary-container text-on-primary font-label-lg text-label-lg px-4 py-2 rounded-lg hover:bg-primary transition-colors">
                      Ir al tablero →
                    </a>
                    <a href="/mapa.html" class="bg-surface-container-lowest border border-outline-variant text-on-surface font-label-lg text-label-lg px-4 py-2 rounded-lg hover:bg-surface-container-low transition-colors">
                      Ver lista en el mapa
                    </a>
                  </div>
                </div>
                <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                  <div class="bg-surface-container-low border border-outline-variant rounded-lg p-4">
                    <div class="text-body-sm text-on-surface-variant">Inmuebles limpios</div>
                    <div class="font-headline-lg text-headline-lg tabular-nums mt-1">${fmtEntero.format(qc.inmuebles_antes)} → ${fmtEntero.format(qc.inmuebles_despues)}</div>
                  </div>
                  <div class="bg-surface-container-low border border-outline-variant rounded-lg p-4">
                    <div class="text-body-sm text-on-surface-variant">Inmuebles en nivel Crítico</div>
                    <div class="font-headline-lg text-headline-lg tabular-nums mt-1" style="color:#B42318">${fmtEntero.format(qc.criticos_antes)} → ${fmtEntero.format(qc.criticos_despues)}</div>
                  </div>
                  <div class="bg-surface-container-low border border-outline-variant rounded-lg p-4">
                    <div class="text-body-sm text-on-surface-variant">Personas en nivel Crítico</div>
                    <div class="font-headline-lg text-headline-lg tabular-nums mt-1">${fmtEntero.format(qc.personas_critico_antes)} → ${fmtEntero.format(qc.personas_critico_despues)}</div>
                  </div>
                  <div class="bg-surface-container-low border border-outline-variant rounded-lg p-4">
                    <div class="text-body-sm text-on-surface-variant">Inmuebles que cambiaron de nivel</div>
                    <div class="font-headline-lg text-headline-lg tabular-nums mt-1 text-primary-container">${fmtEntero.format(qc.cambiaron_nivel)}</div>
                  </div>
                </div>
                ${
                  qc.detalle_cambios_nivel && qc.detalle_cambios_nivel.length
                    ? `<div class="overflow-x-auto border border-outline-variant rounded-lg">
                        <table class="w-full text-left text-body-md">
                          <thead class="bg-surface-container-low border-b border-outline-variant">
                            <tr>
                              <th class="px-4 py-2.5 font-semibold">Inmueble</th>
                              <th class="px-4 py-2.5 font-semibold">Nivel anterior</th>
                              <th class="px-4 py-2.5 font-semibold">Nivel nuevo</th>
                            </tr>
                          </thead>
                          <tbody class="divide-y divide-outline-variant">
                            ${qc.detalle_cambios_nivel
                              .map(
                                (c) => `
                                <tr>
                                  <td class="px-4 py-2 font-semibold tabular-nums">${escapar(c.id_inmueble)}</td>
                                  <td class="px-4 py-2">${chipNivelHtml(c.antes)}</td>
                                  <td class="px-4 py-2">${chipNivelHtml(c.despues)}</td>
                                </tr>`
                              )
                              .join("")}
                          </tbody>
                        </table>
                       </div>`
                    : `<p class="text-body-md text-on-surface-variant">Ningún inmueble cambió de nivel respecto a la versión anterior.</p>`
                }
              `
              : `<p class="text-body-md text-on-surface-variant">Aún no se ha ejecutado una nueva aprobación en esta sesión. Revise el lote en el paso 2 y pulse «Aprobar y recalcular».</p>`
          }
        </section>`;

      let seccionDetalle = "";
      if (estado.mostrarDetalleTecnico) {
        const filasBit = (estado.bitacora || []).filter((f) => {
          if (estado.filtroBitacoraDestino && f.destino !== estado.filtroBitacoraDestino) return false;
          if (estado.filtroBitacoraTexto) {
            const q = estado.filtroBitacoraTexto.toLowerCase();
            const txt = `${f.regla} ${f.archivo} ${f.registro} ${f.campo} ${f.valor_anterior} ${f.valor_nuevo} ${f.accion}`.toLowerCase();
            if (!txt.includes(q)) return false;
          }
          return true;
        });

        seccionDetalle = `
          <section id="panel-detalle-tecnico" class="bg-surface-container-lowest border border-outline-variant rounded-lg p-space-lg space-y-5">
            <h2 class="font-headline-sm text-headline-sm text-on-surface">Detalle técnico por regla y bitácora de cambios</h2>
            <div class="overflow-x-auto border border-outline-variant rounded-lg">
              <table class="w-full text-left text-body-sm tabular-nums">
                <thead class="bg-surface-container-low border-b border-outline-variant">
                  <tr>
                    <th class="px-3 py-2 font-semibold">Regla</th>
                    <th class="px-3 py-2 font-semibold">Descripción</th>
                    <th class="px-3 py-2 font-semibold">Severidad</th>
                    <th class="px-3 py-2 font-semibold">Total</th>
                    <th class="px-3 py-2 font-semibold">Corregidos</th>
                    <th class="px-3 py-2 font-semibold">Marcados</th>
                    <th class="px-3 py-2 font-semibold">Cuarentena</th>
                  </tr>
                </thead>
                <tbody class="divide-y divide-outline-variant">
                  ${Object.entries(pr)
                    .map(
                      ([rid, r]) => `
                      <tr>
                        <td class="px-3 py-2 font-mono font-semibold">${escapar(rid)}</td>
                        <td class="px-3 py-2">${escapar(DESCRIPCION_REGLA[rid] || r.nombre)}</td>
                        <td class="px-3 py-2">${escapar(r.severidad)}</td>
                        <td class="px-3 py-2 font-semibold">${fmtEntero.format(r.registros)}</td>
                        <td class="px-3 py-2">${fmtEntero.format(r.corregidos)}</td>
                        <td class="px-3 py-2">${fmtEntero.format(r.marcados)}</td>
                        <td class="px-3 py-2">${fmtEntero.format(r.en_cuarentena)}</td>
                      </tr>`
                    )
                    .join("")}
                </tbody>
              </table>
            </div>

            <div class="space-y-3">
              <div class="flex flex-wrap items-center gap-3">
                <h3 class="font-label-lg text-label-lg text-on-surface">Bitácora auditable (${fmtEntero.format(filasBit.length)} filas)</h3>
                <select id="filtro-bit-destino" class="px-2.5 py-1.5 border border-outline-variant rounded-lg text-body-sm bg-surface-container-lowest">
                  <option value="" ${estado.filtroBitacoraDestino === "" ? "selected" : ""}>Todos los destinos</option>
                  <option value="bitacora" ${estado.filtroBitacoraDestino === "bitacora" ? "selected" : ""}>Correcciones (bitácora)</option>
                  <option value="marca" ${estado.filtroBitacoraDestino === "marca" ? "selected" : ""}>Marcas</option>
                  <option value="cuarentena" ${estado.filtroBitacoraDestino === "cuarentena" ? "selected" : ""}>Cuarentena</option>
                </select>
                <input id="filtro-bit-texto" type="search" value="${escapar(
                  estado.filtroBitacoraTexto
                )}" placeholder="Filtrar por código, campo o regla…" class="px-3 py-1.5 border border-outline-variant rounded-lg text-body-sm bg-surface-container-lowest min-w-[240px]"/>
              </div>

              <div class="max-h-80 overflow-auto border border-outline-variant rounded-lg">
                <table class="w-full text-left text-body-sm tabular-nums">
                  <thead class="bg-surface-container-low border-b border-outline-variant sticky top-0">
                    <tr>
                      <th class="px-3 py-2 font-semibold">Regla</th>
                      <th class="px-3 py-2 font-semibold">Archivo</th>
                      <th class="px-3 py-2 font-semibold">Registro</th>
                      <th class="px-3 py-2 font-semibold">Campo</th>
                      <th class="px-3 py-2 font-semibold">Anterior</th>
                      <th class="px-3 py-2 font-semibold">Nuevo</th>
                      <th class="px-3 py-2 font-semibold">Acción</th>
                      <th class="px-3 py-2 font-semibold">Usuario</th>
                    </tr>
                  </thead>
                  <tbody class="divide-y divide-outline-variant">
                    ${filasBit
                      .slice(0, 250)
                      .map(
                        (f) => `
                        <tr>
                          <td class="px-3 py-1.5 font-mono">${escapar(f.regla)}</td>
                          <td class="px-3 py-1.5">${escapar(f.archivo)}</td>
                          <td class="px-3 py-1.5 font-semibold">${escapar(f.registro)}</td>
                          <td class="px-3 py-1.5">${escapar(f.campo)}</td>
                          <td class="px-3 py-1.5">${escapar(f.valor_anterior)}</td>
                          <td class="px-3 py-1.5">${escapar(f.valor_nuevo)}</td>
                          <td class="px-3 py-1.5">${escapar(f.accion)}</td>
                          <td class="px-3 py-1.5">${escapar(f.usuario)}</td>
                        </tr>`
                      )
                      .join("")}
                  </tbody>
                </table>
              </div>
            </div>
          </section>`;
      }

      raiz.innerHTML =
        encabezadoStepper +
        avisos +
        tarjetaResumenLote +
        seccionCargar +
        grillaTresTarjetas +
        barraInferiorAprobar +
        seccionQueCambio +
        seccionDetalle;

      enlazarEventos();
    }

    function enlazarEventos() {
      raiz.querySelectorAll("[data-paso]").forEach((btn) => {
        btn.onclick = () => {
          estado.paso = Number(btn.dataset.paso);
          render();
        };
      });

      const selLote = raiz.querySelector("#selector-lote");
      if (selLote) {
        selLote.onchange = () => {
          estado.loteId = selLote.value;
          estado.resultadoAprobacion = null;
          estado.bitacora = null;
          cargarDatos();
        };
      }

      const btnIrCargar = raiz.querySelector("#btn-ir-cargar");
      if (btnIrCargar) {
        btnIrCargar.onclick = () => {
          estado.paso = 1;
          render();
        };
      }

      const formSubir = raiz.querySelector("#form-subir-lote");
      if (formSubir) {
        formSubir.onsubmit = (ev) => {
          ev.preventDefault();
          subirLoteNuevo(formSubir);
        };
      }

      const btnSample = raiz.querySelector("#btn-recargar-sample");
      if (btnSample) btnSample.onclick = () => recargarSample();

      const btnCsv = raiz.querySelector("#btn-descargar-csv");
      if (btnCsv) btnCsv.onclick = () => descargarInforme("csv");

      const btnJson = raiz.querySelector("#btn-descargar-json");
      if (btnJson) btnJson.onclick = () => descargarInforme("json");

      const btnAprobar = raiz.querySelector("#btn-aprobar-lote");
      if (btnAprobar) btnAprobar.onclick = () => ejecutarAprobacion();

      const btnDetalle = raiz.querySelector("#btn-toggle-detalle");
      if (btnDetalle) {
        btnDetalle.onclick = async () => {
          estado.mostrarDetalleTecnico = !estado.mostrarDetalleTecnico;
          if (estado.mostrarDetalleTecnico && !estado.bitacora) {
            await cargarBitacora();
          }
          render();
        };
      }

      raiz.querySelectorAll("[data-ver-bitacora]").forEach((btn) => {
        btn.onclick = async () => {
          estado.mostrarDetalleTecnico = true;
          estado.filtroBitacoraDestino = btn.dataset.verBitacora || "";
          if (!estado.bitacora) await cargarBitacora();
          render();
          const panel = raiz.querySelector("#panel-detalle-tecnico");
          if (panel) panel.scrollIntoView({ behavior: "smooth" });
        };
      });

      const fDest = raiz.querySelector("#filtro-bit-destino");
      if (fDest) {
        fDest.onchange = () => {
          estado.filtroBitacoraDestino = fDest.value;
          render();
        };
      }

      const fTxt = raiz.querySelector("#filtro-bit-texto");
      if (fTxt) {
        fTxt.oninput = () => {
          estado.filtroBitacoraTexto = fTxt.value;
          render();
          const nuevoInput = raiz.querySelector("#filtro-bit-texto");
          if (nuevoInput) {
            nuevoInput.focus();
            nuevoInput.setSelectionRange(nuevoInput.value.length, nuevoInput.value.length);
          }
        };
      }

      raiz.querySelectorAll("[data-acc]").forEach((btn) => {
        btn.onclick = () => {
          const idx = Number(btn.dataset.idx);
          const item = estado.cuarentena[idx];
          if (!item) return;
          const acc = btn.dataset.acc;
          if (acc === "aplicar-sug") {
            const top = item.sugerencias && item.sugerencias[0];
            if (top) decidirCuarentena(item, "aplicar_sugerencia", top.candidato, top.puntaje);
          } else if (acc === "sug-alt") {
            const sidx = Number(btn.dataset.sidx);
            const sug = item.sugerencias && item.sugerencias[sidx];
            if (sug) decidirCuarentena(item, "aplicar_sugerencia", sug.candidato, sug.puntaje);
          } else if (acc === "aprobar-item") {
            decidirCuarentena(item, "aprobar", null, null);
          } else if (acc === "excluir") {
            decidirCuarentena(item, "excluir", null, null);
          } else if (acc === "otra") {
            const sugerido =
              (item.sugerencias && item.sugerencias[0] && item.sugerencias[0].candidato) ||
              item.valor_anterior ||
              "";
            const nuevoValor = window.prompt(
              `Ingrese el valor corregido para ${item.registro} (${item.campo || item.regla}):`,
              sugerido
            );
            if (nuevoValor !== null && nuevoValor.trim() !== "") {
              decidirCuarentena(item, "corregir", nuevoValor.trim(), null);
            }
          }
        };
      });
    }

    const selRol = document.getElementById("selector-rol");
    if (selRol) {
      selRol.onchange = () => {
        const nuevoRol = selRol.value;
        window.TERRITORIO_ROL = nuevoRol;
        localStorage.setItem("rol", nuevoRol);
        localStorage.setItem("tp_rol", nuevoRol);
        if (nuevoRol === "funcionario" && !localStorage.getItem("funcionario_token")) {
          localStorage.setItem("funcionario_token", TOKEN_DEMO);
          localStorage.setItem("token", TOKEN_DEMO);
          localStorage.setItem("tp_token", TOKEN_DEMO);
        }
        cargarDatos();
      };
    }

    await cargarDatos();
  }

  window.cargarCalidad = inicializarPantallaCalidad;

  document.addEventListener("DOMContentLoaded", () => {
    const raiz = document.getElementById("raiz-calidad");
    if (raiz) inicializarPantallaCalidad(raiz);
  });
})();
