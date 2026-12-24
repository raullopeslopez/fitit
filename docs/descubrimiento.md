# Descubrimiento de alimentos: auditoría, baseline y contrato (#420)

Épica #419. Lo que hay hoy, cuánto cuesta y qué contrato se construye en #421–#426.
Medido el 2026-12-13 contra producción (sólo lectura) y contra un Postgres 16 local.

## 1. Lo que hay

### Catálogo de producción

| | CIQUAL | Open Food Facts | Tuyo (manual) | Tuyo (chat) |
|---|---:|---:|---:|---:|
| Filas | 3.185 | 7.865 | 24 | 1 |
| Sin kcal | 93 (2,9 %) | 0 | 0 | 0 |
| Sin proteína | 18 | 52 | 0 | 0 |
| Sin grasa o hidratos | 90 | 84 | 0 | 0 |
| Sin fibra | 60 | 5.032 (64 %) | 11 | 1 |
| **Sin grupo/subgrupo** | 0 | **7.865 (100 %)** | 24 | 1 |
| Con código de barras | 0 | 7.865 | 18 | 0 |
| Con formato (`package_grams`) | 0 | 3.745 (48 %) | 0 | 0 |
| `needs_review` | 0 | 0 | 0 | 1 |

- **Familias**: sólo CIQUAL las tiene (`food_groups.familia(subgroup_code)`). Todo el
  catálogo comercial y todo lo tuyo carecen de ellas. Un filtro por familia que exija
  familia deja fuera el 71 % del catálogo y el 100 % de lo que compras.
- **Duplicados**: hay 1.082 pares nombre+marca repetidos en OFF, que suman 2.970 filas.
  Suelen ser el mismo producto en otro formato o con otro EAN. Además, 7 códigos de
  barras salen en más de una fila. `food_search._sin_repetidos` ya funde lo que es
  igual de verdad (mismo código, o misma identidad con las cifras a un redondeo), y
  `product_identity.identity_key` da la clave.
- **Identidad**: en OFF, `retailer` y `state` son nulos en la base en el 100 % de las
  filas. Se derivan al leer (`retailer_of` por marca blanca, `state_of` por palabras),
  así que no sirven para filtrar en SQL sin repetir esa derivación.
- **Índices de `foods`**: `user_id`, `name_folded`, `brand_folded`, `barcode`,
  `subgroup_code` y el único `(source, source_ref)`. No hay ninguno sobre las cifras.
  Con 11.000 filas no hace falta (§3).
- **Alias**: 5.962 (de la traducción de CIQUAL). Equivalencias para buscar por nombre,
  no para clasificar.

### Señales del usuario (el único con diario)

- 220 entradas en 31 días (desde el 2026-09-02); 107 alimentos distintos, 53 en los
  últimos 28 días. De las entradas, 72 son de CIQUAL, 51 de OFF y el resto tuyos.
- 17 platos y ninguna idea de plato pendiente.
- **La despensa está vacía** (`pantry_items` = 0). La disponibilidad «probable» que
  daría `despensa.alimentos_en_casa` no tiene datos hoy. El contrato la lleva, pero el
  MVP no puede apoyarse en ella: casi todo saldrá como `unknown`.
- Reglas: dos de proteína por kg (1,5–2 g/kg, `soft`). **No hay ninguna restricción
  expresa guardada**, ni alergia ni exclusión. Ver §4.4.

### Código a reutilizar

| Qué | Dónde | Para |
|---|---|---|
| Visibilidad (catálogo + lo tuyo, sin archivado) | `models.visible_foods` | primer filtro, siempre |
| Plegado y palabras | `naming.fold_exercise_name`, `food_search.query_words` | filtro por nombre, sin FTS |
| Deduplicación | `food_search._sin_repetidos`, `product_identity.identity_key` | un producto, una fila |
| Familia | `food_groups.familia` | diversidad y filtro (sólo CIQUAL) |
| Lo habitual | `routers/foods.py` `/frequent` (ventana, moda de cantidad, comida) | modo habitual. **Vive en un router**: #421 lo extrae a un servicio sin cambiar su respuesta |
| Cantidad práctica | `packages.py`, `my_measures.py`, `/frequent` | «un yogur», «medio paquete» |
| Aritmética | `nutrition.py` | kcal y macros de la cantidad propuesta; nada se calcula fuera |
| Disponibilidad | `despensa.alimentos_en_casa` | `probable`, si hay datos |
| Contexto | `get_profile`, `get_day` (objetivo, restante, proyección) | qué hueco llenar |

## 2. Modos

| Modo | Universo de candidatos | Por defecto |
|---|---|---|
| `habitual` | Lo comido en los últimos 28 días (los platos, todavía no: §5.2) | no |
| `hibrido` | Lo habitual más lo del catálogo que encaja, mezclados por el ranking | **sí** |
| `descubrimiento` | Lo que **no** has comido en 28 días: primero el catálogo y después, sólo en #424, fuera | no |

En los tres, lo comido en los últimos 3 días sale **penalizado**, no excluido: si es lo
único que encaja, sigue saliendo. «No lo has comido» nunca significa «lo tienes en casa».

## 3. Baseline

`backend/scripts/bench_discovery.py` siembra un catálogo con la forma del de producción
(3.185 + 7.865 filas, la misma proporción de nulos y sin grupo en lo comercial), un
usuario con 220 entradas y otro usuario cuyos alimentos no deben aparecer. Mide
`search_foods` de referencia y un **prototipo** de consulta de candidatos: filtra en
SQL (`visible_foods`, kcal > 0, proteína no nula, densidad proteica ≥ 8 g/100 kcal,
fuera lo de 3 días, universo según el modo), ordena por densidad y corta en k.

Postgres 16 local, caliente, n = 50:

| Llamada | p50 ms | p95 ms | filas | bytes JSON |
|---|---:|---:|---:|---:|
| `search_foods` (una palabra) | 21,9 | 57,5 | 400 (antes del corte de 30) | — |
| candidatos `habitual` k=10 | 4,7 | 9,8 | 10 | 2.444 |
| candidatos `habitual` k=30 | 6,1 | 7,3 | 25 | 6.108 |
| candidatos `hibrido` k=10 | 5,8 | 7,6 | 10 | 2.450 |
| candidatos `hibrido` k=30 | 4,1 | 6,3 | 30 | 7.321 |
| candidatos `descubrimiento` k=10 | 4,7 | 6,2 | 10 | 2.450 |
| candidatos `descubrimiento` k=30 | 4,7 | 7,0 | 30 | 7.321 |

`EXPLAIN ANALYZE` del híbrido con k=10 da 4,2 ms de ejecución y 0,17 ms de plan, con un
recorrido secuencial de `foods`. **No hace falta ningún índice nuevo.** Revisarlo si el
catálogo pasa de ~100.000 filas.

Fuera de la consulta, y por separado:

- **Red**: de este contenedor a `/api/health` en producción, p50 210 ms, p90 680 ms
  (TLS ya abierto). Desde el móvil o desde el cliente MCP será distinto. Es el coste
  que domina, y por eso cuenta el número de llamadas, no los milisegundos del motor.
- **Arranque en frío**: Render `plan: free` duerme el servicio tras inactividad, y
  despertarlo cuesta decenas de segundos. Se mide y se informa aparte; no entra en el
  p95 del motor.
- **Neon**: no se ha medido la consulta contra la base de producción, porque sólo
  existe el prototipo. #421 la mide en `fitit_dev`.

Lo que hay que reproducir:

```bash
cd backend
uv run python -m scripts.bench_discovery --database-url postgresql+asyncpg://USER:PASS@localhost/DESECHABLE
```

**Borra el esquema.** Nunca contra una base con datos.

## 4. Decisiones

### 4.1 Nulos

- Un filtro sobre un nutriente **no deja pasar el nulo**: no se puede comprobar. Pedir
  «≥ 20 g de proteína» con la proteína desconocida no es un sí.
- Un nutriente que **no está en el filtro** no excluye nada. Se devuelve `null` y se
  cuenta en `unknown`, como en `get_day`. La fibra (64 % nula en OFF) nunca filtra por
  defecto.
- Ningún ranking suma un nulo como cero. Si la puntuación necesita una cifra que falta,
  esa componente no puntúa y el motivo lo dice (`reasons: ["protein_unknown"]`).
- Las kcal de la cantidad propuesta las calcula `nutrition.py`. Si falta alguna cifra,
  la línea sale con `null` y `uncertainty`.

### 4.2 Sin categoría

- **No se clasifica el catálogo para el MVP.** Un candidato sin familia es válido y se
  marca `family: null`.
- La diversidad («no tres yogures») se hace por **familia cuando la hay y por
  `identity_key` cuando no**: dos productos de la misma marca y el mismo nombre base
  cuentan como repetidos. No se infiere familia por palabras en #421; si el ranking
  (#422) lo necesita, se propone allí con su test.
- Un filtro por familia («un lácteo») sólo puede ser exacto en CIQUAL. Sobre lo
  comercial cae al nombre (`query_words`), y el candidato lo dice:
  `matched_by: "name"` frente a `"family"`.

### 4.3 Identidad y duplicados

- La clave es `product_identity.identity_key`. Entre filas que comparten clave sale
  **una**: la tuya antes que la del catálogo y, si no, la más completa (`_completitud`).
- Dos variantes (otro sabor, otro estado) **no** se funden. Es la misma regla que en la
  búsqueda (#409), y no se reabre.
- Un producto tuyo y su gemelo del catálogo con el mismo EAN cuentan como uno.

### 4.4 Restricciones expresas

- Una restricción es **lo que el usuario dijo en esta petición** («sin lactosa», «nada
  de cerdo») o una que haya guardado explícitamente (#425). Nunca se infiere del
  historial: no haber comido nunca gambas no es una alergia.
- Se aplica como **filtro duro** y antes de ordenar. Una preferencia, como «me gusta
  el skyr», sólo ordena y nunca salta una restricción.
- Un alimento cuyo cumplimiento no se puede comprobar no se presenta como seguro. Pasa
  con «sin lactosa» sobre un producto sin lista de ingredientes en la base, que es el
  caso de todo el catálogo. Sale con `restriction_check: "unknown"`, o no sale si el
  usuario pidió certeza. El MVP sólo comprueba exclusiones por nombre y familia, y lo
  dice.
- Hoy no hay restricciones guardadas (§1): el MVP las recibe en la petición.

### 4.5 Disponibilidad

`known` (registrado como comprado en `pantry_items`, ≤ 14 días), `probable` (lo comes
cada semana: ≥ 1 vez en cada una de las 2 últimas semanas) y `unknown` (todo lo demás,
también lo del catálogo). Es una pista y no una promesa. Con la despensa vacía, el
`known` será raro.

## 5. Contrato

Dos capas. **Los candidatos** (#421, construido) son alimentos que pasan los filtros,
con sus cifras por 100 g. **Las alternativas** (#422 ranking, #423 cantidades y la
herramienta MCP `discover_foods`) los ordenan y los convierten en algo que se cuenta
(«un skyr de 150 g»), con las kcal de esa cantidad calculadas por `nutrition.py`.

### 5.1 Candidatos — `app/food_discovery.py` (#421)

`POST /foods/discover` y `POST /foods/discover/batch`. Son `POST` porque la pregunta
lleva rangos y listas, pero **no escriben nada**: un escenario cuenta filas antes y
después, y un test comprueba que todas las sentencias son `SELECT`.

Petición (todo opcional; los filtros se combinan con «y»):

```json
{
  "mode": "hibrido",                         // habitual | hibrido | descubrimiento
  "per_100g": {"protein": {"min": 10}, "kcal": {"max": 150}},
  "protein_per_100kcal_min": 8,
  "family": "lacteo",                        // las de food_groups.FAMILIAS
  "like": "yogur",                           // palabras, como la búsqueda
  "brand": "Mercadona",                      // marca o cadena (marca blanca incluida)
  "state": "cold_cut",                       // raw | cooked | cold_cut; estricto
  "has_package": true,
  "exclude": ["lactosa", "cerdo"],           // restricciones expresas: filtro duro
  "meal_slot": "snack",                      // el historial, sólo de esa comida
  "window_days": 28,                         // 7..90
  "k": 10                                    // 1..30
}
```

El lote es `{"queries": [...]}`, con 3 preguntas como máximo y **un solo límite**: la
suma de sus `k` no pasa de 30. Por encima, 422 y no un recorte silencioso.

Respuesta (unos 500 bytes por candidato):

```json
{
  "candidates": [{
    "food_id": 3410, "name": "Skyr natural", "brand": "Hacendado",
    "kind": "product", "mine": false,
    "provenance": "off", "source_kind": null,
    "per_100g": {"kcal": 63, "protein": 11, "fat": 0.2, "carbs": 4, "fiber": null},
    "basis": null,
    "family": null, "matched_by": "name",     // family | name | null si no se pidió familia
    "state": null, "package_grams": 150,
    "novelty": "known", "times_eaten": 4, "last_eaten": "2026-12-11",   // known | not_recently | new_to_you
    "availability": "probable",              // known | probable | unknown
    "restriction_check": "name_only",        // passed | name_only | null sin restricciones
    "uncertainty": ["fiber_unknown", "family_unknown"],
    "reasons": ["eaten_often", "eaten_weekly", "data_incomplete"]   // §10
  }],
  "passed_filters": 17,                      // antes de quitar repetidos y cortar en k
  "excluded_unknown": {"protein": 1},        // fuera sólo por no saberse esa cifra
  "reasons": [],                             // no_history_in_window | nothing_passed_filters | fewer_than_k | count_capped
  "ranking": "ranking/1"
}
```

Cómo resuelve cada cosa:

- **Familia**: exacta en lo clasificado (`subgroup_code`); **sólo** en lo que no tiene
  clasificación (`subgroup_code IS NULL`) cae al nombre (`FAMILY_WORDS`). Un alimento de
  CIQUAL clasificado en otro subgrupo no es de la familia, se llame como se llame.
- **Restricciones**: las que se saben por familia (`RESTRICTIONS`: lactosa, lácteo,
  carne, pescado, huevo, frutos secos, legumbre) excluyen la familia y su vocabulario
  en el nombre y la marca. Las demás («cerdo», «gluten») sólo por nombre.
  `restriction_check` es `passed` sólo si todas se saben por familia y el alimento
  está clasificado; si no, `name_only`. El vocabulario se equivoca hacia excluir de
  más: «leche de avena» sale de «lactosa».
- **Estado**: se deriva al leer (`state_of`), porque en la base es nulo en todo lo
  comercial. Por eso se filtra después de la consulta y no en SQL, y un estado
  desconocido no pasa.
- **Orden**: el del ranking (§10). La consulta sólo decide qué filas entran en las
  300 que se ordenan: en híbrido lo que comes, después lo tuyo y lo que tiene más
  cifras.
- **Repetidos**: `food_search._sin_repetidos`, la misma regla que la búsqueda. El
  mismo código de barras sale una vez y es el tuyo; dos variantes siguen siendo dos.
- **Consultas**: cinco fijas, sea cual sea k (historial, filas, recuento, nulos
  excluidos y despensa). Sin `nutrients_json` y sin cargar formatos.

### 5.2 Alternativas — `app/food_alternatives.py` (#423)

`discover_foods` en el chat (`readOnlyHint`) y `POST /foods/discover/alternatives` en la
app: la misma función y la misma respuesta (un escenario compara las dos). Va en lotes,
`{"queries": [...]}`, hasta 3 preguntas cuyos `k` suman como mucho 30. Por defecto 6
alternativas por pregunta, para que el chat componga hasta tres. Cada pregunta admite
lo mismo que §5.1 y además **límites por cantidad** (`per_amount`: «≤ 250 kcal, ≥ 15 g
de proteína»), que se aplican antes de cortar y con las cifras de Fitit.

```json
{
  "ranking": "ranking/1",
  "results": [{
    "alternatives": [{
      "food_id": 3410, "name": "Skyr natural", "brand": "Hacendado",
      "amount": {"measure": "unidad", "count": 1, "grams": 150, "source": "package"},
      "nutrients": {"kcal": 94.5, "protein": 16.5, "fat": 0.3, "carbs": 6.0},
      "per_100g": {"kcal": 63, "protein": 11, "fat": 0.2, "carbs": 4},
      "provenance": "off", "novelty": "new_to_you", "availability": "unknown",
      "restriction_check": null, "reasons": ["fits_goals", "new_to_you"],
      "uncertainty": ["family_unknown"],
      "preview_item": {"food_id": 3410, "grams": 150}
    }],
    "passed_filters": 17, "excluded_unknown": {"amount": 1}, "reasons": []
  }]
}
```

Desde #425 cada resultado dice además con qué modo se contestó y de dónde salió
(`"mode": "hibrido", "mode_from": "default"`; o `request`, o `notes`) y qué apartaron
tus notas (`"excluded_by_notes": ["sardinas"]`). Ver §12. En las alternativas (chat y app) `mode` ya no tiene
valor por defecto en la pregunta: si no lo dice, decide §12.

**La cantidad** (`app/discovery_amounts.py`) sale de, por este orden:

1. la tuya: la moda de los últimos 90 días, con su medida si fue una («2 cda»), y de
   esa comida si se pidió una;
2. una unidad del envase según la etiqueta (`food_packages.unit_grams`), si cabe en una
   vez;
3. la ración por defecto del alimento;
4. el envase entero si es de una vez: hasta 150 g en sólidos (un yogur, un skyr, una lata
   de atún) y 350 g en bebidas (una lata, un batido); un fiambre, nunca.

Si no hay ninguna, `amount` es `null` con `amount_unknown`, y el chat estima como en
cualquier registro (regla 5). **No se inventa ninguna cantidad.** Las macros las
calcula `nutrition.macros_de`, la misma cuenta que `calcular_nutrientes` sin los
micronutrientes, porque el motor no carga `nutrients_json`. Pesado con hueso, no hay
macros aquí (`weighed_with_bone`): las pone `preview_food`.

**`preview_item`** va tal cual a `preview_food`, que es quien da las cifras finales; un
escenario comprueba que coinciden. Va en gramos, así que si se registra desde ahí la
entrada queda en gramos aunque la cantidad viniera de una medida.

**Tamaño**: con 6 alternativas, por debajo de 3.000 bytes en JSON compacto. Hay un
escenario que lo fija. El cliente MCP recibe además el mismo contenido como texto.

**Las instrucciones** del agente ganan la regla 21. Una pregunta de qué comer es una
sugerencia: ni registro ni plan. El caso normal se resuelve con `get_day` (si importa
lo que queda), una llamada a `discover_foods` con todo y `preview_food`. Como mucho tres
alternativas, cada una con una cantidad que se cuenta, las cifras de Fitit y su motivo.
«Probablemente en casa» sólo con `availability` known o probable. Nunca se relajan los
límites ni las exclusiones, y se registra sólo cuando el usuario dice que se lo comió.

**Fuera de #423**: tus platos como alternativa. Tienen otra forma (ingredientes, no un
`food_id`) y no los pide la issue; quedan para cuando se vea que hacen falta.

## 6. Métricas y objetivos iniciales

| Métrica | Objetivo inicial | Cómo se mide |
|---|---|---|
| p95 del motor, caliente | ≤ 500 ms (con ranking: 8–99 ms, §10) | `bench_discovery` |
| Llamadas MCP de lectura, caso interno | ≤ 3 tras el contexto (`get_day` + `discover_foods` + `preview_food`), así lo pide la regla 21 | con un cliente real, tras desplegar (#426) |
| Tamaño de respuesta | REST de candidatos: unos 5 kB con k=10 y 15 kB con k=30, medido. `discover_foods`: < 3,2 kB con las 6 por defecto (era 3 kB; subió en #426 al ir primero las que traen cantidad, que pesan más porque traen lo útil) | `bench_discovery`; escenario «The answer stays small» |
| Búsquedas web y LLM del backend en modos internos | 0 | test que falla si se llama a la red |
| Resolución interna | % de peticiones con `external_search.reason = enough_internal` | respuestas de `discover_foods` (#426) |
| Aceptación | % de propuestas registradas en 24 h. No implica consumo | entradas con origen en una propuesta (#425) |
| Coste del LLM externo | **desconocido**: no es observable sin instrumentar el cliente | se marca así, no se estima |

Holgura: con el motor 50 veces por debajo del objetivo, **no se optimiza nada** hasta
que #421 mida la versión real en Neon. El coste está en la red y en las llamadas.

## 7. Escenarios

- `backend/tests/features/food_discovery.feature`: los candidatos (#421). Son 23
  escenarios y están en verde. Cubren filtros combinados, familia exacta o por nombre,
  marca o cadena, los tres modos, el usuario sin historial, la disponibilidad,
  restricciones por familia o sólo por nombre, la falta de resultados explicada sin
  relajar nada, los nulos, los duplicados y las variantes, producto frente a
  genérico, el aislamiento entre usuarios, los límites, el lote, el orden estable y
  que nada escribe.
- Los 10 escenarios del ranking (#422) en el mismo archivo: lo habitual por
  frecuencia, el descubrimiento por encaje, el usuario nuevo sin castigo, la mezcla de
  híbrido, «nunca» antes que «hace tiempo», lo de los 3 últimos días abajo, las cifras
  que faltan, la variedad, la despensa caducada y los motivos.
- `backend/tests/unit/test_discovery_ranking.py`: el ranking sin base. Los tres modos
  sobre los mismos candidatos, la estabilidad frente al orden de entrada, que los pesos
  suman 1 y que no castiga a quien no tiene historial.
- `backend/tests/features/food_discovery_alternatives.feature` (#423): 11 escenarios,
  en verde. La herramienta de sólo lectura, el envase de una vez como unidad, la
  cantidad que repites, la medida que repites, ninguna cantidad inventada, los límites
  por cantidad, la previsualización con las mismas cifras sin escribir, la paridad
  entre app y chat, el lote, el tamaño y que no sale a la red.
- `backend/tests/test_food_discovery_queries.py`: número de consultas, sin
  `nutrients_json`, sólo `SELECT`.
- `backend/tests/pg/test_discovery_pg.py`: lo mismo contra Postgres con 11.000 filas,
  incluido el `EXPLAIN ANALYZE`.

## 8. Toques

No hay pantalla: es el chat. En el caso normal («¿qué meriendo con proteína?») son
**cero toques en la app**: una frase y tres llamadas de lectura. Registrar una
alternativa sigue siendo `preview_food` + `log_food`, como hoy. No sube nada.

## 9. El motor contra la baseline (#421)

`bench_discovery` con el motor real, en el mismo Postgres 16 local y con la misma
siembra (n = 50, caliente):

| Llamada | p50 ms | p95 ms | candidatos | bytes |
|---|---:|---:|---:|---:|
| prototipo de #420, híbrido k=10 | 5,6 | 7,0 | 10 | 2.450 |
| motor `habitual` k=10 | 10,3 | 12,7 | 10 | 5.030 |
| motor `habitual` k=30 | 7,4 | 9,2 | 26 | 12.912 |
| motor `hibrido` k=10 | 30,2 | 69,1 | 10 | 5.043 |
| motor `hibrido` k=30 | 26,5 | 70,3 | 30 | 14.869 |
| motor `descubrimiento` k=10 | 27,1 | 72,2 | 10 | 4.984 |
| motor `descubrimiento` k=30 | 34,7 | 85,5 | 30 | 14.755 |

El motor cuesta de 5 a 10 veces lo que el prototipo, porque hace cinco consultas en vez
de una y trae 300 filas enteras para quitar repetidos en Python. Aun así está a una
sexta parte del objetivo. **No se añade ningún índice**: el `EXPLAIN ANALYZE` con
11.000 filas (`tests/pg`) resuelve la consulta en milisegundos con un recorrido
secuencial. Lo primero que se tocaría, si hiciera falta, es `SCAN` (300 filas), no la
base.

La respuesta es el doble de grande que la compacta prevista, porque lleva procedencia,
identidad e incertidumbre por candidato. Es lo que necesita la app. El chat, que paga
por cada byte, recibe la forma compacta de #423.

## 10. Ranking (#422)

`app/discovery_ranking.py`, versión `ranking/1`. Ordena los candidatos que ya pasaron
todos los filtros y todas las restricciones: **ordenar no es filtrar**, y nada de aquí
saca a nadie de la lista.

### Señales

Cada una vale de 0 a 1 y sale de datos que el candidato ya enseña.

| Señal | Qué mide | Sin datos |
|---|---|---|
| encaje | Cuánto pasa de cada límite pedido: `exceso / (exceso + límite)`. Pasar el doble vale 0,5, y no satura: 21 g y 11 g no empatan. | Sin límites, 0,5 para todos |
| calidad | La fracción de cifras conocidas, −0,3 si está por revisar y −0,2 si las kcal son estimadas | — |
| familiaridad | Las veces que lo has comido en la ventana, relativas a lo que más comes | 0 para todos: sin historial no hay castigo |
| novedad | Nunca comido 1, comido pero no en la ventana 0,5, comido en la ventana 0 | — |
| disponibilidad | Comprado en los últimos 14 días 1, comido cada semana 0,6, el resto 0 | 0 |

### Pesos por modo (suman 1)

| | encaje | calidad | familiaridad | novedad | disponibilidad |
|---|---:|---:|---:|---:|---:|
| `habitual` | 0,25 | 0,10 | 0,50 | 0 | 0,15 |
| `hibrido` | 0,30 | 0,10 | 0,25 | 0,25 | 0,10 |
| `descubrimiento` | 0,45 | 0,20 | 0 | 0,30 | 0,05 |

### Correcciones

- **Lo reciente**: lo comido hoy, ayer o anteayer resta 0,40. Baja, pero no sale.
- **Variedad**: se elige en orden, y cada candidato de una familia ya elegida pierde 0,15
  por cada uno de ella que haya arriba. Sin familia, cuenta la primera palabra del
  nombre («yogur», «skyr»).
- **Mezcla en híbrido**: mientras arriba sólo haya conocidos, o sólo nuevos, el otro
  tipo gana 0,10. Con eso los tres primeros traen al menos uno de cada, si existen.
- **Desempate**: a igual puntuación, `food_id`. El orden no depende del orden de
  entrada; hay un test que baraja los candidatos.

### Qué sale

La puntuación **no sale**: no hay ningún número que parezca un consejo clínico. Sale el
orden, la versión (`ranking`) y los motivos de cada candidato (`reasons`). Son códigos
cortos que la app y el chat traducen, y cada uno se comprueba con un campo que ya está
en la respuesta:

`fits_goals`, `eaten_often`, `eaten_before`, `new_to_you`, `not_eaten_lately`,
`bought_recently`, `eaten_weekly`, `data_incomplete`, `eaten_recently` y, si no hay
otro, `passes_filters`.

Ni precio, ni stock, ni alérgenos: no están en la base y no se inventan.

### Coste

`bench_discovery`, el mismo Postgres local y la misma siembra que en §9:

| Llamada | p50 ms | p95 ms | antes (§9) p95 |
|---|---:|---:|---:|
| `habitual` k=10 | 6,5 | 7,9 | 12,7 |
| `habitual` k=30 | 8,9 | 10,4 | 9,2 |
| `hibrido` k=10 | 58,4 | 88,8 | 69,1 |
| `hibrido` k=30 | 55,4 | 94,5 | 70,3 |
| `descubrimiento` k=10 | 54,7 | 91,9 | 72,2 |
| `descubrimiento` k=30 | 55,0 | 99,3 | 85,5 |

Ordenar las 300 filas, con la variedad elegida una a una, añade unos 20 ms en los
modos que traen muchas. El peor caso sigue a una quinta parte del objetivo.

Cambiar un peso o una corrección es cambiar `VERSION`.

## 11. Fuera de Fitit (#424)

Fitit **no busca en la web**: ni scraper, ni proveedor nuevo, ni llamadas desde el
backend. Quien busca es el chat. Fitit decide **cuándo puede** y le da un presupuesto.

### Cuándo

Cada pregunta de `discover_foods` lleva `external`: `never` (el usuario no quiere),
`if_needed` (por defecto) o `requested` (lo pidió). La respuesta trae
`external_search`:

| Caso | `allowed` | `reason` |
|---|---|---|
| Modo `habitual` | no | `habitual_mode`: lo que ya comes no está fuera, ni aunque se pida |
| `external: never` | no | `not_permitted` |
| `external: requested` | sí | `requested` |
| Menos de 3 alternativas dentro (o menos de las pedidas, si se pidieron menos) | sí | `few_internal_candidates` |
| Si no | no | `enough_internal` |

Con permiso, el presupuesto es **2 búsquedas y 3 productos por recomendación**
(`max_searches`, `max_products`). Sin permiso, los dos son `null`.

### Cómo (regla 22 del agente)

Antes de buscar fuera, `search_foods`: puede que ya esté. Cada producto se identifica
primero por su código de barras (`find_barcode`) y después por nombre, marca y variante
en la web del fabricante o del súper, o en su etiqueta. Nunca en agregadores: además de
la regla, `create_food` los rechaza por dominio. Las unidades sólo cuentan si el envase
las declara, y lo estimado se dice con «≈». Las exclusiones del usuario valen también
fuera.

Darlo de alta sigue la regla 7 sin cambios:
- **con código**, las cifras de Open Food Facts y entra revisado;
- **sin código**, las cifras se enseñan con su fuente, se espera el «vale» y entra
  revisado (`user_confirmed`);
- **sin el «vale»**, entra provisional (`needs_review`).

`create_food` ya rechaza un producto que tienes (`same_identity`). Mejorar uno que
existe es `correct_food` (reglas 14 y 17), no un alta nueva. Si la evidencia no basta,
el chat lo dice y no escribe nada.

### Reutilizar: por qué no hay caché nueva

Lo **encontrado** ya se reutiliza sin caché: lo que el chat da de alta queda en tu
catálogo con su fuente (`source_note`, `source_kind`) y su fecha de revisión
(`verified_at`). La siguiente pregunta lo encuentra dentro, y si con eso ya hay
bastante, `external_search` dice `enough_internal`. El escenario «What was found
outside once is inside the next time» lo comprueba: la segunda vez son 0 búsquedas
fuera.

Lo **no encontrado** (una búsqueda que no dio nada) es lo único que una caché nueva
añadiría. No compensa hoy, por cuatro razones:

- Hace falta una tabla y una herramienta de **escritura** nueva para que el chat apunte
  sus búsquedas fallidas, y el chat tendría que acordarse de usarla.
- Una búsqueda fallida depende de las palabras, del momento y del buscador del cliente.
  Su clave es frágil, y un TTL corto la hace casi siempre caducada.
- Mezclarla entre usuarios filtraría qué busca cada uno. Por usuario, con un solo
  usuario activo y sin datos de cuántas búsquedas se repiten, no hay ahorro que medir.
- **Invalidar por cambio de producto** ya lo hace el catálogo: un alimento se corrige
  encima (`correct_food`, `recompute`), no caduca.

Se revisa si `mcp_feedback` o la observación de #426 muestran búsquedas fallidas
repetidas.

### Lo que Fitit no puede ver ni garantizar

- **Las búsquedas del cliente**: Claude y ChatGPT buscan en la web con sus propias
  herramientas. Fitit no ve cuántas hicieron ni qué leyeron. El presupuesto es una
  instrucción, no un límite que se pueda hacer cumplir.
- **Su coste en tokens**: no es observable sin instrumentar el cliente. Se marca como
  desconocido, no se estima.
- **Lo que sí queda en Fitit**:
  - Cada alta del chat, en la base (`food_changes`, `mcp_operations`, con su fuente).
  - Cada pregunta a `discover_foods`, en el log de Render (no en la base: es una
    lectura). Es una línea con sólo recuentos y la decisión, sin nombres ni texto del
    usuario, por ejemplo `discover mode=hibrido k=6 found=1 passed=1
    external=few_internal_candidates`. Va bajo el logger `app`, el único que
    `main._configure_logging` saca a stdout. Desde #426, además, una línea por llamada
    con su coste en el servidor (`discovery surface=… sql=… bytes=… ms=…`):
    `docs/benchmark-descubrimiento.md`.

  Con eso se cuenta cuántas preguntas se resolvieron dentro, cuántas permitieron salir
  y cuántas altas vinieron después. No basta para saber cuántas búsquedas hubo.

## 12. Preferencias y aprendizaje explícito (#425)

### Qué se aprende y qué no

Sólo lo que dices. Dos cosas, las dos sobre las sugerencias:

- **El modo** que prefieres: habitual, híbrido o descubrimiento. Sin elegir, híbrido.
- **Lo que no quieres que te sugiera**, como filtro duro, igual que `exclude`.

Lo que **no** se aprende, a propósito:

- **No elegir no es rechazar.** De tres alternativas te comes una; las otras dos no
  dicen nada. Contarlas como rechazo hundiría lo nuevo en dos semanas.
- **«Hoy no» no es «nunca».** Un rechazo con motivo del momento (no tengo, no me
  apetece) no se guarda. Sólo «no me sugieras X».
- **Aceptar no es comer.** «Vale, me tomo el skyr» no apunta nada. Lo que te comes lo
  dice el diario, y el diario ya alimenta la familiaridad (§10): es la única señal
  de «me gusta» que el motor usa, y es la buena, porque es lo que pasó.
- **Nada de perfiles sensibles.** Que no comas algo no dice nada de alergias, salud
  ni religión, y no se deduce. Si tú dices una alergia, va como «No sugerir» porque
  la dijiste tú, no como diagnóstico.

### Dónde vive: en las notas, sin tabla nueva

La issue pedía probar primero si las notas del perfil (`save_notes`/`get_profile`,
`users.profile_notes`) bastan antes de crecer el esquema. Bastan, con una condición:
que `discover_foods` las lea él mismo. Si el chat tuviera que llamar a `get_profile`
antes de cada sugerencia, el caso normal pasaría de tres lecturas (`get_day`,
`discover_foods`, `preview_food`) a cuatro, y `get_profile` es la lectura más pesada
de todas (hábitos de 8 semanas, platos, plan). Así que las notas llevan dos líneas con
forma fija, que el chat escribe con `save_notes` (regla 23) y Fitit lee
(`app/discovery_prefs.py`):

```
Sugerencias: descubrimiento
No sugerir: sardinas, kéfir
```

- Mayúsculas, tildes y un punto final dan igual. Cualquier otra forma («creo que le
  gusta lo nuevo») **no cuenta como elegida**: una preferencia a medias no debe actuar
  como si la hubieras dicho. Hay un escenario que lo fija.
- Si una línea se repite, vale la última. Una línea `Sugerencias:` que no se entiende
  deja el modo sin elegir (híbrido), no el de antes.
- «No sugerir» admite hasta 10 términos y se aplica como `exclude`: familias
  («lácteos») o palabras del nombre.

**Lo que pides ahora manda** sobre las notas para esa pregunta: «hoy algo de siempre»
es `mode: habitual` aunque tus notas digan descubrimiento. Las exclusiones sólo
suman: las de las notas se añaden a las de la pregunta y ninguna quita otra.

Cuesta una consulta por llamada (la columna `profile_notes`), no una por pregunta:
el test de consultas pasa de 8 a 9.

### Lo que las notas ya resuelven sin código nuevo

| Requisito de la issue | Cómo queda |
|---|---|
| Aislamiento y autorización | `profile_notes` es una columna del usuario que llama; un escenario comprueba que las notas de otro no cambian tus sugerencias. |
| Idempotencia | `save_notes` ya lleva `request_id`. |
| Rectificación | Se reescribe la línea; `save_notes` reemplaza las notas enteras. |
| Retención | La de las notas: hasta que las cambias. No hay histórico de propuestas. |
| Consumo ficticio | No existe: no se guarda ninguna aceptación. |
| Deducido como confirmado | La regla 23 prohíbe escribir una línea que no dijiste, y una línea con otra forma no se lee. |

### Lo que se queda fuera, y cuándo volvería

No hay registro de propuestas ni de rechazos, ni ids de propuesta. Sin aceptaciones
guardadas no hay nada que conciliar con el consumo, y `report_feedback` sigue siendo
para fallos de la herramienta, no para gustos.

Volvería a abrirse si el piloto enseña alguna de estas cosas:

- El chat escribe mal las líneas (otra forma, o las pierde al reescribir las notas):
  se vería como `mode_from: default` con notas que dicen otra cosa.
- Hacen falta más de 10 exclusiones, o las notas se acercan a sus 2.000 caracteres.
- Hace falta medir aceptación (cuántas sugerencias acaban en el diario): eso pide ids
  de propuesta y es una decisión de #426, no de aquí.

### El piloto

Lo que está probado aquí es el lado de Fitit: los escenarios de
`food_discovery_alternatives.feature` (8 de #425) y los unitarios de
`tests/unit/test_discovery_prefs.py`. El lado del chat, que escriba las líneas sólo
cuando las dices y que no lea `get_profile` para sugerir, pide el cliente real con el
conector refrescado, y va en la validación de #426:

1. «Prefiero que me sugieras cosas nuevas» → `save_notes` con `Sugerencias:
   descubrimiento` y el resto de notas intacto.
2. «¿Qué meriendo?» → `discover_foods` sin `mode`, contesta con `mode_from: notes`.
3. «No me sugieras sardinas» → línea `No sugerir`; la siguiente sugerencia no las trae
   y, si viene al caso, lo dice con `excluded_by_notes`.
4. Elegir una de tres y no las otras → las notas no cambian.


## 13. Validación con un cliente real (#426)

Primera prueba en producción, sólo lectura (2026-12-15): «¿qué meriendo con proteína?»
cabe en 3 llamadas y ~3,5 kB, y `habitual` acierta. Pero el modo por defecto no servía,
y se corrigieron tres cosas:

- **Híbrido no mezclaba.** Las 6 alternativas eran nuevas: lo comido en los últimos tres
  días resta 0,40, y `MIX_BONUS` (0,10) no lo compensaba frente a lo nuevo con mejor
  encaje. Ahora `mix_top` reserva la tercera plaza: si hay de las dos clases y arriba
  sólo hay una, la mejor de la otra sube ahí. Vale para los candidatos (app) y para las
  alternativas (chat).
- **Proteína por 100 kcal con casi cero kcal.** El bicarbonato (0,1 g / 0,4 kcal) daba
  25 y salía como merienda. El filtro exige ahora `RATIO_MIN_KCAL` = 20 kcal/100 g.
- **Alternativas sin cantidad arriba.** La mitad venía con `amount_unknown`. Ahora lo
  que se puede contar va antes (orden estable dentro de cada grupo), mirando al menos
  30 candidatas; lo que no tiene cantidad sigue, detrás, si no hay otra cosa.

Queda abierto: `availability` sale `unknown` también en lo que se come a menudo; está por
revisar si es la regla de «cada semana» o el dato.

Repetida tras desplegarlo, dos hallazgos más, corregidos:

- **El envase entero como «una vez».** El café molido (250 g) y el jamón cocido (200 g)
  salían como «1 unidad»: un solo tope de 250 g era demasiado laxo y `unit_grams` no
  tenía ninguno. Ahora el tope va por clase (150 g sólidos, 350 g bebidas, el fiambre
  nunca) y vale también para la unidad declarada. Lo que no cabe cae a tu cantidad o a
  la ración; si no hay, `amount_unknown`. Nunca se recorta a un peso inventado.
- **Ingredientes como merienda.** La gelatina neutra (89 g de proteína / 100 g) pasa
  cualquier filtro de proteína y tiene calorías, así que el umbral de 20 kcal no la para.
  Fuera de los candidatos lo que no se come solo: el grupo 10 de CIQUAL («Ingredientes y
  ayudas culinarias») y, en lo que no tiene grupo, nombres que sólo nombran el
  ingrediente («gelatina neutra», «café molido»…; `INGREDIENT_WORDS`). Pedirlo por su
  nombre (`like`) lo sigue encontrando.

Tercera prueba (2026-12-24), tres más, corregidos:

- **El envase pequeño que son varias veces.** 150 g de turrón (835 kcal), de chía o de
  beicon pesan lo que un skyr y salían como «1 unidad». El envase entero sólo es una vez
  si además no pasa de `SINGLE_SERVE_MAX_KCAL` = 300 kcal; sin kcal no se sabe. La
  unidad que declara la etiqueta no lleva este tope.
- **Pavo crudo y bacalao para merendar.** `meal_slot` sólo filtraba el historial. Con
  `snack`, lo nuevo tiene que parecer una merienda: por subgrupo de CIQUAL
  (`SNACK_SUBGROUPS`) o por cómo empieza el nombre (`SNACK_STARTS`). Lo que ya has
  merendado pasa siempre, y pedir por `like` o `family` se salta la regla. Los dulces no
  están en la lista: hay que pedirlos. Las demás comidas no se limitan.
- **Lo contable no llegaba a mirarse.** La consulta trae `SCAN` = 300 filas y ordenaba
  por cifras completas y nombre corto: con límites por cantidad, «merienda con ≥ 10 g de
  proteína» daba una sola opción y no el Skyr de 150 g, al que le falta la fibra. Con
  `per_amount` o merienda, lo que puede tener cantidad va antes (`maybe_countable`).

Queda abierto: una cena sin más filtros en `descubrimiento` sigue trayendo casi todo sin
cantidad, y sin criterio de qué es una cena.

Las cifras del café molido Hacendado (8,75 g de proteína / 50 kcal por 100 g) vienen así
de Open Food Facts y parecen del café preparado; no se han tocado.
