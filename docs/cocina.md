# Cocina: grasa añadida, volumen y crudo/cocinado

Decidido el 2026-12-08, #414 (P0.6, épica #408, feedback Fitit #21). Código:
`backend/app/cooking.py` (lo que se valida), `backend/app/nutrition.py`
(`gramos_de_volumen`, `gramos_repartidos`, `DENSIDAD_ACEITE`); migración
`fd1089ffe2ad`. Lo comparten `POST /food-log` y el MCP (`preview_food`, `log_food`).

**El agente interpreta** la técnica y los ingredientes («a la plancha con seis
pulsaciones, para dos»); **Fitit calcula y valida**. Nada de factores de cocción,
de merma ni de absorción sin fuente.

## Auditoría (lo que había)

| Dónde | Qué hacía |
|---|---|
| `nutrition.MEDIDAS` | Cucharada 15 g, cucharadita 5 g, vaso 200 g, taza 240 g, **iguales para todo alimento** (docs/medidas-caseras.md). Una cucharada de aceite pesa 15 g aunque sean 13,65. |
| `ingredient_line.py` | El parser de recetas toma 1 ml = 1 g para todo, aceite incluido; la cifra queda a la vista en el borrador. |
| `dishes.basis` (`raw`/`cooked`) y `method` | Un plato dice cómo se pesa; no hay conversión entre bases, a propósito. |
| `Batch` / `gramos_de_fraccion` | La olla se reparte por fracción de la receta; el peso cocinado sólo traduce la fracción. |
| MCP `log_food` | Sin mililitros ni reparto ni crudo/cocinado. «Pulsación» era una medida de casa cualquiera: sin peso, pedía `measure_grams`; con él, estimación guardada como tuya. «6 pulsaciones» no casaba con «pulsación». |
| Instrucciones MCP, regla 5 | «Comer fuera: estima la ración, aceite incluido». Nada impedía sumar aceite a un frito que ya lo trae. |
| «Comer fuera» (Gemini, `hidden_fat`) | Con «sí», una línea de aceite o salsa obligatoria, también para un frito. Resuelto el 2026-12-08 (ver «Comer fuera»). |

## Volumen → masa

Sólo con densidad documentada. Hoy, los aceites de cocinar (el nombre empieza por
«aceite» y su grasa, si se sabe, pasa de 90 g/100 g): **0,91 g/ml**, FAO/INFOODS
Density Database v2.0 (2012), aceite de oliva a 20 °C; los de semillas dan
0,91–0,92. 10 ml → 9,1 g. Cualquier otro volumen vuelve pidiendo gramos (MCP
`needs_amount`, REST 422): no se toma como agua.

**Las medidas de cocina también (decidido por el usuario el 2026-12-08).** Una
cucharada (15 ml), cucharadita, vaso o taza de un alimento con densidad pesa sus ml
por ella: una cucharada de aceite, 13,65 g. Sin densidad, la tabla de siempre (15 g).
Misma cuenta (`nutrition.gramos_de_medida`) en REST, voz, MCP y el borrador de un
plato desde receta; lo ya apuntado no cambia (docs/medidas-caseras.md §2).

La entrada guarda los ml (`log_entries.volume_ml`) junto a los gramos, y la cantidad
es `declared` (#411): la dijiste tú. Repesarla en gramos olvida los ml, como «2 cdas».

## Calibración del pulverizador

No hay mecanismo nuevo: es **una medida tuya** «pulsación» sobre el aceite (#410),
con su procedencia (#411). Se guarda y se corrige con `correct_measure` (chat) o
`POST /foods/{id}/portions` (app): queda `declared`. 6 pulsaciones con 0,25 g → 1,5 g,
cierta. Corregirla no mueve lo ya apuntado. Sin calibración, «6 pulsaciones» **no se
adivina**: vuelve pidiendo el peso de una (`measure_grams`); si el chat lo estima,
queda como estimación hasta que la confirmes. Las medidas casan en singular o en plural.

## Grasa añadida y fritos

La grasa va en su propia línea con `fat_for` (las posiciones de las líneas para las
que se usó) y `fat_scope`, obligatorio con ella:

| `fat_scope` | Qué es | Cómo entra |
|---|---|---|
| `cooking` | En la sartén o la bandeja | **Estimación**: no se sabe cuánto quedó en el recipiente. No se da por absorbida entera ni se aplica un porcentaje. |
| `eaten` | Toda en el plato (aliño, spray sobre la comida) | Como se dijo. |
| `extra` | Encima de la grasa que ya trae un frito | Como se dijo, y la respuesta lo dice: «only this extra is added». |

Un perfil que ya incluye la grasa de freír (`fat_in_profile: true`) **no admite**
`cooking` ni `eaten`: vuelve `fat_in_profile` («would count it twice»). Fitit nunca
suma aceite por su cuenta. Cada línea trae `added_fat {scope, for_foods, note}`.

## Reparto entre raciones

`split_servings` (y `eaten_servings`, 1 por defecto): la cantidad dada era para
varias raciones; se apunta tu parte, a partes iguales. 10 ml para dos → 4,55 g y
5 ml. La respuesta trae `split {total_grams, servings, eaten}`.

## Crudo o cocinado

`weighed` (MCP) / `weight_basis` (REST): cómo se pesó. Se guarda en
`log_entries.weight_basis`. Se compara con el estado del perfil:

- **`mismatch`** (pesado cocinado, cifras de crudo, o al revés): no se apunta
  (`basis_mismatch` / 422). No hay factor de cocción.
- **`pending`**: sólo se sabe un lado (el producto no dice su estado, o tú no
  dijiste cómo lo pesaste). Se apunta y la línea lo dice (`basis_note`).
- `match`, o nada si no se sabe ninguno de los dos (un yogur).

## «Comer fuera» (decidido por el usuario el 2026-12-08)

`POST /plans/out/estimate`: Gemini describe la comida en líneas y Fitit las casa con
alimentos. Con «llevaba aceite o salsa», el prompt pide la línea de aceite **pero no
para lo frito**, que ya trae en sus cifras la grasa de freírlo. El prompt no basta:
lo hace cumplir `cooking.fat_left_out`. Una línea de aceite (casada con un aceite
con densidad, o cuyo texto dice «aceite») se quita si otra línea es un frito
(`fat_in_profile` del alimento casado, o «frito/a/os/as» en su texto) **y** ninguna
otra podría llevar aceite aparte (plancha, salteado, asado, horno, ensalada, aliño,
tostada): como no se sabe para qué línea lo puso el modelo, con algo así se queda.
Una salsa (mayonesa, alioli) no es aceite de cocinar y se queda. Lo quitado va en
`fat_left_out` (sus textos). Lo que el usuario elige al cerrar la comida
(`PATCH /plans/entries/{id}` con `items`) no se toca: ahí ya decidió él.

## Dónde enchufa #409

El estado de un **producto** (crudo/cocinado, frito con su grasa) es de #409.
Hoy `cooking.profile_state` y `cooking.fat_in_profile` lo leen sólo del nombre
(«…, cruda», «Patatas fritas»); lo que el nombre no dice es `None`, nunca «crudo»
ni «sin grasa». Cuando #409 añada su estado al producto, esas dos funciones lo
leen de ahí primero y el nombre queda de respaldo. Nada más cambia: el estado de
**la entrada** (`weight_basis`) sigue siendo de la entrada, y `foods` no lleva
columnas de #414.

## Abierto

- ~~Una cucharada de aceite pesa 15 g~~: resuelto el 2026-12-08, pesa 13,65 g.
  Queda la hoja del alimento de la app: su «≈ 30 g» bajo el selector sale de la
  copia `MEASURES` de `food.js`, sin densidad, así que con aceite anuncia ≈ 30 g y
  se guardan 27,3 g. El parser de recetas sigue tomando 1 ml = 1 g en «10 ml de
  aceite» (sólo las medidas de cocina se repesan en el borrador).
- ~~«Comer fuera» puede añadir aceite a un frito~~: resuelto el 2026-12-08 (ver
  «Comer fuera» arriba). Queda que la pantalla de revisión no enseña todavía
  `fat_left_out`: la línea quitada simplemente no aparece.
- Qué grasa fue para qué línea se dice en la respuesta, pero no se guarda: la
  entrada del aceite no apunta a la del frito.
- `plan_dish` no acepta todavía ml, reparto ni grasa con alcance.
