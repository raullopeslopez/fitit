# Trazabilidad y corrección del catálogo (P0.2, #412)

Decidido el 2026-12-08, sobre el contrato de identidad de #409
(`docs/identidad-producto.md`). Dice **de dónde salen las cifras** de un alimento,
cómo se corrige uno y qué rastro deja. El código está en
`backend/app/food_provenance.py` (lectura e historial), `backend/app/nutrition.py`
(`grams_beyond_100`, la coherencia) y las dos puertas de siempre,
`add_food` y `fix_food` (`backend/app/routers/foods.py`), que usan la app y el chat.

## 1. Qué se encontró al auditar

Ya había piezas, repartidas y sin contrato:

- `foods.source` (`ciqual`, `off`, `manual`, `chat`) y `source_ref` (la clave del
  import: código CIQUAL o EAN) — origen de la **fila**, no de las cifras.
- `source_kind` (`off`, `label`, `brand`, `supermarket`) y `source_note` (URL o
  «etiqueta») — sólo los rellenaban el chat y el escáner.
- `needs_review` — provisional de un chat. Al confirmarlo **no quedaba fecha**: un
  alimento revisado y uno de antes de existir la revisión eran indistinguibles.
- **No existía**: la base de las cifras (por 100 g o por 100 ml: una bebida de Open
  Food Facts se guardaba por 100 ml en columnas `_100g` sin decirlo), la fecha de
  verificación, quién verificó, ni ningún historial de cambios.
- Coherencia: el chat rechazaba kcal que no cuadran (`kcal_disagreement`); la app
  no comprobaba nada, ni siquiera macros que suman más de 100 g.
- Duplicados: `create_food` rechazaba la misma identidad; **corregir** no, así que
  renombrar un alimento lo podía dejar igual que otro tuyo.
- `correct_food` (chat) no aceptaba los campos de identidad; `PATCH /foods/{id}` sí.
- Corregir a mano una cifra borraba `source_kind` pero dejaba `source_note`: la URL
  de antes seguía firmando cifras que ya eran tuyas. (Se arregla en la procedencia,
  no borrando la nota: §4.)

## 2. Lo que se guarda

Tres columnas nuevas en `foods`, todas nulas, y **ninguna migración las rellena**:
una fila de antes no gana una verificación que nadie le dio.

| Columna | Valores | Quién la escribe |
|---|---|---|
| `nutrient_basis` | `100g` \| `100ml` | Alta y corrección (`FoodIn`/`FoodPatch.nutrient_basis`, `per` en el chat). Con código y OFF, la ficha. |
| `verified_at` | momento | Alta no provisional, «Confirmar», toda corrección. |
| `verified_by` | `user` \| `barcode` | `user`: una persona (formulario, «vale» del chat, confirmar, corregir). `barcode`: el chat lo dio de alta por su EAN con la ficha de OFF, sin que nadie mirara. |

Y una tabla, `food_changes`: una línea por alta (`create`), corrección (`correct`) y
confirmación (`confirm`) de un alimento **tuyo**. Lleva quién (`user_id`), cuándo,
por dónde (`channel`: `app` \| `chat`, y `mcp_operation_id`), qué (`changes`:
`{campo: [antes, después]}`, sólo lo que cambió), la fuente tal como quedó
(`source_note`, `source_kind`) y cuántas entradas rehízo (`redone_entries`, sólo un
provisional). Una corrección que no cambia nada no deja línea. Nada la borra ni
la reescribe. El catálogo compartido no tiene historial: lo escriben los imports.

## 3. Lo que se lee: `provenance`

En `FoodOut` (`GET /foods`, `GET /foods/{id}`, `PATCH`, `POST`, el alimento de
`GET /foods/barcode/{ean}`) y en el chat (`search_foods`, `find_barcode`,
`preview_food` por línea, `create_food`, `correct_food`):

```json
{
  "origin": "label",          // ciqual | open_food_facts | label | brand | supermarket | user | null
  "reference": "product label", // código CIQUAL, «Open Food Facts, EAN …», URL o «etiqueta»
  "basis": "100g",            // 100g | 100ml | null
  "review": "verified",       // catalogue | provisional | verified | unverified
  "verified_on": "2026-12-08",
  "verified_by": "user",      // user | barcode | null
  "official": false
}
```

- **`official` es sólo CIQUAL** (tabla de composición publicada por ANSES, con su
  código). Open Food Facts lo rellena cualquiera; la etiqueta, la web de la marca o
  del súper, lo tecleado y lo que trae un chat son fuentes, no datos oficiales, y
  nunca se presentan como tales. Las instrucciones del MCP lo dicen (regla 15).
- **`review`**: `catalogue` (compartido: se lee, nadie aquí lo revisa),
  `provisional` (de un chat, sin «vale»), `verified` (con fecha y quién) o
  `unverified` (no consta: las filas de antes de #412, y las que se confirmaron
  antes de que hubiera fecha). Una fila de antes **nunca** se lee como verificada.
- **`origin`** sale de `source_kind` si lo hay; si no, `user` para lo tecleado en la
  app y para un alimento de chat cuyas cifras se reescribieron a mano; `null` si
  nadie lo dijo (un alimento de chat de antes de `source_kind`). Un alimento de chat
  sin `source_kind` pero verificado por una persona se lee como reescrito a mano: el
  chat siempre dice la clase de su fuente, así que si falta es que se olvidó al
  teclear encima. Entonces `reference` es `null` aunque la nota siga guardada (ver §4).
- **Lo deducido al leer**, sin guardarlo: CIQUAL es por 100 g; la referencia de una
  fila del catálogo es su `source_ref`; un alimento escaneado en la app (`off` sin
  nota) se refiere a «Open Food Facts, EAN» de su código.
- La propuesta de OFF que todavía no es un alimento (`find_barcode`,
  `GET /foods/barcode/{ean}` con `resolution = open_food_facts`) lleva su
  `provenance` con `review: null`.
- `FoodOut.mismatch` dice si las kcal no cuadran con los macros.
- Historial: `GET /foods/{id}/changes` (sólo lo tuyo; de otro, 404; del catálogo, `[]`).

## 4. Corregir

Una sola función, `fix_food`, para `PATCH /foods/{id}` y `correct_food`:

- **Autorizado**: sólo lo tuyo. El catálogo, 403 en la app y rechazo en el chat; lo
  de otro, 404. El chat necesita permiso de escritura.
- **Coherente**: proteína + grasa + hidratos + fibra, como quedarían, caben en 100 g
  (±2 g de redondeo; la fibra no cuenta dos veces en `by_difference`; por 100 ml no
  se decide). Si no, 422 / rechazo, también al dar de alta. Las kcal que no cuadran
  son una sospecha y no un imposible: el chat las rechaza (no es quien mira la
  etiqueta); la app las guarda si tú las escribiste y lo dice en `mismatch`, como ya
  avisaba la pantalla.
- **Desconocido sigue desconocido**: sólo cambia lo que se manda; un nutriente que no
  se dice queda `null`.
- **Sin duplicados**: si cambia nombre, marca, variante o estado y queda con la misma
  identidad (`same_identity`) que **otro alimento tuyo**, 409 en la app (con ese
  alimento) y rechazo en el chat (con su `food_id`). Otra variante u otro estado sí
  entra. Una ficha tuya de algo que también está en el catálogo es legítima.
- **Hacia delante**: lo apuntado conserva sus cifras (`log_entries` congela). La
  única excepción sigue siendo la de CLAUDE.md: corregir un provisional rehace todas
  sus entradas; nada de esto la amplía.
- **La fuente**: cifras nuevas del chat traen su fuente, que sustituye a la anterior.
  Cifras reescritas a mano olvidan `source_kind`, y **`source_note` se queda como
  estaba**. #412 borraba también la nota; el usuario lo rechazó el 2026-12-08 y se
  volvió a lo de antes. Las cifras quedan tuyas (`origin: user`, verificadas por ti,
  `verified_by: user`) y la procedencia no las atribuye a la nota: `reference: null`,
  nunca `official`, nunca `verified_by: barcode`. La nota sigue en `FoodOut.source_note`
  (y en el historial de cada cambio) como lo que es: de dónde salieron las cifras
  antes de que las corrigieras.
- **Identidad desde el chat**: `correct_food` acepta `variant`, `state`, `retailer`,
  `manufacturer` y `per`, y pasa por `fix_food` como la app. Cierra el hueco de #409.
- Corregir verifica (`verified_by: user`) y deja su línea en el historial.

## 5. Abierto

- `POST /foods` (la app) no rechaza la misma identidad que otro alimento tuyo; el
  chat sí. Cambiarlo cambia lo que ve la app al dar de alta: pide tu visto bueno.
- La app no manda `nutrient_basis`: el formulario dice «por 100 g», pero un escaneo
  de bebida guarda cifras por 100 ml. Hace falta que la pantalla lo mande.
- Si OFF propone cifras que no caben en 100 g, el formulario de la app las enseña y
  al guardar llega un 422 (antes se guardaban).
- Los imports del catálogo no ponen fecha de versión (CIQUAL 2020, la descarga de
  OFF): `verified_on` del catálogo es `null`.
- Las entradas del diario no guardan la procedencia con la que se apuntaron; el
  historial y las fechas permiten reconstruirla.
