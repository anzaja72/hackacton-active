/* Ingreso de funcionarios: usuario y clave (POST /api/sesion).
 * Sin servidor (versión publicada en Netlify) valida solo el usuario de demostración
 * en el navegador, con SHA-256, y lo avisa en pantalla. */
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const form = $("ing-form");
  const campoUsuario = $("ing-usuario");
  const campoClave = $("ing-clave");
  const btnEnviar = $("ing-enviar");
  const btnOjo = $("ing-ojo");
  const cajaError = $("ing-error");
  const nota = $("ing-nota");

  // Solo el usuario de demostración, para el modo sin servidor
  const USUARIO_DEMO = "funcionario.demo";
  const NOMBRE_DEMO = "Funcionario de demostración";
  const SHA256_CLAVE_DEMO = "2d12439b9545b18fb9912b87ffc28ecb28119838d174f224164a7d2483f538a2";

  function destino() {
    const v = new URLSearchParams(location.search).get("volver") || "";
    // Solo rutas internas: empiezan por "/" y no por "//" ni "/\"
    if (v.charAt(0) === "/" && v.charAt(1) !== "/" && v.charAt(1) !== "\\") return v;
    return "/inicio.html";
  }

  function mostrarError(texto) {
    cajaError.textContent = texto;
    cajaError.classList.add("visible");
  }

  function limpiarError() {
    cajaError.textContent = "";
    cajaError.classList.remove("visible");
  }

  async function sha256Hex(texto) {
    const datos = new TextEncoder().encode(texto);
    const h = await crypto.subtle.digest("SHA-256", datos);
    return Array.from(new Uint8Array(h)).map((b) => b.toString(16).padStart(2, "0")).join("");
  }

  function tokenLocal() {
    const a = new Uint8Array(12);
    crypto.getRandomValues(a);
    return "estatico-" + Array.from(a).map((b) => b.toString(16).padStart(2, "0")).join("");
  }

  btnOjo.addEventListener("click", () => {
    const visible = campoClave.type === "text";
    campoClave.type = visible ? "password" : "text";
    btnOjo.setAttribute("aria-pressed", visible ? "false" : "true");
    btnOjo.textContent = visible ? "Mostrar" : "Ocultar";
  });

  let modoSinServidor = false;
  TP.servidorActivo().then((activo) => {
    modoSinServidor = !activo;
    if (modoSinServidor) nota.classList.add("visible");
  });

  async function ingresarConServidor(usuario, clave) {
    let resp;
    try {
      resp = await fetch("/api/sesion", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ usuario, clave }),
      });
    } catch (_) {
      mostrarError("No hay conexión con el servidor. Revise la red e intente de nuevo.");
      return null;
    }
    let cuerpo = {};
    try { cuerpo = await resp.json(); } catch (_) {}
    if (resp.ok && cuerpo.token) return cuerpo;
    if (resp.status === 401) mostrarError("Usuario o clave incorrectos.");
    else if (resp.status === 429) mostrarError(cuerpo.detail || "Demasiados intentos. Espere unos minutos e intente de nuevo.");
    else mostrarError("No se pudo ingresar en este momento. Intente de nuevo en unos minutos.");
    return null;
  }

  async function ingresarSinServidor(usuario, clave) {
    const ok = usuario === USUARIO_DEMO && (await sha256Hex(clave)) === SHA256_CLAVE_DEMO;
    if (!ok) {
      mostrarError("Usuario o clave incorrectos.");
      return null;
    }
    return { token: tokenLocal(), nombre: NOMBRE_DEMO };
  }

  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    limpiarError();
    const usuario = campoUsuario.value.trim();
    const clave = campoClave.value;
    if (!usuario || !clave) {
      mostrarError("Escriba su usuario y su clave.");
      (usuario ? campoClave : campoUsuario).focus();
      return;
    }
    btnEnviar.disabled = true;
    btnEnviar.textContent = "Ingresando…";
    try {
      const activo = await TP.servidorActivo();
      modoSinServidor = !activo;
      if (modoSinServidor) nota.classList.add("visible");
      const sesion = activo ? await ingresarConServidor(usuario, clave) : await ingresarSinServidor(usuario, clave);
      if (!sesion) {
        campoClave.value = "";
        campoClave.focus();
        return;
      }
      TP.guardarSesion(sesion.token, sesion.nombre || sesion.usuario || usuario);
      location.replace(destino());
    } finally {
      btnEnviar.disabled = false;
      btnEnviar.textContent = "Ingresar";
    }
  });

  campoUsuario.focus();
})();
