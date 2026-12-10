/* Recorrido de demo (P6). Activo con ?demo=1 y persiste en sessionStorage hasta salir. */
(function () {
  "use strict";
  if (window.__tpDemo) return;

  try {
    if (/[?&]demo=1(&|$)/.test(location.search)) {
      if (sessionStorage.getItem("tp_demo") !== "1") sessionStorage.removeItem("tp_demo_paso");
      sessionStorage.setItem("tp_demo", "1");
    }
    if (sessionStorage.getItem("tp_demo") !== "1") return;
  } catch (_) {
    return;
  }
  window.__tpDemo = true;

  const PASOS = [
    { texto: "Así llegan los datos sucios", href: "/calidad.html" },
    { texto: "Así los detectamos y resolvemos (cuarentena)", href: "/calidad.html#cuarentena" },
    { texto: "Por qué este inmueble es crítico", href: "/mapa.html?inmueble=INM-00473" },
    { texto: "El plan y su meta en rango", href: "/plan.html" },
    { texto: "Lo que ve la ciudadanía: sin casas ni personas", href: "/publico.html" },
  ];
  const mismaRuta = (href) => href.split("#")[0].split("?")[0] === location.pathname;

  function pasoActual() {
    let g = 0;
    try { g = Number(sessionStorage.getItem("tp_demo_paso")) || 0; } catch (_) {}
    if (g >= 1 && g <= PASOS.length && mismaRuta(PASOS[g - 1].href)) return g;
    const i = PASOS.findIndex((p) => mismaRuta(p.href));
    return i >= 0 ? i + 1 : 0; // 0 = fuera del recorrido (p. ej. inicio)
  }

  let n = pasoActual();
  const barra = document.createElement("div");
  barra.className = "tp-demo";
  barra.setAttribute("role", "region");
  barra.setAttribute("aria-label", "Recorrido de demostración");
  document.body.appendChild(barra);

  function ajustarPadding() {
    document.body.style.paddingBottom = barra.offsetHeight + "px";
  }

  function pintar() {
    try { if (n) sessionStorage.setItem("tp_demo_paso", String(n)); } catch (_) {}
    const texto = n
      ? "<strong>Paso " + n + " de " + PASOS.length + "</strong> · " + PASOS[n - 1].texto + " →"
      : "<strong>Recorrido de demo</strong> · 5 pasos, 5 minutos →";
    barra.innerHTML =
      '<span class="tp-demo-texto">' + texto + "</span>" +
      '<button type="button" id="tp-demo-ant"' + (n <= 1 ? " disabled" : "") + ">Anterior</button>" +
      '<button type="button" class="tp-demo-sig" id="tp-demo-sig">' +
      (n === PASOS.length ? "Terminar" : n ? "Siguiente" : "Comenzar") + "</button>" +
      '<button type="button" id="tp-demo-salir">Salir</button>';
    barra.querySelector("#tp-demo-ant").addEventListener("click", () => ir(n - 1));
    barra.querySelector("#tp-demo-sig").addEventListener("click", () => (n === PASOS.length ? salir() : ir(n + 1)));
    barra.querySelector("#tp-demo-salir").addEventListener("click", salir);
    ajustarPadding();
  }

  function ir(dest) {
    if (dest < 1 || dest > PASOS.length) return;
    try { sessionStorage.setItem("tp_demo_paso", String(dest)); } catch (_) {}
    const href = PASOS[dest - 1].href;
    if (href.split("#")[0] === location.pathname && !href.includes("?")) {
      n = dest;
      pintar();
      const el = document.getElementById(href.split("#")[1] || "");
      if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
      else window.scrollTo({ top: 0, behavior: "smooth" });
      return;
    }
    location.href = href;
  }

  function salir() {
    try {
      sessionStorage.removeItem("tp_demo");
      sessionStorage.removeItem("tp_demo_paso");
    } catch (_) {}
    barra.remove();
    document.body.style.paddingBottom = "";
    window.__tpDemo = false;
  }

  document.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape" && document.body.contains(barra)) salir();
  });
  window.addEventListener("resize", ajustarPadding);
  pintar();
})();
