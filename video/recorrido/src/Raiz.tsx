import {Composition} from "remotion";
import {Recorrido} from "./Recorrido";
import tiempos from "./tiempos.json";

export const Raiz = () => {
  return (
    <Composition
      id="Recorrido"
      component={Recorrido}
      durationInFrames={tiempos.cuadros}
      fps={tiempos.fps}
      width={1920}
      height={1080}
    />
  );
};
