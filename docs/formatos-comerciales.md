# Formatos comerciales: «medio bote», «una lata», «un yogur del pack» (P0.3, #413)

Decidido el 2026-12-08 (épica #408, feedback Fitit #8). Código: `backend/app/packages.py`
(reglas puras), `backend/app/mcp_food.py` (`preview_food`/`log_food`), las puertas de
siempre para escribir (`add_food`/`fix_food` en `routers/foods.py`). Migración
`c2f5a8e1d374` (sobre `a6c3e8d1f925`).

## 1. Auditoría (antes de este cambio)

- Sólo existía `foods.package_grams` (#403): el neto en gramos, para que la lista de la
  compra cuente envases. Lo escribían `POST /foods`, `create_food` (OFF gana al chat) y el
  import de OFF del catálogo, que **cuenta un ml como un g** (`volume_as_grams`).
- `FoodOut` no lo devolvía, y `FoodPatch` no podía corregirlo.
- No había escurrido, unidades por envase, volumen, fuente ni confirmación.
- «Medio bote» desde el chat era una **medida de casa**: si no tenías «bote», el chat
  estimaba `measure_grams` y quedaba como medida tuya. Un formato del producto acababa
  guardado como estimación personal.
- `openfoodfacts.package_grams` cogía la primera cifra de `quantity`: con «Peso escurrido
  240 g, peso neto 400 g» el envase salía de 240 g.
- `quantity_source = 'package'` y `portions.provenance = 'package'` estaban reservados por
  #411 sin que nadie los escribiera.

## 2. El modelo

**Un formato es del alimento, no tuyo.** Tabla `food_packages` (todo nulo: `NULL` es
«nadie lo ha dicho»):

| Columna | Qué es |
|---|---|
| `label` | Cómo se llama el envase, si alguien lo dijo: «bote», «lata», «pack». |
| `net_quantity` + `net_unit` | Contenido neto, `g` (masa) o `ml` (volumen). Van juntas. |
| `drained_grams` | Peso escurrido, en gramos. No puede pasar del neto en gramos. |
| `units` | Cuántas unidades trae (pack de 4). |
| `source` | De dónde salió: **el vocabulario de `foods.source_kind`** (`off`, `label`, `brand`, `supermarket`). |
| `confirmed` | Lo confirmaste (`true`), o no se sabe (`NULL`). |

Y `foods.package_basis`: a qué peso se refieren las cifras por 100 g, `net` (el contenido
tal cual) o `drained` (escurrido). No es procedencia de nutrientes (eso es #412): dice de
qué peso son.

**Separado de tus medidas.** Las raciones con tu `user_id` siguen siendo tuyas
(`app/my_measures.py`) y no se tocan. No se reutilizó `portions` para los formatos: una
ración es un peso por etiqueta, y un formato necesita dos pesos (neto/escurrido), una
unidad de medida y unidades por envase; además las raciones tuyas se ven sólo por ti y
los formatos son del producto. Por eso `portions.provenance = 'package'` sigue sin
escribirse: queda reservado, sin uso.

**El envase de antes.** `foods.package_grams` no se migra: si un alimento no tiene filas
de formato, `formats_of()` lo lee como un formato neto **sin fuente ni confirmación**
(`id: null`). Si el alimento es tuyo son gramos (el alta sólo acepta gramos); si es del
catálogo, el import pudo contar ml como g, así que su unidad es desconocida.
`package_grams` sigue siendo lo que usa la compra: al escribir formatos se pone al primero
en gramos (un volumen no cuenta).

## 3. Las reglas (`app/packages.py`)

- **Fracción de un envase identificado**: «medio envase» de 360 g → 180 g, con
  `quantity_source = 'package'`. Cierta (`quantity_estimated = false`) si el formato tiene
  fuente o está confirmado; si no, **no se sabe** (`null`), nunca «cierta».
- **Neto y escurrido no se mezclan**: con `package_basis = 'drained'` se usa el escurrido;
  con `net`, el neto; sin base y con escurrido conocido, pendiente (`unknown_basis`). Cifras
  por escurrido sin peso escurrido: pendiente (`no_drained_weight`).
- **Un volumen no se pasa a gramos** (`volume`), ni un neto de unidad desconocida
  (`unknown_net`).
- **Varios formatos que pesan distinto** → pendiente (`formats_differ`) con todos; el chat
  pregunta y vuelve con `package_id`. Si pesan lo mismo no hay pregunta.
- **Unidades**: «2 yogures» de un alimento sin peso por unidad pero con un pack de 4 ×
  500 g → 250 g, mismo origen `package`. Packs con unidades de distinto peso: pendiente
  (`units_differ`).
- **Sin formato** (`no_format`): vale tu medida de ese nombre si la tienes; si no,
  pendiente. La estimación del chat (`measure_grams`) **no** se guarda como medida tuya:
  el chat lo apunta en gramos con `estimated: true`.
- Palabras de envase: envase, bote, lata, paquete, tarro, frasco, brik, botella, botellín,
  tarrina, terrina, bolsa, caja, pack, sobre, bandeja (y plurales). `package_id` fuerza el
  camino de envase con cualquier `measure`.

## 4. REST

- `FoodOut`: `package_grams` (el hueco de #403), `package_basis` y `packages`
  (`PackageOut`: `id`, `label`, `net_quantity`, `net_unit`, `drained_grams`, `units`,
  `source`, `confirmed`). Lo devuelven `GET /foods`, `GET /foods/{id}`, `POST` y `PATCH`.
- `FoodIn`: `packages` (`PackageIn`, hasta 8) y `package_basis`. Sólo `package_grams` crea
  un formato neto en gramos con la fuente de las cifras (`source_kind`).
- `FoodPatch`: `packages` sustituye la lista entera (`[]` la vacía y deja
  `package_grams = null`); omitido no toca nada. `package_basis` se corrige igual.
- 422 si: neto sin unidad, escurrido mayor que el neto en gramos, formato vacío o fuente
  fuera del vocabulario.

## 5. MCP

- `search_foods`/`find_barcode` (`FoundFood`): `package_grams`, `package_basis`,
  `packages`.
- `preview_food`/`log_food`: `measure` = palabra de envase y `count` (0.5 = medio);
  opcional `package_id`. Cada línea trae `package` (`PackageUse`: `format`, `count`,
  `grams_per_package`, `basis`, `by_units`). Una línea que no se puede pesar vuelve en
  `unresolved` con `status: "pending_package"`, `reason`, `hint` y `packages` (cada
  opción con `grams_per_package` o su `reason`).
- `create_food`: `drained_grams`, `package_units`, `package_basis`. Con código y OFF que
  da el envase en gramos, el formato entero sale de su `quantity` (neto, escurrido,
  unidades) con fuente `off`; si no, el del chat, con su `source_kind`, confirmado si
  `user_confirmed`.
- **Preview no escribe** (se comprueba contando `foods`, `food_packages`, `portions`,
  `log_entries`, `mcp_operations`) y **log apunta lo mismo**: el mismo `_resolve` y el
  mismo `packages.resolve`; con `food_id`, `measure`, `count` y `package_id` iguales sale
  la misma línea.
- Open Food Facts: `quantity` ahora separa el escurrido del neto («400 g (peso escurrido
  240 g)», «Peso escurrido 240 g, peso neto 400 g» → neto 400) y lee las unidades
  («4 x 125 g» → 4).

## 6. Lo que no cambia

- `log_entries` congela: el formato no se guarda en la entrada, sólo los gramos y
  `quantity_source = 'package'`. Cambiar un formato no mueve ningún día.
- Ninguna migración ni import rellena formatos a toro pasado.
- La app no enseña nada nuevo: los campos viajan en la respuesta.

## 7. Abierto

- Un mismo producto en dos formatos con **dos EAN** (pack de 4 y de 8) sigue siendo dos
  alimentos; `food_packages` podría llevar su propio código y `barcode` promoverse a tabla,
  pero toca la resolución de #409 entera. No se hizo.
- `package_basis` no lo rellena nadie automáticamente: OFF no dice si sus cifras van por
  escurrido. Con escurrido conocido y sin base, «medio bote» queda pendiente hasta que
  alguien lo diga: en la app (`PATCH /foods/{id}`) o, desde #417, el chat con
  `correct_food(package_basis=…)` (§8).
- El import del catálogo (`scripts/import_off.py`) no escribe filas de formato: sus
  envases siguen como `package_grams` de unidad desconocida.
- Sin densidades: «media lata de 330 ml» no se pesa.

## 8. El chat enriquece los formatos de un alimento que ya tienes (#417)

Decidido el 2026-12-09. Caso: un alimento tuyo con `packages: []` y «un tercio de bolsa»
que vuelve `pending_package` / `no_format`. El chat encuentra el formato en la etiqueta o
en la ficha, pero no podía guardarlo sin la app, y darlo de alta otra vez duplicaba el
alimento.

**Por la misma puerta.** `correct_food` (MCP) pasa por `fix_food`, como `PATCH /foods/{id}`;
las reglas de cada formato son las de `PackageIn`. No hay otra ruta de cálculo: lo que
se guarda lo lee `app/packages.py` igual para `search_foods`, `preview_food` y `log_food`.

**Semántica (`correct_food`).**

| Parámetro | Qué hace |
|---|---|
| `packages` con `id` | Actualiza ese formato: cambian sólo los campos que se dan (`null` explícito borra uno). Conserva su `id`. |
| `packages` sin `id` | Si ya hay un formato con el mismo neto, lo actualiza (así repetirlo no lo duplica); si hay varios con ese neto y la etiqueta no lo decide, **se rechaza pidiendo el `id`**; si no hay ninguno, lo añade. Uno nuevo necesita `source`. |
| `remove_package_ids` | Quita esos formatos. Es la única forma de quitar uno. |
| `replace_packages: true` | `packages` (sin `id`) pasa a ser la lista entera. Explícito; con `id` o con `remove_package_ids` se rechaza. |
| `package_basis` | `net` / `drained`. `drained` pide algún formato con peso escurrido. |
| Nada de lo anterior | Los formatos no cambian. |

El envase de antes (`package_grams` sin filas) se conserva como un formato más al tocar
los formatos, para que añadir uno no lo borre por omisión. La respuesta (`CorrectedFood`)
trae `before.packages` y `food.packages`, con sus `id` y `package_basis`.

**Peso por unidad.** Dos cosas distintas, y se dicen aparte:

- `unit_grams` (columna nueva): el peso de una unidad **declarado** por la etiqueta o la
  ficha («12 bolitas de 28 g»). Si las cifras van por neto (o nadie dijo la base y no hay
  escurrido), «dos unidades» lo usa.
- `avg_unit_grams` (calculado, no se guarda): el neto en gramos entre `units`.

La línea por unidades dice cuál usó (`package.unit_grams`, `package.unit_grams_declared`).
Un recuento hecho mirando una foto no es `units`: las instrucciones del MCP (regla 17) lo
prohíben, y `confirmed: true` sólo va con el «vale» del usuario. `unit_grams × units` no
puede pasar del neto en más de un 5 % (422 / rechazo).

**Referencia.** `reference` (columna nueva, hasta 300 caracteres): dónde se leyó el
formato (URL de la ficha, «etiqueta de la bolsa»), para poder comprobarlo. `source` sigue
siendo la clase de fuente (`off`, `label`, `brand`, `supermarket`).

**Lo que no se mueve.** Un cambio sólo de formatos (`packages`, `package_basis`) no toca
las cifras ni `source_kind`, **no revisa** un provisional (sigue `needs_review`) y **no
rehace** ninguna entrada, tampoco de un provisional: la regla de recomputación de
provisionales (CLAUDE.md, «`log_entries` congela») es para cifras mal tecleadas, y un
formato no cambia cifras. El diario guarda gramos, nunca un formato.

**Autorización, idempotencia, trazabilidad.** Sólo alimentos tuyos: el catálogo compartido
se rechaza. Cada llamada va por `request_id` (`_once`): repetirla devuelve lo mismo sin
volver a escribir. El historial (`food_changes`) apunta ahora `packages` (sin `id`) y
`package_basis` en cada cambio, con canal `chat` y la operación MCP.

**REST.** `PackageIn`/`PackageOut` ganan `unit_grams` y `reference`; `PackageOut`, además,
`avg_unit_grams`. `PATCH /foods/{id}` sigue sustituyendo la lista entera (la hoja de la app
manda todas), y un PATCH sólo de formatos tampoco revisa el alimento. Migración
`e5b9d3a7c418` (sobre `c2f5a8e1d374`).

**Tests.** `tests/features/formats_from_chat.feature` (MCP + REST, sintéticos),
`tests/unit/test_packages.py` y `tests/test_food_packages.py`.

**Pendiente, a mano.** Comprobar en ChatGPT, tras «Refresh» del conector, que el esquema
nuevo de `correct_food` aparece; probarlo contra `fitit_dev` con los sintéticos, nunca con
consumos ficticios en producción.
