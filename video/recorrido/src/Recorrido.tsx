import {AbsoluteFill, Audio, Img, Sequence, continueRender, delayRender, interpolate, staticFile, useCurrentFrame} from "remotion";
import tiempos from "./tiempos.json";

const esperaFuente = delayRender("Public Sans");
const fuente = new FontFace("Public Sans", `url(${staticFile("fonts/public-sans.woff2")})`, {weight: "100 900"});
fuente.load().then((cargada) => {
  document.fonts.add(cargada);
  continueRender(esperaFuente);
}).catch(() => continueRender(esperaFuente));

const MARCA = "#0943B5";
const TEXTO = "#142334";
const FONDO = "#FAF8FF";
const SUAVE = "#434653";

type Cue = (typeof tiempos.cues)[number];

const marco = (toma: string | null, frame: number, duracion: number) => {
  const zoom = interpolate(frame, [0, duracion], [1, 1.045], {extrapolateRight: "clamp"});
  if (!toma) {
    return (
      <AbsoluteFill style={{alignItems: "center", justifyContent: "center", padding: "0 160px"}}>
        <div style={{fontSize: 28, fontWeight: 700, letterSpacing: 1.4, color: MARCA, textTransform: "uppercase"}}>
          Gestión del riesgo · Barranquilla
        </div>
        <div style={{fontSize: 84, fontWeight: 750, color: TEXTO, lineHeight: 1.05, marginTop: 18, textAlign: "center"}}>
          Territorio Previene
        </div>
        <div style={{display: "flex", gap: 16, marginTop: 36}}>
          {[
            ["Inundación", "#1D4ED8"],
            ["Deslizamiento", "#7C2D12"],
            ["Incendio de cobertura vegetal", "#B91C1C"],
          ].map(([nombre, color]) => (
            <div
              key={nombre}
              style={{
                color,
                background: "#fff",
                border: "1px solid #C4C6D6",
                borderRadius: 999,
                padding: "10px 18px",
                fontWeight: 700,
                fontSize: 26,
              }}
            >
              {nombre}
            </div>
          ))}
        </div>
      </AbsoluteFill>
    );
  }
  return (
    <AbsoluteFill style={{alignItems: "center", justifyContent: "center", padding: "120px 80px 210px"}}>
      <div
        style={{
          width: 1560,
          height: 760,
          borderRadius: 16,
          overflow: "hidden",
          background: "#fff",
          boxShadow: "0 12px 40px rgba(20,35,52,.16)",
          border: "1px solid #C4C6D6",
        }}
      >
        <Img
          src={staticFile(`tomas/${toma}.png`)}
          style={{width: "100%", height: "100%", objectFit: "contain", objectPosition: "center", transform: `scale(${zoom})`, background: "#fff"}}
        />
      </div>
    </AbsoluteFill>
  );
};

const Frase = ({cue}: {cue: Cue}) => {
  const frame = useCurrentFrame();
  const cuadros = Math.round(cue.duracion * tiempos.fps);
  const opacidad = interpolate(frame, [0, 6, cuadros - 6, cuadros], [0, 1, 1, 0], {extrapolateLeft: "clamp", extrapolateRight: "clamp"});
  return (
    <AbsoluteFill style={{opacity: opacidad}}>
      {marco(cue.toma, frame, cuadros)}
      <div style={{position: "absolute", top: 36, left: 64, right: 64, display: "flex", justifyContent: "space-between", alignItems: "center"}}>
        <div style={{fontWeight: 800, fontSize: 28, color: MARCA}}>Territorio Previene</div>
        <div style={{background: MARCA, color: "#fff", borderRadius: 999, padding: "8px 16px", fontWeight: 700, fontSize: 22}}>{cue.criterio}</div>
      </div>
      <div style={{position: "absolute", left: 120, right: 120, bottom: 48, display: "flex", justifyContent: "center"}}>
        <div
          style={{
            background: "rgba(255,255,255,.96)",
            color: TEXTO,
            borderRadius: 14,
            padding: "16px 28px",
            fontSize: 34,
            fontWeight: 650,
            lineHeight: 1.25,
            textAlign: "center",
            boxShadow: "0 8px 24px rgba(20,35,52,.12)",
            maxWidth: 1500,
          }}
        >
          {cue.subtitulo}
        </div>
      </div>
      <Audio src={staticFile(`voz/${cue.id}.wav`)} />
    </AbsoluteFill>
  );
};

export const Recorrido = () => {
  return (
    <AbsoluteFill style={{background: FONDO, fontFamily: '"Public Sans", system-ui, sans-serif', color: SUAVE}}>
      <Audio src={staticFile("musica.wav")} volume={0.16} />
      {tiempos.cues.map((cue) => {
        const desde = Math.round(cue.inicio * tiempos.fps);
        const duracion = Math.round((cue.duracion + 0.2) * tiempos.fps);
        return (
          <Sequence key={cue.id} from={desde} durationInFrames={duracion}>
            <Frase cue={cue} />
          </Sequence>
        );
      })}
    </AbsoluteFill>
  );
};
