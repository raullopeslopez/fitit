# Benchmark y métricas del descubrimiento de alimentos (#426)

Cómo medir lo que cuesta en el servidor una pregunta del tipo «¿qué meriendo con
proteína?», con qué objetivo, y qué no se puede medir desde aquí. Contexto del motor:
`docs/descubrimiento.md`.

## Objetivo

- **p95 ≤ 500 ms** con el motor caliente, por llamada, en Postgres, con un catálogo de
  la forma del de producción. Es el tiempo del motor (lo que mide la sonda), no el de
  la petición entera.
- **0 llamadas del backend a la web o a un modelo** en cualquier modo, también cuando
  el chat puede buscar fuera (`external_search.allowed`): buscar fuera lo hace el
  chat, no Fitit (#424).
- **Número fijo de sentencias SQL**, que no crece con `k` (ya lo fija
  `tests/test_food_discovery_queries.py`).

## Qué se mide en el servidor

### En producción: una línea de log por llamada

`app/discovery_metrics.py` envuelve las cuatro puertas del motor y deja, al acabar
cada llamada, una línea bajo el logger `app.discovery_metrics` (sale por stdout, así
que se ve en los logs de Render):

```
discovery surface=mcp questions=1 mode=hibrido from=default pool=12 window=12 passed=12 returned=6 no_amount=0 external=enough_internal reasons=- sql=9 bytes=3512 ms=14.2
```

| Campo | Qué es |
|---|---|
| `surface` | Por dónde llegó: `mcp` (`discover_foods`), `rest_discover`, `rest_batch`, `rest_alternatives` |
| `questions` | Preguntas en la llamada (hasta 3) |
| `mode`, `from` | El modo usado y de dónde salió: `request`, `notes`, `default` |
| `pool` | Candidatos que el motor ordenó (como mucho `SCAN` = 300) |
| `window` | De esos, los que se miraron para darles cantidad práctica |
| `passed` | Los que pasaron los filtros en SQL |
| `returned` | Los devueltos |
| `no_amount` | Devueltos sin cantidad práctica (`amount: null`) |
| `external` | La decisión de salir fuera (`enough_internal`, `few_internal_candidates`, `requested`, `not_permitted`, `habitual_mode`) |
| `reasons` | Los códigos de `reasons` de la respuesta, unidos con `+` |
| `sql` | Sentencias que llegaron a la base, contadas en la conexión de esa llamada |
| `bytes` | Tamaño del JSON de la respuesta |
| `ms` | Milisegundos del motor, sin autenticación ni serialización |

Con varias preguntas, los campos por pregunta van separados por comas en el mismo
orden (`mode=hibrido,habitual`). `-` quiere decir «no aplica en esta puerta»: el
`/foods/discover` de candidatos no tiene cantidades ni decisión de salir fuera.

**Sin datos personales.** Ni usuario, ni nombres de alimento, ni nada de lo que el
usuario escribió (`like`, `brand`, `exclude`). `tests/features/food_discovery_metrics.feature`
lee la línea con una expresión cerrada: cada clave es fija y cada valor es un número o
un código, así que no hay dónde meter otra cosa. El mismo feature comprueba que `sql`
coincide con las sentencias que de verdad llegaron a la base y `bytes` con el tamaño
de la respuesta HTTP.

La línea por pregunta que ya existía (`discover mode=… k=… found=… passed=…
external=…`, logger `app.food_alternatives`) sigue igual.

### Las llamadas a la web y a modelos: cero, fijado por test

No van en la línea porque no son una medida sino una propiedad: el motor no tiene
ningún camino hacia fuera. El escenario «No question makes the backend reach the web
or a language model» lo comprueba en los tres modos y con `external` en `if_needed`,
`requested` y `never`, por el chat y por la app, contando toda llamada de
`httpx.AsyncClient` (por ahí sale todo lo que el backend manda fuera: Gemini, Groq,
Open Food Facts, recetas, Taski) y toda resolución DNS. El benchmark cuenta las
llamadas de `httpx.AsyncClient` en la columna `red`.

## Qué sólo puede observar el cliente

Fitit no ve nada de esto y **no se estima**: se marca como desconocido.

- **Tokens y coste** de Claude o ChatGPT al componer la respuesta: desconocido.
- **Búsquedas fuera de Fitit** que haga el chat (cuántas, qué leyó): desconocido. El
  presupuesto de `external_search` es una instrucción, no un límite que Fitit pueda
  hacer cumplir.
- **Latencia de extremo a extremo** que nota el usuario (modelo + red + Fitit): sólo la
  parte de Fitit está en `ms`.
- **Llamadas del flujo**: Fitit ve cada llamada que recibe (`get_day`,
  `discover_foods`, `preview_food`), pero no sabe qué llamadas forman una misma
  conversación. El «3 llamadas en el caso normal» de #426 se contó a mano en el chat.

## El benchmark: `scripts/bench_discovery.py`

Siembra un catálogo sintético con la forma del de producción (3.185 genéricos con
grupo, 7.865 productos sin grupo, los nulos en la misma proporción), un usuario
sintético con 31 días de diario (220 entradas, ~107 alimentos) y sus notas de
sugerencias, y otro con alimentos propios que no deben aparecer. Después mide en
caliente (`--warmup` vueltas sin contar, `-n` medidas) por modo:

- `discover`, k = 10 (lo que sirve `POST /foods/discover`);
- `alternatives`, una pregunta, k = 6 (lo que sirve `discover_foods`);
- `alternatives` con 3 preguntas y `discover_batch` con los 3 modos (el máximo de una
  llamada);
- `search_foods`, de referencia.

Usa la misma sonda que producción, así que `sql` y `bytes` son los de la línea de log.

### Salvaguardas

- **Sin `--database-url`, un SQLite desechable** en un directorio temporal que se
  borra al acabar. Es un ensayo: comprueba que todo corre, no representa Postgres.
- **Se niega** (y no siembra nada) si el host es de Render, si el nombre de la base no
  contiene `dev`, `bench` o `test`, si la base no tiene el esquema (en Postgres no
  migra: eso lo hace el despliegue), o si hay usuarios con diario que no son suyos.
  Las cuentas de QA de `fitit_dev` se aceptan una a una con `--accept-user`.
- **Sólo toca lo que siembra**: usuarios `bench-synth-*`, lo suyo, y catálogo con
  `source_ref` `bench:*` (códigos de barras con prefijo GS1 `200`, que no existen en
  ninguna tienda). Lo borra al acabar, también si algo falla a medias; `--keep` lo deja.

### Ensayo en SQLite

```bash
cd backend
uv run python -m scripts.bench_discovery            # n=50, warmup=5
```

Resultado del 2026-12-16 en un portátil (n = 30, warmup = 5). **No es representativo:
SQLite en disco local, sin red**; sirve para ver que corre y la forma de la salida.

```
sqlite · 11050 alimentos de catálogo · n=30 en caliente
llamada                          p50 ms   p95 ms  sql  filas   bytes  red
discover habitual k=10             10.0     10.6    5     10    5648    0
alternatives habitual k=6          17.6     18.6    9      6    3626    0
discover hibrido k=10              75.6    113.4    5     10    5574    0
alternatives hibrido k=6           88.9    108.6    9      6    3580    0
discover descubrimiento k=10       75.5    111.0    5     10    5605    0
alternatives descubrimiento k=6     89.1    129.9    9      6    3652    0
alternatives 3 preguntas          246.4    283.4   23      9    5740    0
discover_batch 3 modos            147.1    187.1   12     30   16349    0
search_foods (referencia)          26.1     66.6    4    400       0    0
p95 peor: 283.4 ms (objetivo ≤ 500 ms) · red: 0
```

### Contra `fitit_dev` (Postgres, Neon) — sin ejecutar

```powershell
cd backend
uv run python -m scripts.bench_discovery --database-url "<cadena pooled de fitit_dev>" --accept-user qa-1 --accept-user qa-2
```

La cadena es la de `DATABASE_URL` del servicio `fitit-dev` (`docs/entorno-dev.md`),
tal como la da Neon: el script la pasa a `asyncpg` igual que la app. `--accept-user`
sólo hace falta para las cuentas de QA que tengan diario; si queda otra, el script
dice cuántas y no siembra.

**Ojo con la red.** Cada sentencia paga un viaje de ida y vuelta a Neon
(`us-east-2`). Desde un portátil en Europa son ~100 ms por viaje, así que 9
sentencias pesan ~900 ms que en producción no existen. Para comparar con el objetivo,
ejecútalo desde cerca de la base (la shell del servicio `fitit-dev`, en Ohio) o
resta `sql × RTT` y dilo en el informe. La cifra que manda es la de producción: el
`ms` de la línea de log, medido en el servidor.

### Informe de desviaciones

Al ejecutarlo en Postgres, anotar aquí: fecha, SHA, desde dónde, RTT medido, la tabla,
y cada llamada con p95 > 500 ms o `red` > 0 con su causa. La baseline de #420
(prototipo, < 10 ms en Postgres local) está en `docs/descubrimiento.md`.

**2026-12-24 · Postgres 16 local, sin red · n = 20 en caliente · 11.050 alimentos.**
Antes: `601fd5d`. Después: meriendas y cantidades (§13 de `docs/descubrimiento.md`), el
ordenado sin mirar todos los pares y `_tokens` memorizado.

| llamada | p50 antes | p50 después | p95 antes | p95 después |
|---|---|---|---|---|
| alternatives habitual k=6 | 30 | 27 | 34 | 36 |
| alternatives hibrido k=6 | 170 | 137 | 196 | 201 |
| alternatives descubrimiento k=6 | 161 | 139 | 193 | 187 |
| alternatives 3 preguntas | 499 | 577 | 591 | 705 |

**Tres preguntas no cumple** (p95 > 500 ms), ni antes ni después. La máquina baila
±100 ms: alternando las dos versiones tres veces salen 530/482/513 ms de mediana antes y
451/478/572 después, o sea empate. Más de la mitad es SQL: cada pregunta recorre el
catálogo tres veces (filas, recuento y desconocidos) con 16 `LIKE`, y el JIT de Postgres
suma ~60 ms. Es por donde seguir si la cifra de producción lo pide.
