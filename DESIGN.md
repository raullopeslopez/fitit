# Design System — Fitit

> Read this before any visual or UI change. Fitit is a **training instrument**, not a
> wellness app. Every choice serves one thesis: *lean on purpose*.

## Product Context
- **What this is:** Personal workout tracker. Log sets; when you pick an exercise, see
  your previous marks so you know what to beat.
- **Who it's for:** A serious lifter tracking progressive overload. Solo use, no social feed.
- **Space/industry:** Strength-training / gym logging (peers: Hevy, Strong, Fitbod).
- **Project type:** Android app (Capacitor) que también se instala como PWA. Used
  one-handed, in the gym, between sets. Desde 2026-10-02 la referencia es la app nativa,
  no la web: ver **Sistema v2** más abajo.
- **Design thesis:** An instrument, not a lifestyle brand. Numbers are the product, and the
  product is measured in **taps to a logged set**. Design for the hand that is holding a
  phone one-handed, mid-set, between two working sets — not for the moment of triumph.
  Records, streaks and history are real features and stay; they just don't get to set the
  layout. When a rare action and a per-set action compete for the same space, the per-set
  action wins, every time.

## Aesthetic Direction
- **Direction:** Industrial / utilitarian with editorial numeric hierarchy.
- **Decoration level:** minimal → intentional (type and numbers do the work; one subtle
  ruled-line "logbook" texture allowed, nothing more).
- **Mood:** Precise, confident, zero filler. Feels like a tool a serious lifter reaches
  for between sets, not a brand trying to be liked.
- **Anti-slop:** no purple/violet gradients, no 3-column icon-in-circle grids, no gradient
  CTAs, no decorative blobs, no generic "health green" as identity.

## Marca
> **«Tinta y naranja», 2027-01-02** (#565, epic #568). Sustituye a cobalto, limón, tomate y loza
> y al medio disco y medio plato. Donde algo de más abajo la contradiga, manda esto.

### Color: neutros cálidos y uno solo
| Color | Token | Trabajo |
|---|---|---|
| Naranja `#FF8D28` (noche `#FF9230`) | `--naranja` | **la acción principal** de la pantalla, el arranque y el icono |
| Tinta `#211D19` | `--tinta` | la letra, y la letra sobre naranja |
| Claro `#F8F6F3` | `--claro` | el fondo de día, y la letra sobre tinta |

- **Naranja es «esto es lo siguiente»**: `Apuntar`, `Apuntar entreno`, `Entrar`. Sólo rellena: nunca es
  letra, borde ni adorno (sobre claro da 2,1 a 1). Encima va tinta (7,2). Excepción única: los dos
  puntos del logo.
- **Lo demás que se toca va en tinta** (`--accent`): enlaces, pestaña activa, lo elegido. Se distingue
  por peso y forma, no por color.
- **Ningún apartado tiene color propio.** Comida y entreno se distinguen por su nombre y su icono. Los
  colores de los músculos y de las familias de alimento siguen: son datos.
- **El récord** se dice con la palabra y el peso de la letra, en tinta. **Rojo** es sólo error o borrar.
- **Bloques** (`.sobre-naranja`, `.sobre-gris`): cambian los *tokens* de lo que llevan dentro, así que un
  botón, un hueco de carga o el foco salen bien sin regla propia. Naranja: arranque y «actualiza».
  Gris: la cabecera de entrenar y del marcador. La barra de estado va con ellos (`ponTono`).

### Letra
**Host Grotesk** para todo, cifras incluidas (`--font`). Va dentro de la app
(`src/fonts/`, licencia OFL): carga sin red y no se pide a Google. Pesos 400, 500, 600 y
700; no hay 800. Tracking −0.02em en titulares, no más apretado. Todas sus cifras miden lo
mismo, así que las columnas cuadran.

### Icono y logo
- **La F**, en dos piezas macizas. Hay un segundo dibujo, con el corte y el pie más anchos, para 32 px
  o menos (favicon y aviso de Android).
- App, favicon y PWA: F en tinta sobre naranja. Aviso de Android: la silueta en blanco.
- **El nombre**, «Fitit», hecho con las piezas de la F, que es su primera letra. Los puntos de las dos
  íes son redondos: entreno y comida. Sobre el fondo de la app, letras en `--text` y puntos en
  naranja; sobre naranja, todo en tinta. No se escribe con Host Grotesk ni con la F delante.
- El dibujo sale de `frontend/src/marca.js`. `npm run icons` (en `frontend/`) genera desde
  ahí `brand/`, `public/` y los de Android; no se editan a mano. Los iconos de dentro de la
  app (`icons.jsx`) son otra cosa y no cambian.

### Arranque
`ColdStart.jsx` pinta, `arranque.js` hace la cuenta (la prueba `arranque.test.js`). Sobre naranja,
desde el primer instante.
- **Abre pronto** (menos de 0,8 s): la F quieta y un fundido corto. Es lo normal.
- **Tarda**: la F deja sitio, sale el nombre y los dos puntos caen en sus íes; mientras se espera, botan
  y se pasan el turno. Se tocan, nunca se pisan.
- **Sigue tardando** (3,8 s de espera): el nombre sube y debajo pasan las tarjetas. A los 12 s,
  «Empezar a registrar ya».
- **Listo**: un punto sube, crece y la app se abre desde él. No bloquea: mientras se abre ya se puede
  tocar.
- **Con «reducir movimiento»**: el logo quieto y un fundido.

### Entrar
`Login.jsx`, sobre `PantallaEntrar.jsx`. El logo del arranque sobre el fondo de la app, y debajo
lo mínimo. Lienzo «Fitit: entrar».
- **El nombre**, letras en `--text` y los dos puntos en naranja. `LogoEntrada.jsx` lo coloca y lo mueve
  con la cuenta de `arranque.js`.
- **Google delante** (`Continuar con Google`) y `Entrar con contraseña` detrás, que abre con el
  cursor ya en `Usuario`. En el APK el botón es nuestro; en la web lo pinta Google, blanco.
- **Mientras contesta**: `Entrando…`, y los puntos botan hasta que hay respuesta. A los 4 s, `Puede tardar un minuto.`
- **Al entrar**: el botón crece hasta llenar la pantalla y sube (`EntradaCapa.jsx`). La app ya
  está montada debajo: no espera a la animación.
- **Cuando no se puede, dice por qué**: `Usuario o contraseña incorrectos`, `Sin conexión. Inténtalo
  otra vez`, `Fitit no responde. Inténtalo otra vez`, `Cuenta sin acceso`. Si te ha echado la sesión,
  `Sesión caducada` / `Tus series siguen guardadas.`
- **Con «reducir movimiento»**: el logo quieto y se entra sin transición.

## Typography
> **Desde 2026-12-25, Host Grotesk para todo** (**Marca → Letra**). Los tamaños de la tabla
> siguen; las caras que nombra, y Bricolage en **Marcador**, quedan como historia. Donde
> este documento diga «Geist», «Mono» o «letra del sistema», léase Host Grotesk.

All three faces are free (Google Fonts) and share an engineered/technical feel.
- **Display/Hero:** Space Grotesk — headings, workout names. Weights 600/700, tracking -0.01 to -0.03em.
- **Body/UI:** Geist — labels, buttons, running text. Weight 400/600.
- **Data/Numbers:** **Geist Mono** — weight, reps, estimated 1RM, dates. Always
  `font-variant-numeric: tabular-nums`. This is the signature: the log reads like an
  instrument readout, not a feed.
- **Code:** Geist Mono (same as data).
- **Loading:** `https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@500;600;700&family=Geist:wght@400;500;600&family=Geist+Mono:wght@400;500;600&display=swap`
- **Scale** (16px root):
  | Role | Size | Weight | Font | Tracking |
  |------|------|--------|------|----------|
  | Display figure | 2.6rem / 41.6px | 400 | Geist Mono | -0.02em, tabular-nums |
  | Hero (h1) | 1.6rem / 25.6px | 700 | Space Grotesk | -0.03em |
  | Title (h2) | 1.15rem / 18.4px | 600 | Space Grotesk | -0.01em |
  | Body | 1rem / 16px | 400 | Geist | 0 |
  | Data (numbers) | 1rem / 16px | 500 | Geist Mono | 0, tabular-nums |
  | Big stat (PR/1RM) | 1.4rem / 22.4px | 600 | Geist Mono | 0, tabular-nums |
  | Meta/small | 0.85rem / 13.6px | 400 | Geist | 0 |
  | Label | 0.8rem / 12.8px | 600 | Geist | 0.01em |
  | Micro (stamp) | 0.7rem / 11.2px | 600 | Geist Mono | 0.06–0.14em, uppercase |
- **Below Label there is exactly one step, and it is not for reading.** The stylesheet had
  drifted to nine distinct sizes under 12.8px — 12.48, 12.0, 11.84, 11.52, 11.2, 11.0,
  10.88, 10.5, 10.4 — which is not a scale, it is the absence of one. Two different things
  were hiding in that drift, and they want opposite answers:
  - **Prose that had simply been shrunk** — a hint, a caption, the list of muscles a week
    still owes. There is no case for setting a sentence below the smallest step the scale
    defines: on paper, `--muted` at 11.84px is where a label stops being quiet and starts
    being unread. **Anything read as a sentence is Label 12.8px or larger, no exceptions.**
    If prose seems to need less than 12.8px, the prose is too long, not the type too big.
  - **Stamps** — uppercase, letterspaced marks that annotate a figure instead of being read
    as words: the `SER` after a set count, `ESTA SEMANA`, `VIE · DESCANSO`. An instrument
    needs these, and it needs them below the reading sizes: a gauge's tick labels are
    smaller than anything you read off it, and a unit set at the same size as its quantity
    turns `15 SER` from one reading into two tokens of equal weight. So **Micro exists, and
    only for uppercase letterspaced non-prose stamps** — a unit, a column head, a section
    rule. It is not an escape hatch: if it has a lowercase letter in it, it is not a stamp.
  A **nav caption is not a stamp** — `Días`, `Progreso` are words you read, so the bottom
  tabs sit at Label, not Micro. They fit: the tab's 56px `min-height` governs the bar's
  height, so the caption grows inside a box that does not move.
- **Display figure is one number per screen**, the one read from arm's length: today's
  target in the workout, what's left of the day's kcal, the cold-start stat. If a screen
  wants two, one of them is a Big stat.
- **Glyphs are not type.** A chevron, a `×`, a `⋯`, a `✓` or the stepper's `−`/`+` are
  sized to the box they sit in, like an icon, and sit outside the scale. They are listed
  by selector in `frontend/src/typeScale.test.js`; anything else with a `font-size` off
  this table fails that test. So does any size under Label that isn't Micro, and a
  `fontSize` attribute in the Progreso chart — SVG text takes its size from the stylesheet
  (`.chart-point-label`, `.chart-tick`), where the test can see it.

## Color
> **Desde 2026-12-25 mandan los cuatro colores de Marca** y los valores de **El sistema: base
> común → Color**. De este apartado sigue el razonamiento (el color es escaso y significa
> algo, contraste AA medido, rojo sólo para borrar); los hex y el ámbar son historia.

- **Approach:** restrained — monochrome instrument palette + a single "effort" accent.
  Color is rare and meaningful. Dark-first (gyms, night, OLED); full light mode too.
- **Accent (amber "effort"):** brand, CTAs, active/focus, links. Replaces the old
  generic health-green. Amber = heat, chalk-and-iron, the burn.
  - dark: `#FF6A2C` · light: `#E4571B`
- **Text on the amber fill:** near-black ink (`--on-accent` `#16181B`), not white. White on
  amber fails AA (3.70 light, 2.86 dark); ink passes both (5.8 / 6.23) and reads industrial.
- **Amber *as text*** (links, active tab, badges, the stepper `+`) goes deeper on light so it
  clears AA on paper: `--accent-ink` `#C2440F` (light) / `#FF6A2C` (dark). Fills, borders and the
  record keep `--accent`.
- **PR / record:** the earned moment only, and it is **not one colour**. Since 2026-07-26
  it is spent on the `PR peso` label and the summary deltas — the glow and the highlight
  behind the headline number are gone with the readout they sat on.
  - dark: `#FFA733` (accent at full intensity) — brighter than the accent.
  - light: `#A83208` — *deeper* than the accent.
  - Why they differ: on paper you cannot get louder than the accent by going brighter.
    `#FFA733` scores **1.94** on white, under the 3.0 floor for large text. The range
    above `#E4571B` collapses toward white, so on light the record goes hotter-iron
    rather than brighter-flame. Verified worst case across every `--pr` use: **5.35**.
  - Same reason the treatment differs: a 24px amber glow is invisible on white. Dark
    emits light; paper takes ink.
- **The accent is never spent on static labels.** A label that never changes wearing the
  effort colour leaves the record beneath it looking like more of the same. Labels are
  muted; amber means something happened.
- **Neutrals (dark, default):**
  - bg `#0B0C0E` · surface `#15171A` · surface-raised `#1D2024`
  - text `#F2F3F5` · muted `#9BA1A9` · border `#24272C`
- **Neutrals (light — warm "paper", not cold):**
  - bg `#F4F2EE` · surface `#FFFFFF` · surface-raised `#FFFFFF`
  - text `#16181B` · muted `#616875` · border `#E6E2DA`
- **Semantic:**
  - **There is no success or warning hue.** Both were listed here and neither was ever
    a token: a saved set confirms in `--text`, and nothing in the app warns without being
    either destructive (`--danger`) or a note (`--muted`). A green tick would be a second
    accent on the one screen whose accent means effort. Add one only with a use for it.
  - error / destructive: dark `#F87171` / light `#CE1F1F` (true red reserved for destructive)
    - Measured on the surface it is actually painted on, hover veil included. The old
      pair failed AA in **both** themes: dark `#EF4444` gave 4.345 on `--surface-raised`
      and 3.676 under the 6% `--text` hover wash; light `#DC2626` gave 4.319 on warm
      paper `#F4F2EE` and 4.276 on hover. 16px/600 is not "large text" under WCAG, so
      the floor is 4.5, not 3. The new pair: dark 5.911 at rest / 5.001 on hover;
      light 5.469 on white, 4.891 on paper, 4.842 on hover.
  - info: muted text, no dedicated hue
- **Focus ring:** `color-mix(in srgb, <accent> 30%, transparent)`, 3px.
- **Dark mode strategy:** dark is the primary surface (design here first); light is a
  warm-paper inversion, reduce accent saturation ~10% for contrast on light.
  The theme follows the phone by default and can be pinned in **Tú → Ajustes →
  Tema** (`Móvil` / `Claro` / `Oscuro`). The stylesheet reads only
  `<html data-theme>`, never `prefers-color-scheme`; `src/theme.js` sets it.
- **Contrast:** text on bg and accent-on-surface must pass WCAG AA (4.5:1 body, 3:1 large).

### Color por músculo (categorical — deliberate exception)
> **Marcador (2026-10-19):** los valores cambian a la paleta del lienzo: pastel en
> oscuro (Pecho `#FF9B7A`, Espalda `#8FD3FF`, Hombro `#FFD45C`, Bíceps `#B9A7FF`,
> Tríceps `#F7A8D8`, Cuádriceps `#C6F36B`, Isquios `#9BE7C4`, Glúteo `#FFB86B`,
> Gemelo `#7FE0E8`, Core `#E8E2D0`) y su versión honda en claro (`#D9542B`,
> `#1F7FC0`, `#B58700`, `#6B52D9`, `#C2438C`, `#4F8F12`, `#1E8F63`, `#C46A12`,
> `#138E99`, `#7D776A`). Las reglas de abajo siguen: marca, nunca texto.

Explicit, user-approved exception to "one accent only": muscle groups get a full
categorical palette so Progreso can be organized and read by muscle. Scope rules:
- **For data encoding only**, never for brand/CTA/state. Amber stays the sole
  brand/effort/PR accent and is **not** in this palette (so "record" keeps meaning).
- **Color rides a mark, not text.** A muscle is shown as a colored dot/line beside
  its name; labels/values stay in ink. Color is never the only cue.
- **Fixed 10-group set**, assigned in canonical order (below). A colour per
  individual muscle would be an unreadable rainbow — ten is the ceiling, and the
  hue wheel is full: the tenth (Glúteo, 2026-10-02) only fit as a dark,
  low-chroma copper, and in dark mode it clears its neighbour Cuádriceps by
  ΔE 15.2 against a floor of 15. An eleventh group is not a new hue: fold it
  into an existing one.
- **The four leg groups sit adjacent in the order** (Cuádriceps · Glúteo ·
  Femoral · Gemelo), because that is the pairlist the validation was run
  against. Reordering them re-opens the check.
- Validated colorblind-safe on the *adjacent* pairlist in both modes via the
  dataviz `validate_palette.js` (light surface #fff, dark #15171A). Re-run it if
  you touch these hues.

  | Grupo | dark | light |
  |-------|------|-------|
  | Pecho | `#3987e5` | `#2a78d6` |
  | Espalda | `#008300` | `#008300` |
  | Cuádriceps | `#d55181` | `#e87ba4` |
  | Glúteo | `#a16336` | `#7d3f17` |
  | Femoral | `#8046c8` | `#8b4bc0` |
  | Gemelo | `#0093a8` | `#0089a0` |
  | Hombro | `#c98500` | `#eda100` |
  | Bíceps | `#199e70` | `#1baf7a` |
  | Tríceps | `#9085e9` | `#4a3aa7` |
  | Core | `#e66767` | `#e34948` |

  Light mode carries a contrast WARN on `#e87ba4`, `#eda100` and `#1baf7a`
  (below 3:1 on white). It is dismissable here and only here because the rule
  above already forces relief: every mark in this palette sits beside its
  muscle's name in ink, so colour is never carrying identity alone.

  **The palette now renders on four surfaces, not two, and the light figures get
  worse on the fourth.** Días draws these dots with no card under them, so they
  sit on the page background — `#0B0C0E` on dark and warm paper `#F4F2EE` on
  light — rather than on `#15171A` / `#FFFFFF`. Re-run on all four: lightness
  band, chroma floor, CVD separation and the normal-vision floor pass
  everywhere, and the worst adjacent pair is unchanged (`#199e70 ↔ #c98500`
  ΔE 8.4 protan on dark, `#0089a0 ↔ #8b4bc0` ΔE 8.8 deutan on light). What moves
  is the light WARN, because paper is darker than white:

  | hue | grupo | on `#FFFFFF` (card) | on `#F4F2EE` (Días) |
  |-----|-------|--------------------|---------------------|
  | `#e87ba4` | Cuádriceps | 2.69 | 2.41 |
  | `#eda100` | Hombro | 2.17 | **1.94** |
  | `#1baf7a` | Bíceps | 2.82 | 2.52 |

  So Hombro's real floor is 1.94, not the 2.17 this section used to imply. The
  dismissal still stands for the same reason and no other — on Días every dot is
  7px of colour sitting immediately left of its muscle's name in ink at 15.9:1 —
  but the number a reader should be arguing with is 1.94. **Do not "fix" this by
  darkening the hues**: the lightness band is what the CVD separation was solved
  inside, and moving a hue out of it re-opens the whole pairlist.

  **A muscle dot must never be readable as a band mark**, since Días puts both in
  one row. They are kept apart on three axes at once and it only takes one:
  the dot is round (7×7, `border-radius: 50%`) and every band mark is a straight
  edge (1px zone rule, 2px tail, 3×16 needle); the dot lives in the name column
  and the band marks live in the track, so they never share an x; and — the axis
  that cannot degrade — **every band mark is achromatic** (`--text` at 18 / 55 /
  100%, channel spread ≤ 5) while every hue in this palette clears the chroma
  floor by a wide margin (lowest spread 131, `#008300`). Grey is the band's
  vocabulary and colour is the muscle's, and neither may borrow from the other.

### Color por comida (categorical — segunda excepción deliberada)
> **RETIRADO el 2026-10-18 (Marcador).** Las comidas van sin color: el nombre y el orden
> del día ya las distinguen, y con color Desayuno se confundía con Hombro. El color es de
> los músculos. `data-slot` se queda en el marcado para decir qué comida es, sin estilo.

Segunda excepción aprobada a «one accent only», y a la regla propia de Comida de
que **el color codifica progreso, no categoría**: las cuatro comidas del día
llevan tono propio para poder barrer el scroll sin leer. Igual que la paleta de
músculos, vive dentro de una frontera, y aquí la frontera es más estrecha:

- **El tono es marca, nunca dato.** Tiñe la banda del nombre de la comida al
  24 % sobre el fondo (era el 20 % sobre la tarjeta: desde 2026-10-10 el diario
  no va en tarjetas, y contra `--bg` oscuro el 20 % se quedaba en 1,15), pinta el punto de 7 px que va antes del nombre y el filete que cierra la
  banda. **No toca una cifra, no toca una barra, no toca el héroe.** El contrato
  de color de la cabecera de macros —el anillo y las barras se llenan al comer,
  en ámbar la proteína y en tinta las kcal, los hidratos y la grasa, `--pr` al
  cerrar— no lo toca el tono.
- **El suelo es 3:1, no 4,5.** Es el de un elemento no textual, que es lo único
  que el tono pinta. No es una rebaja: es la consecuencia de la regla anterior.
  Si el tono tiñera el subtotal habría que subirlo hasta pasar AA como texto
  sobre las dos superficies, y **no existe ninguna luminosidad que haga eso y
  siga por debajo del ámbar** — medido barriendo L y C en los dos temas. O el
  tono se calla, o hay dos colores peleándose por decir qué importa.
- **El ámbar sigue mandando.** Ningún tono llega al contraste de `--accent-ink`
  contra su superficie. Es la línea que separa «marca de categoría» de «segundo
  acento», y `comida.browser-test.jsx` la mide en los dos temas.
- **El montón «Sin asignar» no lleva tono.** No es una comida que elegiste, es lo
  que se quedó sin elegir; darle color lo pondría a competir con las cuatro que
  sí decidiste. En el DOM se marca por ausencia: las cuatro llevan `data-slot`,
  ese montón no lleva el atributo.
- **Un hueco no pesa más que lo registrado.** La comida vacía se tiñe al 12 %,
  la mitad que una con contenido. Al 20 % la tarjeta entera pesaba más que una
  comida con tres cosas dentro.

  | Comida | token | valor | oklch |
  |--------|-------|-------|-------|
  | Desayuno | `--slot-desayuno` | `#4e925e` | `oklch(0.60 0.105 150)` |
  | Comida | `--slot-comida` | `#3c88b8` | `oklch(0.60 0.105 240)` |
  | Cena | `--slot-cena` | `#8573b8` | `oklch(0.60 0.105 295)` |
  | Snack | `--slot-snack` | `#aa6694` | `oklch(0.60 0.105 340)` |

  Misma luminosidad y misma croma; sólo cambia el matiz. **Un único juego para
  los dos temas**, que no lo tiene ningún otro color de esta hoja, y sale porque
  la banda entera cabe bajo el ámbar por los dos lados: 4,31–5,22 contra la
  tarjeta oscura (acento 6,29) y 3,36–4,17 contra la clara (`--accent-ink` 5,09).

  **Esta paleta no pasa la validación de daltonismo, y es a propósito.** Con
  deuteranopia, Comida y Cena caen a 0,01 de distancia en oklab: el mismo color.
  Es el precio de la misma luminosidad, y es el precio correcto porque **aquí el
  color no identifica** — el nombre de la comida está escrito en la tarjeta, en
  Space Grotesk a 16 px, y el tono sólo sirve para barrer. Es justo al revés que
  «Color por músculo», donde el dot acompaña al nombre pero también viaja solo, y
  por eso aquella sí va escalonada en luminosidad y ésta no. Escalonar ésta
  arreglaría el daltonismo y costaría que las cuatro dejasen de leerse como una
  familia; además, en tema claro no existe un juego escalonado que además esquive
  el ámbar, `--pr` y `--danger` —se buscó y no hay ninguno—.

## Spacing
- **Base unit:** 4px.
- **Density:** comfortable-compact — data rows tighter, cards breathe.
- **Scale:** 2xs(2) xs(4) sm(8) md(12) lg(16) xl(24) 2xl(32) 3xl(48) 4xl(64).

## Layout
> **Entrenando** (abajo, en «El sistema») manda sobre lo que aquí se dice de la pantalla de
> apuntar: tarjetas que se pliegan, «hero», fichas y el editor de una serie son historia.

- **Approach:** grid-disciplined, single-column, mobile-first (this is correct for the
  use case — do not add multi-column dashboards).
- **Grid:** one column. Content max-width **480px**, centered.
- **Touch targets:** minimum 44px on all interactive controls (one-handed, gym use).
- **Set list = spec sheet:** numbers right-aligned, Geist Mono, tabular. Exercise/label
  left, values right.
- **Newest first, everywhere.** Days, workouts within a day, exercises within a workout.
  The thing you are doing now is the thing at the top. Order is settled on load and then
  frozen for the session: nothing re-sorts under your thumb while you are logging.
- **Cards fold.** Only the newest exercise starts open; the rest collapse to a single
  spec-sheet row. Many can be open at once, because supersets are real. The whole header
  is the control (full width, 44px), not a small chevron you have to aim at one-handed.
- **A folded row still answers "what did I do here":** exercise name alone on the left; the
  muscle tag rides the top-right (not glued to the name), with the digest right below it —
  a tidy right column. The digest is Geist Mono, always shaped `N series · [tope] weight ×
  reps`. It names one *real*
  working set, never decoupled reps/weight ranges (with `4 × 8–12 · 50–60 kg` you can't
  tell which weight went with which reps). When every set matched, that set speaks for all
  (`4 series · 25 kg × 15`). When they varied, show the hardest — the **top set by est.
  1RM**, the same set the PR logic tracks — labelled `tope` so a single pair isn't read as
  the whole exercise (`4 series · tope 60 kg × 8`). Full per-set detail is one tap away in
  the open card. Cardio reports time, not reps. **Emphasis is by hierarchy, not colour:**
  the headline figure — the working weight (cardio: the time) — is lifted to ink while the
  count, `tope` tag and `× reps` stay muted, so the number reads first. Amber is never
  spent here; it belongs to the PR alone.
- **One number per idea, and it has to be a number you lift.** The headline on an open
  card is `Última vez · hace 3 días` over the heaviest set of that session — `82.5` large,
  `kg × 5` beside it in muted mono. Not an estimated 1RM: nobody walks to the rack
  thinking "96.3 theoretical single". The record is marked where it happens, on the row
  that took it (`PR peso`), and nowhere else — no banner, no glow. A banner covers the log
  for a moment and leaves nothing behind; the label survives a reload.
- **Three surfaces, so a screen of cards says which one you're in.** *hero* (the exercise
  you're logging: `--surface-raised` under a 7% accent wash, border at 26% accent — the
  only card wearing amber, and only as a wash), *raised* (the one card a screen is about),
  *quiet* (already done — sunk toward the background rather than framed). On dark every
  card takes `inset 0 1px 0 rgba(255,255,255,.045)`: there's no light to cast a shadow, so
  the top edge catches it instead.
- **The primary action is pinned to the bottom, never the top.** One-handed, the top
  corners are the hardest reach on the screen and the bottom edge is where the thumb
  already rests. Días pins its start/continue CTA directly above the tab bar; the list
  scrolls under it. **A pinned bar over a scrolling list owes that list a fade.** The
  bar's top edge is opaque, so whatever the scroll position happens to be, it cuts one
  row somewhere — and a session name sliced in half horizontally, with no gradient and no
  mask, reads as a rendering fault rather than as "there is more below". 28px of the page
  colour, hanging above the bar and outside its box, so nothing inside the bar moves and
  the fade never eats a tap.
- **Rare actions do not take content-weight controls.** Export, logout, delete and rename
  are weekly-or-rarer, and delete is irreversible and sits next to rows a thumb aims at.
  They go behind the `⋯` overflow (delete armed by a second tap), or onto Progreso, which
  is the screen you visit deliberately. Días carries only what you touch mid-session.
  **Sticky preferences count as rare actions**: weight unit is chosen once ever and rest
  once a session, so they live in the overflow too, never pinned above the cards.
- **Ask a question only when it has something to decide.** The Fuerza/Cardio choice
  applies to a name the backend has never seen; an autocompleted exercise keeps its
  stored kind. A control that is inert nineteen times out of twenty is not shown those
  nineteen times.
- **An optional input that nobody fills is not optional, it is absent.** RPE and nota were
  folded behind a toggle rather than removed, and the log answered the question: 1 set in
  277 carried an RPE, 6 carried a note. The log form asks for reps and weight and nothing
  else. What a note usually said was true of the lift rather than of that set, so the note
  moved to the exercise, where it is read before the first rep; the per-set note survives
  only inside a set's own editor, reached by tapping the set it is about.
- **A control's position must not depend on how much you have logged.** `+1 serie` sat
  under the set list and sank a row per set, so the quickest control on the screen was
  off-screen by the fifth set. Anything you press repeatedly gets a fixed home.
- **Content above the mechanism that produces it.** Progreso stacked three selectors and
  a submit button on top of the chart, so a phone had to scroll the whole apparatus to
  reach what the screen is for. The chart leads; the picker sits directly under the thing
  it drives.
- **One path per job.** Chips charted a lift on tap while the text field demanded a second
  tap on `Ver progreso` — the same act with and without a confirmation step. Picking a
  known lift now charts it either way, and the button is gone.
- **Don't fetch what the previous screen already handed you.** `/days` returns every
  workout with every set — the same shape `/workouts/{id}` does — so Días passes the
  workout itself, not just its id, and Entreno draws before the network answers. It still
  refetches, so a stale hand-off self-corrects; the seed only removes the blank frame.
- **Nothing may claim a record before it knows what the record is.** An absent set of
  previous marks means "not fetched yet", which is not "there are none". Both the PR
  badge and the celebration wait for that difference — otherwise the comparison falls
  back to the session's own running peak and set 2 wins a record for beating set 1.
- **A preference you never change but *can* flip silently is not a preference.**
  The kg/lb toggle was sticky, invisible once set, and one tap away at all times — so a
  mid-session flip turned a 90 lb pulldown into 90 kg and manufactured a record that
  never happened. The relabel tool built to undo that couldn't: it hid itself whenever a
  block mixed units, which is exactly the shape a flip produces. Kilos and kilometres,
  full stop. When the only fix for a control is another control, remove the first one.
- **A search box must search.** Substring, case- and accent-folded, with the matches
  listed as tappable rows under the field. Exact-match-only meant typing `gemelo` did
  nothing whatsoever for `Gemelo Máq.` — no results, no filtering, no message. Native
  `<datalist>` is not a search: the browser surfaces it when it feels like it, and on a
  phone that is never.
- **An empty result must name the right failure.** "No data to chart" for a name that was
  never logged blames the log for a typo. A known lift with no curve and an unknown name
  are different sentences.
- **Say a thing once.** A search box holds what you are typing, not what you already
  found — the card title and the active chip already state that. One state serving as
  both query and selection is how the same name ends up printed three times on one
  screen, twice within a thumb's width.
- **A filter may hide behind a swipe; content may not.** The seven muscle groups are a
  closed set the user knows by heart, so that row scrolls on one line and costs nothing.
  A row of exercise names is the opposite — it *is* what you are looking for, so it can
  neither scroll (hidden) nor wrap (taller than the chart it drives). It was removed
  instead: tapping a muscle charts its top lift, and the search box reaches the rest.
  Two rows of identical pills doing two different jobs read as one control repeated
  anyway. A half-cut chip at the edge is the signal that there is more.
- **Tapping a thing edits that thing; menus are only for actions that aren't "edit this".**
  A set row opens its own editor and the workout title opens its rename. The chart title
  did too, until `Editar ejercicio` became the one door onto the exercise; a second,
  invisible door to the same sheet is one too many. An overflow holding only `Editar` and `Borrar` was a menu
  standing between you and the row you had already pointed at. `Borrar` rides inside the
  editor it belongs to; menus keep what genuinely isn't editing — `Borrar día`,
  `Borrar entreno`, `Repetir`, and the settings.
  - **Exception: exercise card headers in Entreno.** That surface is already the fold
    control, full-width and 44px so it can be hit one-handed. One surface cannot mean two
    things, which is why renaming an exercise lives behind `Editar ejercicio` — a line at
    the foot of the open card, and the same line on Progreso — and never on the header.
  - The cost is a real one: a tappable row with no frame around it is an invisible
    affordance. It is paid once, and repaid on every edit — and the press state is what
    answers the finger. Cardio rows keep their `⋯`, because there is no editor to open.
- **Print only figures a decision depends on.** Per-exercise tonnage (`1050 kg volumen`)
  was arithmetically true and physically meaningless — nobody changes the next set
  because a sum reads 1050. The series count stays, because that one is read between
  sets. Cardio keeps `Total 24:30 · 5 km`: time and distance are measured, not derived.
- **A day is a ruled logbook entry, not a card.** A card spends ~100px of border, padding
  and shadow to carry one row: three days filled a phone. Ruled, seven do. Cards are for
  things you *work inside* (an exercise), not things you *scan past* (a past day).
  **The margin is a left gutter, and the hairline goes over the whole block.** The first
  version ran the rule *across* the row, from the date to the overflow, which put a
  horizontal cut between a date and its own session — so the line read as a divider above
  the session rather than as its stamp. The date now sets in a 3.6rem mono gutter (one
  token per line: `SÁB 8` in ink / `AGO` muted, the year taking a third line on the rare
  day that needs it) with the session hanging to its right, and the rule separating one day
  from the next sits over date and session together, which is the only place it means
  "new day". That rule is `color-mix(in srgb, var(--text) 17%, transparent)`, not
  `--border`: at `--border` the boundary between two *days* weighed exactly the same as the
  boundary between two sets of the same exercise, so nothing said which scale you were on.
- **The list is cut into weeks, and the days you didn't train are drawn.** A week is the
  unit a lifter plans in, and "how much have I done this week" was answerable only by
  counting rows. A mono rule per week — `ESTA SEMANA` in ink, `3 DÍAS · 50 SERIES` muted,
  no surface, one line of type — turns a scroll into a report. Rest days get a dashed amber
  hairline with a mono label (`VIE · DESCANSO`, or `4 DÍAS SIN ENTRENAR` for a run), and
  **only inside the current week**: a gap you can still act on is information, a gap in
  March is decoration. Their own rule stays at `--border`, weaker than a day's, because a
  rest is subordinate to the day it sits under.
- **A session row is two lines of constant height.** Naming every muscle group wrapped to
  two or three lines, so a full-body day stood twice as tall as a push day and the list
  lost the rhythm you scan it by — and once four groups sat at similar counts, lifting the
  biggest to ink stopped saying anything. The breakdown becomes a **56×4px proportional
  seam** (one segment per group, `flex-grow` = its set count, widest first) with the main
  group named in ink beside it and the rest collapsed to `+N`. Cardio's segment is striped
  in `--muted` rather than coloured: it has no muscle group by design. Colour still rides a
  mark and never text, which is the whole scope the muscle palette was approved for.
- **Today is marked once.** It carried three cues for one fact — accent hairline, ink date,
  and a `HOY` chip that added a third line to the gutter and made today's row taller than
  every other. The chip is gone; the hairline goes to `2px solid var(--accent)` and the
  date stays in ink. The attention it freed goes to the one state the list could not
  express: `● EN CURSO` on the session still running, in the slot the duration would take.
  The two are mutually exclusive by construction — an open session has no length to report.
- **Dates are data**, so the day list stamps them in Geist Mono, uppercase, no comma
  (`JUE 16 JUL`), and drops the year when it's the current one. Prose dates
  (`jue, 16 jul 2026`) stay inside a workout, where there's one of them.
- **Border radius:** controls 6px · cards 8px · banners 8px · pill 9999px. (Sharper than
  the old 12–16px — instrument, not toy.)

## Fuera de la app: widgets y avisos (APK)
Lo que se ve sin abrir Fitit en Android: los widgets de la pantalla de inicio y dos avisos.
Cómo funciona por dentro: `docs/widgets-entreno.md`.

- **Nada controla el entreno desde fuera** (#519, 2026-12-25). Se retiraron la notificación fija,
  con su `+1` y su ajuste de peso, y los botones del entreno en los widgets. Un widget da para
  cuatro acciones, el móvil bloqueado pone trabas en cada marca y el entreno no sigue un plan
  fijo: registrar bien pide escribir, dictar o el marcador. Los widgets **informan y abren**.
- **Un solo relleno** por superficie, `Empezar entreno`: lo que se busca de reojo.
- **Tamaños.** 4×2 (358 dp de ancho) y 3×2 (≈253 × 176 dp medidos en el launcher del Xiaomi),
  con el mismo diseño; el 4×1 tiene el suyo. Toques de 44 dp como mínimo.
- **Tipos y color.** Los colores son los de la marca (`widget_colors.xml`); la letra, aún la de antes:
  pasarla a Host Grotesk es otra tarea de #517. Los grupos musculares tienen los
  suyos, **sólo para marcar, nunca para texto**. Claro y oscuro los elige el sistema.
- **Nada que se deslice a los lados.** El launcher se queda ese gesto para cambiar de página;
  lo que cambia de pantalla se **toca**.

### Las pestañas (4×2 y 3×2)
Arriba, `Pasos`, `Comida`, `Entreno` en Geist 600 13sp, 18 dp entre ellas; la fila
mide 40 dp a la vista y 44 de toque, que se mete en el margen de arriba (4 dp). La
elegida va en `--text` con un subrayado de 2 dp en `--text` del ancho de la palabra;
las otras, en `--muted`. Debajo, un filete de 1 dp `--border`. Tocar una pestaña la
elige y el widget **la recuerda por su nombre**, también al reiniciar: si mañana
desaparece `Pasos`, quien estaba en Entreno sigue en Entreno. Sin pasos de hoy no hay
`Pasos`; sin objetivo de proteína no hay `Comida`; `Entreno` está siempre. Márgenes
4 16 0. **El aire se reparte por igual** (space-evenly): el mismo hueco entre el
filete, cada bloque y el borde de abajo, y lo que no está se lleva su hueco.
- **Pasos:** `8.432` en Mono 44sp y, a su línea base y 10 dp detrás, `faltan 1.568`
  (Geist 13sp `--muted`, la cifra en Mono `--text`); una barra de 6 dp, radio 3,
  `--text` sobre `--border`; y `Media semanal 7.910` en 12sp `--muted` (cifra en Mono).
  Sin objetivo no hay `faltan` ni barra; cumplido, `faltan` desaparece y la barra se
  queda llena. La barra dibuja un dato, no un tiempo: se repinta cuando cambian los
  pasos, nunca cada segundo. Tocarla abre Fitit.
- **Comida** (anillos al estilo de los de actividad de un reloj): a la izquierda, dos
  bloques a 14 dp: el sello `PROTEÍNA` (Mono 600 11sp, espaciado 0,1, `--muted`) y
  `118` Mono 24sp + `/202` Mono 15sp + ` G` Mono 600 11sp, todo en `--accent-ink`; y el
  sello `KCAL` con `1460/2569 KCAL` igual, en `--text`. A la derecha, los anillos
  (`FoodRings`, un bitmap) de **136 dp**: fuera, la proteína, 20 dp de `--text` sobre un
  carril del mismo color al 22 %; 3 dp de hueco; dentro, las kcal, 20 dp de `--muted` sobre el suyo al 14 %.
  Extremos redondos y **nada en el centro: cada cifra sale una vez** (antes, lo que
  faltaba iba en el centro y las cifras otra vez a la derecha). Cerrada la proteína,
  su anillo y su cifra pasan a `--pr`. Sin objetivo de kcal, ni anillo de dentro ni
  bloque `KCAL`. Tocarla abre Comida.
  - **En el 3×2** (≈253 dp) `1460/2569 KCAL` no deja sitio al anillo: se quitan ` G` y
    ` KCAL` (la unidad ya la dice el sello) y el anillo mide lo que queda, unos 100 dp
    (nunca menos de 88). Sólo se quitan si eso le da más anillo.
  - Los datos los manda la app al abrirse y al volver a primer plano (`syncFood`), y
    Comida al cargar hoy (`publishFood`); el widget no consulta el servidor, por
    decisión del usuario (y porque despertaría a Render cada vez). Al instalar una APK
    nueva y al encender el teléfono se repinta con lo guardado
    (`WidgetRefreshReceiver`).
  - El día de comida corta a las 04:00: a esa hora el widget se repinta solo y, si lo
    guardado es de otro día, sale vacío con los mismos objetivos (`—/202 G`).
- **Entreno:** una franja vertical de 4 dp (radio 2) del color del grupo muscular del
  último entreno y, 12 dp a su derecha, `2` en Mono 40sp + `días` en Geist 600 15sp;
  6 dp debajo, `desde el último · Pierna` en 13sp `--muted` con el grupo en 600
  `--text`. Con dos grupos, la franja va partida en dos mitades y dice
  `Pierna · Core`; si no caben (en el 3×2 `Cuádriceps · Core` no cabe), se nombra
  sólo el principal y la franja sigue con los dos colores. `1 día`; hoy, `Hoy` en Geist
  600 en lugar del número, sin `días`, y debajo `último entreno · Pierna`. Cardio o un
  grupo sin color: franja en `--border-strong`. Sin último entreno, sólo el botón.
  Debajo, `Empezar entreno`, 44 dp a lo ancho, radio 12, en naranja: es lo único naranja del widget.

### El 4×1
`Entreno` y el día (`jueves 25`), con `Empezar entreno` a la derecha: abre el de hoy, o lo
empieza. 358 × 84 dp, radio 22.

### Sesión caducada
En los tres: `Sesión caducada` / `Abre Fitit para volver a entrar. Tus series siguen guardadas.`
y un botón con borde, **sin relleno**, `Abrir Fitit` (en el 4×1, sin la frase y `Abrir`).

### El aviso del descanso
- **`Descanso terminado`**, y nada más: sin botones, sin texto debajo y sin sonido. Vibra tres
  veces, se asoma aunque estés en otra app o con el móvil bloqueado, y se quita solo al minuto.
  Tocarlo abre Fitit.
- **Sólo si no estás mirando.** Con la app delante vibra el marcador y no sale aviso. Mientras
  descansas no hay nada en la bandeja. `Saltar` lo quita.
- El permiso de notificaciones se pide una vez, al apuntar la primera serie.

## El sistema: base común (desde 2026-12-12)
**Es el sistema de la app.** Lienzo «Sistema de diseño Fitit», elegido por el usuario el
2026-12-12 (E4.1, #473) entre dos o tres opciones por pieza: **letra del sistema con las
cifras en Geist Mono**, **un solo acento y los iconos con color por familia**, **listas
agrupadas de iOS** y **barra flotante de iOS**. Se probó detrás del ajuste «Diseño nuevo»
(Tú, por dispositivo) y desde E4.6 (#478) es el único: el ajuste y el diseño de antes se
quitaron. Donde choca con lo anterior (Marcador, Sistema v2) manda esto; lo que no dice,
sigue (récord en oro, `--danger`, nada legible bajo Label, una cifra Display por
pantalla, colores de músculo). Debajo, las piezas que eligió cada apartado (E4.2–E4.5).

### Principios
Valen para toda pantalla nueva y para revisar las que hay (docs/rediseno.md §2 y §2b).

1. **Fitit decide; tú corriges.** Lo probable ya viene puesto —la medida, lo de siempre, la
   talla—. Es la regla de los mínimos toques de CLAUDE.md llevada a las decisiones: el caso
   normal cuesta un toque y corregir es la excepción.
2. **Lo esencial primero; el detalle al tocar.** Una cifra a la vista por pantalla (en Comida, con
   la proteína en la segunda línea); el
   desglose, detrás de ella («1646 kcal quedan» abre «Tu día en cifras»).
3. **Hechos, sin juicio.** Colores neutros: nada rojo por pasarse, ni verde por cumplir, ni
   rachas, ni «vas bien». Nada recuerda lo que no se ha hecho. `--danger` es para errores y
   para borrar, nunca para un dato.
4. **Tocar abre, cerrar guarda, todo se deshace.** Sin «Guardar» y sin diálogos para lo que
   tiene «Deshacer». La confirmación, sólo para lo irreversible, donde es la decisión.
5. **La explicación, si la pides.** Una ⓘ que se abre en su sitio; nunca un aviso, un banner
   ni una notificación de «he aprendido».
6. **La fase es el contexto.** Lo que se mide se lee respecto a la fase en curso (Bajar,
   Mantener, Subir) y se compara con las anteriores, no con un ideal.
7. **Animación con propósito.** Se anima para explicar de dónde viene algo y adónde va, nunca
   para decorar: muelles que se pueden interrumpir, 200–350 ms, nada espera a una animación,
   háptica ligera al confirmar y nunca al navegar, y con «Reducir movimiento» todo pasa a
   fundido o a nada. Las pestañas no se deslizan.

### Tipografía
- **Host Grotesk para todo** (Marca → Letra), cifras incluidas, siempre `tabular-nums`. La
  cifra se distingue de su palabra por tamaño y tinta, no por otra letra.
- Escala: título de pantalla 34 px / 700, tracking −0.02em; la cifra de la pantalla,
  54 px (44 si comparte la parte de arriba con otro bloque); nombre de fila 17 / 600;
  segunda línea 14 / 400; cabecera de grupo 13 / 500 en mayúsculas, tracking 0.02em, en
  `--muted`; nombre de pestaña 12,8 / 600 (no los 10 pt de iOS: es texto que se lee). El día de Comida añade
  tres: 20 para lo que toca, 16 / 600 para lo que se toca y 15 para las kcal y su segunda línea.

### Color
| Token | Claro | Oscuro | Uso |
|---|---|---|---|
| `--bg` | `#F8F6F3` | `#2A1F18` | fondo |
| `--surface` | `#FFFFFF` | `#35271E` | grupos y hojas |
| `--text` | `#211D19` | `#F8F0E8` | tinta y cifras |
| `--muted` | `#6D665F` | `#C6B6A7` | cabeceras y segundas líneas; y las kcal de cada comida, que acompañan a la del día |
| `--border` | `#E6E1DB` | `#534033` | la raya entre filas |
| `--gris` | `#EEEAE5` | `#46352A` | botones y huecos sin acento |
| `--accion` / `--on-accion` | `#FF8D28` / `#211D19` | `#FF9230` / `#211D19` | la acción principal, sólo de relleno |
| `--accent` / `--on-accent` | `#211D19` / `#F8F6F3` | `#F8F0E8` / `#211D19` | lo demás que se toca, y lo elegido |
| `--pr` | `#211D19` | `#F8F0E8` | récord: se dice con la palabra |
| `--danger` | `#B3122A` | `#FF8095` | error y borrar |

Toda la letra pasa AA sobre `--bg`, `--surface` y `--gris` en los dos temas (peor caso: `--muted` de
día sobre `--gris`, 4,72). `src/marca.test.js` y `browser/marca.browser-test.jsx` lo miden.

- **El naranja es lo que se toca para hacer lo previsto**, no un adorno. La pestaña activa lleva la
  tinta al 12 %.
- **Iconos con color por familia**: tercera excepción deliberada a «un acento», tras los
  músculos (la de comidas sigue retirada). Círculo de 40 px con el fondo de la familia y el
  dibujo en trazo de 1,8 px del tono hondo:

  | Familia | Claro: fondo / trazo | Oscuro: fondo / trazo |
  |---|---|---|
  | Pan y cereales | `#FFF0D2` / `#8F5B00` | ámbar al 18 % / `#FFC66B` |
  | Grasas y aceites | `#EFF3CF` / `#5E6B00` | lima al 18 % / `#C9D66A` |
  | Bebidas | `#DAF2F1` / `#00706F` | turquesa al 18 % / `#5ED6D3` |
  | Proteína | `#FBE3E0` / `#A8231B` | coral al 18 % / `#FF8A80` |
  | Verdura y fruta | `#E0F1E1` / `#2A7330` | verde al 18 % / `#7FD487` |
  | Sin familia | `#EEEEF0` / `#636366` | `#2C2C2E` / `#AEAEB2` |

  El tono es marca, nunca dato: no cambia con la cantidad ni por pasarse, no tiñe texto, y
  lo que dice el icono lo dice también el nombre. Qué familia lleva cada alimento: ver
  «Comida» abajo.

### Superficies
- **Listas agrupadas de iOS**, en lugar de la regla 1 de Marcador («Sin tarjetas») y de sus
  bandas a sangre. Cada grupo en `--surface`, radio 16 px, 16 px de margen a los lados.
  Filas de 64 px como mínimo, con relleno de 10 / 16 px. La raya de 1 px entre filas
  empieza donde empieza el texto (68 px con icono, 16 sin él).
- La cabecera del grupo va fuera de la tarjeta, con 36 px de sangría, 20 px encima y 6
  debajo; a la derecha, su cifra en Mono.
- Lo que no es una lista (la cifra de la pantalla, las macros) va sobre `--bg`, sin tarjeta.

### Barra de pestañas
- **Flotante**: 16 px a cada lado, 26 px sobre el borde (más el área segura), 64 px de
  alto, en píldora; fondo translúcido (blanco al 78 % en claro, `#252528` al 82 % en
  oscuro) con desenfoque de 20 px y sombra suave.
- **Resumen · Entreno · Comida · Tú**, **todas con icono de 22 px y su nombre debajo**; la
  activa, con el tinte del acento en píldora; las demás en `#3C3C43` / `#AEAEB2`. Sustituye
  a la píldora maciza en la que sólo la activa tenía nombre.
- Al cambiar de pestaña no hay animación lateral (rediseño §2b).

### Comida: el día (#524; en línea, desde 2027-01-01)
Una línea por comida. **Lo apuntado es un dato; lo que falta, un botón, en el mismo sitio.** Sin tarjeta,
sin títulos y sin marcas de hecho: la jerarquía va con peso y gris, y la superficie blanca sólo existe
mientras algo está abierto. Manda el vídeo aprobado (pieza `chef-semana`). Código: `Comida.jsx`,
`ComidaNueva.jsx`, `comidaGuardada.js`, `movimientoComidas.js`, `usePulsacion.js` y `Menu.jsx` (los
dos, también de Entreno); estilos `.comida-*`.

- **Arriba, sobre el fondo.** Márgenes de 20. La fecha a 17 / 600 (`Domingo 3`) con «⌄», y a la derecha
  `Plan semanal` en 16 / 600 `--accent-ink`; con una semana pasada a la vista, `Ir a hoy`, o `Esta
  semana` si ya miras hoy. Debajo la cifra a 54 / 700 y su palabra a 20 / 600: «1898 kcal quedan», «39
  kcal por encima» o, otro día, «kcal por debajo»; sin objetivo, «331 kcal hoy» / «kcal ese día».
  Tras la proteína, la raya de 6 px: lo comido en `--text` sobre `--pista`; pasarse no la tiñe. Tocar
  la cifra abre «Tu día en cifras». Si cambia estando delante, rueda hasta la nueva; de «quedan» a «por
  encima» sale puesta. Con la letra grande, la palabra baja de línea.
- **La proteína, en la segunda línea** (17 / 400): `y 66 g de proteína`, `Quedan 66 g de proteína` si
  las kcal ya se han pasado, `21 g de proteína por encima`. Es la única cifra que acompaña a la de la
  pantalla. Sin objetivo no hay línea; con algo sin medir, «—».
- **La fase no sale aquí**: está en Resumen y en Tú.
- **La semana, al tocar la fecha.** Cerrada de entrada. Siete columnas de 26 × 36 px, cada día contra **su propio** objetivo (el que
  regía ese día, sin congelar). Lo comido en `--barra`; el día mirado, en `--text`, con su inicial a 600;
  tope visual en 120 %. Debajo, sólo la inicial: la fecha la dice el título. Sin juicio: ni rojo ni verde.
  A su izquierda, una flecha de 44 px a la semana anterior; también se desliza. La que hay se queda
  hasta que llega la otra.
- **Una comida, apuntada.** 52 px. El icono de su momento (24 px, trazo 1,7, `--muted`): sol que sale,
  sol, taza, luna. Luego **qué llevaba**, a 17 / 400 en tinta: los nombres, de más a menos kcal, sin
  repetir y **sin cortar nunca**, con «›» pegado a la última palabra. A la derecha, sus kcal a 15 / 400
  en `--muted`; «—» si algo no se midió, del mismo gris. Un plato es su nombre, no sus ingredientes.
  Con algo sin medir empieza por qué es, a 600: `Judía verde sin medir.` Entre líneas, una raya desde
  el texto. El nombre de la comida lo dice el icono, y en letras para el lector de pantalla y al
  abrirla. En el orden en que se comen; lo sin asignar, al final.
- **Una comida, abierta** (#562, `YaApuntado.jsx`). La misma tarjeta que la que toca: `--surface`, radio
  36, borde `--border`, a 16 del borde, y `Añadir algo más` se retira. Con un solo plato, su nombre a 20 /
  700 con `⌄`, debajo `Cena · 640 kcal` y a la derecha `1 plato ⌃⌄`; si no, `Cena` y sus kcal. Cada
  alimento, 48 px: nombre a 17 / 600 con `›` y su cantidad con `⌃⌄`, sin iconos de color. Un plato entre
  otras cosas lleva su nombre y su `1 plato ⌃⌄`, y debajo lo suyo, sangrado 16 y a 400.
  - **Cuánto.** La rueda vertical, en la unidad en que se apuntó: gramos, o cucharadas de media en media.
    Los platos, de media en media, y todo lo que llevan con ellos. Las kcal cambian al momento. `≈` se
    conserva hasta que pones tú la cantidad.
  - **Qué.** Tocar un nombre abre debajo `Mover` y `Quitar` y, sangrados 16, cuatro alimentos tuyos con su
    cantidad de siempre y `Busca en tus alimentos`, como en la que toca; el elegido entra en el mismo plato.
    Sólo cuando toca, también `Hueso que ha sobrado` y las cifras sin revisar (`Cifras sin revisar` bajo el
    nombre). `Añadir ingrediente` y `Cambiar plato`, igual que en la que toca; sin un plato que lo lleve todo,
    `Añadir alimento`, que entra suelto. Un plato entre otras cosas se cambia o se quita tocando su nombre.
    El nombre del plato va con lo que lleva. Mientras se elige no están ni estos dos ni el pie.
  - **Al pie**, tras una raya: `Mover`, `Repetir hoy` (sólo otro día) y `Borrar cena` en `--danger`, sólo
    letra. `Mover` se vuelve ahí mismo `Desayuno · Comida · Snack · Cena`, con la actual en `--surface`;
    tocar otra la lleva y cierra. Un plato movido entero sigue siendo un plato.
  - **Cerrar guarda**, y también irse a otro día, a otra pestaña o de la app. No hay «Guardar».
- **La línea dice qué se deshace**, a 600, con `Deshacer` en vez de las kcal: `Patata: 200 → 80 g`,
  `Patata → Arroz`, `Añadido: Queso`,
  `Quitado: Yogur`, `Movida a la comida`, `Yogur: cena → snack`, `Cena borrada`. Con varias cosas, `Cena
  cambiada`, y las devuelve todas. 5 s, 7 si es borrada; luego vuelven nombre y kcal, o la línea se va.
- **Mantener pulsada una comida** la levanta y saca `Repetir hoy` (sólo otro día) y `Borrar`, como en
  Entreno. Es el atajo: los dos están a la vista al abrirla. `Repetir hoy` la apunta hoy con sus
  platos, medidas, «≈» y hueso, y te deja donde estabas: `Cena repetida hoy`.
- **Borrar no pregunta**, y se deshace durante 7 s en su misma línea. «Deshacer» lo devuelve como estaba
  y la pantalla va hasta ello. Quitar lo último que queda es borrar la comida.
- **La que toca**, por la hora: una línea más, separada por aire, en negrita (20 / 700) y con su icono
  en tinta. Debajo, a 15 `--muted`, `Cena · 640 kcal`; a la derecha, `Apuntar` en una cápsula `--gris`
  de 36 px (se tocan 44). Es **el plato del plan** para esa comida, con los gramos del plan; sin plato,
  lo de siempre (`Cena · lo de siempre`): lo que está en esa comida al menos el 40 % de los días que se
  apunta, y al menos 3, sin lo ya apuntado hoy. Sin ninguno de los dos no sale nada. Un hueco del plan
  sin plato, en uno de tus sitios o ya confirmado no se ofrece. Tocar la de siempre enseña lo que lleva.
- **La que toca, abierta** (#559, `PorApuntar.jsx`). La del plan se abre para cambiarla antes de
  apuntarla; cambia **sólo lo de hoy**, nunca la receta ni el plan. Tarjeta `--surface` de radio 36 con
  borde `--border`, a 16 del borde; `Añadir algo más` se retira mientras tanto. Las kcal y el nombre
  van con cada cambio (`Contramuslo, arroz y judía verde`); con algo sin medir, `—`. Cerrarla conserva
  lo cambiado (`Cena · ½ plato · 320 kcal`) y es lo que apunta `Apuntar`.
  - **Cuánto.** Cada cantidad lleva `⌃⌄` en `--accent-ink` y se vuelve la rueda vertical («La rueda»).
    `1 plato` cambia a `½ plato`, y vuelve, en un toque.
  - **Qué.** Se elige **dentro de la tarjeta**, sin velo ni panel encima. Tocar un nombre (`›` pasa a
    `⌄`) abre debajo de su fila, sangrados 16, cuatro alimentos tuyos, lo más repetido primero, cada uno
    con su cantidad de siempre, y `Busca en tus alimentos`; `Quitar` ocupa el sitio de la cifra y los
    demás ingredientes siguen a la vista. `Añadir ingrediente` hace lo mismo bajo la última fila
    (`Añadir a la cena`). Con `Cambiar plato`, los platos ocupan el sitio de los ingredientes (`Otra
    cena`, `Busca en tus platos`). Estos dos llevan `Cancelar` a la derecha del título; el ingrediente se
    cierra tocando su nombre. Nunca sale el catálogo. Sin resultados, `Ningún alimento tuyo se llama así.`
  - **Una decisión cada vez.** Mientras se elige no están `Apuntar`, `Añadir ingrediente` ni `Cambiar
    plato`; vuelven al terminar. La tarjeta crece y encoge con muelle, nunca de golpe. Buscando, la
    lista conserva su alto y se desplaza por dentro.
  - `Apuntar` a lo ancho, 48 px en `--accent`; sin ningún ingrediente, apagado.
  - La edición de ingredientes (`Ingredientes.jsx`, `platoAjustado.js`) no sabe de Comida: se
    reutiliza donde haga falta.
- **«Apuntar» se vuelve «Deshacer» en su sitio**, 5 s, y luego sus kcal. La línea encoge de 20 a 17 en
  400 ms. El aviso oscuro de abajo queda para lo repetido, lo de otro día y lo que no se ha podido hacer. Tras
  «Apuntar», el botón descansa 600 ms. En un día pasado no hay propuesta.
- **Al día.** Volver a la app trae lo nuevo sin tocar nada y sin cerrar lo abierto; si ha empezado
  otro día y mirabas hoy, pasa al nuevo.
- **La casilla, `Añadir algo más`**, fija sobre la barra de pestañas y una sola en la pantalla: 56 px,
  `--gris`, sin borde ni sombra, 17 / 500. Crece hasta ser el panel de añadir; el micro, en
  `--accent-ink` y sin relleno, dicta. Otro día dice para cuál: `Añadir algo más para el domingo 20`,
  y va a la primera comida sin apuntar. Sin voz en el servidor no hay micro. Sin conexión se apaga,
  dice `Apuntar necesita conexión` y pone `Recetas` en el sitio del micro.
- **El panel de añadir** (#560, #561, `PanelAnadir.jsx`). La casilla crecida en 380 ms: `--surface`, radio
  36, a 8 de los lados, encima de la barra de pestañas y con velo. El buscador se queda donde estaba la
  casilla. Una sola lista de alimentos y platos, de **cuatro filas** de 52 px; las demás ruedan dentro y
  la última se desvanece por el pie.
  - **`Lo de siempre`.** Tus favoritos (`★`) y luego lo que más repites. Cada fila: el nombre a 17 / 600 con
    `›`, su cantidad de siempre (`1 ración` en un plato) y `+`, de 36 px en `--gris` (se tocan 52), que
    apunta y cierra; «Deshacer» sale en la línea de su comida. El nombre abre su ficha o su receta.
  - **Buscar.** Abrir no saca el teclado. Escribiendo, el panel baja hasta el teclado y filtra **sólo lo
    tuyo**, letra a letra y por principio de palabra: `En tus alimentos`, con lo escrito a 700 y el resto a
    400. Si no está, `No lo has comido antes.` El catálogo no sale hasta que se pide, con `Buscar «kiwi» en
    todos los alimentos`: entonces `En todos los alimentos`, con la marca debajo, 100 g y, al final, `Crear
    «kiwi»`. `×` borra y vuelve a lo de siempre. Con dos palabras o más, `Apuntar lo que has escrito`.
  - **El micro y la cámara** van dentro del buscador; escribiendo, su sitio es de `×`.
  - **A qué comida, sin preguntarlo.** Un alimento suelto, a la de la hora (a las 18, snack); un plato, a la
    que toca. Se cambia luego, tocando lo apuntado.
  - Dos que se llaman igual llevan debajo su marca y, si es la misma, sus kcal. Lo que lleva hueso y nunca
    has apuntado abre su ficha con el `+`. Vacío: `Aquí saldrá lo que más comes.` Se cierra tocando fuera.
- **La ficha de un alimento** (#560, `FichaAlimento.jsx`). No es otra pantalla: el panel crece en 380 ms, el nombre
  sube de su fila al título y el buscador se vuelve `Añadir 150 g`. De arriba abajo: el nombre a 20 / 700, hasta
  donde haga falta, y `×`; `Corregir`, en gris y sólo si es tuyo, y `☆ Favorito`; la rueda vertical en grande, con la
  unidad al lado en `--accent-ink` y `⌄`: tocarla abre las demás (`Gramos`, `rebanada · 30 g`, `cda ≈ 15 g`); `248 kcal · 47 g de proteína`, con los gramos delante si no va en gramos; las
  cuatro comidas, a la vista; y el botón. Llega con lo que sueles tomar. Con hueso, `Pesado con hueso` entre las
  kcal y las comidas. `×`, atrás y tocar fuera vuelven a la lista. Tres toques, y uno más por cada cambio.
- **Favoritos** (#561, `Favorito.jsx`). Alimentos y platos, guardados aparte y por usuario. `☆ Favorito` a la
  derecha de la línea de las kcal, en la hoja del alimento y en la receta: 44 px, 15 / 600 en
  `--accent-ink`; puesta, `★`. Otro toque la quita. Sin aviso; si falla, vuelve atrás y dice `No se ha podido
  guardar.`; sin conexión, apagada. En las listas la `★` sólo informa, a la derecha del nombre, y el orden es
  el mismo en todas: favoritos, lo que más repites y, a igualdad, el de antes. Sin favoritos no se dice nada.
- **Nombre corto.** El alias más corto que no comparte otro alimento; si no hay, el nombre
  hasta la primera coma. En español de aquí («Plátano», no «Guineo») y con las tildes del alimento.
  Tus alimentos conservan su nombre.
- **Familias.** Pan: cereales, tubérculos, bollería, galletas, cereales de desayuno.
  Proteína: carnes, huevos, pescados, legumbres, yogures y quesos. Grasa: aceites, frutos
  secos, natas, aceitunas. Bebida: aguas, bebidas, leches, bebidas deportivas. Verdura:
  verduras y frutas. El resto (platos compuestos, dulces, helados, condimentos,
  infantil), gris. Un alimento sin grupo (tuyo, OFF) **hereda por nombre** la familia de la
  clave del catálogo más larga contenida en él; un empate entre familias, gris. Se calcula
  al leer, no se guarda.
- **Movimiento.** Al abrir, la tarjeta crece, descubre sus alimentos y aparta a las demás, sin pisarlas; una comida nueva
  entra desde abajo. Muelle en calma (`muelles.js`); con «reducir movimiento», nada se desplaza.
- **Detrás de las comidas**, nada: lo del plan que no se apuntó ayer no se pide hoy. La nota
  de lo sin medir («— no es cero…») vive en «Tu día en cifras»; tocar la nota deja las
  comidas abiertas y sólo con lo incompleto.
- **Vacío:** `Nada apuntado`. **Mientras carga**, el título desde el primer instante y el esqueleto con
  las medidas de lo que viene (visible a los 250 ms). **Después se abre
  con lo último guardado** (14 días en el móvil) y se pone al día encima. **Sin conexión:** la
  línea `Sin conexión`. **Si falla el servidor:** `No se ha podido actualizar` y `Reintentar`. Sin
  nada guardado, «No se ha podido cargar el día.» y «Reintentar»; nunca las cifras de otro día.

**Toques** (#560, #561): apuntar algo de siempre, 2, como antes, y ahora también con un plato; algo tuyo que no
está entre los primeros, 3 y escribir, igual; algo nuevo, 3 → 4, sólo la primera vez (se pide buscar en todos); un
favorito, marcarlo 1 con la hoja abierta. Elegir otra comida antes de apuntar, 1 → 3 (se cambia después).
**Toques** (#562), contando abrir: otra cantidad, 4 → 2 y girar; la de un ingrediente de un plato, 5 → 2 y
girar; las raciones, 4 → 2 y girar; mover la comida entera, 4 por alimento → 3; mover un alimento, 4;
quitarlo, 3; borrar la comida, 2; otro alimento, uno más u otro plato, 3 (antes, quitarlo y volver a
apuntar). Cerrar, 1 más, y no hace falta para que se guarde.
**Toques** (#559): apuntar sin cambiar nada, 1, como antes. Medio plato, 3; otra cantidad, 3 y girar;
otro ingrediente u otro plato, 4, contando siempre abrir y `Apuntar`.
**Toques** (2027-01-01): apuntar lo que toca, 1 (con el plan, antes 2 o más); deshacerlo, 1. Suben uno,
por dejar la pantalla como el vídeo: ver otro día, 1 → 2, y abrir Recetas, 1 → 2.
**Toques** (#528): ver cómo voy al volver del chat, 2 → 0; qué comí en todo el día, 4 → 0; qué lleva
un plato, 2 → 1; borrar un alimento, 4 → 3; borrar una comida entera, 2; repetir la de otro día, 3; un
día de hace más de una semana, 2, y volver, 1. Sube uno, aprobado: repetir justo la de ayer que toca,
1 → 3.

### Plan semanal (desde 2027-01-01)
**Los días arriba y, debajo, las cuatro comidas del elegido.** La app propone algo que cuadra; cambiarlo
cuesta dos toques y pasa en su sitio. Mandan los vídeos aprobados (piezas `plan-semana` y
`plan-una-semana`). Código:
`PlanPantalla.jsx`, `SemanaSimple.jsx` y `PlanDia.jsx`; estilos `.plan-*`.

- **Una semana cada vez (2027-01-02).** `Esta semana | La que viene`, un segmentado de verdad (`.seg`, a 15 / 600): la marca
  en `--text` se desliza y las dos semanas con ella, 320 ms; con «reducir movimiento», cambio seco. La página
  acaba con su semana: ni la otra debajo, ni su título repetido, ni el rango de fechas. **Sólo comida**: las
  series que faltan de cada músculo no van aquí.
- **Sin plan**, en cualquiera de las dos: `Aún no hay plan` a 34 / 700, `2569 kcal al día` y `Generar la semana`
  donde estaría «Enviar a Taski»; un solo botón principal. Mientras, `Generando…` y los pasos. Debajo,
  `¿Tienes una pauta del nutricionista?`, que con plan sólo sigue en «La que viene».
- **Arriba.** `Plan semanal` a 17 / 600, centrado en la línea de «‹ Comida». Siete días de 44 px, la inicial
  a 14 `--muted` y el número a 17 / 600; el elegido, en círculo `--text`. Abre en hoy.
- **El día.** Su nombre a 34 / 700 (`Hoy` si lo es) y sus kcal a 15: `2330 de 2350 kcal`. Si se aparta más de
  un 2 %, lo dice a 600, sin color ni juicio: `60 por encima`. Con algo sin medir, «—» y no compara.
- **Una comida.** El icono de su momento, el plato a 17 / 600 con «›» y, a 15 `--muted`, `Comida · 760 kcal`.
  Tocar el nombre enseña lo que lleva. A la derecha, `Cambiar`, en la cápsula de «Apuntar»: 36 px a la
  vista y 44 al dedo. Lo ya dicho o pasado no lo lleva, y dice `Comido`, `Saltado`…
- **Lo que lleva (#563).** Las líneas de «Abrir la que toca», con el nombre a 400: la cifra (⌃⌄) abre la rueda y
  cambia cuánto; el nombre (›) cambia qué, entre los tuyos, o lo quita, salvo si es el único; y `Añadir
  ingrediente`. Lo cambiado, a 700. Las kcal de la comida y del día van al momento. **Se guarda solo**, sin
  botón, y cambia esa comida, no la receta ni el resto del día: la compra y «Apuntar» la leen ya cambiada.
  `Cambiar` el plato olvida lo cambiado. Si falla, `No se ha podido guardar.` y `Reintentar`. Lo dicho o pasado
  sólo se lee.
- **Cambiar.** La línea pasa a tarjeta `--surface` de radio 28 con cuatro platos tuyos, un buscador si hay más
  y `Algo nuevo o comer fuera`, que abre la hoja de siempre. El botón dice `Cerrar`. Elegir uno lo pone, sin
  confirmar: su nombre sube al sitio del otro, y entra con los gramos ajustados a la parte del día que
  llenaba el de antes.
- **Rebote** (`REBOTE`, `muelles.js`): al abrirse, la tarjeta se pasa un 7 % de su alto y vuelve, y lo de debajo la sigue.
  Al cerrarse no rebota: encoger de más cortaba su texto.
  Con «reducir movimiento», no.
- **La compra.** `Enviar 36 cosas a Taski` a todo lo ancho, sin lo que marcaste que tienes en casa. Enviada,
  `✓ Compra en Taski` y `Enviar otra vez`. `Ver la lista`, debajo; es
  quien dice de qué tienda es cada cosa.

### Entreno (#526, desde 2026-12-25)
Tus entrenos a la vista y apuntar siempre a mano. Sustituye a la de E4.4 (Seguir/Empezar arriba,
por músculo, récords y la lista debajo). Código: `Entreno.jsx`, `useEntrenos.js`, `daysHistory.js` (lo
que dice cada fila), `entrenosGuardados.js`, `pasoEntreno.js`, `Menu.jsx`; estilos `.entreno-*` y
`.menu`. La pantalla de apuntar es otra: **Entrenando**, abajo.

- **Arriba, sobre el fondo.** `Entreno` y, a la derecha, `Ejercicios` (evolución, marcas, renombrar). Debajo,
  un solo botón con tres cifras a 24: `Pull, hace` / `11 días`, `Push, hace`, `Pierna, hace`; `hoy`,
  `ayer` o `—` si no consta. Abre «Por músculo». Un entreno cuenta para **los músculos que le dan
  nombre**, no para la serie suelta del final: Pull es espalda y bíceps; Push, pecho, hombro y
  tríceps; Pierna, cuádriceps, femoral, glúteo y gemelo. **Lo que el chat guardó en resumen no lleva
  músculos y no cuenta**: no se adivinan de su texto. Es un hecho, no un aviso: sin color ni «toca».
- **La lista.** Este mes y el anterior enteros (y el de tu último entreno, por viejo que sea):
  `Diciembre · 9 entrenos`. Lo de antes, plegado bajo `Antes`: una fila por mes y una por año.
- **Una fila**, 68 px: `MIÉ` / `23` (`HOY`); el nombre a 17; una línea a 14 con lo que hiciste,
  precedida de `Récord ·` en `--pr` si aquel día levantaste más que nunca; a la derecha, `20 series`.
  Sin series, lo que duró (`45 min`, `≈ 20–30 min`: un rango no se hace pasar por un número).
- **El nombre**: el que le pusiste o, sin él, sus dos músculos con más series; en un empate, el que
  hiciste antes. La lista de ejercicios que pone el chat («A + B») no es un nombre: ya está debajo.
- **Fijo abajo**, sobre la barra: píldora de 56 en `--accent`, `Apuntar entreno` / `Seguir` (a medias) /
  `Añadir algo más` (en `--gris`: lo de hoy ya está), y el micrófono, que abre Entrenando **ya
  escuchando**. Sin conexión, el micrófono se apaga.
- **`Apuntar otro día`**, junto al primer mes: `Ayer`, `Anteayer`, `Elegir fecha…`. Si ese día ya
  tiene entreno, se abre ése.
- **Mantener pulsada una fila** la levanta y saca `Repetir hoy` (sólo con series y si no es la de hoy;
  apunta sus series en el entreno de hoy, menos los ejercicios que ya estén) y `Borrar`, que borra
  **ese entreno**, no el día, sin preguntar y con `Deshacer` 7 s; hasta entonces no se ha borrado.
- **El paso a Entrenando.** El botón baja y es la casilla, el nombre de la fila vuela al título y la
  cabecera cambia de alto; 320 ms, y al volver, al revés y donde estabas. Con «reducir
  movimiento», fundido.
- **Sin conexión:** la línea `Sin conexión` y lo último guardado (tres meses). **Si falla:**
  `No se ha podido actualizar` sobre lo guardado, o `No se han podido cargar tus entrenos`, con
  `Reintentar`. **Vacío:** `Di lo que has hecho y queda apuntado.` y un ejemplo. **Mientras carga**,
  el esqueleto a los 250 ms.
- **Los detalles** («Por músculo», «Ejercicio») llevan «‹ Entreno» y su h1; el titular de
  la sección no se repite debajo.

**Toques**: apuntar o seguir, 1 → 1; dictar un entreno, 3 → 2; el de ayer, bajar y 4 → 2; repetir, bajar
y 2 → 2 (y queda apuntado, no sólo ofrecido); borrar, bajar y 3 → 2.

### Entrenando (#519, desde 2026-12-25)
Donde se apuntan las series. Sirve igual para **mirarla mientras entrenas** y para
**apuntarlo después**. Sustituye a la pantalla de un ejercicio a la vez (tira, fichas y
anillo de descanso). Código: `Entrenando.jsx`, `EntrenoLinea.jsx`, `Marcador.jsx`,
`HojaEntreno.jsx`, `HojaEjercicio.jsx`; estilos `.ent-*` y `.marc-*`, al final de `styles.css`.

**La lista del día**
- Cabecera gris con el nombre del entreno y una línea: fecha, series y duración. Tocarla
  abre `Este entreno`: `Fecha`, `Duración` (`Sin dato` si no se sabe), `Repetir hoy` si es
  de otro día y tiene series (#526) y `Borrar entreno`.
  `Hecho` y cerrarla de cualquier forma hacen lo mismo: guardar.
- Un ejercicio por fila: nombre (17/600), lo de hoy en grande (`4 × 10 · 55 kg`, 24/500) y
  `Última vez` debajo **sólo si es distinta**. `Récord` en `--pr`; `Nuevo` en `--muted`.
- Debajo, `Lo que más haces` (`Otros que haces` si ya hay series), con lo de la última vez.
  Tocar la fila abre el marcador; el `+` apunta **lo mismo que la última vez**, todas las
  series de una.
- Tocar una fila de hoy la abre ahí mismo: cada serie con su cifra, y dos pasos (kg y reps;
  en cardio, minutos y km) para todas o para la elegida. Debajo, su nota si la tiene y tres
  palabras: `Es otro` (mueve sólo las series de hoy), `Editar` (abre su hoja) y `Quitar`
  (o `Quitar serie 2`), que lo saca de este entreno y nada más. Cerrarla no guarda nada: ya
  está guardado.
- **Lo contado al chat en resumen** va arriba, en su propia tarjeta (#526): qué fue, cuánto
  (`45 min · 5 km`) y la nota, una cosa por línea. Se lee; no se corrige aquí.
- **Abrir la pantalla sin apuntar no crea un entreno.** Se crea con la primera serie.

**La casilla** (`Escribe o dicta`), fija abajo
- Entiende `Remo T 4x10 55`, `dominadas 15 15 12 10`, `cinta 25 min 3 km` y `45 min`. Al
  escribir se ve encima lo entendido y los ejercicios que encajan, el que más haces primero;
  el de hoy dice `Hoy …` y no lleva `+`. Si el nombre no es de nadie, `Crear «Hip thrust»`.
- **Lo que no se entiende no se apunta**: se queda en la casilla. Un nombre dudoso toma el
  que más haces, la fila dice `Escribiste «…»` y al abrirla ofrece los otros y `Es otro`.
- El micrófono está en su lado mientras no hay letra; con letra es la flecha de apuntar.
- **Lo escrito o dictado no cronometra.** Cinco ejercicios apuntados en cuatro minutos no son
  un entreno de cuatro minutos. La duración sale de las series hechas en el marcador, o de lo
  que digas, que manda.

**El marcador**, a pantalla entera
- Un ejercicio para leerlo con el móvil lejos: las cifras a 76/500 (54 si son largas) y un
  solo botón, `Apuntar serie 3`. La siguiente ya viene puesta. La pantalla no se apaga.
- Es la excepción a «una cifra grande por pantalla»: kilos y repeticiones son la misma lectura.
- **El descanso vive en su cabecera**: empieza solo al apuntar, es uno para todo el entreno,
  la cabecera se va llenando y al llegar a cero vibra y se quita. **Nunca cuenta hacia
  arriba.** `−15`, `+15` y `Saltar`; lo que ajustas se recuerda en ese ejercicio. Volver a la
  lista no lo para: sigue en su cabecera.
- **Una serie hecha se toca y se corrige ahí**: se guarda al tocar, y `Seguir con la serie 4`
  te devuelve a la siguiente con lo que tenías puesto. También `Quitar serie 2`. El descanso
  no se para.

**La hoja del ejercicio** (#520)
- Se abre tocando su nombre en el marcador, que lleva `⌄`, también descansando; y con `Editar`
  en la lista, que es el único camino del cardio. Se pone encima de lo que hubiera: el
  descanso sigue y lo puesto para la serie siguiente no se pierde.
- **Casi sin rótulos.** El nombre es el título y se toca para cambiarlo; debajo, la nota
  (`Nota` si está vacía) y las diez fichas de músculo, sin su color: aquí manda la tinta.
  Las fichas y no un desplegable, que en la APK parpadeaba (2026-09-27). Al final,
  `Borrar ejercicio`. Lo largo se lee entero: los campos crecen.
- **Cerrarla guarda**, por cualquier salida, y dice `Cambiado` con `Deshacer`.
- **Juntar.** Si otro parece el mismo, sale `Juntar con Remo en T` con sus series; al escribir,
  los que encajan. La pregunta es `Juntarlos en Remo T`, con las dos filas a la vista. Se
  queda el que más series tiene; si lo has escrito tú, el que has dicho (`Ya tienes …`). La
  nota del que se va se conserva si el otro no tenía. Cardio y fuerza no se juntan.
- **Borrar.** `¿Borrar Remo T y sus 128 series?` · `De todos tus entrenos. No se puede
  deshacer.` · `Borrar` / `Solo de este entreno` / `Cancelar`. La segunda se deshace.
- Juntar y borrar esperan al servidor, porque no tienen vuelta. Si falla: `No se ha guardado`,
  y la pregunta sigue ahí. Si falla cambiar, vuelve a estar como estaba, con `Reintentar`.
- **Sin conexión** se lee y lo dice (`Sin conexión`), pero no se cambia.
- Uno nuevo, sin series, admite músculo y nota antes de la primera, y no ofrece borrarse.

**Todo se deshace**: cada cambio dice qué ha hecho (`Entreno cambiado`, `Entreno borrado`) con
`Deshacer` al lado, sin diálogos. Menos juntar y borrar un ejercicio, que se preguntan. Sin conexión se guarda en el móvil y se envía después.

**Letra**: 34/700, 24/500, 17/600, 17/400, 14/400, 14/600 y 13/500 en mayúsculas, y la cifra
del marcador. Ninguna más; lo vigila `typeScale.test.js`.

**Color**: la cabecera en `--gris` y lo que llevas descansado en `--border`; naranja sólo `Apuntar
serie`. El récord, con su palabra.

**Movimiento** (`muelles.js`): dos muelles, uno que llega y se queda y otro con un poco de vida.
El marcador sale de la fila tocada y vuelve a ella; la serie apuntada vuela a su sitio; lo que
cambia de lugar en la lista va hasta él, y lo que se va se apaga donde estaba; las cifras suben
o bajan según crezcan. La hoja del ejercicio crece o encoge al pasar a una pregunta; la ficha
elegida se rellena en su sitio y nada más se mueve. **Al juntar**, la fila que se va se mete en
la que se queda y las series suben hasta la suma: ver **Motion**. Todo se puede interrumpir. Con
«reducir movimiento», fundido o nada.

**Toques**: igual que la última vez, 4 series: 5 → 1. En directo, 4 series: 5 → 5. Un entreno
entero dictado: no se podía → 2. Editar un ejercicio, abrirlo: salir a otra pantalla → 1;
cambiarle el músculo, juntarlo con su repetido o borrarlo: 3. La nota desde la lista: 2 → 3
(desde el marcador, 2; antes no se podía).

### El aviso con «Deshacer» (8A, desde 2026-12-12)
`frontend/src/AvisoDeshacer.jsx`, estilos `.aviso-deshacer`. Tinta de día y `--elegida` de noche,
radio 14, 16 px a los lados, justo encima de la casilla de Comida; el texto en claro y «Deshacer» igual,
a 600. Se va a los 5 s. La hoja de editar una toma, con la que nació, se retiró en #562.

### Recetas (#530, desde 2026-12-26)
Encontrar una tuya, cocinar con ella y apuntarla. Nacen en el chat («guárdala»); aquí se leen. Código:
`Recetas.jsx`, estilos `.recetas-*` y `.receta-*`. Una sola palabra en pantalla: **receta**, nunca «plato».
- **Se abre** desde Tú, en `Tu comida`, para consultar: sin «+» ni `Apuntar`. Apuntarlas es del panel de añadir,
  donde salen como platos. Sin conexión, también en la casilla de Comida. No es una pestaña.
- **La lista** tapa Comida y deja la barra de pestañas. `‹ Hoy` (o el día que mirabas), título 34 y
  **una sola lista**, sin etiquetas ni filtros por comida (lo pidió el usuario): favoritos, lo que más
  repites y la última guardada o apuntada. Fila de 68 px como poco: el nombre a 17 / 600, y debajo, en 14, `529 kcal · ` y lo
  que lleva, cortado con «…». «+» la apunta sin abrirla. El buscador va abajo, donde la casilla, y
  busca en el nombre y en los ingredientes.
- **La receta** tapa también la barra. Título 1,6rem; `−` `2 raciones` `+` cambia sólo las cantidades,
  para cocinar; `529 kcal por ración` no se mueve. Debajo, si se sabe, cómo se cocina: las mismas
  etiquetas que en la tarjeta del chat (`Air fryer 180 °C · 12 min`), aquí a 14. `Ingredientes` (cantidad a la derecha, «≈» si es
  estimada), `Pasos` numerados, y el enlace: `Ver el vídeo` o `Ver la receta original`, con su sitio.
- **Cocinando** (desde 2026-12-29). Con la receta abierta la pantalla no se apaga. Tocar un paso lo
  deja en tinta, con su número relleno en `--accent` y una luz de `--accent` al 14 %; los demás pasan
  a `--muted`. Tocar otro lleva la luz hasta él; tocarlo otra vez la quita. Hasta el primer toque,
  todos iguales. Sólo cambia al tocar, nunca al desplazarse. Cerrar la receta la olvida.
- **`Apuntar 1 ración en Cena`**, fijo abajo: tu ración, cocines para cuantos cocines, en la comida que
  toca. En otro día dice cuál: `Apuntar 1 ración en Cena, ayer`. Vuelve al día con `Apuntado: Pizza
  casera` y «Deshacer».
- **Lo que Fitit no reconoce** se ve con su cantidad, deja las kcal en «—», y la receta lo dice:
  `Fitit no conoce Yuzu y no puede sumar las kcal. Pídele al chat que lo arregle.`
- **Sin conexión** se leen las últimas que cargaron; apuntar se apaga y dice por qué.
- **Vacía:** `Aún no tienes recetas.` y `Piénsala en el chat y, cuando te guste, dile «guárdala».`
- Toques: abrir una desde Tú, 3; apuntarla desde el panel de añadir, 2; leerla antes de apuntarla, 3.

### Las tarjetas del chat (desde 2026-12-31)
Lo apuntado y la receta guardada, dentro de Claude o ChatGPT (`backend/app/mcp_card.html`).
- **Sin caja.** Van sobre el fondo del chat, con 20 px a los lados para alinearse con su texto. Es la
  excepción a las listas agrupadas: ahí otra superficie es una tarjeta dentro de otra.
- Nombre a 22 / 700; en la receta, `529` a 34 / 700 con `kcal por ración` a 15. Filas de 48 px con raya
  de 1 px. `−` y `+` sin relleno, en `--accent`, con 44 px de zona de toque y las cantidades en columna.
- **Cómo se cocina**, bajo la cifra: una etiqueta por aparato (radio 14, `--accent` al 10 %; de noche,
  la tinta al 13 %), con el aparato en 700 y al lado su temperatura y tiempo. Sin iconos.
- **Los pasos**, plegados al final tras `Ver los 7 pasos`, en `--accent`; abiertos, numerados a 16.
- **La miniatura del vídeo**, 64 × 114 y radio 12, a la derecha del nombre: abre el vídeo. Sólo en las
  recetas de YouTube; nunca una foto genérica.
- **La receta sin guardar** es la misma y acaba en su única acción, `Guardar receta`: píldora de 48 px a
  todo el ancho, en naranja, como `Apuntar 1 ración` en la app. Guardada, el botón desaparece.
- La letra es la del sistema: el marco no deja cargar otra.

### Resumen y la fase (E4.5, desde 2026-12-12)
Elegido por el usuario entre tres opciones de cada pieza (canvas «Sistema de diseño
Fitit», tableros `ResumenPuertasB`, `ResumenConocerteB`, `TuFaseC`).

- **Las fases se llaman Bajar, Mantener y Volumen** en toda la app (Comida, Resumen, Tú y
  la hoja del objetivo). «Subir» y «Ganar» se retiran: un concepto, un nombre.
- **Resumen, desde 2026-12-26 (#532).** Elegido «A · La cifra» entre tres. Sustituye a las
  puertas (17B) y a «Conocerte» (18B). Contesta cómo voy sin leer una tabla, y no repite lo
  que ya dicen Comida («quedan hoy») y Entreno (la semana). **Cabe sin bajar en 390 × 844.**
  - **El peso manda, y es tu media**, nunca una pesada: `98,9` a 54 / 600 y `kg` a 22;
    `1,9 kg menos que el 2 de octubre` (`más`, `Igual que`) a 17; y en `--muted`, `Media de 3
    pesadas · la última, 97,8 el 22 dic`. Se compara con la media que traías al empezar la
    fase o, si no era reciente, con la primera de dentro. Tocarlo abre Cuerpo.
  - **Sin inventar.** Una pesada sola: `—`, `Con otra pesada tendrás tu media`. Ninguna: `Aún
    no te has pesado`. El primer día de una fase: `Con esto empiezas la fase`.
  - **El dibujo.** Un círculo en contorno por pesada; la línea en tinta es la media y **se
    corta** tras más de 30 días sin pesarse, con `sin pesadas` en el hueco. El tiempo va a
    escala. Con una sola pesada no hay dibujo.
  - **El dedo por la curva** (desde 2026-12-29, `useDedo.js`). De lado, la cifra es la media de ese
    día: `Tu media el 2 de octubre` y `Ese día pesaste 100,6`; sin media, `—` y `Sin media el…`. Una
    raya en el día y lo posterior al 25 %; nada se mueve de sitio. Al soltar vuelve la de hoy.
    Tocar sigue abriendo Cuerpo. **Igual en la gráfica de un ejercicio**: la serie de esa sesión y
    `El 20 oct`, o `Récord del…` si lo fue. Sin vibración: leer no es confirmar.
  - **`Últimas 4 semanas`**, siempre hasta ayer: Comida (`12 días enteros` · `2567 kcal al
    día`), Entreno (`Antes, 11` · `10 entrenos`) y Pasos (`Antes, 6.690` · `7.089 al día`),
    con una barra por semana en `--muted`. Fase más corta: `Desde el 14 de diciembre`, sin
    «Antes» (sólo se compara con cuatro semanas de la misma fase). El primer día: `Desde hoy`,
    `Cuenta desde mañana`. Cada fila lleva a lo suyo. Sin selector de periodo.
  - **Un día entero** tiene tres comidas o más —o todo su plan dicho— y todo medido
    (`dias_enteros`, la regla del gasto medido). Los demás no entran en ninguna media.
  - **Un entreno** cuenta con series o con lo contado al chat sin ellas.
  - **`Fases anteriores`**, si hay: `Mantener · feb – jul` y lo que cambió la media; tocarla
    abre sus cifras en su sitio.
  - **Sin conexión**, lo último guardado y `Sin conexión` junto al título. Si falla el
    servidor, `No se ha podido actualizar` y `Reintentar`.
  - Toques: ver la tendencia, 0 (antes 1); ver comida, entreno y pasos de 4 semanas, 0 (antes
    no se podía).
- **Cuerpo pierde «Días cuidados»** (2026-12-26): se parecía a una nota. Sus pasos son los de
  los siete días cerrados: hoy no cuenta, un día sin dato no es un cero, y cumplir la meta no
  cambia el color.
- **El menú de fase (19C).** Anclado, de iOS (250 px, radio 14, `--surface-raised`): las tres fases
  con ✓ en la actual, una separación y «Cambiar el inicio…», que abre la fila «Desde» con el
  selector de fecha (cerrarlo guarda). Elegir otra fase la empieza hoy; elegir la actual sólo cierra.
  Cambiar de fase: 2 toques. No pide confirmación: no reescribe ningún día. En Tú cuelga de la
  línea de fase; es una sola pieza (`FaseTu`) para donde haga falta.
- **La raya entre filas** va en un `::before` desde donde empieza el texto (68 px con
  icono, 16 sin él), no en una sombra interior: la sombra tapaba la raya.

### Tú (#537, desde 2026-12-26)
Elegido por el usuario: «A · El objetivo», entre tres. Sustituye a la banda amarilla y a sus filas.
Código: `Perfil.jsx`, `useTu.js`, `FaseTu.jsx`, estilos `.tu-*`.
- **Sin color.** Sobre el fondo, y en tinta lo que se toca.
- **La fase**, una línea de 17 / 600 en `--accent-ink`: `Bajar · desde el 27 de julio` (`desde hoy`,
  `Elegir fase`). Abre el menú 19C.
- **El objetivo**: la cifra a 54 / 600, `kcal al día` a 22 y `Proteína 202 g · Hidratos 280 g · Grasa
  71 g` a 17. Sin poner: `—` y `Aún sin objetivo`.
- **`Tus datos` y `Ajustes`**: filas de 52 px. Lo de pocas opciones se elige **en su fila** (44 px de
  alto sobre `--gris`, la elegida en `--elegida`); el objetivo diario, la altura y la meta de pasos, con la rueda; el año,
  con el teclado y ya seleccionado.
- **`Tu comida`** (#561): una fila, `Recetas`, con cuántas tienes.
- **`Dónde compras`** (#549, desde 2026-12-31), la primera de `Ajustes`: `Mercadona y Lidl`, `Mercadona
  y 2 más` o `Sin elegir`. Abre una hoja con las cadenas en filas de 52 px, círculo de 24 px (elegida,
  en `--accent`) y `Principal` en la primera que se eligió; debajo, `Otra tienda` para escribir
  cualquiera. Sin «Guardar»: salir guarda. Si las dice el diario, vienen marcadas y la nota es `Lo sé
  por lo que apuntas. Cámbialo si no es así.`
  **El mapa** (desde 2026-12-31). `Buscar sitios cerca`, un botón de 52 px, pide la ubicación; con el
  permiso ya dado, busca solo al abrir. La lista pasa a ser lo que hay alrededor, con su distancia a
  la derecha (`350 m`, `1,2 km`), y encima va el mapa: 300 px, de lado a lado,
  con los colores `--mapa-*` y los nombres de las calles principales y los barrios en `--mapa-rotulo`, a 11 px
  (desde 2027-01-02). Se abre en 320 ms bajo el título y la lista baja con él; las tiendas llegan de cerca a lejos,
  una cada 60 ms, y la que se marca bota una vez. Marcar una fila lleva el mapa a su tienda si está fuera; marcar en
  el mapa baja la lista a su fila. Al bajar la lista, el mapa se queda arriba, salvo en pantallas de menos de 700 px. Cada tienda es su nombre en una píldora y un punto; si dos nombres se
  tapan, el segundo se queda en su punto. Tocar en un sitio marca en los dos. Al moverlo sale `Buscar
  en esta zona`. Sin permiso: `Sin tu ubicación, acerca el mapa a tu zona o elige de la lista.` La
  distancia no se dice si la ubicación es aproximada (más de 500 m de margen) o si se busca en otra
  zona. El crédito, `© OpenMapTiles © OpenStreetMap`, siempre a la vista.
  La usan la lista de la compra (por tiendas cuando son varias, con `19 cosas` y la marca debajo) y
  la semana que viene (`Con alimentos de Mercadona y Lidl`). Toques: 3 con una tienda, 0 si ya la
  dice el diario.
- **La pregunta al empezar** (#566, desde 2027-01-02): una pantalla entera, una vez, al abrir la app, si ni
  has elegido tiendas ni las dice tu diario. `¿Dónde sueles comprar?` a 34, `Fitit usará los alimentos de esos
  sitios en tus recetas, tu semana y tu lista.` a 17 y, al pie, `Buscar sitios cerca` (60 px) y `Ahora no`. Al
  tocarlo se pide la ubicación y salen ahí mismo el mapa y la lista de `Dónde compras`; el botón pasa a `Seguir`.
  Mientras busca, cinco filas vacías. Toques: 1 para quitarla, 4 con una tienda, permiso incluido.
- **Al pie**, `De dónde salen los alimentos` (el crédito que piden las licencias) y `Salir`.
- **Sin conexión**: lo último guardado y `Sin conexión` junto al título. Lo que necesita al servidor
  se lee y pierde su chevrón; los ajustes son del móvil y siguen valiendo.
- **Sin propuestas** (2026-12-29): el objetivo lo pone el usuario y nada más lo cambia. Al ponerlo, el
  servidor reparte sus macros.
- Toques: cambiar el objetivo, 2 y girar; el sexo, 1
  (antes 2); la altura, 2 y girar (antes 2, borrar y teclear).

### La rueda (#537, desde 2026-12-26)
Girar es la forma de poner una cifra, en toda la app, y hay dos. **La de arco** (`Rueda.jsx`), en una
hoja, para un dato tuyo: el objetivo, la altura. **La vertical** (`RuedaVertical.jsx`, desde 2027-01-01),
para la cantidad de un alimento, sin salir de su línea. Ninguna otra.

**La vertical en grande**, en la ficha de un alimento, donde la cifra es lo que se viene a decir: 188 de alto, la
elegida a 40 / 700 en una banda de 200 × 56 (216 si no va en gramos), y sus vecinas a 26 y a 17.

**La vertical.** La línea crece 78 px; la cifra elegida, a 20 / 600 en una banda de 130 × 38
`--relleno-suave`, y sus vecinas encima y debajo, más pequeñas y tenues cuanto más lejos. La unidad no
gira. De 1 en 1 g hasta 50 y de 10 en 10 desde ahí, o de media en media pieza si va por piezas; una cifra que no cae en un paso se
queda entre sus vecinas, sin redondear. Vibra en cada una. Tocar la elegida la deja teclear, con lo
escrito ya seleccionado. Vacío no es 0: se queda lo que había. Con teclado, las flechas.

**La de arco**, pedida por el usuario: circular, menos de media circunferencia, y que vibre en cada punto.
- **El arco** de una rueda de radio 260 asoma por abajo, de borde a borde de la hoja; la hoja es `--bg` y
  la rueda `--surface`, que sigue por detrás del botón hasta abajo.
- **Una raya cada 2,25°**: larga (26) cada diez, media (18) y corta (11). Los números, a 14 en
  `--muted`, no giran con ella. Fuera de los extremos no hay rayas.
- **La aguja**, fija arriba, en `--accent`. La cifra a 54 / 600 debajo (46 si lleva miles) y su unidad.
- **Se gira con el pulgar**: a la izquierda sube, a la derecha baja. Vibra una vez por raya (`tap`) y
  no contra el tope. Con teclado, las flechas.
- **Un solo botón**, que dice lo que pone: `Poner 190 cm`. Cerrar sin tocarlo no cambia nada.

## Marcador (2026-10-18 – 2026-12-12)
> **Queda como historia desde 2026-12-12**, igual que Space Grotesk: lo sustituye **El
> sistema: base común** (arriba). Sigue vigente sólo lo que el sistema no dice y aquí se
> decidió: el récord en oro (`--pr`), el rojo de borrar (`--danger`), la paleta de
> músculos y «total o partes, no los dos». Bricolage, Tiza/Carbón, «sin tarjetas», las
> bandas a sangre y la barra de cinco pestañas se fueron con el diseño de antes.

Sistema del lienzo «Fitit sin tarjetas» (página *Sistema de diseño*), aprobado por el
usuario el 2026-10-18 con cuatro decisiones: **piel primero, navegación después**,
**Bricolage** para titulares, **comidas sin color**, **récord en oro**. Manda sobre lo
anterior donde choca; lo que no dice, sigue.

### Paleta
| Token | Oscuro (por defecto) | Claro | Uso |
|---|---|---|---|
| `--bg` | Carbón `#101113` | Tiza `#F5F3EE` | fondo |
| `--surface` | Grafito `#1C1D20` | Papel `#FFFFFF` | hojas, barra |
| `--surface-raised` | `#26272B` | `#FFFFFF` | botón secundario, relieve |
| `--text` | Hueso `#F3F0E8` | Carbón `#101113` | tinta y cifras |
| `--muted` | Ceniza `#9A9890` | Ceniza honda `#66645D` | sellos y etiquetas, **nunca cifras** |
| `--accent` | Mandarina `#FF6A2C` | `#E4571B` | la acción: un sitio por pantalla |
| `--accent-ink` | `#FF6A2C` | `#B83F0C` | mandarina como texto |
| `--pr` | Oro `#FFC53D` | Oro hondo `#8A5A00` | sólo récords y avisos |
| `--danger` | `#FF5A5F` | `#C62828` | borrar de verdad; texto rojo, nunca relleno |
| `--border` | `#2A2B2F` | `#E2DFD8` | la línea entre filas |

Todo texto pasa AA sobre las superficies donde cae (peor caso: `--danger` oscuro sobre
`--surface-raised`, 4,89). El coral del hidrato (`--carbs`) se queda.

### Tipografía
Tres caras, cada una un trabajo: **Bricolage Grotesque 800** para titulares (pantalla 54,
sección 28, fila 19, tracking negativo), **Geist** para el cuerpo y las etiquetas,
**Geist Mono** para toda cifra (Display 72, una por pantalla). Etiqueta mínima 12,8; el
sello en Mono 11,2 mayúsculas sigue siendo la única talla por debajo.

### Reglas
1. **Sin tarjetas.** Se separa por tamaño (un titular abre bloque), por una línea de 1 px
   entre filas, por aire (24–28 px entre bloques) y, como mucho una vez por pantalla, por
   una **banda a sangre** del color de lo que trata.
2. **Cada dato tiene su casa:** entero donde se cambia, resumido en el resto.
3. **Un concepto, un dibujo** en toda la app.
4. **Se cuenta lo que falta**, siempre igual (`−12`, «faltan 62 g de proteína»).
5. **El estado se dice una vez:** forma o color, no además una palabra. Discontinuo =
   previsto; oro = récord.
6. **La unidad, en la cabecera**, una vez por columna.
7. **Dos sellos por pantalla** como mucho.
8. **Total o partes, no los dos:** el total a la vista, el desglose al tocar.

### Formas
Píldora para todo lo que se toca (botón principal 60 px de alto, secundario 48, mínimo
44); 12 px para muestras de categoría; discontinuo para lo previsto; banda a sangre para
lo importante. El stepper es la cifra sin caja, `−` en contorno y `+` relleno.

### Migración
**Piel primero, navegación después.** Los tokens y la tipografía cambiaron de golpe en toda
la app (2026-10-18). Lo demás —quitar tarjetas, bandas, tallas nuevas— va pantalla a
pantalla con las cinco pestañas de hoy. La barra flotante Hoy / Semana / Historial /
Progreso / Tú se decide al final, con las pantallas ya hechas. Pendiente también: la paleta
de músculos pastel con su versión honda (llega con Días y Progreso), el kit de marca
(`brand/`, aún en Space Grotesk) y los colores del widget nativo (APK).

| Pantalla | Marcador |
|---|---|
| Toda la app | tokens, Bricolage, récord en oro, comidas sin color (2026-10-18) |
| Comida | «Hoy» como titular de pantalla (Bricolage 800, 54 px = `3.375rem`, nuevo paso de la escala) con la fecha en sello a su derecha; cada comida, titular de fila (Bricolage 800, 1,4rem); lo previsto, discontinuo de 1,5 px sin fondo; «Lo comí» en Hueso (`--text` de relleno, `--bg` de letra), porque el único mandarina de la pantalla es «Añadir comida». También en «Sin decir». Toques: los mismos (2026-10-19) |
| Plan | «Plan» como titular de pantalla (54 px) con la semana en sello a su derecha; «Esta semana / La que viene» en píldora sobre `--surface` con la elegida en tinta (`--text` de relleno), sin mandarina; la tira de días y cada día sin caja ni velo (hoy lo dice el sello «HOY»), el día como titular de sección (Bricolage 800, 1,6rem) con 28 px de aire debajo; «Cómo va la semana» bajo una raya con el sello en oro (`--pr`, aviso). Pendientes: la revisión semanal (tarjeta tonal) y «¿Ya compraste?». Toques: los mismos (2026-10-19). **Desde 2026-10-23** las dos semanas van seguidas y la píldora es índice (pegada arriba, en tinta la semana por la que pasas); el sello del rango pasa del titular de pantalla al de cada semana, y sin plan en ninguna, «Generar la semana» de la que viene baja a relieve para que el mandarina sea uno |
| Días | «Días» como titular de pantalla (54 px); el nombre de cada entreno, titular de fila (Bricolage 800, 1.15rem); el mes plegado, titular de sección (1.6rem, 800); la casilla de un músculo sin series, rellena de `--border` en vez de un contorno (fila, semana y tira de semana). Con ella llega la paleta de músculos pastel/honda, que cambia también los puntos de Entreno y Progreso. Pendientes: el «+» de anotar otra fecha arriba y el kcal por día del lienzo (es estructura). Toques: los mismos (2026-10-19) |
| Progreso | «Progreso» como titular de pantalla (54 px); Series / Ritmo / Evolución en píldora con la elegida en tinta; las tres vistas sin tarjeta (sobre el fondo, dos bloques seguidos separados por raya y 28 px), con la tira de cifras de Evolución sobre `--bg`; los músculos de Evolución sin punto, en contorno de 1,5 px de su color y, elegidos, en relleno pastel con tinta negra — el pastel (`--mf-*`) es el mismo en los dos temas, porque la versión honda con negro encima no pasa AA. Pendiente: la cifra Display de 72 y el periodo en píldoras del lienzo (estructura). Toques: los mismos (2026-10-19). **Desde 2026-10-23** las vistas se llaman Ejercicio · Músculos · Cuerpo, van seguidas en ese orden con su titular de sección, y la píldora es índice; la etiqueta «Ejercicio» del buscador queda para el lector de pantalla, porque el titular ya lo dice |
| Perfil | «Perfil» como titular de pantalla (54 px); el peso, la única banda a sangre (velo tonal de canto a canto, sin esquinas); las secciones sin tarjeta, abiertas por un sello (Mono 0,7rem, mayúsculas, `--muted`) y con las filas en la columna del sello; los selectores (`.unit-toggle`: Descanso, Pantalla activa, Semana de descarga, Tema — y el de Descanso del menú de Entreno) en píldora sobre `--surface` con la elegida en tinta, ya no en mandarina. Pendiente: el objetivo como banda (lienzo «Tú»), que es estructura y pide un color de banda. Toques: los mismos (2026-10-19) |
| Entreno | El ejercicio de pantalla ya no es tarjeta (sin velo ámbar ni borde) y su nombre es titular de sección (Bricolage 800, 1.6rem; el lienzo pide 52 px, pero los nombres largos no caben junto al músculo y el pliegue); los de hoy, pestañas sin caja con la de pantalla subrayada en mandarina (3 px) y las demás en Ceniza; las fichas, la cifra sin caja con `−` en contorno y `+` relleno de `--surface-raised` con la tinta de acción, ambos en píldora; las series, filas separadas por una raya en vez de bandas alternas. Pendientes (estructura): «Una rep más» como banda, el nombre a 52 px, la lista «ahora / —» de series por hacer. Toques: los mismos (2026-10-19) |
| Comida simple · Hoy (2026-10-22) | Aprobado en el lienzo «Comida simple» (fila Premium). Con plan, **lo que toca** es el protagonista sin caja: sello «Ahora · Comida» en `--accent-ink` con cuatro rayitas de lo dicho, el plato en Bricolage 800 a 1,6rem, los gramos en mono, «+ hidrato · has entrenado» en contorno `--carbs`, y «Comido» (único relleno mandarina, 60 px) + «Otra cosa» en relieve. El resto, «Tu día»: filas con un **círculo a la izquierda** (vacío = previsto, lleno con ✓ = dicho). **El discontinuo deja de significar previsto** en Hoy: se retiró del botón «Comido» de las filas y de «Sin decir». Siete puntos de días cuidados (ventana móvil, el de hoy en aro mandarina) sustituyen a la franja de la semana; con las cuatro dichas, «Día cuidado» en banda `--surface`. Sin botones flotantes en Hoy. Toques: comida prevista, 1 (igual); el FAB «Añadir» pasa a «Algo más, fuera de las comidas» al pie |
| Comida simple · Otra cosa (2026-10-22) | Añadir se titula «Cena · otra cosa» con «en vez de …» debajo. El micro y la cámara (un icono, la escalada código → etiqueta de siempre) van **dentro del buscador**; la tarjeta «Foto del envase» sólo aparece para avisar de que no se puede. Lo que sueles comer en esa comida y tus platos de esa comida son **filas**: nombre, cantidad en píldora (se toca para cambiarla) y «+» relleno de tinta, que apunta. Salen de la pantalla «Comí fuera», «Nuevo plato», «Alta a mano» (queda «Crear «…»» en los resultados) y el pie. Toques: lo de siempre en esa comida, 2 desde Hoy («Otra cosa» → «+»), igual que antes |
| Comida simple · Mientras piensa (2026-10-22) | La espera de la IA (`EsperaIA.jsx`): el paso real en `--muted` con un **barrido de luz** de `--text` (1,4 s), y debajo **huecos** del resultado sobre `--bg` al 8 % de tinta; nada si contesta en < 0,4 s, al menos 0,6 s si aparece, «Está tardando · Seguir esperando / Escribirlo yo» a los 8 s. Lo que llega entra fila a fila (90 ms). Sin arcoíris ni colores nuevos; con «reducir movimiento», sin barrido. «Apuntar lo que has escrito» es la primera fila de los resultados, en tinta invertida, cuando lo escrito tiene dos palabras o más; la revisión se titula «Revisa lo que entendí», con la frase entre comillas, «Cambiar la frase» y «Apuntar · N cosas» |
| Comida simple · Semana (2026-10-22) | «Esta semana»: el entreno arriba (igual), y la comida como **cuadrícula 7 × 4** (Desay. · Comida · Snack · Cena): casilla llena en `--text` = comido, gris (`--text` 22 % sobre `--bg`) = previsto, contorno = sin apuntar, nada = sin plan, con la leyenda debajo; la fila de hoy sobre `--surface` y la elegida con aro mandarina. Debajo, el día elegido (titular 1,6rem) con sus platos, que se tocan para cambiarlos. La compra es una **banda a sangre** en `--surface` con «N cosas · sin mandar / en Taski» y «Preparar» en mandarina. «La que viene»: «Aún no hay plan» con tu objetivo y «Generar la semana» (60 px); generando, la espera con la cuadrícula en huecos; generada, «Tu semana, lista» con comidas y platos, la cuadrícula que se llena día a día, los dos pasos y «Preparar la compra». La pauta va plegada («¿Tienes una pauta del nutricionista?»). Salen la revisión del domingo, «Cómo va la semana», «Generar otra», el ticket y «¿Ya compraste?»; las reglas salen también de Perfil |
| Comida simple · Cambiar (2026-10-22) | La hoja se titula «Cambiar la cena», con «Jueves · Cena» y «Ahora: …». «Tuyas»: tus otros platos de esa comida, en filas, de un toque. «Nuevas para ti»: «Proponme algo nuevo» trae tres con la espera de la IA («Mirando lo que sueles cenar…»), cada una con su nombre como titular de fila y «Probar» en tinta; «Otras tres» en `--accent-ink` a la derecha del sello. Al pie, «Toca uno y queda cambiado…», comer fuera y «No en las cenas» como enlace. Salen la barra de macros y los gramos de lo propuesto, «Ideas con» y «Aquí no» en cada idea |
| Comida simple · Compra (2026-10-22) | La lista se titula «Compra». Arriba, la cifra de lo que queda por comprar en mono a 54 px con «cosas que comprar», y «Marca lo que ya tienes en casa. N fuera.». Cada artículo lleva un **círculo** a la izquierda: tocado, se llena con ✓ y la fila se apaga **en su sitio** (deja de contar; se recuerda para las semanas siguientes). «Enviar a Taski» es el único mandarina, 60 px, fijo al pie; enviada, una banda a sangre en Hueso «✓ En Taski» con lo que ha pasado. Sale el «en el carro» (casilla, contador y barra) y la sección «Ya lo tengo» |
| Hoy · el marcador (2026-12-11) | Lienzo «Hoy: las macros, a la vista». Entre los siete puntos y «Ahora», sin caja: lo que queda de kcal en mono a 54 px (`3.375rem`, la cifra de la pantalla, como la de Compra) con el sello «KCAL QUEDAN» y «de 2569»; debajo una barra de 6 px y tres columnas —Proteína, Hidratos, Grasa— con lo comido en mono 1,4rem, « / objetivo g», su barra de 6 px (proteína en el acento, las demás en tinta, `--pr` sólo con la proteína cerrada) y «faltan N» (cifra en tinta). Pasado: «N de más», sin color; proteína cerrada: «Cerrada». Sin objetivo: «KCAL LLEVAS» con lo comido y sin barras. Con plan y sin él. Al bajar, la **tira**: el marcador encogido a 52 px pegado arriba en `--surface` («Quedan 1967 kcal · P 85 · H 278 · G 57» y una raya de 3 px con la proteína). Tocar el marcador o la tira abre la hoja «Tu día en cifras»: tabla kcal / P / H / G con una fila por comida apuntada, y Comido, Objetivo y Faltan (lo que sobra con «+»). Salen el pliegue «Macros del día», los anillos, la línea «Te faltan…» y la hoja «Resumen del día». Toques: ver las macros, 0 (antes 1 sin plan; con plan, imposible); el desglose por comida, 1 |

## Sistema v2 — Material tonal (desde 2026-10-02)
La app se usa como APK, y la piel heredada de la PWA no lo parecía: formularios con un
«Guardar» al pie, datos del servidor escritos en frases pequeñas en `--muted`, y ninguna
de las piezas que en Android dicen «esto se toca». El usuario eligió la dirección
«Material 3 tonal» entre tres maquetas. Este apartado **se suma** al documento: lo que no
dice aquí sigue igual (tres tipografías, una sola tinta de acento, Geist Mono para toda
cifra, la escala tipográfica, 44px de objetivo táctil, `NULL` se pinta `—`).

**Se migra pantalla a pantalla.** Una pantalla está en v2 o no lo está; no hay
interruptor viejo/nuevo, y durante unas semanas convivirán las dos pieles.

| Pantalla | Estado |
|---|---|
| Perfil | migrada (H1, 2026-10-02) |
| Comida | migrada (H2 y revisión semanal, 2026-10-02). La tarjeta de macros mantiene la proteína como cifra grande: decisión del usuario. Con objetivo son dos anillos (proteína fuera, 12 de trazo; kcal dentro, 7) con su leyenda al lado, e hidratos y grasa en barra de 6 px a pares debajo |
| Comida (v3, 2026-10-10) | Diario sin tarjetas: título «Hoy»/«Ayer»/día con la fecha en sello, tira de la semana en vez de flechas, resumen de macros sin caja, comidas como secciones a todo el ancho con el `+` en su banda, y lo planificado dentro de su comida en un recuadro discontinuo |
| Comida (v4, 2026-10-18) | Con plan y mientras cumples, sin anillos ni subtotales: la tira del día arriba (kcal por comida, P/H/G dentro, lo comido apagado). Fuera del plan, vuelven los anillos y la comida dice cuánto descuadra |
| Plan (2026-10-10) | Pestaña nueva: «Esta semana / La que viene» en control segmentado, la semana en tarjetas por día, la revisión y generar en la que viene |
| Plan v2 (2026-10-13) | «Esta semana» sólo para seguir: tira de siete días fija arriba (letra, número y «3/4» en mono; un día sin plan es «—»; la letra de hoy en `--accent-ink`) que salta a cada día, la semana entera debajo, «· Lo siguiente» en tinta en la próxima comida de hoy, y de cómo va sólo «Donde se cae es …» en tarjeta tonal. «La que viene» es el domingo: «¿Ya compraste? · Subir ticket» en tarjeta tonal arriba mientras la lista mandada a Taski espera su ticket, luego revisión, generar, lista de la compra, tus platos y, al pie, subir o pegar una pauta. Diseño y decisiones en `docs/designs/plan-tab.md` |
| Entreno (en curso, desde 2026-10-11) | **Historia desde 2026-12-25: la sustituye «Entrenando», en «El sistema».** Un ejercicio a la vez. **Los de hoy, en una tira de chips bajo la cabecera (2026-10-16):** punto del músculo, nombre y `1/3` (o `3 ✓` llegado a las de la última vez), el de pantalla con borde ámbar y velo tonal, un toque para ir a cualquiera; sólo con dos o más. El pie, pegado encima de la barra, guarda `Siguiente ›` (el siguiente sin empezar después del de pantalla), lo que sueles hacer, `Terminar entreno` y el buscador para añadir. La serie que toca: «N.ª serie» con la marca de la última vez y «A batir · … · una rep más». Peso y reps en fichas grandes rellenas con lo previsto. El descanso es un anillo en el centro con −15 s · Saltar · +15 s, y mientras corre las fichas se compactan. **Excepción a «una cifra Display por pantalla»:** sin descanso, las dos fichas llevan la cifra a tamaño Display (son lo que vas a registrar); descansando, sólo el anillo. Pack de diseño y decisiones en el lienzo «Fitit · Editar ejercicio». **Corregir una serie (2026-10-15):** tocar la fila la abre en su sitio con dos steppers en el orden de las fichas (kg \| reps), «+ Nota» y «Borrar serie»; sin «Guardar»: cerrar la fila (o abrir otra) guarda, y cerrarla sin cambios no manda nada. Lienzo «Fitit · Entreno: saltar entre ejercicios». **Terminar y nombrar (2026-10-15, alternativa C):** sin nombre puesto, el entreno se llama por sus dos músculos con más series («Pecho · Tríceps») con un sello `AUTO`, también en Días; tocar el título (o ⋯ › «Cambiar nombre») abre una hoja de un campo con tus nombres de otros días en chips, y cerrarla guarda (vacío = el automático). Empezar ya no pregunta el nombre. Con todo lo de hoy hecho, «Terminar entreno ✓» es el atajo principal del pie y lleva a Días. Lienzo «Terminar y nombrar entreno» |
| Días (historial, 2026-10-12) | La lista se pliega con la edad: esta semana, la anterior y la de tu último entreno enteras; el resto del mes y del anterior, una fila por semana (siete casillas lunes–domingo con el color del músculo principal del día) bajo el nombre del mes, que se queda fijo arriba al bajar; antes, una fila por mes y otra por año. Cada fila se abre en su sitio. Los músculos de una sesión son **diez celdas fijas** en orden canónico, encendidas según sus series (sustituyen a la raya y al «Pecho +2»); una semana cerrada lleva una vez, bajo su regla, las diez celdas con nombre y cifra — no la que está en curso. Cabecera, tira de la semana y botón flotante, pendientes |
| Progreso | fuera de esta tanda |

### Reglas nuevas
- **Un dato del servidor es una cifra, no una frase.** Si el backend devuelve un número,
  la pantalla lo pinta en Geist Mono a tamaño Data o mayor y en `--text`, y lo que lo
  explica va al lado como etiqueta. «ESTIMADO CON UNA FÓRMULA» en mono gris de 11px era
  el caso tipo: la procedencia es un **chip**, no un pie de foto.
- **Se edita en una hoja, no en un formulario.** Un ajuste es una fila (`ListRow`) con su
  valor a la derecha; tocarla abre una hoja con ese único campo, y **cerrarla lo
  guarda** —el fondo, Atrás o Intro—, sin «Guardar» ni «Cancelar» (2026-10-24). Si son
  opciones (chips), tocar una guarda y cierra. Vacío guarda «sin dato» (`null`); lo
  ilegible o fuera de rango no se guarda y la hoja lo dice, y salir otra vez deja lo que
  había. La excepción es «Tu objetivo», donde aceptar la cifra es una decisión y sus
  botones se quedan. Desaparecen los botones «Guardar mis datos» al pie de una tarjeta.
- **La acción principal de la pantalla es un botón flotante extendido** (`Fab`): icono +
  verbo, abajo a la derecha, encima de la barra de pestañas. Uno por pantalla como mucho.
  Sigue la regla de siempre —la acción va abajo, donde está el pulgar— con la forma que
  Android ya enseña a buscar.
- **Lo que se elige es un chip.** Una opción, un filtro, un día: `Chip`, con
  `aria-pressed` si es seleccionable. Un chip con `›` abre algo (la línea del plan).
- **Superficies tonales.** Además de *hero*, *raised* y *quiet*, hay `--surface-tonal`:
  la superficie con un 8 % de ámbar, para la tarjeta que pide una respuesta (la revisión
  semanal) y la cabecera de una pantalla (el peso en Perfil). El ámbar sigue siendo una
  sola tinta: aquí es un velo, no un color nuevo. Sobre ella el texto es `--text`.
- **Radios v2:** tarjeta 20px (`--radius-card`), hoja 24px arriba (`--radius-sheet`),
  chip y botón flotante 16px (`--radius-pill`). Las pantallas v1 conservan 8/6.

- **La barra de pestañas lleva iconos de trazo** (SVG en `currentColor`, 1,8 de
  trazo) dentro de una píldora de 56×30; la activa se marca llenando la píldora
  con el ámbar al 18 % y pasando la etiqueta a tinta. Sustituye a los glifos
  `▮▮ ↗ ◒ ◍`, que no tenían uno para Plan. Cinco pestañas: Días, Progreso,
  Comida, Plan, Perfil.
- **Elegir entre dos vistas de lo mismo es un control segmentado**, no dos chips:
  «Esta semana / La que viene» en Plan. Un chip sigue siendo una opción o un
  filtro suelto.

### Componentes (`frontend/src/ui/`)
Cuatro, porque son los que piden Comida y Perfil. Un componente nuevo entra aquí cuando
lo usan **dos** pantallas; antes vive en la suya.

| Componente | Qué es | Notas |
|---|---|---|
| `Sheet` | hoja inferior modal | Asa, título, `role="dialog"`, `aria-modal`. Se cierra con el velo y con Escape. Reutiliza `.sheet-scrim` / `.sheet` y les añade `.ui-sheet`. |
| `Fab` | botón flotante extendido | Icono + verbo. Fijo sobre la barra de pestañas, con el inset seguro. |
| `Chip` | opción, filtro o atajo | `aria-pressed` sólo si `selected` está definido; con `onClick` y sin `selected` es un atajo. |
| `ListRow` | fila de ajuste | Etiqueta (+ pista opcional) a la izquierda, valor en mono a la derecha, `›`. Es un `button` de 56px. |

## Motion
> El arranque es la excepción grande (2026-12-25): **Marca → Arranque**.
- **Approach:** minimal-functional. One expressive moment only: the PR.
- **Easing:** enter `ease-out` · exit `ease-in` · move `ease-in-out`.
- **Duration:** micro 80ms · short 150ms · medium 250ms · long 400ms.
- **PR celebration:** amber pulse + count-up on the number (~400ms). Everything else is
  instant and quiet — the user is mid-workout.
- **Respect `prefers-reduced-motion`:** drop the PR animation to a static state.
- **Third exception, Ritmo (2026-10-12):** opening a muscle drops its last session in and
  fills its calendar week by week, its days popping in. Same rule: off under
  `prefers-reduced-motion`.
- **Cambiar de pestaña (2026-10-23):** la barra es una fila (Hoy · Semana · Historial ·
  Progreso · Tú) y la pantalla se mueve por ella: hacia una pestaña a la derecha, la vieja
  sale 32 px a la izquierda fundiéndose (120 ms, acelera) y la nueva entra desde 32 px a la
  derecha (240 ms, frena); hacia la izquierda, al revés. Sustituye a «las pestañas son
  hermanas, nada empuja de lado». Tocar la pestaña en la que estás no mueve nada. Con
  «reducir movimiento», fundido.
- **Secciones que entran al asomar (2026-10-23):** cada pantalla es un scroll de secciones,
  y la que empieza fuera de la pantalla sube 16 px y se funde (320 ms, frena) la primera vez
  que asoma por abajo; también la que la carga empuja abajo antes de verla. Lo que ya se ve
  al abrir no se mueve. Va por `data-seccion` (`movimientoSecciones.js`). Con «reducir
  movimiento», nada.
- **Índice de secciones (2026-10-23), retirado el 2027-01-02:** el Plan semanal era su último sitio y ahora enseña
  una semana cada vez: píldoras que parecían cambiar de semana y sólo bajaban la página. Se fue `ui/Indice.jsx`.
- **Pantallas que se abren encima (2026-10-23):** las `.food-screen` (Otra cosa, Compra, Tus
  platos, Tus sitios, Tus reglas, Comer fuera, Ideas, Nuevo plato, Nuevo alimento…) suben
  24 px fundiéndose al abrir (320 ms, frena) y bajan al cerrar (200 ms, acelera), como copia
  muda en `movimientoHojas.js`. «Abrir un día» conserva la suya.
- **Fourth exception, juntar dos ejercicios (2026-12-25, #520):** the row that goes slides under
  the one that stays (380 ms) and its sets count up to the sum; the sheet lowers itself a second
  later, or at a tap. It cannot be undone, and the movement is what shows which one stays. Off
  under `prefers-reduced-motion`.
- **Second exception, Series por músculo (2026-10-11):** opening its ten rows grows each
  bar from zero (400 ms `ease-out`, 30 ms between rows). The growth is the reading — which
  bars stop short of their rule — not decoration. Off under `prefers-reduced-motion`.

## Migration Notes (from current styles.css)
The current implicit system is competent but generic. To adopt this:
1. Swap `--accent` green (#16a34a / #22c55e) → amber (#E4571B / #FF6A2C); add `--pr` glow.
2. Warm the light neutrals (#f6f7f9 → #F4F2EE); introduce the dark-first palette above.
3. Load Geist + Geist Mono; set `--font-body: 'Geist'`, add `--font-mono: 'Geist Mono'`.
4. Apply `--font-mono` + tabular-nums to all numeric data (sets, 1RM, dates, streak).
5. Tighten `--radius` 12→8, card radius 16→8, control radius 10→6.
6. Keep 44px targets, focus rings, light/dark — only the values change.

## Decisions Log
| Date | Decision | Rationale |
|------|----------|-----------|
| 2027-01-02 | Comida: fuera `Sin decir`, la lista de lo del plan sin apuntar de ayer y anteayer | Usuario: *«Lo de sin decir quítalo»*. Debajo de hoy pedía cuentas de otros días. Lo de ayer se apunta abriendo ayer |
| 2027-01-02 | Comida: la ficha de un alimento va dentro del panel de añadir, con la rueda vertical en grande; fuera la hoja de antes, `Tus cantidades`, la tabla de macros y `Sin asignar` | #560, aprobada en vídeo. `Corregir`, `Favorito` y cambiar de unidad no estaban en la maqueta: se quedan para no perder lo que ya se podía hacer, y la unidad se cambia donde se lee |
| 2027-01-02 | Comida: `Añadir algo más` crece en su sitio con cuatro filas de lo de siempre, y busca primero en lo tuyo; favoritos con estrella; fuera la pantalla de añadir, sus botones de comida y «en vez de …»; `Recetas`, en Tú | #560 y #561, aprobado en vídeo (`chef-semana`). El usuario: *«Me lío, no sé cómo usar la app»* y, al buscar, *«¿sale todo ese churro de lista larga?»*. Añadir abría otra pantalla con cinco comidas, dos listas y el catálogo entero. La estrella lleva su palabra porque un icono solo no se ve como acción. Un alimento nuevo cuesta un toque más, la primera vez, a cambio de no ver nunca el catálogo sin pedirlo |
| 2027-01-02 | La marca «Tinta y naranja»: neutros cálidos, un solo color para la acción principal, la F de dos piezas y el nombre hecho con ellas | #565. El usuario no la quería fría e impersonal, pero tampoco como un videojuego. Descartó una paleta berenjena, los discos y las pesas (*«tosco»*, *«parece de coches»*) y eligió la F; pidió que el nombre no se despegara de ella y aprobó el vídeo del arranque |
| 2027-01-02 | Comida: lo apuntado se corrige en su tarjeta; fuera las hojas de la toma y del plato, las tallas, la ⓘ, renombrar el plato y deslizar para borrar | #562, aprobado en maqueta y vídeo (`chef-semana`). Corregir una cantidad costaba 4 o 5 toques y se hacía en otra hoja con otro estilo; ahora 2 y girar, y la línea dice qué se deshace |
| 2027-01-01 | Comida: el ingrediente y el plato se eligen dentro de la tarjeta, sin panel encima | #559, aprobado en vídeo. El panel sobre la tarjeta era una cosa encima de otra y tapaba el resto del plato. Mismos 4 toques. Con la lista abierta, las kcal que quedan pueden salirse por arriba |
| 2027-01-01 | Comida: lo que toca se abre para cambiar cantidades, ingredientes o plato antes de apuntarlo; segunda rueda, vertical | #559, aprobado en maqueta (`chef-semana`). Antes, comer la mitad u otra cosa era apuntar y corregir después. La regla «la de arco es la única» se cambia: una hoja por cada ingrediente tapaba el plato y sumaba toques |
| 2027-01-01 | Plan semanal: los días arriba y las comidas del elegido debajo; `Cambiar` en cada una, en su sitio y con rebote; fuera la cuadrícula de estados | El usuario aprobó el vídeo de la pieza `plan-semana`. La semana entera en una lista no le gustó, las flechas ⇄ no decían «cambiar» y pidió el rebote de los desplegables de Apple |
| 2027-01-01 | Comida en línea: fuera la cabecera cobalto y la tarjeta; lo apuntado es un dato y lo que falta, un botón en el mismo sitio; el plato del plan se apunta desde el día | El usuario aprobó el vídeo de la pieza `chef-semana` y pidió que la app quede «tal y como lo has mostrado en vídeo», por encima de las reglas de aquí: *«las guías de diseño van cambiando conforme a lo que voy pidiendo»*. Cambian cuatro: las kcal de cada comida van en gris; Comida abre sin color; la semana se guarda tras la fecha; «Recetas» pasa dentro de «Añadir algo más». |
| 2026-12-26 | Tú: el objetivo arriba, todo en una pantalla, y la rueda para poner cifras | Usuario: *«quiero abrirla, cambiar una cosa y salir, sin buscar»*. Tres filas abrían la misma hoja, y la cifra propuesta no decía de dónde salía sin abrirla. Entre tres dibujos eligió el del objetivo. La rueda sale de su *«menos de media circunferencia»* y *«que vibre cada punto que se mueva»*; se quitó «Escribirlo» |
| 2026-12-26 | Recetas: un botón con su nombre junto a la casilla, una sola lista y la receta a pantalla entera | #530, propuesta 1 de tres. Los platos existían sin sitio donde leerlos: abrir una receta era imposible, no difícil. El usuario quitó las etiquetas por comida (*"no hay que etiquetarlo por toma"*). El botón va en letras porque ningún icono dice «recetas» solo, y no es una quinta pestaña porque se llega ya desde Comida, a cenar. Se crean en el chat, que es donde las piensa. Toques: abrir, 2 (antes no se podía); apuntar, 2 desde la lista (los de antes) o 1 con ella abierta. |
| 2026-12-26 | Comida, segunda vuelta: los nombres vuelven a la fila, los iconos sólo al abrirla; se va «Como ayer»; borrar no pregunta | #528, dibujo «A» elegido entre cuatro. Con los datos del usuario: 199 de sus últimos 204 alimentos entraron por el chat, uno de cada tres salía con el icono gris, y «Como ayer» no acertó entera ninguna de 21 comidas y cenas. La queja del 25-12 («mucho texto») era de nombres al mismo tamaño que el título; ahora son una línea en gris bajo él. Cambian cuatro reglas: la fila cerrada nombra lo que lleva; el nombre de la comida baja de 20 a 17 y sus kcal de 17 a 14, porque ya no compiten con nada; el diálogo de borrar se va, porque «Deshacer» devuelve todo; y la pantalla se abre con lo guardado. Repetir justo la comida de ayer sube de 1 a 3 toques, aprobado. |
| 2026-12-25 | Comida: el día es una línea por comida, con iconos en vez de nombres; la que toca propone «Como ayer» y una casilla fija para apuntar | #524. En los 9 últimos días con comida, 106 de 111 alimentos habían entrado por el chat: la pantalla se mira más que se usa para apuntar, y era una fila por alimento. La primera versión listaba los nombres bajo cada comida; el usuario: *"veo mucho texto y las tomas y alimentos no se diferencian"*. Quedaron el título, las kcal y los iconos, y los nombres al tocar. Cambian tres reglas: la proteína acompaña a la cifra de la pantalla, las comidas llevan sus kcal, y los nombres de lo que «Apuntar» registra se leen al tocar la fila (el 2026-12-24 se pedían siempre enteros). Pérdida asumida: cerrada, tres carnes son tres iconos iguales. Corregir un alimento sube de 1 a 2 toques, aprobado; repetir la comida de ayer baja a 1. |
| 2026-12-25 | Entreno: la lista de entrenos manda, el botón baja a la mano y arriba sólo queda cuánto hace de Pull, Push y Pierna | #526. Seguir/Empezar, por músculo y récords ocupaban la primera pantalla, y los entrenos, que es a lo que se viene, empezaban debajo del todo; los contados al chat salían vacíos. De tres propuestas, el usuario eligió ésta viéndola animada. Los récords pasan a la fila del día en que pasaron, y «Por músculo» y «Ejercicios» quedan a un toque. Lo que duró lo contado al chat se lee de sus tramos, sin copiarlo al entreno. Toques: dictar, 3 → 2; el de ayer, 4 → 2; borrar, 3 → 2; el resto, igual y sin bajar. |
| 2026-12-25 | Un ejercicio se edita, se junta y se borra sin salir de Entrenando | #520. Cambiarle el nombre, el músculo o la nota obligaba a salir a Entreno → Récords → Todos los ejercicios, y desde Entrenando sólo se podía añadir. Una hoja sobre el marcador, abierta por el nombre. Dibujada, animada y recortada antes de construirla: «hay mucho texto, ¿no?», y se quedó casi sin rótulos. Juntar ya no exige saber que hay que teclear el otro nombre: el repetido se ofrece solo. Borrar vuelve a estar en el entreno, que se había quitado el 2026-09-27 porque ahí «Eliminar» sólo sacaba de la sesión: ahora las dos cosas están en la misma pregunta, con la que se deshace al lado de la que no. El servidor conserva la nota del que se va. Toques: abrir, 1; músculo, juntar o borrar, 3; la nota desde la lista, 2 → 3 (aprobado). |
| 2026-12-25 | La pantalla de entrar es el arranque sobre fondo claro, con el disco en tomate y limón | El usuario descartó la primera (toda en cobalto: *"demasiado azul y no usas toda la paleta"*) y la segunda (un disco gigante con cifras), y eligió el logo grande de la primera con el fondo de la segunda y el disco rodando. El disco en dos colores es una excepción a la regla del logo, sólo aquí. La contraseña pasa detrás de un toque, y lo ahorra abriendo con el cursor puesto. Toques: Google 1 más elegir cuenta, contraseña 3, los de antes. La sesión se renueva sola: usando la app no se vuelve a ver. |
| 2026-12-25 | Entrenando: la lista del día, una casilla que entiende lo que escribes o dictas, y el marcador; fuera la notificación fija y los controles de los widgets | #519. El usuario apunta muchas veces al acabar, sin plan fijo, y la pantalla de antes sólo servía para ir serie a serie; además nombre, anillo y fichas competían. Registrar desde fuera de la app se probó muchas versiones y no fue fiable: cada móvil trata a su manera el bloqueo y los avisos. Ahora se escribe o se dicta todo de una, o se usa el marcador, que se lee de lejos y lleva el descanso dentro. Fuera de la app queda un aviso: `Descanso terminado`. Toques: igual que la última vez, 5 → 1; en directo, 5 → 5; dictado entero, 2. |
| 2026-12-25 | La marca nueva: Host Grotesk, cobalto, limón, tomate y loza, medio disco y medio plato, y el arranque con el disco rodando | #516, primera tarea del rediseño (#517). El usuario la fue eligiendo pieza a pieza: pocos colores y aire, como Apple, pero con algo vivo que anime a actuar. Un trabajo por color para que el color diga dónde estás y qué se toca. El icono junta entreno y comida, que es lo que hace la app. El movimiento sólo sale si hay que esperar. Los toques no cambian. Reordenar las pantallas va aparte, una a una. |
| 2026-12-19 | El nombre de un plato del diario se toca para cambiarlo | #504: el chat nombra él mismo el plato que le dictas sólo con ingredientes, y el usuario pidió poder renombrarlo. Se cambia en su sitio, en la cabecera de la hoja del plato, y no en una hoja aparte, porque esa hoja no abre otra encima. El lápiz en `--muted` es lo único que dice que el título se toca. Toques: 2 más escribir. |
| 2026-12-19 | Un plato apuntado es una fila que abre su hoja | #503, propuesta «Platos en el diario» aprobada. Las cinco tomas de unas lentejas pasan a ser una fila con sus raciones, y su hoja reutiliza la de una toma: − / + de raciones arriba e «Ingredientes» debajo; un ingrediente se abre en la misma hoja con «‹ Plato», sin hoja sobre hoja. Se eligió hoja y no desplegar porque toda fila apuntada abre su hoja (desplegar es de «Lo de siempre», que es una sugerencia). Toques: ración 10+ → 2, borrar 5 → 1, ingrediente 1 → 2 (aprobado). |
| 2026-12-12 | El sistema nuevo es el único: fuera el ajuste «Diseño nuevo» y el diseño de antes | E4.6 (#478). Probado por el usuario con sus datos detrás del ajuste por dispositivo de Tú → Apariencia, y dado por bueno. La base común y lo de cada apartado (E4.2–E4.5) pasan a ser el sistema; Marcador queda como historia, como Space Grotesk. Se borran la barra de cinco pestañas (Hoy · Semana · Historial · Progreso · Tú), la entrada lateral al cambiar de pestaña, el marcador de Hoy y su tira, la banda «Entrenar», los siete puntos, «Ahora», la ficha del día de Historial y la línea «Calcula tu objetivo» de Hoy, con sus estilos. Lo guardado del ajuste se borra al abrir. Los siete principios de docs/rediseno.md §2 y §2b entran en «El sistema → Principios». Toques: los mismos que con el ajuste encendido. |
| 2026-12-12 | Base común del diseño nuevo: sistema + Geist Mono, un acento con iconos por familia, listas agrupadas, barra flotante iOS | E4.1 (#473). Elegida en el lienzo «Sistema de diseño Fitit» entre 2–3 opciones por pieza (tipografía C; color, superficies y barra A). Se lee con la letra del teléfono y las cifras se quedan en Mono, la firma del instrumento; sale Bricolage. El mandarina sigue siendo el único acento; el color por familia del icono es la tercera excepción, y la de comidas sigue retirada. Listas agrupadas en vez de «sin tarjetas», y con ellas el fondo gris de iOS y el negro en oscuro. Barra flotante con las cuatro pestañas nombradas. El tinte de la pestaña activa baja al 12 % para pasar AA en oscuro. Todo bajo el interruptor «Diseño nuevo»: apagado, Marcador. Toques: los mismos. |
| 2026-12-11 | Hoy: el marcador arriba, siempre; deshace «sin cifras mientras cumples» | Usuario: «la app es poco usable en la pantalla de registro, sobre todo no se ven las macros». Con plan, Hoy no enseñaba ni una cifra del día y saber cuánta proteína faltaba no se podía; sin plan, costaba abrir «Macros del día». Aprobó la maqueta del lienzo «Hoy: las macros, a la vista» («me gusta, impleméntalo»): el marcador va entre los siete puntos y lo que toca, con plan y sin él; al bajar se pega como tira, y el desglose por comida va en una hoja al tocarlo («total o partes, no los dos»). Contradice a propósito la decisión del 2026-10-18 (Comida v4) y la del pliegue de PR F. La fibra sale de la cabecera: no tiene objetivo. Toques: ver macros, 0; desglose, 1; apuntar lo previsto, 1 (igual). |
| 2026-10-24 | Tú: las hojas de un dato guardan al cerrarse, sin «Cancelar / Guardar» | Petición del usuario, por el principio de los mínimos toques («ni Guardar cuando salir ya guarda»). Altura, Año de nacimiento, Peso meta y Meta de pasos se portan como el editor de ejercicio y la hoja «Nombre del entreno»: el fondo, Atrás e Intro guardan; salir sin cambios no manda nada. Sexo guarda y cierra al tocar el chip (de 3 toques a 2). Vacío es `null`, nunca cero, como siempre; lo ilegible deja de contar como vacío (antes un «1,7,5» borraba la altura) y, como lo fuera de rango, no se guarda: la primera salida se queda con la frase («Escribe un número.», «Entre 30 y 300 kg.», «Entre 1.000 y 100.000 pasos.») y la segunda cierra dejando lo que había. «Tu objetivo» conserva «Guardar» y «Aceptar». |
| 2026-10-23 | Las pantallas que se abren encima suben, y el ejercicio de Entreno entra por su lado | Usuario: «mete también las pantallas que se abren encima y Entreno», sobre la propuesta del mismo día. Las pantallas encima se cierran con «Cancelar»/«Cerrar» y se portan como hojas a pantalla completa, así que entran como ellas (subiendo) y no empujando de lado, que se leería como avanzar un nivel. En Entreno la duda era moverse a mitad de serie; se queda en 16 px y 200 ms, sin rebote, y sólo al tocar la tira. La copia que sale es la misma pieza para la barra y para Entreno (`salidaMuda.js`). Toques: los mismos. |
| 2026-10-23 | Dentro de cada pantalla se navega con scroll: secciones que entran al asomar, y Progreso y Semana sin pestañas | Petición del usuario: «hacer scroll hacia abajo y que se cambie de sección». Se definieron primero las secciones reales de cada pantalla; de cuatro formas (por páginas, cabecera fija, entrada al asomar, páginas con puntos) eligió scroll libre con entrada, y que las píldoras de Progreso y Semana pasaran a índice con Ejercicio arriba. La entrada es la de las pantallas (16 px, fundido, `backwards` para no dejar `transform`) y sólo para lo que asoma: lo que ya se ve al abrir no se repinta, y lo que la carga empuja abajo sin verlo espera como lo demás. Al montarse las dos semanas a la vez, «La que viene» pide tu objetivo al abrir Semana, no al tocar su píldora. Toques: Ejercicio, 0 (igual); Músculos, Cuerpo y La que viene, 1 o ninguno bajando. |
| 2026-10-23 | Cambiar de pestaña desliza según el orden de la barra | Petición del usuario: una transición entre sección y sección. De tres opciones (deslizar según orden, fundido cruzado, carrusel entero) eligió la de eje compartido: 32 px y no la pantalla entera, para que diga hacia dónde vas sin convertir cada cambio en un viaje (el carrusel chocaba con *minimal-functional*). La vieja sale en 120 ms como copia muda —React ya la ha quitado—, igual que las hojas; la nueva entra con 40 ms de retraso para que se crucen sin pisarse. El contenedor recorta en horizontal (`overflow-x: clip`) para que los 32 px no abran scroll. Entrar y salir de Entreno, abrir un día y los saltos desde botones (Entrenar, Hacer el plan, el widget) siguen como estaban. Toques: los mismos, 1 por pestaña. |
| 2026-10-18 | Marcador: paleta, Bricolage, récord en oro y comidas sin color en toda la app | Usuario, «Ponte con la UI», y en cuatro preguntas: piel primero y navegación después, Bricolage Grotesque en vez de Space Grotesk, comidas sin color (el color es de los músculos) y récord en oro (`#FFC53D` / `#8A5A00`) para que el mandarina sea sólo la acción. Los tokens cambian en un PR; la quita de tarjetas, pantalla a pantalla. |
| 2026-10-18 | Días cuidados: un punto en la franja de Comida y una tarjeta en Progreso → Ritmo | Épica de cuatro comidas, fase 7: la cifra norte. Un día cuenta si dijiste lo que comiste (diario o comida del plan contestada) o entrenaste (al menos una serie). En la franja de la semana de Comida, un punto de 6 px bajo el número del día cuidado, en `currentColor` (sigue la tinta del día, también el elegido); no una segunda fila de cuadros: un concepto, un dibujo. Accesible como descripción («Día cuidado»), no en el nombre del botón. En Progreso → Ritmo, arriba, la tarjeta `Días cuidados` con `47 de 56` en Mono 1,6rem y `días cuidados en 8 semanas`, y cinco barras por mes (la del mes en curso en `--text`, las demás al 25 %) con su cifra encima. Nunca racha: ni «seguidos» ni nada que se rompa. |
| 2026-10-18 | Plan → Cambiar este plato: barra de tres tramos, ideas para esa comida y «Aquí no» | Épica de cuatro comidas, fase 6. Bajo lo propuesto, una barra de 12 px en tres tramos (proteína `--text`, hidrato `--carbs`, grasa `--text` al 35 %) por kcal, con sus gramos debajo en Mono (el del hidrato en `--carbs-ink`); sin una de las tres cifras no se dibuja. Botón secundario `Ideas para el desayuno` (artículo por comida): pide tres a la IA con la comida como dato; vuelven bajo el sello `Propuesta`, cada una con sus ingredientes, una barra fina de 6 px y `Elegir` (primario, 1 toque: cambia el plato del día) y `Aquí no` (enlace). `Aquí no` se sustituye en su sitio por `No volverá en desayunos.` con `Deshacer`. «No en desayunos» pasa a usar el mismo «Aquí no», que se recuerda para el modelo. Sin nada que proponer, la frase de siempre de las propuestas (cuota, sin despensa…). No hay etiqueta «IA»: la idea se juzga por si encaja, no por quién la hizo. |
| 2026-10-18 | Comida v4: sin cifras mientras cumples, tira del día y coral para el hidrato | Épica de cuatro comidas, fase 3; el usuario eligió las dos cosas («Ocultar si cumples», «Coral nuevo para hidrato»). Con plan, mientras lo apuntado es lo del plan (comida dicha `done` con su plato, o fuera confirmada), Comida no pinta los dos anillos ni la línea de cierre ni el subtotal de cada comida: arriba va la **tira del día**, cuatro columnas cuyo ancho son las kcal de cada comida del plan y, dentro, proteína (`--text`), hidrato (`--carbs`) y grasa (`--text` al 35 %) apilados por kcal, con lo comido al 40 % de opacidad. La única cifra de la tira es el hidrato que movió el entreno (`+40 g` en `--carbs-ink`, `−40 g` en `--muted`). Lo apuntado fuera del plan devuelve los anillos y dice en su comida `Fuera del plan · +150 kcal` (raya si no hay kcal medidas). Dentro de la comida planificada, `+40 g de hidrato · por el entreno`. Sin plan, nada cambia. **Token nuevo**, única desviación: `--carbs` (#f08a68 claro / #ff9b7a oscuro) y `--carbs-ink` (#b04a25 claro, 4,88 sobre papel / #ff9b7a oscuro). Contradice a propósito la decisión del 2026-10-02 de anillos siempre visibles: el usuario aprobó en la exploración «Fitit sin tarjetas» quitar las cifras siempre visibles. |
| 2026-10-12 | Evolución: la línea de cada sesión, con los récords en anillo, sustituye a la escalera de récords | Layout de la C del lienzo: el nombre en grande, `Serie más pesada` como cifra del día (`85` + `kg × 5`, `+5 kg desde julio` en `--pr`), una línea en tinta por la serie más pesada de **cada sesión** con anillos `--pr` sólo en los récords, tres cifras (`Récords · Sesiones · Desde la última`) y `Marcas` escritas. La regla del 2026-07-26 sigue en pie: nada interpolado ni 1RM estimado — cada punto es un día que lo hiciste y una bajada es un día que levantaste menos, que es justo lo que la escalera escondía. |
| 2026-10-12 | Progreso en pestañas (`Series · Ritmo · Evolución`); Ritmo pasa a una frase por músculo que se abre en su última sesión y su calendario | Usuario, iterando en el lienzo: de tres maquetas de layout eligió las pestañas, una tarjeta por vista, para que la que vienes a mirar tenga la pantalla para ella. Ritmo era una cuadrícula de 28 días por fila que necesitaba leyenda; tras probar cuadrícula afinada, línea de tiempo, marcas por semana y tabla resaltada, el usuario se quedó con lo más intuitivo: `Core · 1 vez en 4 semanas · hace 11 días`, ordenado por lo más olvidado y en tinta lo que pasa de una semana. Cada fila se abre (una cada vez) en `Última vez · sáb 10 oct` con sus ejercicios y series, y en un calendario `L M X J V S D` de las 4 semanas con sus días en su color; la entrada del detalle se anima (tercera excepción de Motion, apagada con «reducir movimiento»). Los títulos de tarjeta quedan sólo para lectores de pantalla: la pestaña ya los dice. Toques: Series, 0; Ritmo y Evolución, 1 (antes, desplazarse); detalle de un músculo, +1. |
| 2026-10-11 | Series por músculo: la respuesta arriba, los diez músculos plegados y en series reales; la descarga pasa a Perfil | Usuario, iterando la tarjeta en el lienzo: la franja normalizada era la misma en las diez filas *"y al usuario no le aporta nada"*. Ahora arriba va la cifra `6 /10 EN ZONA` con un medidor de una celda por músculo, y debajo sólo lo que pide algo, en bloques con raya de tinta: `PENDIENTE` (gris mientras la semana corre) o `CERRÓ BAJO ZONA` (tinta), y `POR ENCIMA DEL MÁXIMO`; máximo tres por bloque y «y N más». `Ver los 10 músculos` despliega un *bullet graph* (Few) sobre un eje común en series reales: la zona de cada músculo en su sitio como fondo gris, una raya en el mínimo —no en el máximo: un techo no es una meta— y sin raya si el mínimo es 0; la barra desde 0, gris en zona y tinta fuera. Un marco vacío como zona se probó y se descartó: Core a cero parecía una deuda. Los rótulos van bajo el nombre porque al final de una barra larga no caben. La descarga se marcaba con un botón al pie de la tarjeta, que se lee a diario, para algo de una semana de cada seis u ocho: pasa a Perfil → Entreno, sólo la semana en curso, y la tarjeta lo dice en su cifra (`en objetivo de descarga`) y en su texto (`Se cambia en Perfil.`). Toques: ver lo pendiente, 0 (antes había que leer diez filas); ver los diez, +1; marcar la descarga, de 1 a 2 (pestaña Perfil + `Sí`). |
| 2026-10-11 | Tema elegible en Perfil → Apariencia: `Sistema` / `Claro` / `Oscuro` | Petición del usuario. Hasta hoy lo decidía sólo el teléfono, y quien lo tiene en claro no podía tener la app en oscuro en el gimnasio. Mismo control segmentado que Descanso y Pantalla activa, en sección propia al final, antes de `Salir`. La hoja deja de mirar `prefers-color-scheme` y pasa a mirar `<html data-theme>` (una sola fuente; los tokens oscuros no se duplican); un script en línea en `index.html` lo fija antes del primer pintado para que no haya fogonazo claro. Las reglas sueltas por tema van con `:where(...)` para no ganar especificidad: `.card.is-folded` tiene que seguir ganando al `.card` oscuro, como cuando vivían en la media query. La barra del navegador (`theme-color`) sigue al tema elegido. |
| 2026-10-10 | Plan sale de Comida a su pestaña; Comida pasa a diario sin tarjetas | Usuario: *"se mezclan funcionalidades… el plan y el registro"*. Eligió en el lienzo de diseño la separación y, con los cambios ya dibujados, *"todo de golpe"*: pestaña Plan (Esta semana / La que viene, con revisión, generar, lista y tus platos), lo planificado de hoy dentro de su comida con los tres botones de siempre (descartó el círculo + ⋯), botón flotante para añadir (descartó la búsqueda fija abajo), tira de la semana, título del día, resumen sin caja e iconos de trazo en las pestañas. La banda de cada comida sube del 20 al 24 % porque ahora se mide contra el fondo y no contra la tarjeta. |
| 2026-10-04 | Widgets 0.19.0: el 4×2 se lee como la serie, pestañas con nombre y anillos de reloj | Encargo del usuario con la maqueta cerrada. **4×2:** tres partes (nombre; tiempo en 40sp con los aros; fila de dos marcos `32,5 kg` `× 12` y `+1` de 56): el bloque apilado decía `12 reps` y se leía como un formulario; la fila se lee como la serie. El valor va **encima** de las zonas de 44, no entre ellas, porque entre dos zonas no cabía `32,5 kg` en un marco de 129 dp. **Compacto por ancho también** (< 300 dp): la fila no cabe en un 3×2, que se queda con el bloque apilado (con las leyendas nuevas) y el tiempo en la línea del nombre; hasta ahora el compacto era sólo por alto. **Sin entreno:** pestañas `Pasos` `Comida` `Entreno` en vez de puntitos, recordadas por nombre (por posición, al aparecer «Pasos» por la mañana quien miraba Entreno caía en Comida). **Comida:** anillos de 20 dp al estilo de un reloj, cada cifra una vez; en el 3×2 se quitan ` G` y ` KCAL` porque si no el anillo se quedaba en 73 dp. **Entreno:** días desde el último con la franja del color de su grupo; con dos grupos que no caben se nombra el principal. Colores de grupo nuevos en el widget, sólo para marcar. **Notificación:** cerrada a 30sp con la serie en tinta; desplegada como el 4×2 sin Terminar, conservando la línea del ejercicio (abrir la app). La barra del 4×1 se queda con su radio propio a la izquierda en vez de recortarla con el fondo: se ve igual (un rectángulo recortado por la esquina del fondo es eso mismo) y no depende de que el launcher recorte (`android:clipToOutline` sólo existe desde Android 12). |
| 2026-10-04 | La cuenta atrás se cuenta con toques cortos | Pedido del usuario: en la 0.16.0 (pi, pii, piiii) *"el tercero largo no sale"*. No se encontró la causa sin el teléfono conectado, y de las alternativas eligió contar con toques: tres en el 3, dos en el 2, uno en el 1 y uno largo en el cero. Dice cuánto queda sin mirar y sólo depende de toques cortos, que son los que llegan; el único largo, el del cero, es más corto que antes (500 ms frente a 800). |
| 2026-10-04 | El cuerpo de la notificación no abre la app, y −/+ seguidos se pintan una vez | Problema del usuario: con el móvil bloqueado, tocar varias veces −/+ en la notificación desplegada pedía el código. Los botones son broadcasts (no piden desbloquear), pero el cuerpo tenía un `contentIntent` de actividad: cada toque repintaba la tarjeta, y uno que caía mientras tanto (o con la tarjeta ya cerrada por HyperOS) llegaba al cuerpo. Se quita el `contentIntent` y abrir Fitit pasa a ser un toque concreto, la línea del ejercicio; se pierde «tocar en cualquier sitio abre la app», que es justo lo que pedía el código. Además, los ajustes se pintan agrupados (300 ms tras el último) para que haya menos repintados que pisar; el `+1` no se agrupa porque registra. |
| 2026-10-04 | −/+ de 52 dp y 6 dp entre el + de los kilos y el +1 | Mismo encargo: toques más grandes en el bloque, y cerrar el riesgo apuntado en «El bloque de ajuste». En el 3×2 compacto del Xiaomi (≈253 dp) las zonas se quedan en 44, medido: a 52 un `102,5 kg` pisaba el `−`. |
| 2026-10-04 | El 4×1: el descanso se vacía | Opción 2a de la maqueta, elegida por el usuario: el fondo del 4×1 es lo que queda de descanso. Un widget no anima nada salvo el cronómetro, así que la barra se repinta cada 5 s, con alarma inexacta y sin despertar al teléfono (con la pantalla apagada nadie la mira), y nunca con el descanso acabado, en pausa o sin el 4×1 puesto. |
| 2026-10-04 | El fin del descanso vibra 3, 2, 1 y el cero | Pedido del usuario: *"vibre en los tres segundos anteriores… 3, 2, 1, por cada segundo"*. Una sola notificación con un patrón que cubre los cuatro pulsos, y no cuatro avisos: Android suaviza los avisos seguidos de una app (Android 15+), y el del cero, el que importa, sería el más callado. El patrón es del canal, así que es fijo y no se adapta a una alarma tardía: por eso medio segundo tarde no vibra. El canal de dos pulsos de la 0.10.8 se retira (Android no deja cambiar el patrón de un canal), con lo que quien lo hubiera apagado lo vuelve a tener encendido una vez. |
| 2026-10-04 | Pausar el descanso desde el widget | Pedido del usuario: *"añadir un botón al widget para pausar el descanso"*. Eligió él el sitio (sólo el 4×2 y el 3×2: el 4×1 no tiene hueco), qué hace `+1` en pausa (registra y empieza uno nuevo, corriendo) y cómo se ve (el tiempo quieto en `--muted`, y Entreno con `Reanudar`). Es un aro gemelo del de Terminar y no un botón con texto: la fila ya tiene un aro y la regla de «un solo ámbar» deja fuera el relleno; en `--border-strong` porque no es destructivo. Va a la izquierda de Terminar, no junto al tiempo, para no cambiar el alto de la franja del reloj (11 dp arriba y abajo, medidos). Riesgo aceptado: dos aros juntos, uno rojo; si un toque desviado termina el entreno, se separan. |
| 2026-10-02 | Glúteo sale de Femoral: diez grupos, y la paleta pasa de 9 a 10 | Reversión explícita de «nueve es el techo» (2026-08-01), aprobada por el usuario. Femoral juntaba isquios y glúteo con el argumento de que las bisagras que entrenan uno entrenan el otro, y eso es cierto de las bisagras y falso de todo lo demás: la sentadilla hace crecer el glúteo y apenas los isquios (Kubo et al. 2019), así que cada sentadilla pagaba su media serie al único músculo de la pierna que no trabaja, y un hip thrust y un curl femoral caían en la misma fila. Ahora: hip thrust, puente, patada de glúteo y **abductor** (que hasta hoy no tenía grupo) son Glúteo; la bisagra sigue en Femoral y paga ½ a Glúteo; sentadilla, prensa y zancada pagan ½ a Glúteo en vez de a Femoral; el peso muerto paga ½ a cada uno. Banda RP de glúteo tal cual: mínimo 0, máximo 12, así que la fila, como Core, nunca dice «faltan». El color es un cobre (`#a16336` oscuro / `#7d3f17` claro), insertado entre Cuádriceps y Femoral para que la pierna siga junta. La rueda ya estaba llena y no había sitio para un tono vivo: es el único hueco que pasa el validador en los dos modos sin añadir un WARN de contraste, y en oscuro queda a ΔE 15,2 de Cuádriceps (suelo 15), el par adyacente más justo de la paleta en visión normal. Revalidado en las cuatro superficies; el peor par CVD no cambia. |
| 2026-10-02 | La vibración del fin del descanso la pone la tarjeta | Corrige la 0.10.7, que no vibraba en el Xiaomi: la vibración directa desde la alarma, con el teléfono bloqueado, se descarta. La de una notificación sí llega (se vio en la 0.10.6). Así que vibra la tarjeta que ya está, repintada una vez en un canal hermano que vibra, y no se añade ninguna notificación. De paso vuelve el interruptor en Ajustes, que la 0.10.7 había perdido. |
| 2026-10-02 | El fin del descanso sólo vibra | Corrige la del día anterior tras usarla: el usuario lleva el móvil en vibración y lo que le servía era la vibración; el aviso `Descanso terminado` era una segunda notificación para decir lo que la tarjeta ya dice al pasar a positivo. Se quitan el aviso y su canal, y el teléfono vibra directamente, como alarma (`USAGE_ALARM`), porque con la pantalla bloqueada Android ignora las demás vibraciones de una app en segundo plano. Se renuncia al interruptor del canal en Ajustes: no hay canal que apagar. Si alguien quiere callarlo, la respuesta hoy es `Descanso: Sin`. |
| 2026-10-01 | El fin del descanso suena, en un canal propio | Pedido por el usuario para el APK, y reabre el «ni sonido ni vibración» del 2026-09-25 sólo para ese momento. No se le pone sonido a la tarjeta: se reescribe con cada serie y tiene que seguir muda, y Android no deja cambiar el sonido de un canal ya creado. Es una notificación aparte, en `fitit_fin_descanso`, que se quita sola; callarla es apagar ese canal en Ajustes, la misma regla del 2026-07-25 (la preferencia de silencio vive en el canal, no en un interruptor). Y una salvedad que es de producto, no técnica: la alarma sigue siendo inexacta, y **si llega más de 60 s tarde no suena** — un pitido a destiempo da la hora equivocada, peor que no darla. |
| 2026-09-17 | Color por comida, y un solo borde izquierdo por tarjeta | **Segunda excepción categórica**, aprobada por el usuario: las cuatro comidas llevan tono propio (`--slot-*`, cuatro matices en oklch a igual L y C) para poder barrer la lista sin leerla. La frontera es que el tono sea **marca y nunca dato** —velo de la banda del nombre al 20 %, punto de 7 px y filete; ni una cifra, ni una barra, ni el héroe—, y de ahí sale que su suelo de contraste sea 3:1 y no 4,5. No es una rebaja: se barrió L y C en los dos temas y **no hay ninguna luminosidad que pase AA como texto y siga por debajo del ámbar**, así que teñir el subtotal habría costado un segundo acento. La paleta suspende a propósito la validación de daltonismo —Comida y Cena son el mismo color con deuteranopia— porque el nombre va escrito al lado y el tono no identifica; es la diferencia con «Color por músculo», cuyos dots sí viajan solos y por eso van escalonados. El montón «Sin asignar» se queda sin tono y sin `data-slot`: no es una comida que elegiste. **Y el alineamiento:** la fila de un alimento heredaba el `padding: .55rem .2rem` de `.link-row`, de cuando vivía suelta sobre la página, así que dentro de una tarjeta había tres sangrías —cabecera y «+ Añadir» a 1rem del canto, el nombre del alimento a 0,2rem— y la que se quedaba fuera era justo la columna que se barre. `padding-inline: 1rem` y las tres coinciden; el vertical no se toca, que lo gobierna el objetivo de 44 px. `comida.browser-test.jsx` mide las dos cosas sobre el color realmente pintado y sobre la caja realmente maquetada: que el velo se ve (>1,18 contra el cuerpo de la tarjeta) sin leerse como otra superficie (<1,6), que el punto pasa 3:1 y se queda por debajo de `--accent-ink`, que el rótulo sigue pasando AA sobre su propio velo, y que la tarjeta tiene un solo borde izquierdo. |
| 2026-08-31 | Tercera pestaña: `Comida`, y una raya que no es un cero | La app pasa de dos pantallas a tres. `Comida` entra en la barra inferior con caption a Label como las otras dos (56px de `min-height`, la barra no crece) y el isotipo `◒` en mono — se probó `◗`, que a 1rem se pinta como una astilla y no se ve. La pantalla es un instrumento como Progreso: total del día en display mono sobre la superficie *hero* (es lo que la pantalla mide), cuatro macros en rejilla con rótulo Micro, y sello de fecha mono entre dos pasos de día. **La decisión propia de esta pantalla es la raya.** Un nutriente que nadie ha medido vale `null`, no `0`, y en pantalla se imprime `—` **con la tinta de una cifra, no con `--muted`**: en muted se lee como «aquí no hay nada», que es lo contrario de lo que dice. Y como una raya sola sigue siendo ambigua, la tarjeta lleva pie: `— no es cero: 1 entrada sin fibra.` — que además señala cuántas entradas hay que corregir para que aparezca el número. `comida.browser-test.jsx` mide las dos mitades que jsdom no puede: que la raya se pinta con el mismo color y la misma altura de línea que la cifra de al lado, y que el pie pasa AA (4,5) en los dos temas sobre el color realmente pintado. La CTA `Añadir alimento` va al pie de la lista y **no** fija como la de Días: allí es `Continuar entreno` y la quieres a mano a mitad de sesión; aquí registras al terminar de comer, y una barra fija gasta 60px permanentes por un gesto que no interrumpe nada. Y `.comida` reserva 7rem de pie sobre las 4,5rem de `.container`: los paneles se abren al final de la lista, así que sin ese recorrido «Crear …» y «Cancelar» quedaban 24px debajo de la barra justo cuando hacen falta — medido, no estimado. |
| 2026-07-18 | Initial design system created | /design-consultation, from design knowledge (no competitor research). Formalizes the implicit styles.css system and gives Fitit an identity. |
| 2026-07-18 | Amber accent replaces health-green | Every lifting app is red/green/blue; amber = effort/heat, differentiates and makes PRs feel earned. Green demoted to quiet success semantic. |
| 2026-07-18 | Geist Mono for all numeric data | Numbers are the product; mono readout = instrument feel, reinforces "lean on purpose". |
| 2026-07-18 | Dark-first + sharper radius (16→8) | Gym/night/OLED context; sharper shape reads as serious tool, not wellness toy. |
| 2026-07-19 | Categorical muscle-group palette (7 colors) | User-approved exception to single-accent: lets Progreso be organized/read by muscle. Data-encoding only (dot/line, not text/CTA); amber stays reserved for effort/PR. Validated colorblind-safe (adjacent) both modes. See "Color por músculo". |
| 2026-07-21 | Light mode gets its own PR colour (`#A83208`) and its own PR treatment | Light shipped `--pr` equal to `--accent`, so the record was indistinguishable from a CTA, and every small-text use of it (`.pr-flag` 0.68rem, `.bests .delta` 0.78rem, the chart's 10px PR label, `.target-label`) sat at 3.10–3.70 against a 4.5 requirement. Failing AA on the one moment the product exists for. The dark glow can't be reused: `#FFA733` is 1.94 on white. |
| 2026-07-21 | Newest first at every level; order frozen after load | The app was newest-first for days but oldest-first for workouts and exercises, so the set you are mid-way through sank to the bottom of the screen. Freezing the order after load is the other half: a card that reorders itself while your thumb is on the phone is how you tap the wrong thing between sets. |
| 2026-07-21 | Exercise cards fold; only the newest starts open | A five-exercise session was a five-card scroll with the active lift anywhere in it. Folded cards keep a spec-sheet digest so nothing is hidden, only quieted. Accordion (one-open) was rejected: it fights supersets. |
| 2026-07-21 | One 1RM readout (`76 → 81.7`) replaces two | The card printed "A batir · 1RM est. 76" and "Mejor 1RM 88" twelve lines apart, both about 1RM. Merging them keeps the PR as the emotional payload (today's number is the large one, amber when it passes) while removing a competing figure. |
| 2026-07-20 | Consistency heatmap uses the amber ramp, not green | Every contribution grid ships green; a heat map of effort should literally be heat. Intensity = sets logged that day (works for cardio too, where volume doesn't), built with `color-mix(in srgb, var(--accent) N%, transparent)` so it tracks light/dark for free. Level 0 stays neutral, never a faint amber. |
| 2026-07-26 | Heatmap colour = muscle, opacity = volume; the amber ramp goes | The amber grid measured one thing — how many sets that day — and so answered "have I been consistent?", a question about discipline. The question worth a card on Progreso is "have I touched legs this month?". Colour now carries the muscle group (the categorical palette, which is exactly the data-encoding use it was approved for), opacity carries volume in the same four steps, and a day split between two groups splits the cell on a 135° diagonal. The streak hero and the intensity legend go with it. |
| 2026-07-26 | The mark to beat is the last set, not an estimated 1RM; PR banner → row label | An e1RM is a number nobody has ever lifted, printed at 2.6rem as the thing to beat. Replaced by "Última vez · hace 3 días" over the top set of that session. The record moves with it: `PR peso` on the row, defined as more kilos than ever at that rep count *or more* — so a heavy single can no longer outrank a hard set of eight on a formula. The banner and the amber glow on the headline are gone: "momento PR discreto" from the redesign handoff. |
| 2026-07-26 | Three-level surface hierarchy (hero / raised / quiet) | Every card was one surface, so a five-card session gave the eye nothing to fix on. The active exercise now carries a 7% accent wash — the only non-CTA use of amber, and it earns it by being the thing you are actually doing. |
| 2026-07-26 | Progreso drops "Mejores marcas" and the estimated-1RM curve for a record ladder | The curve interpolated through days you were only maintaining, which reads as progress that did not happen; the leaderboard listed your own lifts against nobody. Evolución draws steps through confirmed weight records only, so every corner is a day you did it, and a period summary answers "am I training what I think I'm training" with sets per muscle and a delta. |
| 2026-07-26 | Brand mark B3: a loaded bar that suggests an F, replacing the F that was only an F | Three rounded rectangles — two plate stacks in amber, the sleeve in muted — on a 64 canvas, drawn programmatically (`frontend/scripts/make_icons.py`). The old icon was a white F bled to the edges of an amber square, which silhouettes as a square and says nothing about lifting. Wordmark `fitIt`: second i capitalised at weight 400 against 700, echoing the tall plate. |
| 2026-07-23 | White CTA text → dark ink on amber; new `--accent-ink` for amber-as-text; light `--muted` `#6B7280`→`#616875` | /design-review. White-on-amber failed AA in both themes (3.70 light, **2.86** dark) on the primary button — the same class already fixed for `--pr`, never applied to `--accent`. Amber used as text sat at 3.2–3.7 on paper; `--muted` was 4.32 on the paper bg. Hues unchanged: buttons take near-black `--on-accent` ink (5.8/6.23), amber text takes deeper `--accent-ink` `#C2440F` on light, muted deepened to `#616875` (5.01 on paper). |
| 2026-07-24 | Thesis moves from "the payload is the PR" to **taps to a logged set** | User: *"no me interesa batir marcas sino registrarlas de manera ágil"*. The old thesis was steering every layout call toward the moment of triumph, and Días showed the bill: five chrome buttons (Salir, Exportar, Borrar día ×3) against three rows of content, the primary CTA in the least reachable corner, and no persistence — reopening the PWA mid-workout landed on the day list, one tap and one fetch from the set you were mid-way through. Records/streaks/heatmap all stay as features; they stop setting the layout. |
| 2026-07-24 | Días redesigned around resume, reach and rules | Concretely: the open workout survives a relaunch for 4h (`fitit_open_workout`, restamped each launch); the CTA is pinned above the tab bar and reads `Continuar entreno · Push` once today exists, so a session can't get split in two; racha and Exportar CSV move to Progreso, which already fetches days and already renders the streak hero; Borrar día moves behind a per-day `⋯` with a two-tap arm; Repetir creates today's workout with the same name and hands Entreno the exercise list so the cards are standing with their previous marks loaded; day cards become ruled logbook entries with mono dates. |
| 2026-07-24 | Entreno gets the same treatment as Días: 12 controls above the first exercise card, 0 of them logging | Same audit, next screen. Peso (kg/lb) and Descanso were pinned above every card for choices made once ever and once a session; the Fuerza/Cardio toggle was asked on every add and answered by one in twenty; `Grupo muscular` — a once-per-exercise correction of a classifier guess — sat between the card header and the numbers; RPE and nota cost two permanent input rows above `Registrar`; and `+1 serie` sank a row per set logged. Settings to the header `⋯`, kind toggle only for unknown names, re-tag down beside the unit correction (both are corrections), extras folded, repeat pinned with the log button. |
| 2026-07-25 | Días hands the workout to Entreno; PR badges wait for the marks | Last item of the Entreno audit. Opening a session refetched data Días already had in memory, so it cost a blank frame for nothing. Días now passes the workout object (with the day's date attached, so the header renders too) and Entreno seeds from it, still refetching behind. The audit turned up a blocker on the way: with the cards up before the previous marks arrive, `prSetIds` had nothing to compare against and fell back to the session's own peak — a false `PR` on set 2, flashing on every open. Already true before the seed, just briefly. Fixed by making an absent `previous` mean "unknown" rather than "none", and gating both the badge and the banner on it. That also fixed a quieter one: `best` was state seeded once at mount, so a card built from the log never celebrated a genuine record even after its marks landed; it is derived now. |
| 2026-07-25 | The schema follows: `unit`, `weight_kg` and `distance_unit` dropped | Removing the toggles left the columns they served, which is dead weight the user called out directly ("si quito el toggle se queda código muerto porque dejaría de usar el resto de lógica"). Migration `e3b9c07f5a21` copies `weight_kg` into `weight` — from the canonical column, not a fresh conversion, so records already on screen don't move — converts mile distances, and drops all three columns. `weight` is kilos and `distance` kilometres, stated in the field name and nowhere else. Gone with them: `app/units.py`, `Unit`/`DistanceUnit`, `toKg`/`fromKg`/`displayWeight` (now a lone `showKg` that only rounds), and the `unidad`/`unidad_dist`/duplicate-`peso` CSV columns. The migration carries its own test, because it is the one change in the app that cannot be undone by re-running it: it destroys the provenance in the same transaction that reads it. |
| 2026-07-25 | The kg/lb and km/mi toggles are removed; everything is kilos | The toggle corrupted real data: on 21 Jul a mid-session flip stored a 90 lb pulldown as 90 kg, which showed up in Mejores marcas as `Jalón Neutro 90 kg × 15 · +87.4 kg` — a record that never happened, sitting on top of a genuine 40→55→70→90 lb progression. `weight_units.feature` had *predicted* it in its own opening line ("the toggle is sticky, so sooner or later I log a whole exercise in the wrong one") and answered with a relabel tool instead of removing the toggle — a tool that then hid itself whenever units were mixed, i.e. precisely after a flip. User: *"creo que es una feature que aporta más ruido que utilidad porque yo siempre registro en kg"*. Gone: both toggles, the sticky prefs, the relabel endpoint and its two scenarios. Kept for now: the `unit`/`weight_kg` columns, so the pounds already in the log stay readable — dropping them is a follow-up migration. |
| 2026-07-25 | The box actually searches, and Mejores marcas rows are the picker | User: *"cuando escribo dentro del box no pasa nada… escribir gemelo, y no pasa nada"*. Correct, and it was mine, accumulated: the field only fired on an exact full-name match, so `gemelo` never reached `Gemelo Máq.`; the only suggestion mechanism was a native `<datalist>`, which a phone never shows; and pressing go called the API with a name that does not exist, getting `[]` back and printing "no data to chart" — blaming the log for a typo. Dropping the chip row the day before removed the last way to browse without ever building the way to search. Now: substring matching with accents and case folded, matches listed as tappable rows, the right message for an unknown name, and — the user's own observation, *"abajo se renderiza todo"* — the Mejores marcas rows chart their lift on tap, so the list already on screen is the way in. |
| 2026-07-25 | Progreso drops the exercise-chip row: muscles filter, the box finds | User, on the scrolling rows shipped the day before: *"el scroll horizontal no deja ver los ejercicios"*. Correct, and the previous fix had applied one rule to two different things. Seven muscle groups are a closed memorised set — swiping past them costs nothing. Exercise names are what you are hunting for, so scrolling hides them and wrapping makes the picker taller than the chart it drives. Neither is acceptable, so the row goes: tapping a muscle already charts its top lift, and the search box reaches everything. Third and last representation of the same choice, removed. |
| 2026-07-24 | Progreso's search box stops mirroring the selection; chip rows scroll on one line | User: *"veo chips repetidos"*. `Progress.jsx` held one `name` state commented "search box + the currently charted lift" — two jobs, one variable — so the charted lift was printed as the card title (added the same day), as the field's value and as the active chip. Splitting `query` from `name` states it once. The wrapped chip rows were the other half: seven muscle chips and six lift chips piling into six rows of identical pills doing two different jobs, taller than the chart they drive. One swipeable line each. Same commit fixes a defect introduced with the tap-to-edit surfaces: they were missing from the `button:hover` opt-out list, so a set row filled amber under a mouse — exactly what `1efc3df` fixed for `.link-row`. |
| 2026-07-24 | Direct manipulation: tapping a thing edits it | User: *"puedo ahorrarme acciones de botones pulsando en los campos para editar directamente… y así con todo"*. The per-row `⋯` only ever held `Editar` and `Borrar` — a menu standing between the user and the row they had already pointed at, plus a permanent control on every row. Editing a set goes 2 taps → 1, `Borrar` moves inside the editor it belongs to, and the row gets its width back. Same for the workout title. (The chart title did too until 2026-08-20, when `Editar ejercicio` became the single door onto the exercise: tapping the title no longer renames.) Exercise card headers are the documented exception: that surface belongs to the fold. Also fixes a regression from the Progreso reorder — folding the corrections had taken the exercise name with them, leaving the chart card untitled. |
| 2026-07-24 | Progreso: chart first, picker under it, one path per job, corrections folded | Third screen, same audit. The chart sat below muscle chips + a text field + lift chips + a `Ver progreso` button, so the mechanism outranked the content it produces. The button was also half-dead: chips already charted on tap, so only free-typed names needed it — two paths for one job, one with a confirmation step. Picking a known lift now charts it immediately (the form still submits on Enter for a name nothing knows), and rename + Grupo fold behind `Corregir`, matching the exercise card. Export moves to the foot: it is the rarest thing on the screen. |
| 2026-07-24 | `previous marks` takes an `exclude_workout_id`; cards rebuilt on load fetch their marks | Only the add-exercise path ever fetched previous marks, so a workout reopened mid-session rebuilt every card with `previous: null` — "A batir" disappeared, and `prSetIds` fell back to comparing each set against the session's own running peak, awarding a PR to set 2 for beating set 1 while sitting far under the real record. A wrong record is worse than no record, and the Días resume work made reopening mid-workout the normal path rather than a rarity. The naive fix (just call the endpoint) is also wrong: it counts today's sets, so the mark to beat becomes today's best and nothing can ever beat it. Hence the exclusion, server-side. |
| 2026-07-22 | Folded digest names one real working set (`N series · [tope] W × R`), not ranges | First attempt made reps/weight independent ranges (`4 × 8–12 · 50–60 kg`), but decoupling them loses the pairing — you can't tell which weight went with which reps. Instead name a single real set: when all sets match, that pair speaks for all (`4 series · 25 kg × 15`); when they vary, show the hardest (top set by est. 1RM, the PR set) labelled `tope` so it isn't mistaken for the whole exercise (`4 series · tope 60 kg × 8`). Every token is real and paired; the full per-set breakdown lives in the open card. Same commit fixed the folded header so the digest always sits on its own right-aligned line under the name, instead of inline for short names and wrapped for long ones. |
| 2026-07-25 | Sets land on screen before the server answers; a pending set gets a muted dot, never a warning | Direct consequence of the *taps to a logged set* thesis: the taps were already down to one, but a `fetch` sat between the tap and the row, and the gym is a basement on a free tier that sleeps. The row now renders instantly and the rest clock starts on the tap. The new visual state is deliberately quiet — every set is pending for a second or two, so it is the normal case, not an error: full-strength numbers, no border, no banner, a 5px `--muted` dot that pulses (static under `prefers-reduced-motion`). Amber stays spent on the PR. A pending set is not editable (no server id yet) and the log button no longer disables itself, because a second tap means a second set. A failed request rolls the row back and says so; the retry queue that removes the rollback is the next step. |
| 2026-07-25 | One arrival per set, not one per app switch | The re-announcement shipped the day before fired on every `visibilitychange → hidden`, and hidden is not only "phone locked" — it is also "opened WhatsApp", "checked the music", "pulled down the shade". Re-arriving has to make a sound to count as an arrival, so the fix for an invisible notification became a banner interrupting whatever else the phone was doing. User: *"ni siquiera le he dado al botón y me salta mientras hago otras cosas"*. The right unit is the set, not the app switch: logging one buys exactly one arrival, spent by the first hide that follows, and the next has to be earned by lifting something. The cost is real and accepted — leave the app twice between sets and the second lock has no card on it, because the platform will not redraw what is already in the shade. Better a control that is missing sometimes than an alarm that fires while you are answering a message. |
| 2026-07-25 | The notification badge stops being the app icon | The small monochrome slot (status bar, and the circle on the notification itself) was pointed at `icon-192.png`, which is a full-bleed amber square with a white F knocked out of it. Android does not draw a badge as an image: it keeps the alpha silhouette, discards the colour and tints what is left. A square that is opaque edge to edge silhouettes as a square, so the F was never in it — a grey block sat where the mark should be. `badge-96.png` is the same F, white on transparent, nothing else, inset to the middle ~60% so a circular crop cannot clip it, and one notch bolder than the app icon because a hairline stem vanishes at 24dp. The large `icon` stays as it was: that slot *is* drawn as an image, and the amber square is the mark. |
| 2026-07-25 | The notification arrives a second time when the app is hidden | Last symptom standing, and the status line from the previous entry is what isolated it: with `Descanso: Sin` the notification was reported present (`ok`, `shown: 1`), sat in the shade with both buttons, and never appeared on the lock screen — while `Descanso terminado` always did. The difference between them is not the content, it is the *arrival time*: MIUI (user's Xiaomi 12 Pro) draws on a locked screen what arrives while locked and redraws nothing already in the shade. The end-of-rest alert qualified by accident; the notification born the instant you tap Registrar never could, since the phone is by definition unlocked and in your hand at that moment. So the page posts `rest-announce` on `visibilitychange → hidden` and the worker re-shows under the same tag with `renotify: true`. Hiding *is* the pocketing — no timer guessing at how long somebody takes to put a phone away, and no re-announcement when they never do. A rest that already ran out keeps saying `Descanso terminado` rather than having a passed deadline written back over it. |
| 2026-07-25 | The lock-screen notification reports back into the app | Three rounds of "it doesn't appear" and three different causes, none of them visible from the phone: a stale service worker, `silent: true`, and then nothing at all. The common factor was that the app could see none of its own feature — the notification is built on another thread and shown by the platform, so *worker never woke*, *worker threw*, *permission revoked*, and *Android dropped it* were four different bugs wearing the same face. The handover became a round trip (`MessageChannel`), the worker answers `{ ok, shown }` — `shown` from `getNotifications`, so `ok: true, shown: 0` isolates "the platform kept nothing" from every worker-side failure — and one muted line under the toggle names it, with the time of the last good one. Debug output would have been a console log nobody on a phone can read; this is the only evidence available to the person actually holding the device. |
| 2026-07-25 | The rest notification stops being `silent`; `renotify` carries the quiet instead | User, after it worked once: the notification reached the shade but never the lock screen, while YouTube Music's did. `silent: true` was the cause, and it was mine — set on the reasoning that every set puts this on screen, so it is the normal case rather than news. Android takes that literally: several skins (One UI among them) hide silent notifications from the lock screen by default, which is the one surface where this feature exists at all. `renotify: false` does the same job better — a replacement under the same tag does not re-alert, so it sounds once when it first appears in a session and then updates in silence, set after set, while `done` and the typed-set receipt still ask to be heard. Wanting it fully mute is a real preference and it belongs in Android's own per-site channel, not in a flag that costs the lock screen. General rule: politeness that hides a control is not politeness. |
| 2026-07-25 | Rest and lock-screen logging become two settings, not one | User: *"igual no quiero trackear los segundos de descanso pero sí quiero poder registrar las series sin entrar a la app"*. Correct, and the coupling was mine: the notification *was* the rest, so `Descanso: Sin` silently removed the `+1 serie` button as well. They are different wants. `Aviso de descanso` becomes **`Registrar sin abrir`** and stands on its own; the rest only decides whether the notification also carries a countdown and a buzz. `endsAt: null` is a first-class case in the worker, not a degraded one: the exercise becomes the title, the body is just the set, no timestamp, no alarm. Two consequences worth stating: skipping the rest no longer closes the notification (skipping a rest is not leaving the session, and the button is the reason it is there) — it is re-sent without its clock; and the wording moved off the wire entirely, since the worker has to rewrite it anyway the moment a different set is typed in. The old preference key is read once as the new one's default so nobody has to switch it on twice. |
| 2026-07-25 | The notification's second action becomes a text field; `Saltar` is dropped | Verified on the user's Android that the two buttons render, then: *"¿podría meter peso y repeticiones custom desde la notificación?"*. Yes — Chrome/Android supports `type: 'text'` actions, with the typed string arriving as `event.reply`. But `Notification.maxActions` is 2, so it costs a slot, and `Saltar` is the one that can be spared: swiping already dismisses the notification and the countdown ends by itself, whereas a pyramid or a drop set previously had no lock-screen path at all. The platform gives one field, not two, so the parser is deliberately generous about separators and deliberately unwilling to guess — a lone `12` is ambiguous between reps and weight, and an invented set is worse than a missing one. A rejection answers with the format, in a notification, because that is the only channel back to someone holding a locked phone. The typed set also becomes what `+1 serie` repeats from then on: on the way down a drop set, the next repeat is the weight you just named. |
| 2026-07-25 | The rest goes to the lock screen, and the screen stops going dark | Latency and signal were the first bottleneck (#47/#48) and they are gone; the one left is physical — pocket, wake, unlock, find the app, find the card, tap, pocket. So the rest timer becomes a notification with a `+1 serie` button, and a straight set is one tap on a locked phone. It has to live in the service worker, because the page is exactly what stops running when the screen goes off: the page hands over the set to repeat, the token and its own unsent count, and the worker owns the notification from there. Two rules keep the log honest — the worker **writes the set to disk before it goes near the network** (same order the outbox uses), and it **will not send while the page still has older sets queued**, because `set_index` is assigned in arrival order and a lock-screen set overtaking one from the app rewrites the session. Unsent sets are handed back to the page on the way in; the page's outbox stays the only thing allowed to drain. The other half is a screen Wake Lock while a session is open (on by default, off in the overflow), which removes the trip entirely while you're standing at the rack. Cardio is deliberately excluded: the interval you just ran is not the one you are about to run. Storage is the Cache API rather than IndexedDB — two small JSON blobs, the same eviction bucket, forty fewer lines. |
| 2026-07-25 | Nothing in a session may depend on the network being up right now | The optimistic row was honest only while the request eventually succeeded; underneath it, a set logged in a basement was still lost. Three caches make the session self-sufficient: an **outbox** (sets queued FIFO on disk before they are on screen, drained on launch / `online` / app-forward, never on a polling timer), a **workout cache** (one slot — without it `getWorkout` fails on reopen and the screen dead-ends while the queue holds sets for a session you can no longer see), and a **previous-marks cache**. Adding an exercise no longer fails on a dead network either. Two rules keep it honest: a set the server *judged and refused* (4xx that isn't 401) is dropped out loud, because retrying a 422 forever blocks every set behind it; and **cached marks may never award a record** — they were fetched excluding a different session, so they understate history, and a PR against an understated mark is a PR that never happened. The card shows the numbers and withholds the badge, with one muted line saying why. |
| 2026-07-26 | Cardio gets an amber-ring dot where a muscle dot would go | User: *"el círculo del ejercicio de cardio tiene que tener un borde color ámbar"*. Cardio has no muscle group, so the exercise-card header and the Días session row simply drew no dot at all for it — the one exercise kind with no colour cue. A second explicit exception to "amber is effort/PR only" (the first being the categorical muscle palette): `.dot-cardio` is a transparent circle with an amber *border*, not a fill, so it doesn't compete with the PR or CTA amber. Shown in the Entreno card header (`Workout.jsx`) and, since a cardio-only day still needs a mark, in the Días session row (`Days.jsx`) alongside the muscle dots. |
| 2026-08-01 | The period summary compares equal spans, and never averages a week it hasn't lived | User: *"veo las series y veo en negativo"*, on the 1st of a month. The card measured a period in progress against a finished one — one day of August against four weeks of July — so every group read as a collapse, which is a statement about the calendar and not about training. Three fixes, one idea: the comparison window is now the *matching stretch* of the previous period (nine days of month against the first nine of the month before, Wednesday against Wednesday), whole against whole only once both are closed; `weeksElapsed` floors at one **day** instead of one week, because taking the three days a month has managed and dividing them by seven was the arithmetic behind the collapse; and a month reports plain counts until it holds a full week, since 12 sets on the 1st extrapolates to 84/week — a number nobody has done. The subtitle names the span the numbers came from ("3.7 semanas", "6 días") while the period is open, and the footer says which stretch it compared against. Two silences went with it: a muscle you stopped training now holds its row at zero (*Espalda 0 series, −6*) instead of vanishing from the one card that asks "am I training what I think I'm training", and the sets no group claims — cardio by design, unrecognised lifts by accident — are stated under the bars, because otherwise they are volume in the total that colours no row and the arithmetic just looks broken. |
| 2026-08-01 | Series por músculo abre Progreso; el día se desglosa; la semana en curso se marca | Four changes, one idea: the weekly set count is the KPI and it was the hardest number on the app to reach. (1) The period summary moves from the foot of Progreso to the top — it was under the calendar, the ladder and the picker, three scrolls down on a phone, which is where you put something you don't expect to be read. (2) A Días session row stops being `nombre · ●● · 12 series` and becomes the same line over a per-muscle breakdown (`Pecho 6 · Tríceps 4 · Hombro 2`): the dots said *which* groups were touched and nothing about how much, so six sets of chest and one warm-up of shoulders drew the same mark as a real push session. Cardio and untagged sets keep their own entries, because the parts have to add up to the total on the row above. (3) The heatmap marks the column you are in with a 10% accent wash and its date in `--accent-ink` — today's cell was already outlined, but a 21px square cannot say which of ten weeks it belongs to, and the column *is* the unit. (4) The folded exercise digest drops "hoy" (`3 series · tope 80 kg × 8`): every card on that screen belongs to the session you are looking at, so the word separated nothing, and on a reopened or backfilled day it named the wrong one. It stays on the open card's set-list header, where its job is separating today's sets from the `Última vez` marks directly above them. |
| 2026-08-01 | Cada fila de series por músculo dice su banda, y lo que falta para la siguiente | The bar drew the reference — a tick at 10, full at 20 — but reading it meant decoding two tick positions against a fill, and every figure on the row was one you had already done. Each row now carries a state line under its bar: `en zona` (10–20), `sobre la zona` (>20), and when it is short, the gap rather than the total — `+4 a la zona`, `+2 al mínimo`. The gap is the only number here you can act on in the next session, and a muscle holding at zero finally says something (`+4 al mínimo`) instead of just drawing an empty bar. Stated in whatever unit the row prints, so a month's weekly average gets `+2.1 al mínimo` and not a monthly total measured against a weekly reference. No colour on it — a gap is neither a record nor a destructive act — so the rows with something owed are lifted to ink and the settled ones stay muted, the same hierarchy-not-colour rule the folded digest follows. It rides *inside* the bar's own column rather than on a second full-width line: a 8px bar in a row sized by its 0.8rem name has the slack, so nine rows cost ~45px instead of ~126. Nothing above 20 is called a peak or an excess — the research says returns fall off past the zone, not that more is wrong. |
| 2026-08-01 | Pierna se parte en Cuádriceps / Femoral / Gemelo, y la paleta pasa de 7 a 9 | Explicit reversal of the 2026-07-19 "keep it to these 7", approved by the user. The weekly-set reference needs a per-muscle number to mean something, and one "Pierna" bucket held squats, leg curls and calf raises at once: *Pierna 20 series* could be twenty sets of squats with the calves untouched — a figure you cannot hold against a reference and learn anything from. Glutes ride with the hamstrings under Femoral rather than taking a tenth slot, because the hinges that train one train the other and ten categorical hues stop separating cleanly. Two new hues (violet `#8046c8`/`#8b4bc0`, teal `#0093a8`/`#0089a0`); the old Pierna pink stays on Cuádriceps so the largest slice of existing history keeps its colour. Re-validated on the adjacent pairlist in both modes: all checks pass. |
| 2026-08-04 | El heatmap deja de ser un calendario: una fila por músculo, marcas binarias, ordenadas por abandono | User: *"importante también que la información que muestre en el heatmap y en la card de progreso no se solape"*. Las dos tarjetas codificaban la misma variable — series por músculo — y en la duplicada el resumen de periodo gana de calle: dice el número exacto, el objetivo y el delta, mientras la rejilla lo decía con opacidad, que no distingue 3 series de 6. Con el volumen fuera, los nueve tonos tenían que cargar solos con la identidad del músculo, lo que exige una leyenda de nueve chips que no cabe en una tarjeta de móvil (855px de scroll en 447 visibles, "Gemelo" cortado en el borde). La leyenda desbordada era el síntoma; la codificación, la causa. La dimensión categórica se va al eje Y, donde las etiquetas son gratis: una fila por músculo con su nombre en tinta, un día por columna. El color se queda (decisión del usuario) pero deja de ser portante — cabalga sobre una marca junto al nombre al que pertenece, que es exactamente el alcance para el que se aprobó la paleta. Las marcas son binarias porque "cuánto" es la dimensión de la otra tarjeta y decirlo dos veces es como acaban discrepando. Lo que queda es frecuencia, leída como densidad a lo largo de una fila, y el hueco al final de una — así que las filas se ordenan por ese hueco, el más largo arriba, y "qué entreno hoy" lo contesta el orden en vez de otro control. El track es de columnas `1fr`, no de celdas fijas: la ventana son semanas enteras cortadas en hoy (22–28 días según el día de la semana), y así llena el ancho de la tarjeta cualquiera que sea. Se van con ello la leyenda-filtro, la celda partida en diagonal, la rampa de opacidad `heat-v1..4` y el readout al tocar (el desglose por día ya vive en Días). Se queda intacto el subtítulo del resumen (`N entrenos · N series · 2 de 7 días`): con la rejilla ya no contando sesiones, `entrenos` no duplica nada, y `2 de 7 días` es el denominador de los números de su propia tarjeta, no una métrica de ritmo. |
| 2026-08-03 | El calendario empieza en tu primera semana entrenada, y se alinea a la izquierda | "Qué has entrenado" drew ten columns whether or not there was anything in them, so on a log that starts in July the card spent seven of its ten columns — most of its width on a phone — on weeks that predate the first workout. Ten weeks becomes a ceiling instead of a count: the leading run of untrained columns goes, the rest stays. Only the leading run, because a gap *between* two trained weeks is the answer to "did I skip one?", and closing it would sit non-adjacent weeks side by side while the hint under the grid still promises one column per week. An empty log keeps the current week alone — its today cell is the one you can still fill, and a card with no columns says nothing. The trim exposed a latent alignment bug: `.heat-cal` was `justify-content: center`, which cost nothing while the grid was always ten columns wide and filled the card, but floated a short grid into the middle of a card whose title, chips and hint are all flush left — opening a gutter where the weekday labels belong. Now `flex-start`. Centring a box of variable width against fixed left-aligned neighbours was the bug; the width was not. |
| 2026-08-04 | El entreno abre diciendo qué músculo sigue reciente, y "Última vez" fecha el día que entrenaste | Dos cambios sobre la misma pregunta: cuándo pasó esto. (1) Al abrir una sesión, una línea apagada sobre el formulario de añadir: `Entrenado hoy: Pecho · ayer: Femoral, Cuádriceps`. Va antes del formulario porque el momento de saberlo es antes de elegir qué añadir, no después. Sin color, sin icono y sin card — informa, no dictamina, la misma postura que toma la semana en curso; el ámbar sigue siendo de CTA y PR. Ausente del todo cuando no hay nada que decir, que es la mayoría de sesiones: un "todo recuperado" sería ruido en el sitio donde van los ejercicios. Agrupada por día en vez de por músculo, o una línea con todo de ayer repetiría la palabra por cada grupo. (2) La etiqueta `Última vez · hace 3 días` salía de `sets[0].created_at`, que es cuándo se escribió la fila, mientras el backend elegía esa sesión por `Day.date`. Coincidían mientras se registrara en el momento y se separaban en cuanto no. Contra datos reales el desfase era de 4 series sobre 277, todas de un día: latente, no visible, pero silencioso. `PreviousMarks` trae ahora `last_date`, el día del mismo `Day` con el que se eligió la sesión. La ventana de recuperación se define en días ("hoy o ayer") y no en horas por lo mismo: las 48 h de la evidencia son una aproximación, y calcularlas desde `created_at` habría comprado precisión falsa a cambio de un fallo silencioso cuando registras una sesión a posteriori. |
| 2026-08-05 | RPE se va, la nota sube al ejercicio, y `Corregir` pasa a ser `Editar ejercicio` | Usuario: *"los campos de RPE y Nota así como el de Corregir son poco útiles… el usuario apenas los ve y realmente no se usan"*. Los datos de producción lo confirman antes que ninguna opinión: sobre 277 series, **1** lleva RPE y **6** llevan nota. Y el RPE no alimentaba nada — se guardaba y ahí moría; `deload.js`, la barra de progreso y las marcas no lo miran. Un campo que nadie rellena y nada lee no es opcional, es peso muerto detrás de un desplegable. Fuera del formulario, fuera de la fila de serie, fuera del editor: la columna se queda en la BD y el CSV la sigue exportando, que es donde el único RPE histórico tiene sentido. La nota es otro caso: lo que la gente escribiría —el agarre, la altura del banco, el hombro que molesta— es verdad del ejercicio y no de una serie, así que escrita por serie desaparecía en el log de la semana siguiente. Sube a `exercises.note`, se muestra bajo el nombre en la tarjeta abierta, y se edita desde el mismo pliegue que corrige el músculo. Eso obliga a un desvío sobre el plan: `Corregir` iba a mostrarse solo en ejercicios sin clasificar, pero ahora es la única puerta a la nota, así que se queda siempre y se renombra `Editar ejercicio`, que es lo que hace. El saldo en pantalla es un control menos, no dos: la tarjeta abierta pierde la fila `+ RPE y nota` entera. La nota puntual sobrevive dentro del editor de la serie, que se abre tocando la serie de la que habla. |
| 2026-08-10 | La fila del día pierde el chevron: el borde derecho es sólo `⟳` | Desviación deliberada de la maqueta del handoff, que dibujaba `⟳ ›`. Medido en producción: el `›` era un `<span>` de 9×20 **fuera** del `<button>` de la fila, pegado a cero píxeles del `⟳` de 36×44. O sea, el único glifo que decía "entra por aquí" era la única zona muerta de la fila —nada al tocarla, la hoja de borrar al mantenerla— y fallar unos píxeles hacia la izquierda registraba un entreno. Una maqueta estática no puede enseñar eso: dibuja los dos glifos y ambos parecen controles. Quitarlo no cuesta función, sólo la pista de que la fila lleva a algún sitio, y **todas** las filas de esta lista llevan a algún sitio: la pista es redundante tras el primer uso, y quien contesta al dedo es el velo de `:active` — el mismo trato que este documento ya aceptó para las filas tocables de serie. El borde derecho pasa a tener un significado y uno solo. Con ello, la columna del `⟳` se reserva también donde no hay botón (`.day-repeat-empty`): sin el hueco, la fila de la sesión en curso se estiraba 48px más a la derecha que las demás y su contador se salía de una columna de cifras tabulares alineadas a la derecha, que es justo para lo que se ponen en mono. |
| 2026-08-08 | Días se lee como una semana de entrenamiento: 8 cambios del handoff de rediseño | Implementación de `design_handoff_dias_redesign`, sobre el cambio de la fila del día del mismo día. La pantalla estaba disciplinada pero le faltaba *estructura por encima de la fila*: nada decía en qué semana estabas, nada mostraba los días saltados, y la altura de cada fila dependía de cuántos grupos tocó, así que la lista no tenía ritmo que escanear. (1) Regla de semana con totales (`ESTA SEMANA · 3 DÍAS · 50 SERIES`), calculada en cliente sobre lo que ya devuelve `listDays()`; semana ISO lunes–domingo. (2) `HOY` se va: tres señales para un hecho, y el chip añadía una tercera línea al gutter. Quedan el filete —ahora `2px solid var(--accent)`— y la fecha en tinta; la atención liberada va a `● EN CURSO`, el único estado que la lista no sabía expresar, en el hueco de la duración. (3) Marcadores de descanso, ámbar discontinuo, sólo en la semana en curso. (4) El desglose pasa a *seam* proporcional de 56×4px: mismo dato, altura constante, y el color sigue cabalgando una marca. Cardio va rayado en `--muted` porque no es un músculo. (5) Un solo CTA (`Continuar entreno`, sin el nombre de la sesión, que ya lo dice la fila) y `Anotar otra fecha` como enlace quieto; el formulario de retro-fecha pasa a hoja inferior en vez de desplegarse sobre la lista. (6) `Repetir` sube a la fila como `⟳` de 44px y el `⋯` desaparece con su tercera columna; `Borrar día` pasa a pulsación larga, conservando los dos toques. (7) El filete de día sube a `color-mix(text 17%)` — a `--border` pesaba lo mismo que la línea entre dos series de un mismo ejercicio — y el sello de fecha parte tinta/apagado. (8) `Salir` de 13.6px `--muted` a 15px `--text` con área táctil de 44px: lo silencioso había llegado a ilegible, en la esquina más difícil de alcanzar con una mano. Dos añadidos de formato: `sessionMinutes` imprime `58′` / `64′` (minutos totales con primo) porque una columna de duraciones tiene que mantener un ancho y seguir siendo un número — `1h 05` se queda en la cabecera de la sesión, donde hay una sola; y `20 series` pasa a `20 SER`, porque la palabra repetida en cada fila era ruido. Tres defectos encontrados al verificarlo en el navegador y no en los tests: `.sets li` trae `flex-wrap: wrap` y `.link-row` es `width: 100%`, así que `⟳` y `›` caían a una segunda línea bajo cada día; anular `.link-row::after` empataba en especificidad y perdía por orden, dibujando dos chevrones; y `.sheet-item` no estaba en la lista de exclusión de `button:hover`, así que `Borrar día` se rellenaba de ámbar con el texto en rojo encima — tercera vez que esa lista hay que ampliarla para un botón fantasma nuevo. |
| 2026-08-10 | Una semana sin nada dentro no dibuja filas: dice lo que es y entrega el cierre de la anterior | Estado real de la cuenta un lunes por la mañana, que es uno de cada siete días. Con la semana a cero la tarjeta seguía dibujando las nueve filas —un músculo callado conserva su fila— y cada una imprimía toda su banda como déficit: `faltan 8`, `faltan 10`, `faltan 4`… nueve reproches sobre una semana que nadie ha vivido, justo lo que la entrada del 2026-08-05 prohíbe (*"nunca mientras la semana corre"*). Pero la alternativa obvia —no decir nada— es el otro fallo, y es el que estaba desplegado: la pantalla que existe para medir la semana no mencionaba la semana en la que estás. Así que las filas se van y en su hueco van tres frases, la primera en tinta: `La semana aún no tiene series.` Debajo, lo único que hay en pantalla que es real y definitivo — el cierre de la semana pasada (`La pasada cerró con 44 series en 4 entrenos.`) y qué músculos terminaron por debajo de su banda, con su punto de color al lado (`Cerraron bajo su zona ● Cuádriceps ● Gemelo`, las cuatro mayores y `y N más`). Esos dos son la respuesta a "qué toca hoy" y están dichos en la moneda de esta tarjeta —series contra banda—, que es lo que la separa de Ritmo por músculo, que contesta lo mismo con frecuencia. El subtítulo pierde los ceros (`0 entrenos · 0 series`) y conserva el denominador, `1 de 7 días`, que es la razón entera de que no se deba nada todavía. Una semana cerrada sin entrenar dice `Semana sin entrenar.` y pierde la línea `Semana corta`: cero series no es media semana típica, es ninguna. Y una cuenta sin historial no ve una semana en absoluto — sin flechas, sin `Mes`, sin subtítulo, sólo `Todavía no hay series registradas.` sobre una línea que dice en qué se va a convertir la tarjeta. Nueve pistas vacías son la peor primera pantalla posible y "le debes 6 series al pecho" es una frase rara que decirle a alguien que no ha registrado una serie en su vida. Se arregla de paso una mentira de carga: `days` es `[]` mientras la petición vuelve, la misma forma que tiene una cuenta nueva para siempre, así que la tarjeta espera a que el log conteste antes de declarar nada vacío. |
| 2026-08-10 | Un músculo callado conserva su fila ocho semanas, no una | La semilla de filas a cero salía del periodo inmediatamente anterior, así que un grupo que dejabas de entrenar aguantaba exactamente una semana de silencio y desaparecía a la segunda — que es la primera en la que la ausencia significa algo. La fila se esfumaba justo cuando adquiría algo que decir, de la única tarjeta que pregunta "¿estoy entrenando lo que creo que entreno?". Pasa a ocho semanas, la misma ventana que `typicalWeekSets` y `deloadTargets` ya llaman "tu normal reciente". Sigue acotada, y no "desde siempre", porque una serie mal etiquetada en marzo no puede clavar una fila vacía en la tarjeta para el resto de la vida del log; nueve grupos es el techo en cualquier caso. |
| 2026-08-08 | La fecha del día baja al margen izquierdo; el desglose señala el músculo dominante | Tres cosas sobre la misma fila. (1) Un defecto: `.day-sessions { margin-top: 0 }` estaba escrito 500 líneas por encima de `.sets { margin: 0.9rem 0 0 }` con la misma especificidad, así que perdía la cascada, y encima el padding de fila se pagaba dos veces (`.sets li` + `.link-row`). Eran ~32px de nada entre una fecha y su sesión, y en pantalla cabían 4 días donde caben 6. (2) La regla horizontal que iba de la fecha al `⋯` cortaba entre la fecha y lo que fecha, así que se leía como separador *sobre* la sesión. La fecha pasa a un gutter mono de 3.6rem, la sesión cuelga a su derecha y la línea que separa días va sobre el bloque entero — hoy la lleva en ámbar, que es lo que perdió al desaparecer `.day-line`. (3) Cuatro grupos impresos al mismo peso obligan a sumar para saber de qué fue el día: el mayor sube a tinta (`is-top`) y el resto se queda apagado, número incluido, porque etiqueta y cifra son un solo token. Nada sube cuando todos empatan — marcar todos es no marcar ninguno, y un día full body leyéndose plano es la lectura honesta. Jerarquía, no color: los puntos ya llevan el músculo. Se probó un `·` literal entre pares y se quitó: la fila envuelve, y un separador en todos menos el último deja uno colgando al final de la línea partida. La distancia es el separador (0.9rem entre pares contra 0.3rem dentro de uno). También `20 series · 41 min` deja de ser una cadena mono única: el contador es lo que se escanea a lo largo de una semana y va en tinta, la duración es contexto y baja a 0.75rem apagado. |
| 2026-08-05 | Una semana corta lo dice una vez, y la descarga también calla el delta | La tarjeta trataba cualquier semana floja como un suspenso repetido: `+7 a la zona` en cada fila más el delta rojo al lado, dieciocho marcas de fallo para una semana que igual fue gripe que dejadez — y ninguna accionable, porque la semana ya terminó. Dos arreglos. (1) La descarga silenciaba las palabras pero no el delta, que según este mismo documento es *lo único de la fila que lleva color* y por tanto la marca más ruidosa de las dos: se quitaba el reproche escrito y se dejaban nueve números rojos diciendo lo mismo. Además no informa de nada, porque una descarga está definida como menos que la semana anterior — ese delta reporta una decisión, no un resultado. (2) Una semana cerrada por debajo de la mitad de tu semana típica recibe una sola línea, `Semana corta · 9 series, la mitad de tu semana típica`, y las filas callan del todo: sin `faltan N` y sin delta. La fracción es la más cercana de cuatro (mitad / tercio / cuarto / menos de un cuarto) porque por construcción siempre está por debajo de la mitad y decir "la mitad" cuando es un cuarto sería falso. Umbral en la mitad y no en el tercio: el tercio es el número de la descarga, que es un plan, y esto solo describe. Un umbral visible es preferible a nueve implícitos, aunque cualquier umbral aquí sea una decisión de gusto. Nunca en el mes —cuatro o cinco semanas con una floja dentro es un mes—, nunca mientras la semana corre, y nunca sobre una descarga, que ya se explica con sus propias palabras. |
| 2026-08-10 | La fila de músculo invierte su jerarquía: el número manda, el nombre acompaña, y el delta se va | La tarjeta existe para decir cuántas series lleva ese músculo esta semana, y esa cifra era el token más pequeño y más apagado de la fila: `0.74rem` en `--muted` bajo un nombre de `0.82rem/600` en tinta, a ~250px de la aguja que la explica y con la columna del delta (74px, un 19% del ancho) en medio. Pasa a `1.4rem/600` en Geist Mono tabular, tinta, pegada al track por la derecha —orden de hoja de especificaciones: etiqueta a la izquierda, valor a la derecha, track detrás— y el nombre baja a Meta (`0.85rem/400`), que es lo que es: identidad, no titular. **El delta semana-contra-semana se va de la fila.** Contesta otra pregunta que la de la banda, se llevaba la columna más ancha de las tres —la mayor parte gastada en un encabezado que explicaba contra qué tramo comparaba— y a media semana se imprimía en gris justamente porque dos tramos sin cerrar no concluyen nada. Los 83px liberados van al track, que pasa de ~183 a 237px. La comparación sigue calculada en `stats.js`; sólo deja de dibujarse aquí. Con ella se van `.sum-delta`, `has-delta` y el encabezado `vs. …`. Tres arreglos más en la misma pasada. (1) **Contraste, medido y en los dos temas.** El borde de la franja y la cola son componentes no textuales que cargan con todo el mensaje, así que el suelo es 3:1 contra la tarjeta —la razón que nadie había medido, porque la ronda anterior optimizó relleno-contra-eje. Al 38%/34% daban 3.34/2.93 en oscuro y **2.40/2.16** en claro, y el claro no se había mirado nunca. Al 55% de la tinta miden 5.55 y 3.95. El relleno sube de 15% a 18% (sin suelo: los bordes llevan el límite). (2) **Escala tipográfica**: `0.74/0.66/0.62rem` no estaban en la escala de este documento, cuyo tamaño menor es Label 12.8px. Ahora `1.4rem` la cifra, `0.85rem` nombre y pies, `0.8rem` estado y encabezados. (3) **44px**: la flecha de periodo medía 32px de ancho y el chip `Mes` 30 de alto. | 
| 2026-08-10 | La aguja fuera de la franja lleva un caret; el pie deja de enseñar a leer el dibujo | Dos casos que la posición sola no puede resolver, y son los que produce una semana real: Cuádriceps a 8.5 contra un MEV de 8 cae ~3px dentro de la franja, y Gemelo a 17 contra un MRV de 16 cae ~4px fuera. Idénticos en pantalla, distinguibles sólo leyendo la cifra —que es exactamente el trabajo que la fila promete ahorrarte—, y la cola que los separaría mide menos que el ancho de la aguja. La aguja lo dice ahora ella misma: fuera de la franja le crece un caret apuntando de vuelta a la franja, forma y no distancia, legible con cualquier hueco, y encima redundante con la dirección. Sin color, tinta como todo lo demás del track. El pie pierde una de sus tres líneas: *"por debajo la marca se sale por la izquierda, por encima por la derecha"* enseñaba a leer un dibujo que ya has leído, y necesitarla es la acusación. Quedan dos frases, las dos cosas que el track no puede decir: que la franja es el margen de **ese** músculo y no un número compartido (`La franja es el margen productivo de ese músculo: cada uno tiene el suyo.`), y cómo cuenta un compuesto (`Un músculo secundario cuenta media serie.`). Corrección de documentación de la misma pasada: la entrada del 2026-08-05 decía que las filas de una semana corta caían a una forma neutra `9 de 10` "que la semana en curso ya usaba" — esa forma no existe ni existió en el código. La semana en curso imprime `faltan N` en apagado (el hueco es el único número accionable mientras la semana corre; el veredicto en tinta espera a que cierre) y una semana corta calla del todo. La entrada queda corregida a lo que hace el código. |
| 2026-08-11 | La cabecera dice de qué semana habla, y todo lo que hay en esa línea va en la unidad de las filas | El subtítulo soldaba tres hechos al mismo peso —`1 entreno · 109 series · 1 de 7 días`— y el tercero es el único que decide cómo leer los otros dos: sin él, nueve filas de cuentas se leen como una semana terminada. Era además el más apagado y el último de la línea. Pasa a una línea en dos registros: delante, en tinta y en Geist Mono tabular, **el denominador y nunca la unidad** (`Día 2 de 7` mientras la semana corre, `1.6 semanas` en el mes); detrás, apagado, las cuentas. `3 de 7 días` además mentía de forma sutil: pegado a `2 entrenos` se lee como tres días *entrenados*, y son días *transcurridos*. Lo que el marcador aporta y nada más en pantalla puede aportar es **la fracción** —un martes contra un domingo—, que es lo que decide cómo leer un `faltan 10`; se lo gana sobre todo en la semana en blanco, donde no hay filas que lo digan de otra forma. Con `Mes`, el marcador imprime el tramo (`1.6 semanas`) y no la palabra "media": el `/sem` que cabalga cada cifra y el encabezado `media/sem` sobre las filas ya lo dicen, y sobre las cifras en vez de al lado. **Las cuentas se imprimen en la unidad en la que se imprimen las filas.** Dejadas como totales del mes quedaban detrás de `Media de 1.6 semanas` unidas por el mismo `·` que las une entre sí, así que el modificador les alcanzaba hacia delante y `4 entrenos` se leía como cuatro sesiones *a la semana* cuando el ritmo real era 2.5. `193 series` se autocorrige por absurdo; cuatro entrenos por semana no —es una semana normal—. Ningún separador arregla eso de forma fiable, así que lo arregla el registro: con `/sem` en cada cifra no queda nada sobre lo que el marcador pueda alcanzar mal. Queda `1.6 semanas · 2.5 entrenos/sem · 122.8 series/sem`, una sola línea a 430px. Se va con ello el pie `Mes en curso — la referencia es por semana completa.`: era el tercer sitio de la misma tarjeta diciendo "esto son medias semanales" y el más débil de los tres, porque iba *detrás* de las filas que pretendía condicionar —el error del chip `HOY`, una pantalla más allá—. Una semana cerrada sigue sin marcador. **Dos correcciones al razonamiento de la ronda anterior, que estaba mal aunque la decisión fuera buena.** (1) No es el `›` deshabilitado lo que dice que una semana está cerrada: medido, el `›` se deshabilita en el índice 0, o sea sobre la semana **en curso**, y al 0.35 de alfa compone 1.93 en oscuro y 1.64 en claro —invisible en ambos—. Lo que carga con el cierre es el título de la nav pasando de `Esta semana` a `3–9 ago`, más los veredictos de las filas pasando de apagado a tinta. (2) `Día 2 de 7` no es "lo único que impide leer nueve filas de cuentas como una semana terminada": `Esta semana` en la nav lo dice también y `faltan N` es una tercera pista. Lo que aporta en exclusiva es la fracción, que es otra cosa. |
| 2026-08-11 | Una semana de solo cardio no son nueve reproches: es una frase y sus cuentas | Defecto encontrado bajo una resolución de merge, y sólo importando `stats.js` en Node —lo que lo convierte en la mejor prueba de que un estado sin caso de banco es un estado que nadie vuelve a mirar—. La tarjeta decidía "aquí no hay nada que dibujar" con `rows.length === 0 || sets === 0`, y una semana en la que sólo corriste no cumple ninguna de las dos: el cardio no tiene grupo muscular por diseño, así que `counts` vuelve vacío, pero cualquiera que haya levantado algo en las ocho semanas anteriores recibe las nueve filas sembradas a cero (2026-08-10, la ventana que P4 amplió de un periodo a ocho semanas —correcto para una semana normal y justo lo que hace absurda a ésta—), y `sets` está por encima de cero porque las series de cardio son series. Resultado: nueve carriles imprimiendo toda su banda como déficit sobre una semana en la que sí entrenaste. Exactamente los "nueve reproches" que prohíbe la entrada del 2026-08-10, por una puerta que esa entrada no cerró. La condición pasa a ser una sola y la que de verdad importa: **una fila se dibuja cuando tiene volumen dentro** (`rows.some(r => r.sets > 0)`). Cubre los tres casos —sin filas, sin series, y series sin clasificar— porque los tres son el mismo. "No se clasificó nada" y "no pasó nada" son frases distintas, así que la primera conserva sus cuentas: `Día 2 de 7 · 2 entrenos · 4 series` sobre `Ninguna serie con músculo asignado.`, y debajo el mismo traspaso que recibe cualquier semana sin filas (`La pasada cerró con 44 series en 4 entrenos.` y quién cerró bajo su zona). El pie `4 series sin músculo asignado` desaparece en ese caso: sin filas encima no es una nota al pie, es la misma frase dicha dos veces. Nace con su caso de banco, `?harness=volume&caso=cardio`. |
| 2026-08-11 | El dibujo se llevó su pie de foto: Días dice que la zona es de cada músculo | La pantalla que abre la app dibuja nueve carriles y la palabra `zona`, y la única frase que explica qué es esa franja vivía en Progreso, que es la pantalla a la que llegas *segundo*. Nueve rayas al mismo x sobre la misma rejilla de nueve filas se leen como un 10–20 compartido, y bajo esa lectura la semana normal se contradice sola: en `caso=lunes`, `Core 1.5` cae dentro de la franja y `Pecho 4` dice `faltan 2` —imposible si la escala fuera una—. Así que baja a Días la línea que ningún track puede dibujar, en la versión de una sola línea que cabe: **`La zona es la de cada músculo, no la misma para todos.`** Dice `zona` y no `franja` porque `zona` es la palabra impresa sobre el track de esa pantalla; la segunda frase del pie de Progreso (`Un músculo secundario cuenta media serie.`) se queda allí, porque es aritmética que se consulta y no cambia cómo se lee el dibujo. Y hace un segundo trabajo: **es la costura**. `.sum-rows` terminaba a 0px del primer `.day-block`, así que el `2px solid var(--accent)` de hoy —la única línea horizontal con color de la pantalla— se leía como el borde inferior de la tabla de volumen en vez de como el sello de fecha de ese día, y dos listas que se escanean a velocidades completamente distintas no tenían nada entre medias. Prosa en la cara de texto separa mejor que un hueco: cambia el registro, no sólo la distancia. Cuesta 36px, pegada arriba (0.4rem) y suelta abajo (0.625rem), y salen de la lista de días, que es el reparto que esta pantalla justifica. Ausente cuando no hay filas que anotar (semana en blanco, semana de solo cardio, cuenta nueva): un pie que explica un dibujo que no está es peor que ningún pie. En una semana marcada como descarga manda el texto de la descarga, porque la banda contra la que se mide no es la de referencia. | 
| 2026-08-11 | `● EN CURSO` pasa la AA en claro, y `Anotar otra fecha` mide 44px | Dos defectos de la misma pantalla, ambos medidos y ninguno visible en una captura. (1) **Contraste.** El chip `● EN CURSO` es texto pequeño —suelo 4.5:1— y en claro daba **3.76**: `--accent-ink` `#c2440f` sobre una píldora de ámbar al 16% que compone `#f1d9cc`. El relleno se estaba comiendo justo el contraste que `--accent-ink` compra: ese token está definido contra el fondo de papel, y teñir el suelo *hacia* la tinta es cómo se gasta. En claro la píldora deja de ser un lavado y pasa a ser una ficha: `--surface` de fondo (**5.09** contra la misma tinta) con el ámbar en el canto como anillo `inset` en vez de en el relleno —a plena intensidad y no al 45%, porque al 45% componía 1.79 contra los dos lados y un componente no textual tiene suelo de 3:1; `--accent` mide 3.70 contra la ficha y 3.31 contra el papel—. Oscuro no se toca: **5.64** sobre `#321b13`, y la regla se escribe como override en `prefers-color-scheme: dark` y no al revés, porque ese es el bloque que los bancos reinyectan para forzar tema. De paso el tamaño sube de `0.656rem` (10.5px, fuera de la escala de este documento por abajo) a Label 12.8px; con `line-height: 1` la píldora mide 14.8px contra los 15px de antes, así que la fila no se mueve (91.38px medidos antes y después; la entrada decía 93.06, que era una medida anterior a la pasada de tipografía y se quedó sin actualizar). (2) **44px.** `Anotar otra fecha` medía 398×36 clavado bajo la CTA, o sea un blanco corto en la esquina donde descansa el pulgar. Los 8px que faltaban salen del `padding-bottom` de la barra y no de su altura: la barra está anclada abajo, así que crecerla habría subido la CTA, que está medida en 780–832 en los seis casos. La etiqueta acaba 4px más abajo y más separada del botón de arriba, que es la otra mitad de la misma queja. **Corrección del registro:** el mensaje de commit de `7485996` dice que "las nueve filas y dos días caben sin hacer scroll" a 430x932. Es falso. Lo que cabe (84→603) son las nueve filas, la regla de semana y la cabecera; el `scrollHeight` medido antes de esta pasada era 1169 en `lunes` y 1262 en `llena` contra 932, y con el pie de foto dentro es 1201 / 1384 / 1240 (`lunes` / `llena` / `intacto`) —la cifra de `llena` se anotó mal la primera vez, 1298, y son 86px más—. La segunda sesión y la CTA no caben; la CTA parecía caber porque está fija. No es un defecto —el recorrido de scroll son ~330px y la pantalla se lee bien— pero la afirmación no era cierta. | 
| 2026-08-16 | La marca deja de ser una mancuerna y pasa a ser la retícula que crece | Llega el kit de marca (`brand/`) y con él una identidad que la app puede pintar con sus propios tokens en vez de con una imagen: cuadrados que crecen hacia la esquina superior derecha, la de arriba a la derecha al 100 % y en ámbar. Tres consecuencias en pantalla. (1) **El isotipo del header pasa a SVG en línea.** `mark.png` era un PNG de tinta fija, así que en tema oscuro dependía de que el recorte llevara ya el color correcto; ahora la tinta es `currentColor` (hereda `--text`) y la celda ámbar es `var(--accent)`, de modo que la marca cambia con el tema por construcción y no por tener dos ficheros. El kit y este documento comparten los mismos valores —`#16181b`/`#e4571b` en claro, `#f2f3f5`/`#ff6a2c` en oscuro—, que es lo que hace posible atarla a tokens sin desviarse de la marca. (2) **Va la retícula 3×3, no la 4×4.** El kit pone el suelo de la 4×4 en 24 px y el isotipo del header mide 20.2 medidos (0.79em sobre un `h1` de 25.6px, la proporción del lockup). A ese tamaño los cuadrados más pequeños de la 4×4 caen por debajo de 1.5px y la marca se lee como una mancha de puntos, que es exactamente lo que se vio en la primera pasada antes de mirarla en pantalla. (3) **Se va la I capital de `fitIt`.** Estaba ahí para que una letra hiciera eco del icono de barra y discos; muerto el icono, la letra sostiene un chiste que ya no existe, y el kit fija el nombre en una sola caja y un solo peso. El tracking pasa de −0.0375em a −0.055em, que es el del lockup. El lockup vivía copiado en App, Login y Register; ahora es `Wordmark.jsx`, una vez. Los PNG servidos se generan desde los SVG del kit con `frontend/tools/make_icons.py` (Pillow, sin cairo ni ImageMagick: los SVG son sólo rectángulos), y con ellos llega un icono `maskable` aparte: el del kit lleva esquinas redondeadas y Android le aplica encima su propia máscara, así que declararlo `any maskable` como estaba lo redondeaba dos veces y asomaba el fondo del lanzador. El favicon pasa a SVG con la tinta atada a `prefers-color-scheme` —en una barra de pestañas oscura el `#16181b` del kit desaparece— con el PNG de 64 como fallback. |
| 2026-08-24 | `--danger` sube en los dos temas: dark `#EF4444`→`#F87171`, claro `#DC2626`→`#CE1F1F` | El rojo destructivo llevaba meses suspendiendo la AA en los dos temas, y **peor al tocarlo que en reposo**. Medido sobre el color realmente pintado, no sobre el token: en oscuro `#EF4444` da **4,345** sobre `--surface-raised` y **3,676** bajo el velo de `:hover` (6 % de `--text`); en claro `#DC2626` da **4,319** sobre el papel. Lo de claro había pasado siempre porque se comprobó contra blanco puro (4,829) y el fondo de tema claro de este documento es papel cálido `#F4F2EE` — un token validado contra el fondo equivocado suspende en silencio. Y el suelo es 4,5 y no 3: `Eliminar ejercicio` va a 16 px/600, que no es «large text» para WCAG. Los nuevos: oscuro 5,911 en reposo y 5,001 en hover; claro 5,469 sobre blanco, 4,891 sobre papel y 4,842 en hover. Barrido de los ocho usos de `--danger`: seis son tinta sobre una superficie (`.set-delete`, `.head-menu-danger`, `.secondary.delete-exercise`, `.sheet-danger`, `.editor-row-danger`, `.alert`) y todos mejoran; dos son velos sin texto encima (fondos al 10–12 %, bordes al 25–35 %) y no cambian de veredicto. El único que empeora es el noveno sitio, el **relleno**: `.dialog-actions .danger`, blanco clavado sobre el rojo, que en oscuro cae de 3,769 a 2,766 — un uso que ya suspendía y que ninguna prueba miraba, porque vive en una hoja modal y las de contraste recorren el panel del editor. Se arregla con un token nuevo, `--on-danger`, hermano de `--on-accent`: blanco en claro (5,469 sobre `#CE1F1F`) y tinta `#0B0C0E` en oscuro (7,079 sobre `#F87171`, 5,233 sobre su hover). |
| 2026-09-26 | Escala tipográfica cerrada y vigilada; «← Días» deja de ser relleno | Auditoría de prod contra este documento: el color se cumplía entero, la tipografía no — 26 tamaños distintos en `styles.css` donde la tabla define 8, y texto en minúscula por debajo de Label en cuatro pantallas (etiqueta de músculo 11,52 px, chips de serie 12,48, `20 d` y meses del ritmo 11,52/10,88, `+ añadir` 12), más sellos a 10,4 en lugar de Micro. Se colapsan las 76 declaraciones: prosa pequeña a Label, sellos a Micro, la deriva de 14–15 px a Body o Meta según sea contenido o nota, 1,05–1,35 a Title o Big stat. Entra un paso nuevo, **Display figure 2,6rem**, porque ya existía dos veces (objetivo de hoy, kcal) y la cifra del arranque en frío estaba a 2,3 sin razón. Los glifos quedan fuera de la escala por nombre, y `typeScale.test.js` hace que el próximo tamaño suelto rompa el build en lugar de esperar a otra auditoría. La cifra de kcal pasa de `--accent` a `--accent-ink`: es texto, y en papel el ámbar como texto es el hondo. «← Días» deja el relleno ámbar que se le dio en #25: con él, la pantalla del entreno tenía tres rellenos ámbar y volver pesaba igual que registrar una serie; ahora es tinta ámbar con marco tenue. `success`/`warning` salen del documento: nunca fueron tokens. |
| 2026-09-26 | Widgets y notificación nativa rediseñados | Consulta de diseño con el usuario (17 iteraciones, vistas previas en `~/.gstack/.../widgets-20260926/`). Tesis «una serie, un toque»: un solo relleno ámbar por superficie. El ruido se midió y se redujo por agrupación, no quitando datos: los seis `−`/`+` sueltos pasan a un bloque de ajuste de una pieza con el `+1` como extremo (siete cajas con borde → cuatro, tres marcas ámbar → una). Sin botón de saltar: al pasarse del descanso el número pasa a `--accent-ink` y cuenta `+00:12`, sin añadir un tono de aviso. Terminar, aro `--danger`. «Sin entreno» gana una segunda pantalla de pasos contra un objetivo nuevo (`/ 10.000`, barra y `Media semanal`), y se cambia tocando los puntitos porque el launcher se queda el deslizamiento lateral. La notificación pasa a diseño propio con el mismo bloque (N4): se pierde escribir desde fuera de la app y la isla de HyperOS, a cambio del tiempo grande hoy. Se descartó convertir este archivo al formato abierto de gstack: la conversión automática inventaba tokens y recuperaba `#EF4444`, retirado por contraste. |
| 2026-09-27 | Cuarta pestaña: `Perfil`, y Comida se queda con el registro | Pedido del usuario al buscar el peso en el formulario del objetivo y no encontrarlo: «la pantalla de comida es solo registro; todo lo que sean ajustes, a una pestaña de perfil». Los ajustes estaban repartidos por tres sitios —el objetivo, el reparto de macros y `Tus reglas` en un cajón `Objetivo diario` de Comida; el peso en Progreso; el descanso y `Pantalla activa` en el `⋯` de Entreno— y Comida mezclaba registrar con ajustar. Ahora la barra tiene cuatro pestañas, `Días · Progreso · Comida · Perfil` (108 px cada una a 430, mismo alto de 56), con el isotipo `◍` en mono como los otros tres. Perfil apila, por este orden, la tarjeta `Peso` (entera: anotar y tendencia; sale de Progreso), `Objetivo` (la propuesta de kcal con sus datos y `Pasos al día`), `Reparto` (proteína, hidratos y grasa, con el total derivado; el botón pasa de `Guardar objetivos` a `Guardar reparto`), `Reglas` (el botón `Tus reglas`, que abre la misma pantalla) y `Entreno` (`Descanso` y `Pantalla activa`, los mismos segmentados que había en el menú), y al final `Salir`, que deja la cabecera: es lo más raro que se hace. Comida pierde la fila `Objetivo diario` y sus hojas; la tarjeta de macros sigue comparando con el objetivo del perfil y los avisos de reglas siguen saliendo, porque son registro. El `⋯` de Entreno se queda con lo que actúa sobre la sesión (`Terminar entreno`, `Borrar entreno`). Consecuencia aceptada: el descanso ya no se cambia a mitad de sesión sin salir de Entreno. |
| 2026-09-27 | `Reparto` pasa a `Macros`, y los gramos salen de la propuesta | El usuario no entendía «Reparto»: eran dos pasos sueltos —las kcal se aceptaban arriba y los gramos se tecleaban abajo— con un aviso de desfase entre ellos. Ahora la propuesta de Objetivo trae sus gramos en una línea mono bajo la procedencia (`Proteína 156 g · Hidratos 332 g · Grasa 72 g`: 2 g/kg de proteína, 25 % de las kcal en grasa, el resto hidratos; `reparto_macros` en `nutrition.py`) y `Aceptar` fija las kcal y los gramos a la vez. La tarjeta se llama `Macros`, lleva una línea que dice qué es (`Cuántos gramos de proteína, hidratos y grasa suman tus kcal.`) y su botón es `Guardar macros`; sigue siendo editable. El aviso de desfase sube su umbral de 1 a 10 kcal: por debajo es el redondeo a gramos enteros. En la tarjeta de peso, el campo pasa de `Peso de hoy` a `Peso`. |
| 2026-09-27 | Fuera la tarjeta `Macros`: se aceptan con las kcal | El usuario: «prefiero no decidir sobre los macros, con la tarjeta de arriba me vale». Tres tarjetas para una sola decisión (cuánto comer) eran dos de más: Objetivo ya enseña los gramos de la propuesta y `Aceptar` los fija con las kcal. Perfil queda en Peso · Objetivo · Reglas · Entreno · Salir. De paso, guardar un peso vuelve a pedir la propuesta (`Weight onSaved` → `Objetivo refresh`): sin eso, la cifra que había que aceptar era la del peso anterior hasta salir de Perfil. |
| 2026-09-27 | El editor de ejercicio vuelve a ser una hoja, y «Eliminar» en Entreno sólo quita de la sesión | El panel en sitio ganó a la hoja cuando la app era una PWA: no apagaba nada y no movía la columna. Para lograrlo medía la página en cada scroll y marcaba `inert` lo que tapaba, y en la APK esa medida peleaba con el sistema: el `<select>` del grupo abría el selector nativo, el viewport cambiaba, el panel se recolocaba y el selector se quedaba parpadeando. El usuario pidió rediseñarlo para nativo y eligió la hoja inferior. Ahora es la hoja de la casa (`.sheet-scrim`/`.sheet`): fija al pie, con fondo, lo de detrás `inert`, un solo paso (nombre, grupo, nota, eliminar) y asa para arrastrar. El grupo son diez fichas en vez de un `<select>`. Abrir no levanta el teclado; Intro en el nombre guarda y cierra. En Entreno, «Eliminar» quita el ejercicio **de esa sesión** (`DELETE /workouts/{id}/exercises/{id}`) y el borrado del ejercicio entero queda sólo en Progreso, la pantalla a la que se va a propósito. |
| 2026-09-27 | Los pasos, primera pantalla del widget sin entreno | El usuario, con una captura del 4×2: el objetivo `/ 10.000` salía cortado por abajo y quería los pasos «siempre la primera card». La cifra de 40sp llevaba un margen negativo abajo y `/ 10.000`, alineado a su línea base, quedaba medio fuera de la fila; el margen de abajo se quita (el de arriba sigue). Las pantallas cambian de orden: pasos, luego empezar; sin pasos de hoy sólo está la de empezar, como antes. La página recordada cambia de clave para que nadie aterrice en `Empezar entreno` por haber estado mirando los pasos. |
| 2026-09-27 | La marca dice dónde estabas y una línea debajo dice el paso siguiente; el RIR vuelve como una pregunta que alguien lee | El usuario quería elegir en Perfil qué referencia ver al registrar, y la pregunta de fondo era qué dice la evidencia. Dice que la vía da igual —subir reps o subir kilos da lo mismo (Plotkin 2022)— y que lo que manda es superar la última sesión y acercarse al fallo (Robinson 2024), así que `Última vez` se queda como está y el selector no se construye. Bajo la cifra entra `Objetivo · 60 kg × 9 · a 1–2 del fallo`, en tinta y a Meta: progresión doble (una rep más; en 12, +2,5 kg y vuelta a 8) más una lectura del RIR, que sube el peso ya si la última serie dejó 3 o más (`· sobraron 3+`). La regla vive en `progression.js`. El RIR vuelve **contra la regla del 2026-08-05**, y por eso no vuelve como campo: aquel RPE lo llevaba 1 serie de 277 y no lo leía nada. Ahora se pregunta después de registrar (`¿Cuántas te quedaban?` con `0 1 2 3+`, 44 px, el activo en tinta y no en ámbar), sólo por la última serie, sin ocupar el formulario, y lo lee el objetivo de la próxima sesión. Se guarda en la columna `rpe` como 10 − RIR (`3+` → 7), sin tocar el backend. La línea va en dos bloques que no se parten porque a 430 px partía «más» sola. Pendiente a propósito: tope, vuelta y salto son fijos; en mancuernas ligeras 2,5 kg es mucho salto. |
| 2026-09-27 | `Objetivo` enseña sólo la cifra, sin el porqué | Usuario, viendo `Objetivo · 22,5 kg × 8 · llegaste a 12`: *"es un poco confuso"*. El 12 al lado de un × 8 se lee como otra cifra que cuadrar, no como el motivo. Entre decir el porqué mejor y quitarlo, eligió quitarlo: la línea queda `Objetivo · 22,5 kg × 8`. La regla no cambia y sigue en `progression.js`; `reason` se calcula aunque no se pinte. |
| 2026-10-02 | Sistema v2 «Material tonal»: hojas, botón flotante, chips y filas de ajuste; los datos del servidor como cifra | Usuario, sobre Comida y Perfil: *"parece más una PWA que una aplicación nativa"* y *"información contenida en frases que apenas son visibles"*. Eligió la maqueta B de tres. Se suma al sistema en vez de sustituirlo y se migra pantalla a pantalla, empezando por Perfil y Comida. |
| 2026-10-02 | Las barras de macros se llenan al comer | Usuario, viendo Comida sin nada apuntado y las barras enteras en ámbar: *"no me cuadran las barras rellenadas si no tengo nada registrado"*. La regla «el cromo a lo que falta» pintaba el día vacío como completo. Ahora lo comido se llena (proteína en `--accent`, hidratos y grasa en tinta) y lo que falta es el carril vacío. `--pr` al cerrar no cambia. |
| 2026-10-02 | La tarjeta de macros pasa a dos anillos | Usuario, ante la tarjeta de barras: pidió alternativas, eligió la del anillo y echó en falta las calorías, que iban en una línea gris al pie. Eligió la B1 de tres: proteína en el anillo de fuera, kcal en el de dentro, cada uno con su cifra y su punto de color al lado («quedan 1109» o «200 de más», restado por el servidor). La jerarquía sigue siendo de grosor (12 / 7 / 6), como pidió al preferir barras de distinta altura. El carril del anillo va en `--border`: en papel, `--surface-raised` es blanco sobre blanco. |
| 2026-10-02 | Comida, tercera pantalla del widget sin entreno | Consulta de diseño con el usuario: pidió un widget de calorías y, al proponerle uno nuevo de 2×2, prefirió *"incluirlo como card dentro del que ya uso, que es el de 3×2"*. Repite la tarjeta B1 de la app (proteína manda, kcal acompaña), a contracorriente de MacroFactor, Cronometer y MyFitnessPal, que ponen las kcal por delante. Orden pasos · comida · empezar, para no tocar la decisión del 27-09. Se actualiza sólo al abrir la app: el usuario descartó la consulta horaria al servidor. |
| 2026-12-12 | Comida en el diseño nuevo: fase, un número, la semana sin juicio y lo de siempre | E4.2 (#474). El usuario eligió 9A, 10C, 11C y 12B entre tres opciones por pieza, el reparto de grupos CIQUAL en familias, la herencia por nombre para lo que no tiene grupo y abrir en Comida. «Lo de siempre» pasa de 2 toques por alimento a 1 para todo. Detalle en «Diseño nuevo → Comida». |
