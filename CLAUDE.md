# Fitit

Personal workout tracker. React (Vite) frontend + FastAPI/Postgres backend, deployed on
Render as a single service. Spec-first: behavior lives in Gherkin `.feature` files driven
green with pytest-bdd. UI is in Spanish; PWA installable.

## Design System
Always read `DESIGN.md` before making any visual or UI decisions.
All font choices, colors, spacing, and aesthetic direction are defined there.
Do not deviate without explicit user approval.
In QA/review mode, flag any code that doesn't match `DESIGN.md`.

## Skills
Las skills se cargan **antes** de empezar, no como repaso al final. Abrir a mano los archivos de
una skill no es usarla.

- **Diseñar, construir o revisar una pantalla:** `diseno-producto`. Si ya hay una maqueta
  aprobada, se revisa contra ella; no se rediseña.
- **Dibujar o animar una pantalla:** `artcraft`.
- **Escribir HTML, CSS o JavaScript de la app:** `modern-web-guidance`.
- **Una función nueva o un arreglo:** `tdd`. Lo que ya está aprobado en la issue no se vuelve a
  preguntar.
- **Publicar:** `deploy`, sólo cuando yo diga que sí.
- **Si chocan, mandan** este archivo y `DESIGN.md`.
- **Al entregar,** di en una línea qué skills has usado, qué han cambiado y cuál te has saltado.

## Principio de producto: los mínimos toques
Regla de toda la app, por encima de cualquier pantalla: **minimizar los toques que hacen
falta para conseguir lo que el usuario venía a hacer.** Se cuentan, no se intuyen.

- **El caso normal cuesta un toque.** Lo más probable va ya puesto: el objetivo en la
  serie siguiente, lo de ayer en la comida de hoy. Si haces lo previsto, un toque lo
  registra; corregir es la excepción y cuesta lo justo (un toque por incremento).
- **Nada de pasos que no deciden nada.** Ni «Guardar» cuando salir ya guarda, ni un
  diálogo para un acto que se deshace con «Deshacer», ni un segundo paso para llegar a un
  control que cabía en el primero.
- **Al proponer o revisar un diseño, di cuántos toques cuesta** el camino principal y
  si baja o sube respecto a lo que hay. Un diseño que añade toques al caso normal necesita
  una razón explícita y mi visto bueno.
- Lo irreversible (borrar historial) sí puede costar un toque de más: ahí la confirmación
  es la decisión, no un trámite.

## Principio de producto: resolver, no preguntar
Regla de toda la app y del chat, al mismo nivel que los mínimos toques: **Fitit conoce al
usuario y le trae el problema resuelto.** No lo convierte en una conversación en la que se
va confirmando cosa por cosa hasta que la solución la acaba dando él.

- **Llega con la respuesta, no con la pregunta.** «Esta semana cenas esto», no «¿qué te
  apetece cenar?». Incluye problemas que el usuario no ha dicho que tiene.
- **Decide con lo que ya sabe:** el diario, las recetas, las costumbres. Lo que se puede
  deducir no se pregunta.
- **Decidir por él exige que corregir sea fácil:** se ve qué se ha decidido y se deshace o
  se cambia con un toque o una frase. La corrección enseña, y no se repite el error.
- **Sin datos suficientes no se adivina.** Una decisión mala molesta más que una pregunta:
  se deja el hueco, o se pregunta una vez, corto y al principio, y no se vuelve a preguntar.
- **No molestar.** Si no hay nada que decidir, no hay aviso.
- No quita las confirmaciones que ya son regla: borrar historial, o las cifras leídas de una
  etiqueta.
- **Cuestióname.** Si una idea mía choca con esto o no se sostiene, dilo con el porqué antes
  de construirla.

## Comida (registro de alimentos)
Reglas permanentes. Valen para todas las fases del tracking de comida, no sólo la 1.

- **`NULL` no es `0`.** Un nutriente sin medir es desconocido. Ninguna suma puede
  convertirlo en cero sin que sea una decisión explícita y comentada. En pantalla se
  imprime `—`, del mismo color que las cifras de al lado, nunca más apagado.
- **`log_entries` congela.** Las macros son copias, no un join contra `foods`. Nada las
  recalcula desde el alimento **por su cuenta** — ni siquiera repesar una entrada, que
  reescala lo congelado (`escalar_nutrientes`).
  La única excepción es `POST /food-log/recompute`, y es explícita: la regla no
  distinguía un alimento que **cambió** (receta nueva, mejor medición: lo de marzo estaba
  bien entonces) de uno **mal tecleado** (no hubo ningún día en que la cifra fuera cierta,
  y congelarla conserva el error). Rehace **un solo día**, el que se está mirando, y sólo
  cuando alguien lo pide desde la hoja de «Corregir». Nada más puede llamarla, y ampliar
  su alcance a más de un día es rediscutir esta regla, no un detalle de implementación.
  Rediscutida el 2026-12-05 para un solo caso: corregir un alimento **provisional** (lo
  dio de alta un chat y sigue `needs_review`) rehace **todas** sus entradas, en
  `PATCH /foods/{id}`. Es el «mal tecleado» puro: sus cifras no fueron ciertas ningún
  día. Confirmado o corregido una vez, deja de ser provisional y congela como los demás.
  Los dos caminos comparten `app/recompute.py`.
  Precisado el 2026-12-09 (#417): corregir **sólo los formatos** (`packages`,
  `package_basis`) no es corregir cifras: no rehace nada ni revisa el provisional.
- **Toda la aritmética nutricional vive en `backend/app/nutrition.py`.** No la dupliques
  y no la muevas al router.
- **`POST /foods` es la única puerta para tus alimentos** (`user_id` no nulo). Ni un
  parser, ni el servidor al resolver un código: nada escribe tus alimentos por otro sitio,
  y `GET /foods/barcode/{ean}` devuelve una propuesta sin tocar la base — hay escenarios
  que lo fijan por los dos lados. El catálogo compartido (`user_id IS NULL`) es la otra
  cara y tiene su propia puerta: **sólo lo escriben los scripts de import** (CIQUAL y Open
  Food Facts, `docs/catalogo-supermercado.md`), a mano, idempotentes y sin tocar nada tuyo.
  Precisado el 2026-10-06: `import_ciqual` ya lo hacía, y la regla siempre se refirió a lo
  tuyo.
  Lo que cambió (2026-09-09) es **quién** la cruza. La regla decía «desde un formulario que
  el usuario rellenó», y eso ponía un formulario delante de un dato que nadie iba a
  corregir: el código de barras identifica el producto mejor que cualquier nombre tecleado,
  la ficha viene de una base pública, y confirmarla campo por campo era pedir una firma sin
  lectura. Un producto resuelto por su código **se guarda en tu catálogo sin preguntar**,
  con su código dentro; es lo que convierte «veinte fotos al día» en «veinte productos
  nuevos al día», y equivocarse ahí se arregla escribiendo encima con `PATCH /foods/{id}`.
  La excepción no se extiende a la **lectura de la tabla**: ahí las cifras las ha inventado
  un modelo mirando una foto, no hay código que las identifique, y la pantalla de «Revisa la
  lectura» sigue siendo obligatoria. La frontera es esa —dato identificado contra dato
  interpretado—, no el ahorro.
  Un **chat** (MCP, `create_food`) también la cruza desde el 2026-12-04, por la misma
  función (`add_food`): da de alta lo que no encuentra con cifras que buscó él y su fuente
  obligatoria. Es dato interpretado, así que la revisión no desaparece: se mueve de antes
  a después. Entra como `source = 'chat'` con `needs_review`, se puede apuntar ya y queda
  marcado hasta que lo confirmas o lo corriges en la app (`docs/mcp-diseno.md` §8).
  Rediscutido el 2026-12-05: la revisión en la app no la hacía nadie, así que vuelve a ir
  **antes**, en el chat. Enseña las cifras y su fuente y espera tu «vale»; con él
  (`user_confirmed`) el alimento entra revisado y congela como cualquier otro. Sin él
  sigue entrando provisional.
  Precisado el 2026-12-06: valen más las cifras del producto que las que el chat encuentra
  por la web. Con código de barras (`find_barcode`, `create_food(barcode=…)`) las cifras
  las pone Open Food Facts, no el chat, y entra revisado sin pedir el «vale»: es la misma
  excepción del dato identificado que el escáner. Si OFF no lo tiene, la etiqueta (el chat
  puede pedir su foto) y el código se guarda igual; después, la web de la marca o del
  súper. Nunca agregadores de calorías: `create_food` los rechaza por su dominio. Cada
  alimento guarda además **qué clase** de fuente fue (`foods.source_kind`: `off`, `label`,
  `brand`, `supermarket`; nulo si nadie lo dijo), para que la app pueda distinguir lo que
  viene del producto.
- **Los alimentos van en la misma BD que los entrenos.** No propongas separarlos; poder
  cruzarlos es el motivo del proyecto.
- **Un alimento no se borra: se corrige.** No hay `DELETE /foods/{id}` ni control que lo
  ofrezca, y hay tests que lo fijan por los dos lados. «Borrar» en esta app es la
  **entrada del diario** —se toca su nombre y «Quitar»—, que es otro objeto; un alimento mal dado
  de alta se arregla escribiendo encima con `PATCH /foods/{id}`, que hace todo lo que
  retirarlo haría y además lo deja utilizable. La columna `archived` existe y la filtra
  `visible_foods()`, pero nadie la escribe: es de una fase que no se construyó.
- **El catálogo compartido es `foods.user_id IS NULL`** (CIQUAL, y luego Open Food Facts):
  se lee, no se edita. Lo que das de alta a mano lleva tu `user_id` y es lo único
  corregible.
- **El día alimentario corta a las 04:00 locales**, derivado al escribir en `log_date`
  desde el offset que mandó el cliente. `food_log_date()` (backend) y `foodDayIso()`
  (frontend) tienen que dar lo mismo: si se separan, la pantalla pide un día y le
  contestan otro, sin error en ninguna parte.
- **Nada de FTS5.** No existe ni en Postgres ni en el SQLite de los tests. La búsqueda
  pliega con `fold_exercise_name()` sobre `name_folded`, igual que los ejercicios.
- Migraciones Alembic versionadas, encadenadas al head, y `tests/unit/test_food_migration.py`
  comprueba que la migración y los modelos dicen lo mismo (sobre todo la nulabilidad).

### Cargar el catálogo CIQUAL
Reglas de normalización razonadas en `backend/scripts/ciqual_rules.md`. El `.xls` no se
versiona (3,6 MB, `--download` lo baja de ANSES); `data/ciqual_es.json` **sí**, porque es
el artefacto caro y tenerlo en el repo evita volver a pagar la traducción.

```bash
cd backend
uv run python -m scripts.import_ciqual --download          # 3.185 alimentos, ~1 s
uv run python -m scripts.import_ciqual --download --dry-run  # parsea y cuenta, no escribe

# Pasar el catálogo a español. `data/ciqual_es.json` ya está en el repo con las
# 3.185 traducciones y sus alias, así que esto no gasta red ni clave.
uv run python -m scripts.translate_foods --apply data/ciqual_es.json

# ¿Ha quedado cargado y en español? Sólo lee, y sirve para producción:
uv run python -m scripts.check_catalogue        # o --database-url postgresql://...
```

`ciqual_es.json` es un **artefacto de datos**: se lee, se corrige a mano y se vuelve a
aplicar. Rehacer la base de datos no cuesta traducir otra vez. `scripts/translate_foods.py`
sigue sirviendo para regenerarlo con un LLM externo (`GEMINI_API_KEY`), pero no hace falta.

El import es idempotente y **no pisa nada tuyo**: sólo escribe filas de catálogo
(`user_id IS NULL`), nunca borra, y no devuelve al francés un nombre ya traducido.

## Testing / Workflow
TDD: write the failing test first, watch it fail for the right reason, implement to green.
- **Backend:** `cd backend && uv run python -m pytest -n auto` (pytest-bdd on in-memory
  SQLite; this is the CI merge gate). `-n auto` (pytest-xdist) spreads the suite over the
  cores, ~4 min → ~1,5 min; leave it off for a targeted `-k` run, where starting the
  workers costs more than the test. Plain `uv run pytest` is broken in this checkout.
- **Frontend:** `cd frontend && npm test` (vitest sobre jsdom, 24 archivos — la suite
  de siempre y la que corre el hook).
- **Frontend, geometría real:** `cd frontend && npm run test:browser`
  (`vitest.browser.config.js`, Chromium vía Playwright a 430×932, ~16 s). Es una segunda
  suite pequeña, no una migración: mide lo que jsdom no puede medir porque no tiene motor
  de maquetación — solapamientos, `z-index`, scroll, `elementFromPoint` y contraste sobre
  el color realmente pintado. Vive en `src/browser/`; los archivos se llaman
  `*.browser-test.jsx` **a propósito**, porque `*.browser.test.jsx` lo recogería también
  la suite de jsdom. La configuración va aparte para no reiniciar el dev server.
  Primera vez en una máquina nueva: `npx playwright install chromium`.
- A git pre-commit hook (`.githooks/pre-commit`, enabled via `core.hooksPath`) runs the
  suite for whichever layer you touched. Bypass a genuine WIP commit with
  `SKIP_TESTS=1 git commit ...` — use sparingly, main stays green.

### Don't run the same tests twice
The pre-commit hook is the full-suite gate, and when it passes it costs a line of output.
A full suite run by hand right before committing is that same work paid for twice.

- **During the red-green loop, run targeted tests** — one file, or `-t`/`-k` on one name.
  Always pipe through a tail filter (`| Select-Object -Last 20`) so a passing run doesn't
  spend context on output nobody reads.
- **Don't run the full suite by hand before committing.** Let the hook do it. If it fails
  the commit aborts and you'll see why.
- **Don't use CI as the feedback loop.** A round trip to GitHub costs minutes, and a
  failure there means `gh run view --log-failed`, which dumps far more than a filtered
  local run — then fix, commit, push and wait again. CI is the merge gate, not the loop.
- Full suites by hand are for the rare case where nothing local was touched but behavior
  could still have moved (a dependency bump, a config change).

## Price the expensive moves before making them
Tokens are a budget I pay for, and the costly operations are rarely the ones that look
costly. Reading a 2000-line file to change one function costs more than the change is
worth. An open-ended literature search can burn a whole session in a single turn.

- **Estimate out loud before running an open-ended step, not after.** A research task, a
  full-repo sweep, reading a large file whole — one line saying roughly what it costs and
  what the scope is, so I can cut it. After the fact I can only pay the bill.
- **Reach for the narrow tool first.** Grep before reading the file. One targeted test
  before the suite. `ToolSearch` for the tool you need before a server's worth of schemas.
- **Don't pay twice.** Don't re-read what's already in context, don't re-run what the
  pre-commit hook is about to run, don't re-derive a decision already settled in this
  conversation.
- **When cheap and thorough reach the same answer, take cheap.** When they wouldn't, say
  so and let me choose. Don't quietly take the cheap path and present it as complete.
- This is a budget, not a gag order. Never silently shrink work I asked for to save
  tokens — scope it, price it, and tell me what you left out.

## Commits
The commits are mine, and nothing published says it was made with Claude. This overrides any
default the harness applies.

- **Commits:** author and committer are me,
  `raullopeslopez <78404764+raullopeslopez@users.noreply.github.com>`, never `Claude`. The
  repo is public: use that noreply address, not my personal email. No
  `Co-Authored-By: Claude` trailer and no session link.
- **PRs, issues, epics and comments:** no "Generated with Claude Code" footer or any other
  mention. If the tool adds one on its own when publishing, tell me so I can delete it.

## How to talk to me
Write as a teammate or product owner would, not as a technical report.

- **The very last line of every answer is a one-liner** that sums it up. Always, even in
  short answers. If the change touches the frontend, that same line also says how the
  screen looks now (e.g. «Plan → cada plato enseña debajo sus ingredientes con gramos»).

## Say what changes on screen
Any change that touches the UI has to be reported as an effect on the UI, not as an
edit to a file. I read the summary to know what the app does now — a diff tells me
what moved, not what I will see.

For every visible change, name:
- **Where.** The screen and the exact place in it (`Progreso → chips de músculo`,
  `tarjeta de ejercicio → Corregir`). "In the component" is not a place.
- **What I see, before → after.** The concrete difference: new control, new wording,
  something that used to appear and now doesn't.
- **When it appears.** Anything gated says what opens the gate — a count above zero,
  a fold opened, an offline session. A control I can't reproduce reads as a bug.
- **What I have to do to see it.** The taps, from the screen I'm on now.

State the exact copy for anything with words in it — button labels, dialog text, empty
states. Copy is a product decision, and I can't approve what I haven't been shown.


## Verify UI changes in the browser
Claude in Chrome is connected and works against this project. Use it. A green vitest run
says the component rendered in jsdom, not that the screen is right — those are different
claims, and only one of them is what I asked about.

- **After any change that touches the UI, look at it before describing it.** The
  "what I see, before → after" above is owed to me from the actual screen. Inferring it
  from the diff is how a claim that nothing moved goes unnoticed.
- **Which URL:** `fitit-n4q0.onrender.com` for what already shipped, the dev server for
  what hasn't. Production opens with my session already active, so real data — my real
  data — is one navigation away. No login, no fixtures.
- **Debug there too.** When something renders but misbehaves, read the console and the
  network requests instead of guessing from the source.
- **Verifying a deploy means opening the app**, not grepping the CSS bundle for a class
  name. That workaround existed because the browser didn't work. It does now.
- Site access is set to "on click" and the extension works anyway — it drives its own tab
  group. Never ask me to widen it to all sites.

### Antes de enseñar una pantalla o sacar un APK
Correcciones mías que no quiero repetir (2027-01-01):
- **Acuerda primero en texto qué se ve**, de arriba abajo, y espera mi sí. Luego se dibuja o se construye.
- **Cada acción lleva su palabra** («Cambiar»), no un icono suelto.
- **Se enseña el conjunto entero** (los siete días, las cuatro comidas), y lo que la app propone se puede cambiar ahí mismo.
- **Lo que se abre se mira a mitad de camino**, no sólo al final: fotogramas de la animación, sin textos pisados.
- **Al tocar, también cuenta lo que pinta Android.** jsdom y Chromium de escritorio no lo enseñan: si no se ha
  probado en un Android, dilo al entregar el APK.
- **Suelo estar en el móvil:** las capturas y los vídeos van por el chat.

### Cómo se saca el APK
No se compila a mano: lo hace GitHub (`.github/workflows/android.yml`) al llegar a `main` una **versión nueva**.
1. En la rama del cambio sube la versión en cuatro sitios: `version` en `frontend/package.json`, las dos del
   principio de `frontend/package-lock.json`, y `versionName` y `versionCode` (+1) en
   `frontend/android/app/build.gradle`. Apúntalo en `CHANGELOG.md`.
   Algo nuevo sube el número de en medio (0.57.1 → 0.58.0); un arreglo, el último.
2. Commit `Versión 0.58.0: <qué trae>`, PR y espera a CI y a «Android APK»: en el PR pasa los tests nativos.
3. Con mi sí, fusiona ff-only. En `main` sale la Release `android-v0.58.0` con `fitit-0.58.0.apk`, en unos 2 min.
4. Comprueba que está (`gh release view android-v0.58.0`) y pásame el enlace:
   `https://github.com/raullopeslopez/fitit/releases/latest`. Se instala encima de la anterior.

Sin versión nueva no hay APK, aunque cambie la web. Si la Release salió mal, lánzalo a mano
(`gh workflow run android.yml --ref main`): reemplaza el APK de esa versión.

### Prod va con la extensión; localhost NO
La extensión de Chrome no inyecta en `localhost` — falla con `Script injection timed out
after 5000ms` y reintentar no arregla nada. No es un problema de permisos y no hace falta
que yo toque nada. Para el dev server usa el Chromium de gstack, que sí entra:

```bash
B=~/.claude/skills/gstack/browse/dist/browse
$B connect                       # lanza su propio Chromium, headed
$B goto http://localhost:5173/
$B js "localStorage.setItem('fitit_token','mock')"   # sin token la app se queda en el login
$B goto http://localhost:5173/   # recarga ya autenticado
$B viewport 430x932              # móvil, que es como la uso
$B click "button[aria-label='Periodo anterior']"     # selectores CSS; `text=Progreso` también vale
$B js "getComputedStyle(document.querySelector('.sum-delta')).color"
$B screenshot --viewport <ruta.png>
```

- **Un backend local no existe.** El dev server proxea `/api` a `localhost:8000` y ahí no
  hay nada (Postgres, sin `.env`). Levanta un mock HTTP mínimo en 8000 que devuelva
  `/days`, `/exercises`, `/exercises/records`; usa `ThreadingHTTPServer`, con el de un
  solo hilo la página se cuelga a medio cargar.
- **Comprueba el color, no lo mires.** `$B js "getComputedStyle(...)"` distingue
  `--muted` de `--danger`; una captura en JPEG no.
- **Recoge lo que dejas montado:** dev server, mock y `$B stop` al terminar. Si el server
  de browse ya cayó, el Chromium queda huérfano — mátalo por PID.
- **Sigue siendo verdad que prod es lo primero.** Si el cambio ya está desplegado, ábrelo
  ahí con la extensión y ahórrate todo esto.

## Working Style
- When there are pending git changes, start with `git status` / `git diff` and finish/commit
  those before broad codebase exploration.
- Ship on a branch → PR → merge ff-only to `main` → Render auto-deploys → verify live
  (run the `/deploy` skill for the verify runbook).
