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
  alguien lo diga en la app (`PATCH /foods/{id}`); el chat no puede (`correct_food` es de
  #412).
- El import del catálogo (`scripts/import_off.py`) no escribe filas de formato: sus
  envases siguen como `package_grams` de unidad desconocida.
- Sin densidades: «media lata de 330 ml» no se pesa.
