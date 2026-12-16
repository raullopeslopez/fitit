# Validación de P0: plan y resultado (#415)

Épica #408. Qué se valida de #409–#414, con qué datos, en qué capa y con qué test.
Empezó como diseño en paralelo a las tareas; cada una trajo sus escenarios, y #415
cerró sobre la integración (`p0/integracion`) con lo que faltaba: recorridos que
encadenan varias tareas por el chat y la app, la comprobación de que ningún preview
escribe en ninguna tabla nueva y la cadena de migraciones. Antes de autorizar
producción quedan el E2E en `fitit_dev` y el humo de producción de abajo.

## Revalidación sobre `main` (2026-12-16)

Rehecha la auditoría contra los criterios de aceptación de #415 con todo P0 ya en
`main` (`0d21586`, con #417 y el descubrimiento dentro), en la rama
`validation/p0-415`. La matriz V1–V33 de abajo seguía en verde; faltaban tres cosas
que la matriz daba por cubiertas sin un test que las fijara, y ahora lo tienen
(`e2e` = `backend/tests/test_p0_integracion.py`):

- **Deshacer y corregir entre cuentas por el chat.** Sólo se probaba entre dos
  clientes de la misma cuenta. `e2e::test_otra_cuenta_no_deshace_ni_corrige_ni_reutiliza_lo_mio_por_el_chat`:
  el chat de otra persona, con el mismo cliente `claude` y permiso de escritura, no
  deshace ni corrige mis entradas, no ve mi alimento ni mi día, y mi `request_id` es
  para ella una petición nueva (la idempotencia es por cuenta).
- **La medida corregida desde la app con otro peso.** Sólo se probaba confirmándola
  con el mismo. `e2e::test_medida_corregida_en_la_app_pesa_lo_nuevo_en_el_chat_y_la_app_sin_tocar_lo_apuntado`:
  `POST /foods/{id}/portions` (250 → 350 g) pesa 350 g cierto en el preview del chat,
  en `log_food` y en `POST /food-log` con la ración; lo apuntado sigue en 250 g y estimado.
- **Un preview no escribe en ninguna tabla**, no sólo en las seis de P0.
  `e2e::test_ningun_preview_ni_lectura_escribe_en_ninguna_tabla_de_la_base` cuenta las
  filas de todas las tablas del modelo (`Base.metadata`) antes y después de un preview
  con todo lo de P0, `search_foods`, `find_barcode`, `get_day` y las lecturas REST.

### Criterios de #415 → tests

| Criterio de aceptación | REST (app) | MCP (chat) | Estado |
|---|---|---|---|
| Fresco frente a fiambre: inequívoco o candidatos explícitos | `e2e::test_fresco_frente_a_fiambre_de_la_misma_marca` (`GET /foods` trae los dos) | ídem (preview = log); `identity` «Chicken is not logged as a cold cut…», «Between my supermarket's fresh chicken and its cold cut…», «Asking for the cold cut gets the cold cut» | Verde |
| Medio envase de 360 g = 180 g con origen verificable | `test_food_packages.py::test_a_scanned_package_says_it_came_from_open_food_facts` (el formato y su fuente en `FoodOut`) | `e2e::test_medio_envase_identificado_por_su_codigo_de_punta_a_punta`; `formats` «Half an identified 360 g package is 180 g, from the package» | Verde (ver limitación REST) |
| Medida estimada reutilizada sigue estimada; corrección explícita sin cambiar el histórico | `e2e::test_medida_corregida_en_la_app…` (**nuevo**); `mcp_food` «Logging in the app with a measure the chat estimated keeps it an estimate» | `e2e::test_medida_estimada_reutilizada_corregida_y_el_historico_intacto`; `mcp_food` «Correcting my cuenco makes later previews weigh the new one», «A one-off 300 g leaves my usual cuenco as it was» | Verde |
| Aceite y pulverizador sin duplicar grasa de cocción | `test_cooking_rest.py` (10 ml = 9,1 g; seis pulsaciones = 1,5 g; reparto; crudo/cocinado) | `e2e::test_aceite_pulverizador_y_frito_en_una_comida_sin_duplicar_grasa`; `mcp_food` «Oil to cook a fried food that already has its frying fat is not counted twice», «Correcting the calibration weighs the next pulsaciones, not the logged ones» | Verde |
| Preview no persiste | `e2e::test_ningun_preview_ni_lectura…` (`GET /foods/barcode`, `/foods`, `/food-log`) (**nuevo**) | `e2e::test_ningun_preview_escribe_en_ninguna_tabla`, `e2e::test_ningun_preview_ni_lectura…` (**nuevo**) | Verde |
| Log = lo previsto e idempotente | — (la app manda gramos; no hay clave de idempotencia en `POST /food-log`) | `e2e` (las cuatro comparan preview y log); `mcp_food` «Repeating a call after a lost reply does not log twice», «The same request id with a different request is refused»; `e2e::test_otra_cuenta…` (idempotencia por cuenta, **nuevo**) | Verde |
| Deshacer respeta la propiedad | `test_food_isolation.py::test_bob_does_not_see_alices_diary` (`PATCH`/`DELETE /food-log/{id}` de otro → 404) | `mcp_food` «The chat only undoes what this same client logged»; `e2e::test_medio_envase…`; `e2e::test_otra_cuenta…` (`undo_entries` y `edit_entry` entre cuentas, **nuevo**) | Verde |
| Migraciones y suite de regresión | `unit/test_migrations.py`, `unit/test_food_migration.py`, `unit/test_p0_migrations.py` (SQLite) | — | Verde en SQLite; Postgres pendiente (E2E) |
| Humo de producción de sólo lectura | — | — | **Pendiente**: necesita despliegue autorizado |

Resultado: `uv run python -m pytest -n auto` → **2776 en verde, 17 omitidos**
(91 s), `ruff check` limpio. Sin cambios en la app ni en el frontend. **Ningún fallo
nuevo**: los tres tests pasaron a la primera.

Una observación que no es fallo: pedir por nombre un alimento **del catálogo**
compartido devuelve `ambiguous` aunque haya un solo candidato, incluso con su nombre
exacto («Pollo, pechuga, sin piel, cruda»). Es la regla de la voz (`choose_food`):
sólo se elige solo lo tuyo o lo habitual, y lo del catálogo se confirma por `food_id`.
Cumple «candidatos explícitos», pero un candidato único que se llama `ambiguous` puede
confundir al chat; si molesta en el E2E, es una decisión de producto, no de este test.

## Datos sintéticos

`backend/tests/sinteticos.py`, comprobado por `tests/unit/test_sinteticos.py`
Son cuerpos de `POST /foods` de antes de P0; los formatos con fuente, la calibración
y el frito se construyen en cada test de `test_p0_integracion.py` a partir de ellos
(la ficha de OFF da el formato de 360 g con fuente `off`).

| Fixture | Qué es | Para |
|---|---|---|
| `POLLO_FRESCO` | «Pechuga de pollo troceada», `Granja Ficticia`, 110 kcal, envase 400 g | fresco frente a fiambre |
| `POLLO_FIAMBRE` | «Pechuga de pollo en lonchas», misma marca, 95 kcal, envase 150 g | ídem; kcal distintas para que una confusión se vea |
| `CATALOGO` + `sembrar_catalogo()` | Dos pollos genéricos con `user_id NULL` | genérico frente a producto, catálogo protegido |
| `GARBANZOS_360` | «Garbanzos cocidos», `Súper Ficticio`, `package_grams=360`, fibra `None` | medio envase, `NULL` ≠ 0 |
| `ACEITE` + `ACEITE_DENSIDAD_G_ML=0.91` | Aceite de oliva, 900 kcal, 100 g de grasa | conversión ml→g, pulverizador |
| `LENTEJAS` + `item_cuenco()` | Alimento casero sin marca; línea `measure="cuenco"` de 250 g | medidas personales e incertidumbre |
| `EAN_*`, `EAN_DESCONOCIDO`, `ean13()` | Códigos GS1 `200…` (circulación restringida: nunca un producto real) con dígito de control válido | resolución por código |
| `ficha_off()` | La respuesta cruda de Open Food Facts de cualquiera de los anteriores | los dos OFF falsos que ya existen |
| `alta()` / `alta_todos()` | `POST /foods` (o `/api/foods` con `prefix`) | sembrar por la única puerta |

Se reutiliza lo que ya hay y no se duplica: el cliente REST (`client`,
`unauthed_stack`, `db_sessionmaker` en `tests/conftest.py`), el chat MCP completo con
tokens efímeros (`chat` y `Chat.call/log/undo/grant` en
`tests/step_defs/test_mcp_food.py`), el OFF falso (`off` ahí mismo, `_install` en
`test_scan_barcode.py`) y Alicia/Bob de `test_food_isolation.py` para el aislamiento.

Capas: **REST** = `TestClient` contra `/foods`, `/food-log`; **MCP** = `tools/call`
por `/mcp` con el fixture `chat`; **Mig.** = Alembic (`test_*_migration.py` y
`alembic upgrade head` sobre `fitit_dev`).

## Matriz y resultado

Cerrada el 2026-12-08 sobre `p0/integracion` (#409–#414 juntas). Cada fila dice qué
test la cubre y si pasa. **Hija** = lo escribió la tarea que la desbloqueaba; **#415** =
nuevo aquí, sólo donde hacía falta encadenar tareas o nadie lo comprobaba; **fuera** =
no se puede probar en este entorno. Abreviaturas:

- `mcp_food` = `tests/features/mcp_food.feature`; `identity` =
  `product_identity.feature`; `provenance` = `food_provenance.feature`; `formats` =
  `commercial_formats.feature` (todas en `backend/tests/features/`). Se citan por el
  título del escenario, que no se mueve con las líneas.
- `e2e` = `backend/tests/test_p0_integracion.py`; `mig` =
  `backend/tests/unit/test_p0_migrations.py`.

### Identificación comercial (#409)

| ID | Criterio | Cubierto por | Estado |
|---|---|---|---|
| V1 | Fresco frente a fiambre: inequívoco o candidatos | Hija: `identity` «Chicken is not logged as a cold cut, even the only one from my supermarket», «My supermarket's chicken is not swapped for its cold cut», «Between my supermarket's fresh chicken and its cold cut, chicken is the fresh one», «Asking for the cold cut gets the cold cut», «A state written on a product counts…». #415: `e2e::test_fresco_frente_a_fiambre_de_la_misma_marca` (sintéticos, REST + MCP, preview = log) | Verde |
| V2 | Buscar por nombre, marca, súper y EAN sin fusionar | Hija: `identity` «Name and brand in one search…», «The supermarket finds its own brand», «A supermarket written on a product is found by it», «A plural finds the singular», «The barcode finds that product, however it is written», «Two variants of one product are two products»; `mcp_food` «A search with a brand keeps only that brand…» | Verde |
| V3 | EAN existente inequívoco; si falta, estado | Hija: `identity` «A barcode I have resolves to my food…», «A barcode in the catalogue resolves to it…», «…says where it was resolved», «A barcode nobody knows says so», «The app's scanner resolves the same way» (`resolution`) | Verde |
| V4 | Falsos positivos y duplicados | Hija: `identity` «The same variant is not created twice», «A barcode with another padding is the same barcode»; `mcp_food` «A brand not on record is not swapped for another», «A barcode I already have is not created again», «A barcode another of my foods already has is refused» | Verde |
| V5 | Hábitos y favoritos | Hija: `identity` «A habit still decides, whatever the brand tie-break»; regresión `frequent_foods.feature`, `usual_amounts.feature` | Verde |

### Trazabilidad del catálogo (#412)

| ID | Criterio | Cubierto por | Estado |
|---|---|---|---|
| V6 | Origen y revisión al leer | Hija: `provenance` «A CIQUAL food is official…», «An Open Food Facts catalogue product is not official», «A food the chat created from the label…», «A provisional food says so…», «The preview says where each line's figures come from» | Verde |
| V7 | Alta/corrección valida y conserva `null` | Hija: `provenance` «Figures that cannot fit in 100 g are refused, in the app and in the chat», «Correcting some figures keeps an unknown nutrient unknown»; `unit/test_food_coherence.py` | Verde |
| V8 | Corrección sólo hacia delante | Hija: `provenance` «A correction applies to what I log next, not to what is logged»; `mcp_food` «Correcting a reviewed food from the chat leaves the diary frozen». #415: `e2e::test_medio_envase_identificado_por_su_codigo_de_punta_a_punta` (alimento creado por EAN, corregido por el chat) | Verde |
| V9 | Catálogo protegido, aislamiento, auditoría | Hija: `provenance` «Every change to a food leaves a trace…», «The shared catalogue has no history…», «Correcting a food into another product I already have is refused…»; `test_food_isolation.py::test_bob_cannot_read_the_history_of_alices_food`, `::test_bobs_correction_never_reaches_alices_food_or_its_history`, `::test_the_shared_catalogue_is_not_editable`; `mcp_food` «The shared catalogue cannot be corrected from the chat». #415: historial `create` → `correct` por el chat en `e2e::test_medio_envase…` | Verde |
| V10 | Datos antiguos = desconocido | Hija: `provenance` «A food stored before provenance existed reads as unknown, never as verified»; `unit/test_food_migration.py::test_a_food_from_before_provenance_is_left_unverified` (**arreglado en #415**: al integrarse #413 detrás, sembraba la fila ya migrada y no probaba nada) | Verde |

### Formatos comerciales (#413)

| ID | Criterio | Cubierto por | Estado |
|---|---|---|---|
| V11 | Medio envase de 360 g = 180 g con origen verificable | Hija: `formats` «Half an identified 360 g package is 180 g, from the package», «A package nobody sourced gives a weight whose certainty is unknown»; `test_food_packages.py` (REST: `package_grams` y `packages` en `FoodOut`). #415: `e2e::test_medio_envase…` (EAN → OFF → alta → 180 g con `format.source = off` y `provenance`) | Verde |
| V12 | Neto frente a escurrido | Hija: `formats` «Half a jar uses the weight the figures are per», «A drained weight with figures nobody said are per what is pending», «Open Food Facts' quantity with a drained weight becomes the format»; `unit/test_packages.py` | Verde |
| V13 | Formatos ambiguos pendientes | Hija: `formats` «Two formats that weigh differently are pending with both, and choosing one logs it» | Verde |
| V14 | Preview no escribe; log reutiliza | Hija: `formats` (cuenta `foods`, `food_packages`, `portions`, `log_entries`, `mcp_operations`). #415: `e2e::test_medio_envase…` (preview = log campo a campo), `e2e::test_ningun_preview_escribe_en_ninguna_tabla` | Verde |

### Medidas personales (#410)

| ID | Criterio | Cubierto por | Estado |
|---|---|---|---|
| V15 | Equivalencia aprendida en preview y log | Hija: `mcp_food` «The next plate weighs the same, and is still an estimate», «A kept measure weighs the preview and the log alike» | Verde |
| V16 | Corrección explícita sin tocar el histórico (cuenco 250 → 350) | Hija: `mcp_food` «Correcting my cuenco makes later previews weigh the new one». #415: `e2e::test_medida_estimada_reutilizada_corregida_y_el_historico_intacto`; por la app, `e2e::test_medida_corregida_en_la_app…` (2026-12-16) | Verde |
| V17 | Excepción de 300 g no toca la medida | Hija: `mcp_food` «A one-off 300 g leaves my usual cuenco as it was» | Verde |
| V18 | Olvidar la medida | Hija: `mcp_food` «Forgetting my measure makes Fitit ask for it again», «…falls back to the food's own one», «Forgetting a measure I do not have changes nothing» | Verde |
| V19 | Aislamiento, idempotencia | Hija: `mcp_food` «Repeating a correction writes it once», «My measure on a catalogue food is mine alone», «Someone else's measure is not mine to forget», «Correcting a measure needs writing» | Verde |

### Incertidumbre de cantidades (#411)

| ID | Criterio | Cubierto por | Estado |
|---|---|---|---|
| V20 | Medida estimada reutilizada sigue estimada | Hija: `mcp_food` «The next plate weighs the same, and is still an estimate» (el antiguo «…no longer an estimate» se reescribió), «Reusing a measure the chat estimated keeps it an estimate, in preview and log», «Logging in the app with a measure the chat estimated keeps it an estimate». #415: `e2e::test_medida_estimada…` | Verde |
| V21 | Pesada o confirmada ≠ estimada | Hija: `mcp_food` «An amount I said is not an estimate», «Setting my measure in the app confirms it…», «Correcting one entry does not confirm the measure it came from» | Verde |
| V22 | Preview y log coherentes | Hija: `mcp_food` «The preview carries the estimate it will log», «Each entry says where its amount came from». #415: las cuatro `e2e` comparan preview y log | Verde |
| V23 | Nutriente desconocido sigue `null` | Hija: `mcp_food` «A day with something unmeasured does not pretend to know the total», «An estimated amount of an unmeasured food is still unknown, not zero»; `formats` (garbanzos sin fibra) | Verde |
| V24 | Migración conservadora | Hija: `unit/test_quantity_migration.py` (4 tests) | Verde |

### Cocina y aceite (#414)

| ID | Criterio | Cubierto por | Estado |
|---|---|---|---|
| V27 | 10 ml de aceite = 9,1 g | Hija: `mcp_food` «Ten millilitres of oil weigh 9.1 g at its documented density», «A volume with no documented density is not taken as water»; `test_cooking_rest.py::test_ten_ml_of_oil_are_logged_as_9_1_g_with_the_volume` | Verde |
| V28 | Calibración del pulverizador | Hija: `mcp_food` «My spray calibration weighs six pulsaciones», «A calibration set in the app…», «Correcting the calibration weighs the next pulsaciones, not the logged ones», «Without a calibration, pulsaciones are not guessed», «A calibration the chat estimated stays an estimate»; `test_cooking_rest.py::test_six_pulsaciones_with_my_calibration_are_1_5_g` | Verde |
| V29 | Sin duplicar grasa | Hija: `mcp_food` «Oil to cook a fried food that already has its frying fat is not counted twice», «Extra oil on a fried food…», «Oil in the pan is an estimate, not all absorbed»; `unit/test_cooking.py`. #415: `e2e::test_aceite_pulverizador_y_frito_en_una_comida_sin_duplicar_grasa` (una comida con todo, y la grasa apuntada es exactamente la suma) | Verde |
| V30 | Reparto; crudo/cocinado | Hija: `mcp_food` «Oil for two servings puts half in mine», «Cooked grams of a raw profile are not logged», «…whose state Fitit does not know are pending», «Grams of a raw profile without saying how they were weighed are pending»; `test_cooking_rest.py` | Verde |

### Transversales

| ID | Criterio | Cubierto por | Estado |
|---|---|---|---|
| V25 | Preview no persiste | Hija: `mcp_food` «A preview says what would be logged…», «A preview with a new measure…keeps nothing», «A preview with a kept measure writes nothing», «Previewing oil writes nothing»; `formats`. #415: `e2e::test_ningun_preview_escribe_en_ninguna_tabla` — once previews (medida nueva, reutilizada, envase, envase desconocido, ml, pulsaciones sin calibrar y estimadas, reparto, crudo/cocinado + grasa, ambigüedad, nombre inexistente) y `find_barcode`/`GET /foods/barcode` sin cambiar `foods`, `portions`, `log_entries`, `food_packages`, `food_changes` ni `mcp_operations`; desde el 2026-12-16 también `e2e::test_ningun_preview_ni_lectura_escribe_en_ninguna_tabla_de_la_base`, sobre **todas** las tablas del modelo | Verde |
| V26 | Log = preview; idempotencia | Hija: `mcp_food` «Repeating a call after a lost reply does not log twice», «The same request id with a different request is refused». #415: `e2e::test_medio_envase…` (mismo `request_id` → mismo id, una entrada) | Verde |
| V31 | Deshacer respeta la propiedad | Hija: `mcp_food` «The chat only undoes what this same client logged»; `test_food_isolation.py`. #415: `e2e::test_medio_envase…` (otro cliente no; lo de la app no; el propio sí); entre cuentas, `e2e::test_otra_cuenta_no_deshace_ni_corrige_ni_reutiliza_lo_mio_por_el_chat` (2026-12-16) | Verde |
| V32 | Migraciones | `unit/test_migrations.py` (una cabeza, todo alcanzable); `unit/test_food_migration.py` (modelo = migración, nulabilidad); #415: `mig::test_p0_is_one_chain_on_top_of_what_was_there` (`b9d2e6f1a487` → `664353ef9239` → `a6c3e8d1f925` → `fd1089ffe2ad` → `b4d7e2a9c613` → `c2f5a8e1d374`, sin ramas), `mig::test_the_food_migration_list_walks_p0_in_the_same_order`, `mig::test_each_p0_migration_goes_down_and_up_again_keeping_the_rows` (×5, SQLite con filas). **Fuera:** `alembic upgrade head` sobre Postgres con datos (paso 1 del E2E en `fitit_dev`) | Verde en SQLite; Postgres pendiente |
| V33 | Regresión | `uv run python -m pytest -n auto`: 2130 tests en verde (2103 de la integración, los sintéticos y los 12 de #415). Sin cambio de UI: `npm test` no se toca. Revalidado el 2026-12-16 sobre `main`: 2776 en verde, 17 omitidos | Verde |

### Resumen

- **33 filas** (V1–V33; no hay V-filas sin test).
- **Sólo por las hijas:** V2–V7, V10, V12, V13, V15, V17–V19, V21, V23, V24, V27, V28, V30.
- **Con test nuevo de #415** (encadenan tareas o nadie lo comprobaba junto): V1, V8, V9,
  V11, V14, V16, V20, V22, V25, V26, V29, V31, V32 — cinco recorridos en `e2e` y siete
  tests en `mig`.
- **Fuera de este entorno:** el E2E en `fitit_dev` (Postgres real, conector de Claude,
  cuentas `qa-1`/`qa-2`) y el humo de producción, de abajo. No se ha ejecutado ninguno.

### Decidido el 2026-12-08, hecho

Decisiones del usuario tras revisar las seis tareas. Hechas en `p0/integracion`, cada
una con sus tests (ver los documentos de contrato):

1. Una cucharada, cucharadita o vaso de un alimento con densidad documentada (el aceite)
   pesa ml × densidad: una cucharada de aceite, 13,65 g y no 15 g.
2. Si el chat manda un `measure_grams` distinto de la medida guardada, la línea dice que
   se ignoró (`ignored_measure_grams`, `measure_note`).
3. `POST /foods` (la app) rechaza con 409 un alimento con la misma identidad que otro
   tuyo, y «Nuevo alimento» enseña el motivo en vez de quedarse bloqueado.
4. Corregir cifras a mano **no** borra `source_note` (se deshace esa parte de #412).
5. «Comer fuera» no añade aceite a un frito: lo quita el código (`cooking.fat_left_out`),
   no sólo el prompt.

## E2E en `fitit_dev`

Antes de autorizar producción. Montaje y cuentas en `docs/entorno-dev.md`
(`fitit-dev.onrender.com`, base `fitit_dev`, cuentas `qa-1` y `qa-2`).

1. **Desplegar** el SHA de `main` candidato en `fitit-dev` (*Deploy a specific
   commit*) y anotarlo. Las migraciones corren al arrancar; comprobar
   `select version_num from alembic_version` = la cabeza del repo.
2. **Sembrar** como `qa-1` por la única puerta, `POST /api/foods`, con los cuerpos de
   `sinteticos.py`:

   ```bash
   cd backend
   FITIT_URL=https://fitit-dev.onrender.com FITIT_USER=qa-1 FITIT_PASS=... \
   uv run python -c "
   import os, httpx
   from tests import sinteticos as s
   u = os.environ['FITIT_URL']
   t = httpx.post(u + '/api/auth/login', json={'username': os.environ['FITIT_USER'],
       'password': os.environ['FITIT_PASS']}).json()['access_token']
   c = httpx.Client(base_url=u + '/api', headers={'Authorization': 'Bearer ' + t})
   print({k: s.alta(c, b)['id'] for k, b in s.TUYOS.items()})
   "
   ```

   Repetirlo choca con el 409 de código repetido: es la idempotencia que se quiere.
   El catálogo de `fitit_dev` es el que haya cargado (`import_ciqual`); no se siembra
   catálogo sintético fuera de los tests.
3. **Recorrer la matriz por el chat** con el conector `fitit-dev` de Claude, como
   `qa-1`, en el orden V1 → V30, en una conversación por bloque. Por cada fila:
   frase dicha, herramienta llamada, resultado, y si coincide. Los consumos van a días
   de `qa-1`; se deshacen con `undo_entries` al terminar cada bloque.
4. **Aislamiento con `qa-2`:** V9, V19 y V31 cruzando las dos cuentas.
5. **Anotar** resultados y SHA en el issue #415; lo que no pase vuelve a su tarea.

## Humo de producción, sólo lectura

Después del despliegue autorizado, con `https://fitit-n4q0.onrender.com` y el
conector de producción. **No se escribe nada:** ni consumos, ni alimentos, ni peso,
ni notas, ni feedback. Ni siquiera «uno para probar y lo deshago».

Herramientas permitidas: las anotadas `READS` (`get_day`, `get_days`, `search_foods`,
`preview_food`, `get_profile`, `preview_plan`, `get_shopping_list`) y `find_barcode`,
que no escribe en Fitit (sólo pregunta a Open Food Facts). Prohibidas: `log_food`,
`edit_entry`, `undo_entries`, `create_food`, `correct_food`, `correct_measure`,
`log_weight`,
`save_notes`, `save_plan`, `plan_dish`, `report_feedback`.

- [ ] `GET /api/health` → `ok`.
- [ ] `GET /.well-known/oauth-protected-resource/mcp` → `resource` = `<origen>/mcp`.
- [ ] `POST /mcp` sin token → 401.
- [ ] Migraciones: `select version_num from alembic_version` (consulta de lectura en
      Neon) = cabeza del repo.
- [ ] Anotar `select count(*)` de `foods`, `portions`, `log_entries`,
      `food_packages`, `food_changes`, `mcp_operations` y `mcp_feedback` **antes**
      de empezar.
- [ ] `tools/list` (el conector lo enseña): están las herramientas nuevas de #409–#414
      con sus descripciones.
- [ ] `get_day` de hoy y `get_days` de la semana: cuadran con lo que enseña la app.
- [ ] `search_foods` por un nombre, por una marca y por un súper de alimentos que ya
      tengas: devuelve candidatos y no elige en silencio.
- [ ] `find_barcode` de un producto que ya tienes con código: lo devuelve sin preguntar
      a OFF.
- [ ] `preview_food` de algo habitual (con medida casera, con un envase, con aceite si
      #414 está): cifras y banderas de estimado coherentes. **No** se apunta.
- [ ] Repetir los `count(*)` del principio: **idénticos**. Si cambia uno, el humo
      falla y se mira qué escribió.

## Limitaciones

De este entorno:

- La suite corre sobre SQLite en memoria (`Base.metadata.create_all`). Las migraciones
  de P0 se suben y bajan sobre SQLite (`mig`), pero la cadena entera contra Postgres
  con datos sólo la prueba el paso 1 del E2E en `fitit_dev`, **no ejecutado** desde
  aquí, igual que el humo de producción.
- El OAuth real (Neon Auth, consentimiento) sólo se prueba en Render; los tests usan
  tokens Ed25519 efímeros.

De producto, recogidas de los informes de #409–#414 (abiertas, no son fallos):

- **Nada de esto tiene pantalla.** Identidad, procedencia, formatos, origen de la
  cantidad, ml y crudo/cocinado viajan en las respuestas REST y MCP; la app no enseña
  ninguno todavía, y la hoja de «Corregir» no escribe los campos de identidad.
- `plan_dish` no acepta ml, reparto (`split_servings`) ni grasa con alcance.
- El parser de recetas (`ingredient_line.py`) sigue tomando 1 ml = 1 g para todo.
- `scripts/import_off.py` no escribe filas de `food_packages`: los envases del catálogo
  siguen como `package_grams` de unidad desconocida.
- La app no manda `nutrient_basis`: un escaneo de bebida guarda cifras por 100 ml sin
  decirlo.
- Un mismo producto con dos EAN (pack de 4 y de 8) son dos alimentos.
- `package_basis` (neto/escurrido) no se puede fijar desde el chat; sólo
  `PATCH /foods/{id}` en la app. Con escurrido conocido y sin base, «medio bote» queda
  pendiente.
- La hoja del alimento enseña «≈ 30 g» bajo dos cucharadas de aceite (`MEASURES` en
  `food.js` no tiene densidad) aunque se apunten 27,3 g. Pide la densidad en `FoodOut` y
  un cambio de pantalla.
- «Corregir» en la app (`PATCH /food-log/{id}`) repesa una entrada estimada pero la deja
  estimada; el MCP la desmarca.
- Qué aceite fue para qué plato se dice en la respuesta, no se guarda.
- No se valida el dígito de control del EAN.
- `POST /food-log` (la app) no apunta por envase («medio bote») ni lleva clave de
  idempotencia: la app manda gramos o una ración y no reintenta. El medio envase y la
  idempotencia sólo existen por el chat; por REST se valida que el formato y su fuente
  lleguen en `FoodOut`.
- Pedir por nombre un alimento del catálogo devuelve `ambiguous` aunque sea el único
  candidato (ver la revalidación de arriba).
