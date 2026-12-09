# Prompts ejecutados en Stitch MCP — Territorio Previene

- **Proyecto Stitch:** `6826472169028159254` (*Territorio Previene*)
- **Modelo:** `GEMINI_3_8_FLASH`
- **Design System ID:** `assets/5bfeac02475743de8f8da4241e3579fb`
- **Fuente única de prompts:** [`ref/STITCH_PROMPTS.md`](../ref/STITCH_PROMPTS.md) (§0 Estilo + prompt específico de cada pantalla; desde la segunda pantalla se antepuso la instrucción: *«Usa exactamente el mismo sistema visual que la pantalla "Tablero de decisión".»*).
- **Privacidad:** Solo se enviaron los prompts de `ref/STITCH_PROMPTS.md` con cifras agregadas del sample sintético (`ref/resultados_preliminares/`). Nunca se enviaron filas de `data/raw/hogares.csv` ni teléfonos reales.

## Registro de pantallas generadas en Stitch

| Pantalla | Dispositivo | Screen ID en Stitch | Notas |
|---|---|---|---|
| `P0` (ancla inicial) | `DESKTOP` | `c6c33b8c08bb4e6e8672ffc0716526ec` | Pantalla ancla con §0 Estilo + P0; generó `assets/5bfeac02475743de8f8da4241e3579fb` |
| `P0` (variante elegida) | `DESKTOP` | `c221c8f1b0c344aaae40a7d7492f56e8` | Elegida entre 3 variantes `REFINE` (`LAYOUT`) por ajuste completo a `1440×900` sin scroll |
| `P1` | `DESKTOP` | `6d11e4b1a7b746dea189b225725c5247` | Reutiliza `designSystem` de P0 |
| `P2` | `DESKTOP` | `7b66846256ae44f691a18295c3dda208` | Panel lateral derecho 440 px sobre Mapa; reutiliza `designSystem` de P0 |
| `P3` | `DESKTOP` | `d7060f07f0f2451ba32c837ec944f24b` | Reutiliza `designSystem` de P0 |
| `P5` | `DESKTOP` | `05fc227b9d5045c096d212742b5b15e9` | Incluye en tarjeta roja la fila de sugerencia de IA local (`Esperansa Alta` → `La Esperanza`, `0,91`) |
| `P6` | `DESKTOP` | `6b04c0dc92ee453cb0a15e5461c13e80` | Reutiliza `designSystem` de P0 |
| `P7` | `DESKTOP` | `448b7a2b0ec24ec8b7471e8f0dca2f49` | Panel lateral derecho 420 px sobre Tablero; reutiliza `designSystem` de P0 |
| `C1` | `MOBILE` | `d36dc7f37c34439b9ad26556c6a79c8b` | Vista pública 390 px; reutiliza `designSystem` de P0 |
| `M1` | `MOBILE` | `2eba12551cae40e1b7dd4f00fbeb7a5b` | Agenda de visitas campo 390 px; reutiliza `designSystem` de P0 |
| `C2` | `DESKTOP` | `73d40aeb7311442a8b589df357054af4` | Ficha familiar imprimible A4 B/N; reutiliza `designSystem` de P0 |
