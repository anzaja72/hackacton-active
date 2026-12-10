/* Captura de voz para «Dictar nota de visita».
 * El navegador graba, convierte a WAV PCM de 16 bits, mono, 16 kHz (el formato que QVAC lee bien)
 * y lo entrega para enviarlo al servidor local. Aquí no se guarda ni se envía nada.
 */
(function () {
  "use strict";

  const FRECUENCIA = 16000;

  // Texto para la persona si no se puede grabar; null si el micrófono se puede pedir
  function motivoSinMicrofono() {
    if (window.isSecureContext === false) {
      return "El navegador solo deja usar el micrófono en el mismo equipo del servidor (localhost) o con conexión segura.";
    }
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || typeof MediaRecorder !== "function") {
      return "Este navegador no permite grabar audio.";
    }
    return null;
  }

  function motivoDeError(err) {
    const n = err && err.name;
    if (n === "NotAllowedError" || n === "SecurityError") return "No hay permiso para usar el micrófono.";
    if (n === "NotFoundError" || n === "OverconstrainedError") return "No se encontró un micrófono en este equipo.";
    if (n === "NotReadableError") return "Otro programa está usando el micrófono.";
    return "No se pudo abrir el micrófono.";
  }

  // Muestras en [-1, 1] → archivo WAV PCM de 16 bits mono
  function wavPcm16(muestras, frecuencia) {
    const buf = new ArrayBuffer(44 + muestras.length * 2);
    const v = new DataView(buf);
    const txt = (pos, s) => { for (let i = 0; i < s.length; i++) v.setUint8(pos + i, s.charCodeAt(i)); };
    txt(0, "RIFF"); v.setUint32(4, 36 + muestras.length * 2, true); txt(8, "WAVE");
    txt(12, "fmt "); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
    v.setUint32(24, frecuencia, true); v.setUint32(28, frecuencia * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true);
    txt(36, "data"); v.setUint32(40, muestras.length * 2, true);
    for (let i = 0; i < muestras.length; i++) {
      const x = Math.max(-1, Math.min(1, muestras[i]));
      v.setInt16(44 + i * 2, x < 0 ? x * 0x8000 : x * 0x7fff, true);
    }
    return new Blob([buf], { type: "audio/wav" });
  }

  // Cualquier grabación del navegador (WebM, MP4…) → WAV de 16 kHz mono
  async function aWav16k(blob) {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    const ctx = new Ctx();
    try {
      const original = await ctx.decodeAudioData(await blob.arrayBuffer());
      const fuera = new OfflineAudioContext(1, Math.max(1, Math.ceil(original.duration * FRECUENCIA)), FRECUENCIA);
      const fuente = fuera.createBufferSource();
      fuente.buffer = original;
      fuente.connect(fuera.destination);
      fuente.start();
      const listo = await fuera.startRendering();
      return wavPcm16(listo.getChannelData(0), FRECUENCIA);
    } finally {
      try { await ctx.close(); } catch (_) {}
    }
  }

  // Empieza a grabar. Devuelve { detener(): Promise<Blob>, cancelar() }. Lanza un Error con mensaje para la persona.
  async function iniciar() {
    const motivo = motivoSinMicrofono();
    if (motivo) throw new Error(motivo);
    let flujo;
    try {
      flujo = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } });
    } catch (err) {
      throw new Error(motivoDeError(err));
    }
    const partes = [];
    const soltar = () => flujo.getTracks().forEach((t) => t.stop()); // apaga el indicador de micrófono
    let grab;
    try {
      grab = new MediaRecorder(flujo);
    } catch (err) {
      soltar();
      throw new Error("Este navegador no permite grabar audio.");
    }
    grab.addEventListener("dataavailable", (e) => { if (e.data && e.data.size) partes.push(e.data); });
    grab.start();
    return {
      detener() {
        return new Promise((resolver) => {
          grab.addEventListener("stop", async () => {
            soltar();
            const crudo = new Blob(partes, { type: grab.mimeType || "audio/webm" });
            partes.length = 0;
            // Si el navegador no logra convertir, se manda tal cual: el servidor también normaliza
            try { resolver(await aWav16k(crudo)); } catch (_) { resolver(crudo); }
          }, { once: true });
          try { grab.stop(); } catch (_) { soltar(); resolver(new Blob([])); }
        });
      },
      cancelar() {
        try { if (grab.state !== "inactive") grab.stop(); } catch (_) {}
        soltar();
        partes.length = 0;
      },
    };
  }

  window.TPDictado = { motivoSinMicrofono, iniciar, aWav16k, wavPcm16 };
})();
