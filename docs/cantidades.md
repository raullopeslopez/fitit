# De dónde sale una cantidad (incertidumbre de cantidades)

Decidido el 2026-12-08, #411 (P0.5, épica #408, feedback Fitit #20). Código:
`backend/app/quantity.py`; migración `664353ef9239`.

## El problema

«Un plato de lentejas» lo estimó el chat la primera vez (≈300 g) y quedó como
medida tuya. La segunda vez pesaba lo mismo y **dejaba de ser estimación**: repetir
una cifra que nadie midió la convertía en cierta. Lo mismo con «tu cantidad de
siempre» cuando todas las veces había sido una estimación.

## Qué significaba `estimated` antes (auditoría)

| Dónde | Qué era |
|---|---|
| `log_entries.entry_source = 'estimated'` | La única marca de una entrada. La escribían: el chat con `estimated: true`, la primera medida de casa (`measure_grams`), los gramos de Gemini en la voz, «Comer fuera» (`dishes.estimated`) y los platos de un plan. La app la pinta «~300 g · estimado». |
| `estimated` en MCP (`get_day`, `preview_food`, `log_food`, `edit_entry`) y REST (voz) | `entry_source == 'estimated'`. Sin estado «no se sabe». |
| `dishes.estimated` | Los gramos de un sitio de fuera los puso un modelo; lo apuntado desde él va `estimated` hasta que lo corriges. Ya era «reutilizar conserva la estimación». No cambia. |
| `foods.kcal_estimated` | Otra cosa: las **kcal** de CIQUAL que salen de Atwater. Incertidumbre del **nutriente**, no de la cantidad. No cambia. |
| `portions` | No guardaba nada: una medida estimada por el chat y una que confirmaste en la app eran iguales. |

## El vocabulario

### `log_entries.quantity_source` (nullable)

| Valor | Qué es |
|---|---|
| `declared` | La pesaste o la dijiste tú (gramos dichos al chat, tecleados en la app, corregidos). |
| `estimated` | La estimó el chat o un modelo sin que nadie la dijera. |
| `portion` | Salió de una equivalencia: una ración («plato», «unidad»), tuya o del alimento. Si es cierta lo dice la ración. |
| `standard` | Una medida de cocina de tamaño estándar (cucharada, vaso: `nutrition.MEDIDAS`). |
| `usual` | Tu cantidad de siempre (la moda de lo que apuntas). |
| `package` | Un formato comercial («medio bote», «una lata»): `app/packages.py`, #413. |
| `NULL` | No se sabe: filas de antes de #411, el lote de la voz sin estimar, `repeat`/`template`. |

### `log_entries.quantity_estimated` (nullable, tres estados)

`true` estimación · `false` cierta · `NULL` **no se sabe**. Con `true`,
`entry_source` es además `'estimated'`, así que `estimated` en REST y MCP sigue
significando lo mismo y la app no cambia. Congelado como las macros: confirmar
una medida después **no** reescribe lo ya apuntado.

### `portions.provenance` y `portions.confirmed` (nullable)

`provenance`: `declared` (el peso lo dijiste tú), `estimated` (lo estimó el chat,
`measure_grams`), `package` (reservado, #413) o `NULL` (nadie lo apuntó).
`confirmed`: `true` si la confirmaste o recalibraste, `false` si no, `NULL` si no
se sabe. Una ración es estimación mientras `provenance = 'estimated'` y no esté
confirmada (`portion_estimated`); `NULL` en las dos es «no se sabe», nunca «cierta».

## Las reglas

- **Reutilizar no confirma.** Una medida que estimó el chat sigue dando entradas
  estimadas —por el chat (`log_food`, `preview_food`) y en la app (`portion_id`)—
  hasta que la confirmas o la recalibras.
- **Confirmar es un acto tuyo.** Hoy: fijar la ración en la app
  (`POST /foods/{id}/portions`, la hoja de la voz), que la deja `declared` y
  confirmada. Corregir **una entrada** (`edit_entry`, «Corregir») hace cierta esa
  entrada (`declared`), pero no confirma la medida de la que salió.
- **Tu cantidad de siempre** es estimación si todas las veces lo fue; deja de
  serlo en cuanto una vez la dijiste; si no, no se sabe.
- **`preview_food` no escribe**: calcula las mismas marcas que `log_food` con el
  mismo `_resolve`, sin guardar entrada ni medida.
- **Cantidad incierta no es nutriente desconocido.** Un alimento sin kcal sigue
  dando `kcal: null` aunque la cantidad sea estimada; nada lo vuelve cero.
- **El chat ve qué medidas son estimación**: `search_foods`/`find_barcode` dicen
  `estimated` en cada ración, y cada línea trae `quantity_source` y
  `quantity_estimated` además del `estimated` de siempre.

## La migración (conservadora)

`664353ef9239` (sobre `b9d2e6f1a487`) añade las cuatro columnas, todas nulas, y
sólo escribe hacia menos certeza:

- Entradas con `entry_source = 'estimated'` → `estimated` / `true`. El resto se
  queda `NULL`/`NULL`.
- Raciones tuyas (`user_id` no nulo) que no son «unidad» → `estimated` / `false`:
  sólo las pudo escribir el chat (`_keep_measure`, desde #394), porque la app sólo
  guarda raciones tuyas desde la hoja de la voz, y ésa sólo pregunta «unidad».
  Una «unidad» tuya pudo venir de cualquiera de los dos: se queda sin saber.
  Las del alimento, también.

## Contrato con #410 (medidas personales) y #413 (formatos)

- #410 corrige y borra medidas tuyas por una función de dominio. Cuando eso sea
  una confirmación o recalibración explícita, llama a
  `app.quantity.mark_portion_confirmed(portion)` (conserva `provenance`, pone
  `confirmed = true`) o, si el usuario dijo el peso,
  `mark_portion_declared(portion)`. #410 no añade columnas a `portions` ni a
  `log_entries`.
- #413 (hecho, docs/formatos-comerciales.md) escribe `quantity_source =
  'package'` en la entrada, con `quantity_estimated` `false` si el formato tiene
  fuente o está confirmado y `NULL` si no. Los formatos no son raciones: viven en
  `food_packages`, así que `portions.provenance = 'package'` sigue sin escribirse.

- #414 (docs/cocina.md) usa este vocabulario sin ampliarlo: unos ml con densidad
  documentada son `declared`; la calibración del pulverizador es una ración tuya
  («pulsación»); la grasa de la sartén (`fat_scope: cooking`) entra como
  estimación. Lo suyo propio va en `log_entries.volume_ml` y `weight_basis`.

## Abierto

- «Corregir» en la app (`PATCH /food-log/{id}`) sobre una entrada **estimada**
  la repesa pero la deja estimada, como hasta hoy; el MCP sí la desmarca.
- No hay forma de confirmar una medida desde el chat sin cambiar su peso; lo
  natural es que venga con #410.
- Las raciones del alimento (CIQUAL, OFF, `piece_grams` de `create_food`) no
  dicen de dónde salen: quedan `NULL`.
