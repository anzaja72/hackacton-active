// Alertas de lluvia sep 2026: línea de tiempo, tarjetas por zona y alerta simulada.
async function cargarAlertas(contenedor, desde, hasta) {
  const q = new URLSearchParams();
  if (desde) q.set("desde", desde);
  if (hasta) q.set("hasta", hasta);
  const d = await (await fetch("/api/alertas?" + q)).json();
  const el = typeof contenedor === "string" ? document.querySelector(contenedor) : contenedor;
  el.innerHTML = '<div class="alertas-tl"></div><div class="alertas-zonas"></div>';
  dibujarLinea(el.querySelector(".alertas-tl"), d);
  dibujarTarjetas(el.querySelector(".alertas-zonas"), d.alertas);
}

function dibujarLinea(el, d) {
  const w = 800, h = 120, max = Math.max(1, ...d.serie.map(s => s.lluvia_mm));
  const colores = ["#2b6cb0", "#c05621", "#2f855a", "#805ad5"];
  const n = Math.max(1, d.serie.length / Math.max(1, d.estaciones.length));
  const lineas = d.estaciones.map((e, i) => {
    const pts = d.serie.filter(s => s.id_estacion === e.id_estacion)
      .map((s, j) => `${(j / n * w).toFixed(1)},${(h - s.lluvia_mm / max * h).toFixed(1)}`).join(" ");
    return `<polyline fill="none" stroke="${colores[i % 4]}" points="${pts}"><title>${e.nombre}</title></polyline>`;
  }).join("");
  const leyenda = d.estaciones.map((e, i) => `<span style="color:${colores[i % 4]}">■ ${e.nombre}</span>`).join(" ");
  el.innerHTML = `<svg viewBox="0 0 ${w} ${h}" width="100%">${lineas}</svg><div>${leyenda} (máx. ${max} mm/h)</div>`;
}

function dibujarTarjetas(el, alertas) {
  el.innerHTML = alertas.map(a => `
    <div class="tarjeta-zona">
      <b>${a.id_zona}</b> ${a.nombre}<br>
      ${a.tiene_umbral ? `Umbral: ${a.umbral_lluvia_mm_h} mm/h · Horas sobre umbral: <b>${a.horas_sobre_umbral}</b>`
                       : "Sin umbral de lluvia (incendio forestal)"}
      ${a.horas_sobre_umbral ? `<br><button data-zona="${a.id_zona}">Alerta simulada</button>` : ""}
    </div>`).join("");
  el.querySelectorAll("button[data-zona]").forEach(b => b.onclick = async () => {
    const r = await fetch("/api/notificaciones/simular", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id_zona: b.dataset.zona }),
    });
    alert(r.ok ? "Alerta simulada enviada (sin envío real)." : "No se pudo simular la alerta.");
  });
}
