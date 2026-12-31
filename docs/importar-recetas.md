# Spec: importar recetas (YouTube / blogs) + diagnóstico

Estado: v1 implementada · 17-dic-2026 (ver «Notas de implementación» al final)
Para: el agente que trabaja en el repo de Fitit (MCP en Render, servicio `fitit`).

## Objetivo

Raul comparte un enlace (sobre todo YouTube Shorts) con Claude diciendo "guárdala" y acaba con un plato suyo en Fitit, con cantidades por ración, listo para usar en los huecos de cocina del plan. Lo más automático posible, sin un LLM en el servidor (salvo para leer un vídeo, al final): el servidor **trae texto**, Claude **interpreta y estima**, el servidor **empareja y guarda**.

## Fuera de alcance en v1

Transcripciones, Gemini/vídeo, proxies, inbox por lista de reproducción, valoraciones 👍/👎, despensa, ticket. Se añaden solo si el diagnóstico demuestra que hacen falta. (Gemini/vídeo: hecho el 30-dic-2026, al final.)

## Hallazgo que condiciona el diseño

- Desde IPs de nube (Render, el navegador de Claude) YouTube no sirve el vídeo ni la página de forma fiable. **La YouTube Data API v3 sí** (oficial, con clave): `videos.list?part=snippet` devuelve la descripción completa, también de Shorts.
- Caso real (`PHUDLyNWtIA`, Charlito Cooks, "Ramen? de supermercado mejorado"): la descripción trae la **lista de ingredientes sin cantidades** ("A good beef ribeye", "Butter"…) y pasos; sin subtítulos. → Lo normal será que **Claude estime los gramos** y Raul los valide. El diseño trata "estimado" como ciudadano de primera.

---

## Herramienta 1 · `import_recipe(url)`

Solo lectura. No interpreta: devuelve el texto fuente estructurado y un `attempt_id`.

### Entrada
- `url` (str): YouTube (`/shorts/ID`, `watch?v=ID`, `youtu.be/ID`, con basura de query tipo `?si=`, `?is=`, `&t=`) o una web cualquiera.
- `request_id` (str): mismo patrón de idempotencia que el resto del MCP.

### Proceso
1. **Normalizar** la URL. Si es YouTube → extraer `video_id`; `canonical_url = https://www.youtube.com/watch?v=<id>`.
2. **YouTube**: `videos.list(part=snippet, id=<id>)` con `YOUTUBE_API_KEY` (env var en Render). Coger `title`, `channelTitle`, `description`, `defaultAudioLanguage`/`defaultLanguage`.
3. **Enlaces en la descripción**: extraer URLs; descartar redes sociales, acortadores de afiliados y tiendas (lista de dominios configurable). Probar como mucho 3, en orden de aparición.
4. **Web (blog o enlace de la descripción)**: GET con timeout corto (≈8 s), seguir redirecciones, parsear **JSON-LD** buscando `@type: Recipe` (también dentro de `@graph` y con `@type` en lista). Sacar `name`, `recipeYield`, `recipeIngredient[]`, `recipeInstructions` (resumido). Si no hay JSON-LD → marcar `no_jsonld`, **no** intentar scraping de HTML en v1.
5. **Heurística barata** `has_ingredient_section`: la descripción contiene "ingredientes"/"ingredients"/lista con viñetas. Solo informativa.
6. Registrar el intento (ver Diagnóstico) y devolver.

### Salida
```json
{
  "attempt_id": "imp_...",
  "source": {"kind": "youtube|web", "url": "...", "canonical_url": "...",
             "video_id": "PHUDLyNWtIA", "title": "...", "channel": "...", "language": "es"},
  "description": "texto completo o null",
  "has_ingredient_section": true,
  "linked_recipes": [
    {"url": "...", "name": "...", "yield": "4 raciones",
     "ingredients": ["200 g de ...", "..."], "instructions_summary": "..."}
  ],
  "already_saved": {"dish_id": 123, "name": "..."} ,
  "warnings": [{"code": "NO_JSONLD", "url": "..."}],
  "error": null
}
```
- `already_saved`: si ya existe un plato con ese `canonical_url`, se indica (no bloquea).
- **Resultados parciales antes que fallo total**: si la descripción llega pero un enlace falla, se devuelve la descripción con un `warning`.

### Errores (códigos estables, nunca excepciones opacas)
`INVALID_URL`, `VIDEO_NOT_FOUND`, `VIDEO_PRIVATE`, `API_KEY_MISSING`, `API_KEY_INVALID`, `QUOTA_EXCEEDED`, `UPSTREAM_TIMEOUT`, `UPSTREAM_HTTP_<status>`, `NO_JSONLD`, `NO_RECIPE_TEXT` (ni descripción útil ni receta enlazada).
Cada error lleva `hint` para Claude (p. ej. `NO_RECIPE_TEXT` → "pide al usuario una captura de los ingredientes").

### Descripción de la herramienta (para el LLM)
Debe decir: no inventes ingredientes que no estén en el texto; las cantidades que falten estímalas **por una ración** y márcalas `estimated`; si la fuente da raciones, divide; si no las da y no se puede inferir, pregunta; enseña la propuesta al usuario antes de `save_dish`.

---

## Herramienta 2 · `preview_dish` + `save_dish`

Siguiendo el patrón del repo (`preview_plan`/`save_plan`, `preview_food`/`create_food`): un plato del usuario **sin planificarlo**.

### Entrada (común)
- `name` (str)
- `ingredients[]`: `name` | `food_id`, `grams` | `pieces` | `measure`+`count` (como `ItemIn`), más:
  - `estimated` (bool): cantidad deducida por Claude, no dada por la fuente.
  - `source_text` (str): la línea original ("A good beef ribeye"), para poder corregir y para diagnóstico.
- `fixed` (bool, default false): plato "por placer" que no se escala (mismo significado que en `plan_dish`).
- `source_url` (str, opcional), `import_attempt_id` (str, opcional).
- `notes` (str, opcional, ≤500): pasos resumidos o trucos.
- `save_dish` añade `request_id` y `user_confirmed`.

### `preview_dish`
Empareja ingredientes como `log_food`, devuelve por ingrediente `food_id`, gramos, nutrientes, `estimated`; totales por ración (kcal, proteína…); `unresolved[]` con candidatos. No escribe nada.

### `save_dish`
- Sin `user_confirmed=true` → no guarda.
- Con algún ingrediente sin resolver → no guarda y devuelve candidatos (igual que `plan_dish`).
- **Dedup**: si ya existe un plato con el mismo `canonical_url`, devuelve ese `dish_id` salvo que se pida `replace=true`.
- Guarda `estimated` y `source_text` por ingrediente, y `source_url` en el plato. El plato aparece en `get_profile` y se puede usar en `plan_dish` por `dish_id`.
- Si viene `import_attempt_id`, cierra el intento en el log (ver abajo).

---

## Herramienta 3 · `diagnose_import` (diagnóstico)

Para que cuando algo falle se vea **dónde** y se pueda mejorar `import_recipe` con datos, no a ojo.

### Registro de intentos (lo escribe `import_recipe`, lo completa `save_dish`)
Tabla `recipe_import_attempts`, retención 90 días. Solo URLs públicas y metadatos; nada personal.

| campo | qué |
|---|---|
| `attempt_id`, `created_at`, `input_url`, `canonical_url`, `kind`, `video_id` | identificación |
| `steps[]` | por paso: `name` (normalize, yt_api, link_fetch, jsonld_parse), `status` (ok/warn/error), `code`, `http_status`, `duration_ms`, `detail` (≤300 chars: dominio, nº bloques JSON-LD, longitud descripción…) |
| `description_len`, `has_ingredient_section`, `links_found`, `links_tried`, `jsonld_found` | señales de contenido |
| `result` | ok / partial / error + código |
| **outcome** (al guardar) | `saved` (bool), `dish_id`, `n_ingredients`, `n_estimated`, `n_from_source`, `n_unresolved_first_try`, `n_changed_by_user` (diferencia entre la primera `preview_dish` del intento y lo guardado) |

`n_changed_by_user` es la métrica clave: mide lo mala que es la estimación de Claude.

### Entrada
- `attempt_id` → traza completa de ese intento, paso a paso.
- `url` → últimos intentos de esa URL; con `rerun=true` re-ejecuta en modo **verbose** (añade a cada paso: cabeceras de respuesta relevantes, primeros 500 chars del cuerpo o de la descripción, tipos `@type` encontrados en JSON-LD) **sin** registrar un intento nuevo de usuario.
- `summary=true` (+ `days`, default 30) → agregado:
  - tasa de éxito / parcial / error por código;
  - por dominio: intentos, % con JSON-LD, errores HTTP;
  - % de intentos con `NO_RECIPE_TEXT`;
  - media de `n_estimated / n_ingredients` y de `n_changed_by_user`;
  - intentos que nunca acabaron guardados (abandonados).
- `selftest=true` → comprueba configuración: clave presente y válida (llamada a `videos.list` de un vídeo fijo), errores de cuota recientes, que salga a internet desde Render.

### Salida
JSON estructurado más un campo `findings[]` con frases cortas ya interpretadas, p. ej.:
- "3 de 10 intentos fallan en `link_fetch` con dominio X (HTTP 403)".
- "60 % de recetas sin cantidades; el usuario cambia 2,4 gramajes por plato de media → revisar estimación".
- "`QUOTA_EXCEEDED` 2 veces esta semana".

### Uso previsto
Cuando una importación sale mal, Claude llama a `diagnose_import(attempt_id)` y explica la causa a Raul. Cada cierto tiempo, `summary` decide qué ampliar: muchos `NO_RECIPE_TEXT` → transcripciones/Gemini; muchos `no_jsonld` en un dominio → parser específico; `n_changed_by_user` alto → mejorar la guía de estimación en la descripción de la herramienta.

### Integración con lo existente
- Añadir `import_recipe`, `preview_dish`, `save_dish`, `diagnose_import` al enum `tool` de `report_feedback`.
- `report_feedback` acepta opcionalmente `attempt_id` para enlazar la nota con la traza.

---

## Configuración
- `YOUTUBE_API_KEY` en Render (servicios `fitit` y `fitit-mcp-sandbox`). Restringir la clave a YouTube Data API v3.
- Cuota: `videos.list` es muy barata frente a la cuota diaria por defecto; comprobar valores actuales en la consola de Google Cloud. No hace falta caché en v1.
- Timeouts: API 5 s, web 8 s, total de `import_recipe` < 20 s.

## Tests (fixtures)
1. Short `PHUDLyNWtIA` (con `?is=...`): descripción con ingredientes **sin cantidades**, sin subtítulos → `ok`, `has_ingredient_section=true`, sin `linked_recipes`.
2. Mismo vídeo como `watch?v=` y `youtu.be/` → mismo `canonical_url`; segunda importación tras guardar → `already_saved`.
3. Blog con JSON-LD en `@graph` y `@type: ["Recipe", ...]` → `linked_recipes` correcto.
4. Descripción con enlace a blog sin JSON-LD → `warning NO_JSONLD`, resultado `partial`.
5. Descripción solo con hashtags → `NO_RECIPE_TEXT` con `hint`.
6. Vídeo privado / inexistente → `VIDEO_PRIVATE` / `VIDEO_NOT_FOUND`.
7. Clave ausente / inválida → `API_KEY_*`; `diagnose_import(selftest=true)` lo detecta.
8. `save_dish` sin `user_confirmed` → no guarda; con ingrediente ambiguo → candidatos, no guarda.
9. `preview_dish` → cambio de gramos → `save_dish`: `n_changed_by_user` correcto en el intento.

## Flujo de uso (para validar la v1)
1. Raul comparte un Short con Claude: "guárdala".
2. `import_recipe` → Claude estima por ración, marca estimados → `preview_dish` → enseña tabla con kcal/proteína.
3. Raul corrige o da OK → `save_dish(user_confirmed=true, import_attempt_id=...)`.
4. Si algo falla → `diagnose_import(attempt_id)`.

Criterio para pasar a v2: tras ~15 importaciones, mirar `diagnose_import(summary=true)`.

## Notas de implementación (v1, 17-dic-2026)

Dónde vive: `app/recipe_import.py` (traer texto, sin base), `app/mcp_recipe.py`
(intentos, `preview_dish`/`save_dish`, `diagnose_import`), escenarios en
`tests/features/mcp_recipe_import.feature`. Lo que difiere de la spec o ella no decía:

- **`yield` se llama `yield_text`** en `linked_recipes`: `yield` es palabra reservada en
  Python y el modelo de salida no puede llamarse así sin alias.
- **Código nuevo `UPSTREAM_UNREACHABLE`**: la web no se pudo abrir por algo que no es
  un estado HTTP ni un timeout (DNS, dirección interna bloqueada por la protección SSRF
  de `fetch_page`, página de más de 2 MB).
- **Privado contra inexistente**: `videos.list` con clave no devuelve los vídeos
  privados, igual que los que no existen. Para distinguirlos se pregunta a oEmbed
  (401/403 → `VIDEO_PRIVATE`, si no `VIDEO_NOT_FOUND`); queda como paso `yt_oembed`
  en la traza. Si oEmbed no contesta, sale `VIDEO_NOT_FOUND` y la pista menciona que
  puede ser privado.
- **«Descripción útil»** (para `NO_RECIPE_TEXT`): tiene sección de ingredientes, o
  quedan ≥ 25 palabras al quitar hashtags, menciones y enlaces.
- **Dominios que se saltan**: lista en `SKIP_DOMAINS`; `RECIPE_IMPORT_SKIP_DOMAINS`
  (separados por comas) añade más sin tocar código.
- **`n_changed_by_user`** compara la primera `preview_dish` del intento con lo guardado,
  ingrediente a ingrediente, reconociéndolos por su `source_text` (si no, por su
  alimento). Cuenta gramos distintos (más de 0,5 g o 1 %), añadidos y quitados. Sin
  vista previa en el intento queda `NULL`, no 0. Por eso `preview_dish` sí escribe una
  cosa: la primera vista previa en el intento (nunca el plato).
- **Dedup**: `dishes.source_url` guarda la URL canónica. Un nombre que ya tienes en otro
  plato se rechaza (`save_dish` pide otro nombre); `replace=true` corrige el plato de esa
  receta en su sitio, no crea otro.
- **Autodiagnóstico**: prueba la clave con `videos.list` de `jNQXAC9IVRw` (el primer
  vídeo de YouTube, estable). «Sale a internet» es haber recibido cualquier respuesta
  HTTP de Google.
- **Intentos por usuario**: `recipe_import_attempts.user_id` existe para que cada uno vea
  sólo los suyos; no guarda nada más del usuario. Se purgan a los 90 días al abrir uno
  nuevo.

## Lo que cambia con #530 (26-dic-2026)

Las recetas se piensan en el chat y se guardan cuando gustan. Manda sobre lo de arriba:

- **«Guárdala» es el sí.** No hace falta enseñar la tabla ni pedir otro «vale»: una llamada a
  `save_dish` con `user_confirmed=true`.
- **`servings`** (en `preview_dish` y `save_dish`): los ingredientes son de la receta entera y Fitit
  divide. Sin él, son de una ración.
- **`notes`** hasta 4.000 letras, un paso por línea. La app los numera.
- **Un ingrediente sin reconocer no impide guardar.** Queda en `dishes.pending_json` con su nombre y
  sus gramos; los totales son «—». Al apuntar la receta, entra en el diario con nombre y gramos, sin
  cifras. Sin gramos, se rechaza y se dice cuál. Una receta con pendientes no va en el plan.
- **`dish_id`** corrige en su sitio; lo que no se manda se queda. Cambiar las raciones pide también los
  ingredientes. Si la receta está en una comida del plan sin contestar, se pueden cambiar sus
  cantidades pero no cuáles son sus ingredientes: el plan guarda los gramos por orden.
- **`get_dish(name | dish_id)`**, sólo lectura: la receta entera con sus líneas y su `dish_id`.

---

## Leer el vídeo cuando no hay descripción (30-dic-2026)

Manda sobre lo de arriba donde se contradigan: hay un modelo en el servidor, pero sólo
**trae texto**. Interpretar y estimar sigue siendo del chat.

### El caso

`OJIuSDgylfs` («BROCHETAS KEBAB», Miguelnaarfit, 49 s): descripción de 0 caracteres y ningún
enlace. La receta sólo se dice en el vídeo, así que `import_recipe` acababa en
`NO_RECIPE_TEXT` y pedía capturas.

**No cumplía el criterio de la v1** (unas 15 importaciones antes de ampliar; había 2). Se
adelantó porque lo que se guarda son sobre todo Shorts. Es una decisión, no una conclusión
de los datos.

### Qué cambia para el usuario

Nada en el gesto: pega el enlace en el chat y pide guardarla. **0 toques de más**, y se ahorra
las capturas. Lo único visible: el chat dice que la receta está **sacada del vídeo**.

### Cómo

Es el último paso de `import_recipe`; no hay herramienta nueva.

1. Descripción y enlaces, igual que antes. **Si traen receta, no se llama a Gemini**, aunque la
   descripción liste ingredientes sin cantidades: ya hay de dónde estimar.
2. Donde se lanzaba `NO_RECIPE_TEXT`, si el vídeo dura **hasta 3 minutos**, se le pasa a Gemini
   `canonical_url`. El servidor no descarga el vídeo: lo lee Google.
3. Gemini **transcribe, no completa** (`VIDEO_RECIPE_PROMPT`). `recipe_video.py` recorta y tira
   lo que no encaja: es contenido ajeno.
4. Si falla, `NO_RECIPE_TEXT` como siempre, con un aviso que dice por qué.

`ImportOut.video_recipe`, `null` si no se leyó el vídeo:

```json
{
  "servings": 8,
  "ingredients": [
    {"text": "1 kg de costilla adobada", "amount_given": true, "seen_in": "speech"},
    {"text": "piparras", "amount_given": false, "seen_in": "speech"}
  ],
  "steps": ["Cortar la costilla en trozos"]
}
```

`text` va tal cual a `source_text` en `save_dish`; con `amount_given: false` la cantidad la
estima el chat y la marca `estimated`.

### Qué modelo, y por qué no el de siempre

La prueba previa (30-dic-2026, 5 Shorts sin descripción) mandó cambiar la propuesta:

| Modelo | Resultado |
|---|---|
| `gemini-3.8-flash` (el principal) | 0 de 5: 503 o más de 180 s |
| `gemini-3.5-flash` (su respaldo) | 4 de 5, entre 23 y 103 s |
| `gemini-3.1-flash-lite` | entre 1,7 y 4,4 s; una de 9 pasó de 60 s |
| `gemini-3.5-flash-lite` | entre 2 y 6 s; 503 en 2 de 8, que contesta en 2 s |

Va con el 3.1 Lite y el 3.5 Lite de respaldo (`GEMINI_VIDEO_MODEL`,
`GEMINI_VIDEO_FALLBACK_MODEL`), 15 s cada uno: con el código final, 5 de 5 en 3 s o menos. De paso no gasta de la cuota de las fotos y la voz.

**¿Inventa?** Contra los subtítulos de dos de ellos (`z-Bhyiv7XzE` y `88MOJSn-TJc`), ningún
ingrediente ni cantidad inventados. En los otros tres no había subtítulos: los modelos
coinciden entre sí, y falta contrastarlos viéndolos. Donde sí falla es **por defecto**: el Lite
se dejó la cebolla de la salsa en `OJIuSDgylfs` y la gelatina opcional de `88MOJSn-TJc`, y
puede repetir un ingrediente que sale en dos momentos.

**En inglés** (2026-12-31, tres Shorts: `OQeRfJjBiA8`, `bPFF1Te40V0`, `ZKnaGTH69m0`): los lee en
2–4 s y deja cada línea en su idioma, que es lo que va a `source_text`. Pasarlo a español y a gramos es
del chat: lo dice `import_recipe`, y lo que sale de tazas o cucharadas va como estimado.

### Límites

- **Uso:** cuenta en `llm_daily_limit`, el mismo contador que lo demás (`count_llm_call`).
- **Repetidos:** la misma `request_id` no vuelve a llamar. `diagnose_import` con `rerun` sí, y gasta.
- **Sólo vídeos públicos de YouTube.** Pasar su enlace a Gemini está en vista previa y sin
  coste, según su documentación; ambas cosas pueden cambiar.

### Avisos y diagnóstico

- Paso `video_read` en la traza: duración y número de ingredientes, nunca cuáles. Si contestó
  el respaldo, lo dice el log (`gemini fallback`).
- Avisos: `VIDEO_TOO_LONG` (también si no se sabe la duración), `VIDEO_READ_OFF` (sin
  `GEMINI_API_KEY`), `VIDEO_READ_QUOTA`, `VIDEO_READ_FAILED`, `VIDEO_NO_RECIPE`.
- `summary.video_reads` cuenta las recetas leídas del vídeo y por qué fallaron las demás.

### Fuera de alcance

Vídeos largos, TikTok e Instagram, subir vídeos propios, guardar la transcripción y cualquier
botón en la app.
