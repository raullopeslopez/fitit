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
| `habitual` | Lo comido en los últimos 28 días, más tus platos | no |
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

Un servicio, `app/food_discovery.py`, que usan igual REST
(`GET /foods/discover`) y MCP (`discover_foods`, #423). **No escribe nada**: ni diario,
ni catálogo, ni despensa. Un test lo fija por los dos lados.

Petición:

```json
{
  "mode": "hibrido",                       // habitual | hibrido | descubrimiento
  "meal_slot": "snack",                    // opcional
  "goals": {                               // todos opcionales; por cantidad propuesta
    "kcal": {"max": 250},
    "protein_g": {"min": 20},
    "protein_per_100kcal": {"min": 8}
  },
  "like": "lácteo",                        // opcional: familia o palabras
  "exclude": ["lactosa", "cerdo"],         // restricciones expresas: filtro duro
  "k": 10                                  // 1..30, por defecto 10
}
```

Respuesta compacta, unos 250 bytes por candidato (2,4 kB con k=10):

```json
{
  "candidates": [{
    "food_id": 3410, "name": "Skyr natural", "brand": "Hacendado",
    "amount": {"measure": "unidad", "count": 1, "grams": 150, "source": "package"},
    "nutrients": {"kcal": 95, "protein": 16.5, "fat": 0.3, "carbs": 6.0},
    "family": "lácteos", "matched_by": "family",
    "novelty": "known",                    // known | new_to_you
    "availability": "probable",            // known | probable | unknown
    "provenance": "off",                   // ciqual | off | manual | chat
    "uncertainty": [],                     // p. ej. ["fiber_unknown", "amount_estimated"]
    "restriction_check": "passed",         // passed | unknown
    "reasons": ["high_protein_density", "eaten_weekly"]
  }],
  "considered": 412,                       // tras filtrar, antes del corte
  "limits": {"k": 10, "max_k": 30},
  "unknown_reasons": []                    // por qué podría haber menos de k
}
```

- **Límites**: `k` 10 por defecto y 30 como máximo. Por encima de 30 se responde 422,
  no se recorta en silencio.
- **Cantidad práctica**: con `measure` y `count`, sacada de la moda de `/frequent`,
  del formato del paquete o de tu medida, en ese orden. Sólo si no hay ninguna, en
  gramos y con `amount_estimated`.
- **Ranking**: es determinista. Con los mismos datos sale el mismo orden; el último
  desempate es `food_id`.
- Las alternativas (hasta 3) las **compone el chat** a partir de los candidatos. El
  backend no llama a ningún LLM ni a la web en los modos internos.

## 6. Métricas y objetivos iniciales

| Métrica | Objetivo inicial | Cómo se mide |
|---|---|---|
| p95 del motor, caliente | ≤ 500 ms (prototipo: < 10 ms) | `bench_discovery`, y en #421 contra `fitit_dev` |
| Llamadas MCP de lectura, caso interno | ≤ 3 tras el contexto (`get_day` + `discover_foods` + `preview_food`) | escenario de #426 |
| Tamaño de respuesta | ≤ 3 kB con k=10, ≤ 8 kB con k=30 | test de contrato |
| Búsquedas web y LLM del backend en modos internos | 0 | test que falla si se llama a la red |
| Resolución interna | % de peticiones con ≥ 3 candidatos sin salir fuera | `mcp_operations` / feedback (#426) |
| Aceptación | % de propuestas registradas en 24 h. No implica consumo | entradas con origen en una propuesta (#425) |
| Coste del LLM externo | **desconocido**: no es observable sin instrumentar el cliente | se marca así, no se estima |

Holgura: con el motor 50 veces por debajo del objetivo, **no se optimiza nada** hasta
que #421 mida la versión real en Neon. El coste está en la red y en las llamadas.

## 7. Escenarios

Los escenarios de aceptación están en
`backend/tests/features/food_discovery.feature`. Los conecta #421 con sus pasos; hasta
entonces ningún test los recoge. Cubren la merienda alta en proteína, la sustitución
de un lácteo, la cena rápida, el usuario sin historial, las restricciones expresas, los
nulos y los productos sin familia, los duplicados, el aislamiento entre usuarios, los
límites y que nada escribe.

## 8. Toques

No hay pantalla: es el chat. En el caso normal («¿qué meriendo con proteína?») son
**cero toques en la app**: una frase y tres llamadas de lectura. Registrar una
alternativa sigue siendo `preview_food` + `log_food`, como hoy. No sube nada.
