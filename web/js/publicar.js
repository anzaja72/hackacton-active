/* Publicar la vista ciudadana — Territorio Previene (solo funcionario, equipo local).
 * El equipo local arma la página «Mi barrio» con totales por zona y barrio y la sube a internet (Netlify).
 * El flujo va en un solo sentido: el sitio publicado no tiene servidor ni se conecta con este equipo.
 */
(async function () {
  "use strict";

  TP.asegurarSesionInicial(false);
  await TP.requiereSesion();
  if (TP.obtenerRol() !== "funcionario") { location.replace("/publico.html"); return; }
  TP.renderBarraSuperior("publicar");

  const E = TP.escapar;
  const raiz = document.getElementById("raiz-publicar");
  const S = { estado: null, resultado: null, error: "", ocupado: false };

  const MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
  function fechaHora(iso) {
    const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(iso || "");
    return m ? `${Number(m[3])} ${MESES[Number(m[2]) - 1]} ${m[1]}, ${m[4]}:${m[5]}` : "—";
  }
  const ESTADO_LOTE = { aprobado: "aprobado", pendiente_de_aprobacion: "pendiente de aprobación" };
  const urlSegura = (u) => (/^https:\/\//.test(String(u || "")) ? u : "#"); // solo enlaces https de Netlify

  async function cargar() {
    try {
      S.estado = await TP.apiFetch("/api/publicacion");
    } catch (e) {
      S.error = e.status === 404
        ? "El servidor de este equipo se inició con una versión anterior y no tiene la función de publicar. Deténgalo y vuelva a iniciarlo con «make api»."
        : (e.detail || "No se pudo leer el estado de la publicación.");
    }
    pintar();
  }

  async function publicar(subir) {
    if (subir && !window.confirm("Se va a publicar en internet la página «Mi barrio» con los totales del lote actual. ¿Continuar?")) return;
    S.ocupado = true;
    S.error = "";
    S.resultado = null;
    pintar();
    try {
      S.resultado = await TP.apiFetch("/api/publicacion", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ subir }),
      });
      S.estado = await TP.apiFetch("/api/publicacion");
    } catch (e) {
      S.error = e.detail || "No se pudo completar la publicación.";
      try { S.estado = await TP.apiFetch("/api/publicacion"); } catch (_) {}
    }
    S.ocupado = false;
    pintar();
  }

  function pintarUltima(u) {
    if (!u || !u.publicado_en) return "<p>Todavía no se ha armado la vista ciudadana en este equipo.</p>";
    const aprobado = u.lote_estado === "aprobado";
    return `<dl class="pub-dl">
        <dt>Armada el</dt><dd>${E(fechaHora(u.publicado_en))}</dd>
        <dt>Lote</dt><dd>${E(u.lote || "—")} · ${E(ESTADO_LOTE[u.lote_estado] || u.lote_estado || "sin estado")}</dd>
      </dl>
      ${aprobado ? "" : `<p class="pub-aviso pub-aviso--alerta" style="margin-top:10px">El lote no está aprobado. Lo recomendable es aprobarlo en <a href="/calidad.html">Datos</a> antes de publicar.</p>`}`;
  }

  function pintarResultado() {
    if (S.error) return `<p class="pub-aviso pub-aviso--error" role="alert">${E(S.error)}</p>`;
    const r = S.resultado;
    if (!r) return "";
    const enLinea = r.subido && r.despliegue
      ? `Publicada en internet: <a href="${E(urlSegura(r.despliegue.url))}" target="_blank" rel="noopener">${E(r.despliegue.url || "")}</a>.`
      : "Paquete armado en <code>sitio_publico/</code>; todavía no se subió a internet.";
    return `<p class="pub-aviso pub-aviso--ok" role="status">Pasó la revisión de privacidad: ${E(String(r.archivos))} archivos, ningún dato por inmueble ni por hogar. ${enLinea}<br><span class="pub-mono">Huella: ${E(r.huella || "")}</span></p>`;
  }

  function pintarHistorial(h) {
    if (!h || !h.length) return "<p>Sin publicaciones registradas en este equipo.</p>";
    const filas = h.map((x) => `<tr>
        <td>${E(fechaHora(x.fecha))}</td><td>${E(x.usuario || "")}</td><td>${E(x.lote || "")}</td>
        <td>${x.error ? `No: ${E(x.error)}` : x.subido ? `Sí · <a href="${E(urlSegura(x.url))}" target="_blank" rel="noopener">ver</a>` : "Solo armado"}</td>
      </tr>`).join("");
    return `<table class="pub-tabla" aria-label="Publicaciones hechas desde este equipo">
      <thead><tr><th scope="col">Fecha</th><th scope="col">Funcionario</th><th scope="col">Lote</th><th scope="col">En internet</th></tr></thead>
      <tbody>${filas}</tbody></table>`;
  }

  function pintar() {
    const est = S.estado || {};
    const net = est.netlify || {};
    const listo = net.token && net.sitio;
    const datos = (est.datos || []).map((d) => `<li>${E(d.contenido)}</li>`).join("");
    const intro = `
      <div>
        <h1>Publicar la vista ciudadana</h1>
        <p class="pub-intro">La página «Mi barrio» que consulta la ciudadanía se publica en internet con solo totales por zona y barrio.
          Este equipo la arma y la sube. El sitio publicado no tiene servidor ni se conecta de vuelta con este equipo.</p>
      </div>`;
    if (!S.estado) { // sin estado del servidor no se muestran tarjetas que podrían engañar
      raiz.innerHTML = intro + pintarResultado();
      return;
    }
    raiz.innerHTML = `
      <div>
        <h1>Publicar la vista ciudadana</h1>
        <p class="pub-intro">La página «Mi barrio» que consulta la ciudadanía se publica en internet con solo totales por zona y barrio.
          Este equipo la arma y la sube. El sitio publicado no tiene servidor ni se conecta de vuelta con este equipo.</p>
      </div>
      ${pintarResultado()}
      <section class="pub-tarjeta" aria-labelledby="t-ultima"><h2 id="t-ultima">Última versión armada</h2>${pintarUltima(est.ultima)}</section>
      <section class="pub-tarjeta" aria-labelledby="t-que">
        <h2 id="t-que">Qué se publica</h2>
        <ul class="pub-lista">${datos}<li>Las páginas «Mi barrio» y «Terreno 3D», con el logo de la alcaldía</li></ul>
        <p class="pub-no">No se publica: inmuebles, coordenadas de viviendas, hogares, teléfonos, SISBÉN, notas de visita, planes por inmueble ni el asistente de IA.
          Si son menos de 5, se publica «menos de 5».</p>
      </section>
      <section class="pub-tarjeta" aria-labelledby="t-acciones">
        <h2 id="t-acciones">Publicar</h2>
        <div class="pub-acciones">
          <button type="button" class="pub-btn" id="btn-armar" ${S.ocupado ? "disabled" : ""}>
            <span class="material-symbols-outlined" aria-hidden="true">inventory_2</span> Armar y revisar
          </button>
          <button type="button" class="pub-btn pub-btn--pri" id="btn-subir" ${S.ocupado || !listo ? "disabled" : ""}>
            <span class="material-symbols-outlined" aria-hidden="true">public</span> Publicar en internet
          </button>
          <a class="pub-btn" href="/publico.html" target="_blank" rel="noopener">
            <span class="material-symbols-outlined" aria-hidden="true">visibility</span> Ver cómo se verá
          </a>
          ${S.ocupado ? '<span role="status">Publicando…</span>' : ""}
        </div>
        ${listo ? "" : `<p class="pub-aviso pub-aviso--alerta" style="margin-top:10px">Para subir a internet falta configurar Netlify en este equipo:
          defina <code>NETLIFY_AUTH_TOKEN</code> y <code>NETLIFY_SITE_ID</code> en <code>.env</code>. Mientras tanto puede armar el paquete y subir la carpeta <code>sitio_publico/</code> a mano.</p>`}
      </section>
      <section class="pub-tarjeta" aria-labelledby="t-hist"><h2 id="t-hist">Historial</h2>${pintarHistorial(est.historial)}</section>`;
    const bA = document.getElementById("btn-armar");
    const bS = document.getElementById("btn-subir");
    if (bA) bA.addEventListener("click", () => publicar(false));
    if (bS) bS.addEventListener("click", () => publicar(true));
  }

  await cargar();
})();
