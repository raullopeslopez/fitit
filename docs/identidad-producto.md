# Identidad de producto (P0.1, #409)

Decidido el 2026-12-08. Este es el contrato sobre el que construyen #412 (trazabilidad y
corrección de catálogo) y #413 (formatos comerciales). Dice **qué producto es** un
alimento de `foods`, cómo se busca y qué pasa cuando la búsqueda no basta para saberlo.
El código está en `backend/app/product_identity.py` (reglas puras) y
`backend/app/food_search.py` (la búsqueda). Las dos cosas son de la app y del chat a la
vez: REST y MCP no tienen lógica propia.

## 1. Qué se encontró al auditar (antes de este cambio)

- **Búsqueda de la app** (`GET /foods`): buscaba todo lo escrito como una sola subcadena.
  «queso batido hacendado» no encontraba nada, y un plural («yogures») tampoco encontraba
  el singular. No buscaba por súper («mercadona» no daba Hacendado) ni por código de barras.
- **Búsqueda del chat** (`search_foods`): tenía una consulta propia cuando había marca
  (`_search_brand`). Eran dos servicios que podían contestar distinto.
- **Código de barras**: se comparaba la cadena tal cual. `08480000123456` y
  `8480000123456` eran dos códigos: no lo encontraba y dejaba darlo de alta dos veces. Si el
  catálogo tenía el código repetido, devolvía la fila que la base diera primero.
- **Desempate del chat** (`_pick`): sin marca dicha y con varios candidatos, si sólo uno
  era de tu súper lo **elegía solo**. Con «pechuga de pollo», un fiambre Hacendado le
  ganaba a la pechuga cruda de CIQUAL sin preguntar. Con marca dicha y un único producto de
  esa marca, lo mismo.
- **Quitar repetidos**: dos fichas del catálogo con el mismo nombre y marca y cifras
  parecidas se fundían, aunque fueran variantes distintas («natural» y «con fresa»).
- **Duplicados del chat**: `create_food` rechazaba cualquier alimento con el mismo nombre y
  marca, así que no se podía dar de alta otra variante.
- **No existía** fabricante, súper, variante ni estado. La marca y el código ya estaban.

## 2. Los campos

Un alimento es **genérico** (sin identidad comercial: CIQUAL, lo casero) o un
**producto** (lleva marca, código, fabricante o súper). Todos los campos son nulos, y
**`NULL` es «nadie lo ha dicho», nunca «no tiene»**.

| Campo | Columna | Significado |
|---|---|---|
| `brand` | `foods.brand` (+ `brand_folded`) | La marca del envase. Puede ser de distribuidor (Hacendado). |
| `manufacturer` | `foods.manufacturer` | Quien lo fabrica, cuando no es la marca. Casi siempre desconocido. |
| `retailer` | `foods.retailer` (+ `retailer_folded`) | El súper que lo vende, escrito por alguien. |
| `variant` | `foods.variant` | Lo que separa dos productos con el mismo nombre y marca: «natural», «con fresa», «finas lonchas». |
| `state` | `foods.state` | `raw` (crudo, se cocina en casa), `cooked` (cocinado) o `cold_cut` (fiambre, embutido: loncheado y listo para comer). |
| `barcode` | `foods.barcode` | El EAN/GTIN tal como se guardó. |

Lo que sale en cada respuesta (`FoodOut.identity` en la app, `identity` en el chat):

```json
{
  "kind": "product",            // 'generic' | 'product'
  "brand": "Hacendado",
  "manufacturer": null,
  "retailer": "Mercadona",
  "retailer_source": "brand",   // 'declared' (escrito) | 'brand' (marca blanca) | null
  "variant": null,
  "state": "cold_cut",
  "state_source": "inferred",   // 'declared' (escrito) | 'inferred' (deducido) | null
  "barcode": "8480000123456",
  "gtin": "8480000123456"       // forma canónica de 13 cifras (14 si es un GTIN-14 de verdad)
}
```

**Lo deducido se dice deducido**, y no se guarda:

- El súper de una marca blanca (`WHITE_LABELS`: Hacendado → Mercadona, Eroski, Auchan y
  Alcampo → Alcampo, Dia, Carrefour, Milbona → Lidl). Una marca que no está ahí no se
  atribuye a ningún súper.
- El estado: escrito manda; si no, el subgrupo CIQUAL `0404` (derivados cárnicos) es
  `cold_cut`, y si no, las palabras del nombre y de los alias (fiambre, lonchas, jamón,
  york, chorizo… → `cold_cut`; cocido, asado, plancha… → `cooked`; crudo → `raw`). Sin
  pistas, `null`. Limitación conocida: «Pechuga de pavo 92 %» no dice que es fiambre; hay
  que escribirlo (`state`).

**Identidad no es alias.** `food_aliases` son otras formas de **llamar** a un alimento
(«acelgas»). Buscar por un alias puede traerlo; nunca lo convierte en otro producto ni le
añade identidad.

**Mismo producto** (`identity_key`): mismo nombre, marca, variante y estado, plegados. Dos
filas con distinta clave son dos productos y nada las funde. Con la misma clave, además
hacen falta cifras iguales o a un redondeo (±5 kcal, ±1 g de proteína) para tratarlas como
la misma al buscar.

**Quién escribe** los campos: sólo las dos puertas de siempre. `POST /foods` y
`PATCH /foods/{id}` (`FoodIn`/`FoodPatch`, vía `IdentityIn`) y, desde el chat,
`create_food` (`variant`, `state`, `retailer`, `manufacturer`), que pasa por la misma
`add_food`. Ninguna migración ni import rellena nada a toro pasado. `correct_food` del chat
los acepta desde #412, por `fix_food` como `PATCH /foods/{id}`, y una corrección que
dejara el alimento con la misma identidad que otro tuyo se rechaza
(`docs/trazabilidad-catalogo.md`).

## 3. El código de barras

- Se acepta con 8, 12, 13 o 14 cifras. `gtin()` da la forma canónica (13 cifras;
  14 sólo si el primer dígito no es 0). `gtin_forms()` da todas las formas en que puede
  estar guardado (8/12/13/14 con ceros de relleno), y **toda** comparación de códigos usa
  esas formas: buscar, resolver, rechazar un código repetido y quitar repetidos.
- No se reescribe lo guardado: un código entra como se dio.
- **Resolver es inequívoco**: lo tuyo antes que el catálogo y, si el catálogo lo tuviera
  dos veces, siempre la misma fila (la más completa; a igualdad, la más antigua).
- Cada resolución dice de dónde sale (`resolution`, en `GET /foods/barcode/{ean}` y en
  `find_barcode`):

| `resolution` | Qué significa | ¿Escribe algo? |
|---|---|---|
| `mine` | Un alimento tuyo con ese código | No |
| `catalogue` | El catálogo compartido lo tiene | No |
| `open_food_facts` | Propuesta de OFF para darlo de alta | No |
| `unknown` | OFF no lo conoce | No |
| `unusable` | OFF lo tiene a medias (`reason`) | No |
| `offline` | No se pudo preguntar a OFF | No |

## 4. Buscar

Un solo servicio, `food_search.search(session, user_id, text, brand=None)`, para
`GET /foods?q=` y el `search_foods` del chat:

- **Código** (8–14 cifras): sólo los alimentos con ese código, en cualquiera de sus formas.
- **Palabras**: cada palabra (sin las vacías: «de», «la»…) tiene que estar en el nombre,
  la marca, el súper escrito o un alias, en cualquier orden. Una palabra que es una cadena
  («mercadona») vale también por sus marcas blancas. Cada palabra vale también en singular
  («yogures» → «yogur»).
- **Marca** (`brand`, sólo el chat): filtra, no ordena. Marca o súper; si no hay nada de
  esa marca, no sale otra.
- **Orden**: nombre exacto, empieza por, contiene, todas las palabras en el nombre, y
  después los que sólo casan por marca, súper o alias. Lo tuyo antes a igualdad.
- **`match`** en cada resultado:
  - `barcode`: es **ese** producto. Lo único que identifica.
  - `name`: el nombre entero coincide con lo escrito. Dos marcas pueden tener el mismo.
  - `partial`: se parece. **Parecerse no es verificar**: el chat tiene que decir qué
    producto y de qué marca antes de apuntarlo.

## 5. Elegir un alimento para una línea (apuntar desde el chat)

`log_food` y `preview_food` casan el texto como la voz (`choose_food`: costumbres
primero, lo tuyo, y si no `ambiguous`). Encima, en el chat:

1. **La marca dicha manda.** Sólo productos de esa marca o súper; si no hay ninguno, vuelve
   `missing` con los que sí hay.
2. **El desempate por tu súper** (Hacendado, Eroski) y el desempate entre los de la marca
   dicha **sólo eligen entre los que pueden ser lo pedido** (`may_stand_for`):
   - un `cold_cut` sólo se elige si se pidió fiambre (fiambre, lonchas, jamón…);
   - si se pidió crudo («crudo», «fresco») o cocinado («asado», «a la plancha»), no se
     cambia por el otro;
   - sin estado dicho («pollo», «pollo troceado»), vale cualquiera menos un fiambre.
3. Si no queda uno claro, la línea vuelve **`ambiguous` con candidatos**. Cada candidato
   lleva `identity` (marca, súper, variante, estado, código) para preguntar bien: «¿la
   pechuga cruda o el fiambre de pechuga Hacendado?». Nunca se elige en silencio otro
   producto.
4. **Las costumbres siguen mandando**: si sueles apuntar el fiambre al decir «pechuga de
   pollo», se apunta el fiambre. Es tu dato, no un parecido.

## 6. Dar de alta sin duplicar

`create_food` rechaza un alimento que ya tienes (o que está en el catálogo) con la **misma
identidad** (nombre, marca, variante y estado), dando su id. Otra variante u otro estado
del mismo nombre y marca es otro producto y sí entra. Un código que ya tienes, con
cualquier relleno, se rechaza en la app (409) y en el chat.

**La app también, desde el 2026-12-08 (decisión del usuario).** `POST /foods` rechaza con
409 otro de **tus** alimentos con la misma identidad; la comprobación vive en `add_food`,
la puerta compartida, así que vale igual para el chat. El `detail` es el del código
repetido (`message` + `food {id, name, brand}`), con el mensaje
«ya tienes ese producto: «Yogur griego» (Hacendado), alimento 12. Mismo nombre, marca,
variante y estado». Tener tu ficha de algo que también está en el catálogo compartido
sigue permitido en la app (es tuya y la corriges tú); el chat, en cambio, también mira el
catálogo antes de crear. El formulario «Nuevo alimento» enseña el mensaje encima de
«Guardar alimento» y deja volver a intentarlo.

## 7. Lo que no cambia

- Búsquedas genéricas («arroz», «pollo»), costumbres (`/foods/frequent`, `habits_for`) y
  la caja vacía (tu estantería) se comportan igual.
- Nada reescribe el diario: la identidad es del alimento, y `log_entries` sigue congelando.
- La app no enseña nada nuevo todavía: los campos viajan en la respuesta.

## 8. Abierto (para #412 y #413)

- ¿Un mismo producto con varios EAN (pack de 4 y de 8)? Hoy son dos alimentos; #413 decide
  si se promueve `barcode` a tabla.
- La hoja de «Corregir» (app) aún no escribe los campos de identidad;
  `PATCH /foods/{id}` y `correct_food` (chat, desde #412) sí.
- El import de Open Food Facts no rellena `retailer` ni `variant` (OFF trae `stores`, pero
  lo rellena cualquiera: dato interpretado, no identificado).
- No se valida el dígito de control del EAN: un código mal tecleado se guarda tal cual.
