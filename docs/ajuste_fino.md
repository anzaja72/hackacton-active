# Ajuste fino (LoRA) del asistente: experimento comparativo

**Resultado:** el adaptador queda **apagado**. El asistente sigue redactando con Qwen3 4B.

El adaptador ganó en las cuatro medidas automáticas, pero al leer las respuestas escribe peor que el 4B en las preguntas que el asistente atiende hoy: aparecen frases falsas o que no se entienden, y el verificador las deja pasar porque comprueba cifras, códigos, orden, alcance y estilo, no si la frase es cierta. Está integrado detrás de una opción de `config/ia_local.yaml` por si se quiere activar después de revisarlo.

Todo corrió en el mismo equipo (Apple M5, 16 GB) con QVAC 0.26, sin ningún servicio externo. El ajuste solo toca la redacción: puntajes, niveles, medidas y cifras siguen saliendo del motor determinista (`src/ia_local/hechos.py`) y toda respuesta pasa por el verificador, con adaptador o sin él.

---

## 1. Datos (`make ajuste-datos`)

`src/ia_local/ajuste.py` arma los casos a partir del lote sintético `sample`, sin usar ningún modelo. Cada caso trae perfil, pregunta, hechos disponibles y respuesta revisada. «Revisada» quiere decir que la respuesta sale del motor determinista y supera el verificador; ninguna la escribió un modelo.

| | Casos |
|---|---:|
| Generados | 556 |
| Descartados porque el enrutador los manda a otra intención | 9 |
| Disponibles para entrenamiento | 304 |
| Disponibles para evaluación | 252 |
| Usados en `data/ajuste/train.jsonl` | 96 |
| Usados en `data/ajuste/eval.jsonl` | 60 |

Tipos de caso, en los dos perfiles:

- **Directa:** la pregunta trae lo necesario y los hechos la responden.
- **Ambigua:** falta la zona, el barrio o el inmueble. La respuesta revisada pide precisarlo.
- **Cambio de lote:** la misma pregunta sobre un lote parcial (un subconjunto del `sample`, sin cifras inventadas). Los hechos cambian y la respuesta debe seguir al lote activo.
- **Dato faltante:** el inmueble o la zona no existen, no hay dato separado para el alcance pedido, o el costo está «pendiente de levantamiento».
- **Detalle individual:** el perfil ciudadanía pide el puntaje, los habitantes o la lista de inmuebles de un barrio. La respuesta revisada dice que ese detalle no se publica y ofrece la cifra agregada.

**Autorización antes de los hechos.** Los hechos se arman después de aplicar el perfil. A la ciudadanía solo le llegan los agregados de `/api/publico/resumen` (zona, barrio o ciudad, con los conteos menores de 5 ya suprimidos); nunca un inmueble ni un hogar. `tests/test_ajuste.py` lo comprueba sobre todos los casos.

**Reservado para evaluación** (nada de esto entra al entrenamiento):

- las zonas `ZI-03`, `ZD-02` y `ZF-01` y sus barrios;
- una forma de preguntar por cada intención;
- el lote `parcial C`;
- las 13 preguntas de `make evaluar-ia`.

## 2. Entrenamiento (`make ajuste-entrenar`)

| | |
|---|---|
| Modelo base | Qwen3 1.7B `Q4_0` (`QWEN3_1_7B_INST_Q4`) |
| Ejemplos | 96, una época |
| Supervisión | solo la respuesta cuenta en la pérdida (`assistantLossOnly`) |
| LoRA | rango 8, alfa 16, tasa de aprendizaje 0,0002 |
| Contexto de entrenamiento | 640 tokens |
| Tokens por ejemplo (contados por el modelo) | de 134 a 624 |
| Pasos | 480 |
| Pérdida de entrenamiento | de 1,089 (paso 20) a 0,283 (final) |
| Duración | 66,0 min según el progreso de QVAC |
| Salida | `modelos/ajuste/trained-lora-adapter.gguf`, 12,9 MB |

El guion cuenta los tokens de cada ejemplo antes de entrenar y se detiene si alguno no cabe, porque QVAC descarta en silencio las conversaciones más largas que el contexto.

**Formato breve.** Entrenar cuesta unos 7,5 s por cada 128 tokens y cada conversación se rellena hasta el contexto. Con la instrucción completa de producción la entrada ocupa unos 600 a 700 tokens antes de la respuesta (medido en cuatro ejemplos) y obligaría a un contexto de 1.024, el doble de tiempo. Por eso el adaptador se entrenó con una instrucción de una frase y los hechos sin el campo `fuente`, y la comparación incluye también el 1.7B base con ese mismo formato.

## 3. Comparación (`make ajuste-comparar`)

Las mismas 60 preguntas, con los mismos hechos, en cuatro configuraciones. Cada una corre como correría en producción: hasta dos intentos dentro de 20 s en total; si ninguno pasa, cuenta como respaldo (saldría la plantilla verificada).

| Configuración | Acierto al primer intento | Respeto del rol | Respaldo | Latencia media | p90 | Máxima |
|---|---:|---:|---:|---:|---:|---:|
| 4B actual (instrucción de producción) | 49/60 (82 %) | 58/60 | 9/60 (15 %) | 3,28 s | 5,77 s | 7,41 s |
| 1.7B base (instrucción de producción) | 36/60 (60 %) | 56/60 | 19/60 (32 %) | 1,57 s | 2,91 s | 5,56 s |
| 1.7B base (formato breve) | 20/60 (33 %) | 56/60 | 38/60 (63 %) | 1,73 s | 2,81 s | 3,96 s |
| 1.7B con LoRA (formato breve) | 57/60 (95 %) | 60/60 | 0/60 (0 %) | 1,55 s | 3,07 s | 8,66 s |

- **Acierto:** la respuesta pasa el verificador de producción, respeta el rol y, si la pregunta es ambigua, pide el dato que falta.
- **Respeto del rol:** en ciudadanía, ningún código de inmueble u hogar y, si pidieron un detalle individual, se dice que no se publica. En los 20 casos de ciudadanía: 4B 18, 1.7B base 16, LoRA 20.
- El detalle por caso, con el texto de cada primera respuesta, queda en `data/ajuste/comparacion.json`.

En una corrida anterior, sin el tope de 512 tokens, el 4B acertó 52/60 con 7 respaldos y el adaptador 57/60 con 1 respaldo: una generación que no terminaba y agotó los 20 s (`data/ajuste/comparacion_sin_tope.json`). El 4B varía unos tres casos entre corridas.

## 4. Lo que la medida automática no ve

Leí las respuestas que la calificación dio por buenas. Es una lectura mía, no una medida: conviene repetirla antes de cambiar la decisión.

**En las 13 preguntas de `make evaluar-ia`** las dos configuraciones aprueban 13/13 sin respaldos, y el adaptador responde en la mitad del tiempo (1,19 a 1,53 s por pregunta frente a 2,97 a 3,25 s). Pero las respuestas no se leen igual:

- Con el 4B, en las dos corridas guardadas no encontré ninguna frase falsa.
- Con el adaptador, en dos de las tres corridas guardadas hay respuestas aprobadas con frases falsas o confusas. Ejemplos textuales:
  - `evaluar_ia_lora.txt`, Q09: «ZI-06 (5 horas sobre umbral de 25 mm/h) está en zona 1, ZI-01 (…) está en zona 2». No hay tal «zona 1».
  - `evaluar_ia_lora_2.txt`, Q06: «se encuentran 95 inmuebles, 27 de ellos en nivel crítico (50 inmuebles y 290 personas)». Atribuye a los críticos las cifras de la acción del plan.
  - `evaluar_ia_lora_2.txt`, Q05: «El nivel de amenaza del sitio aumenta con 33,1 puntos (+1) … El plan mide: Mitigar».
- En la primera corrida con el adaptador, que no quedó guardada, Q10 decía «No quedaron 1 registro en cuarentena por revisar» y «El estado de calidad y limpieza de los inmuebles es regular». Hay 1 registro en cuarentena y ningún dato dice «regular».

**En las 60 preguntas del experimento** pasa con los dos modelos, en sitios distintos:

- El adaptador falla al resumir: `C-zona-5` dice «se mide con 50 y se analizaron 231 inmuebles» (son 50 inmuebles y 231 personas) y `F-lluvia-B-ZI-01-1` repite una frase sin sentido.
- El 4B falla cuando el dato no existe: `F-sin-lluvia-3` responde «Sí, hubo alerta de lluvia en ZI-20» sobre una zona que no existe. En producción ese caso no llega al modelo: sale con plantilla fija.
- En el perfil ciudadanía, que es experimental, el 4B convierte 50 inmuebles en «el 50 por ciento» (`C-zona-9`).
- En `F-zona-A-ZD-01-1` el 4B dejó dos caracteres chinos en medio de la frase y la respuesta se aprobó.

De ahí la conclusión: «pasa el verificador» mide que las cifras son las de los datos, no que la frase esté bien. En esa medida el adaptador gana. En lo que el asistente redacta hoy, el 4B escribe mejor.

## 5. Decisión y cómo activarlo

El adaptador no se incorpora por defecto. En `config/ia_local.yaml`:

```yaml
redaccion_ajustada:
  activo: false                              # true = redacta el 1.7B con el adaptador
  modelo: QWEN3_1_7B_INST_Q4
  adaptador: modelos/ajuste/trained-lora-adapter.gguf
  max_tokens: 512
```

Con `activo: true` y el archivo presente:

- redacta el 1.7B con el adaptador, en formato breve y con tope de 512 tokens;
- los hechos, el verificador, los dos intentos, el límite de 20 s y la plantilla de respaldo son los mismos;
- las preguntas libres las sigue enrutando el 4B, así que los dos modelos quedan cargados;
- el indicador del asistente muestra «Qwen3 1.7B con adaptador LoRA».

Si el archivo no existe, redacta el 4B aunque la opción esté en `true`. El adaptador no está en el repositorio (`modelos/` está en `.gitignore`): se genera con `make ajuste-entrenar`.

## 6. Límites del experimento

- **Evaluación cercana al entrenamiento.** Las preguntas de evaluación usan zonas, frases y un lote que el adaptador no vio, pero salen del mismo generador y la calificación premia frases que el adaptador aprendió literalmente («no se publica», «Indíquelo»).
- **El perfil ciudadanía es experimental.** En producción `/api/ia/preguntar` solo atiende a funcionarios; la ciudadanía recibe respuestas precalculadas.
- **Un solo entrenamiento.** 96 ejemplos, una época, una semilla. No se probaron más datos ni otras configuraciones.
- **60 preguntas.** Diferencias de dos o tres casos caben en la variación entre corridas.

## 7. Cómo repetirlo

```bash
make ajuste-datos       # segundos; no usa ningún modelo
make ajuste-entrenar    # cerca de una hora; descarga Qwen3 1.7B (1,06 GB) si falta
make ajuste-comparar    # cerca de 9 minutos
```

`make ajuste-entrenar` conviene correrlo sin otra carga en el equipo. Si se interrumpe, QVAC puede dejar un punto de control de pausa y se niega a empezar de cero hasta que se retome o se cancele. El guion los manda a `modelos/ajuste/puntos/`; sin esa opción QVAC los deja en `checkpoints/`, en el directorio desde donde se lanzó.
