# Validación independiente de Energy Engine V2 (#450)

Épica #443 (#444–#449). Contrato en `docs/energia-v2.md`; balance y cobertura en
`docs/actividad.md` §7–§8. Revisión hecha por un agente que **no** escribió el código,
sobre `main` en `afbe7b2` (todo el alcance: PR #451–#455). Sólo lectura del código de
producción: lo que falla queda como prueba `xfail(strict=True)` y como entrada de la
tabla de fallos, no como arreglo.

Fecha: 2026-12-10. Producción ya sirve `afbe7b2` (Render, deploy
`dep-dcdh00vlk1mc7393njn0`, en vivo desde las 20:48 UTC): este informe es un go/no-go
**a posteriori**, para mantener o retirar.

## 1. Qué se ha comprobado y cómo

| Vía | Qué | Resultado |
|---|---|---|
| Revisión de código y contrato | `energy.py`, `energy_read.py`, `energy_balance.py`, `energy_scenario.py`, `intake_completeness.py`, `routers/energy.py`, `with_energy` de `mcp_food.py`, regla 19 y docstrings de `mcp_server.py`, `git diff d198d0b afbe7b2` de `routers/targets.py` y `targets.py` | Sin fallos de los invariantes; un fallo menor de fechas (F1) y riesgos abajo |
| Suite backend completa (SQLite) | `uv run python -m pytest -n auto -q` sobre `afbe7b2`, antes de añadir nada | **2412 passed, 12 skipped**, 0 fallos (2 min 46 s) |
| Lint | `uv run ruff check .` | Limpio |
| Postgres real | `tests/pg` con un PostgreSQL 16 local desechable (`FITIT_PG_URL`, puerto 55432) | **12 passed** |
| Pruebas adversarias nuevas | `tests/unit/test_energia_v2_qa.py` (24 funciones, 162 casos) y `tests/step_defs/test_energia_v2_qa_mcp.py` (3) | **164 passed, 1 xfail estricto** (F1) |
| Producción, sin sesión | `GET /api/health`; `GET /api/energy` sin token y con token falso | 200; **401**; **401** |
| Fitit_dev | ver §4 | **No ejecutado** |

## 2. Invariantes de la épica, uno a uno

| # | Invariante | Cómo se comprobó | Veredicto |
|---|---|---|---|
| I1 | Desconocido ≠ 0 | Día vacío por REST: `intake_kcal`, `target_difference_kcal`, `balance_kcal`, `scenario.kcal`, `scenario.intake_kcal` y `target_remaining_kcal` nulos, `no_entries` en `warnings` (`test_an_empty_day_is_unknown_everywhere_not_zero`). `sumar_nutrientes` da `None` a un día vacío; `scenario` no convierte `has_entries=False` en 0. Pasos `null` ≠ `0` (abajo, I5) | OK |
| I2 | Rangos, no intervalos probabilísticos | Todo sale como `[mín, máx]` redondeado a 10; ningún campo dice probabilidad ni confianza; el escenario es una cifra condicional con `assumptions` | OK |
| I3 | La actividad de hoy no entra en el gasto habitual | El escenario usa `ctx.mean_kcal` (gasto medio), nunca `active_kcal` ni `expenditure_kcal`. Dos usuarios idénticos con 12 000 y 30 000 pasos: mismo `scenario.kcal`, distinto `active_kcal` (`test_closed_day_scenario_and_balance_are_independent`) | OK |
| I4 | El escenario no se llama pronóstico ni balance | Docstrings, regla 19, `get_day`/`get_days`, `actividad.md` §8: «if the day ended now…», «not a forecast, not the balance». `kind: intake_minus_habitual` | OK |
| I5 | Sin doble cómputo pasos/bloques/series | Propiedad sobre 25 combinaciones de 1–3 bloques (andar, cinta, elíptica, solapamiento desconocido, fuera del móvil) × 5 cantidades de pasos: lo descontado nunca pasa de lo que valen los pasos del día, ni en el suelo ni en el techo, y nada queda negativo (`test_deduction_never_exceeds_the_days_steps`, 125 casos). Cinta 27 min + sesión de series con pasos `null`/0/2127/20 000: `null` → `partial` y `steps_missing`, 0 → no se descuenta nada, 2127 → descuento ≤ 2127 pasos; las series no dependen de los pasos. Series + bloques en la misma sesión cuentan una vez (prueba existente `test_blocks_joined_to_sets_count_once`) | OK |
| I6 | Día alimentario D con día civil D | REST a las 03:59 y 04:00 de Madrid en las dos noches de cambio de hora de 2026 (29-03, 25-10) y un día normal: el día D−1 sale `open` a las 03:59 (con `food_day_not_finished`) y `closed` a las 04:00, y sus pasos son los del día **civil** D−1, no los de D (`test_scenario_day_status_flips_at_four_madrid`, 6 casos). A las 03:59 pedir el día D por REST es futuro → 422. **Por MCP no** (F1) | REST OK, MCP con F1 |
| I7 | Peso: política y exposición | `reference_weight` sale con `kg`, `basis` (`trend`/`last`) y `date`; una sola pesada → `last` y su fecha; sin pesadas ni perfil → nulo. La política **no** tiene límite de antigüedad (R1) | OK, con riesgo R1 |
| I8 | Paridad REST/MCP | `get_days` y `GET /api/energy` sobre 4 días (3 comidas, 2 comidas, vacío, hoy): `energy` idéntico campo a campo (`test_get_days_and_rest_say_the_same_over_a_range`), además de los «the app reads the same» de `energy_v2.feature` | OK salvo F1 |
| I9 | Compatibilidad de campos existentes | Siguen todos (`method`, `sessions`, `steps`, `active_kcal`, `active_coverage`, `mean_expenditure_*`, `expenditure_*`, `intake_kcal`, `target_difference_kcal`, `balance_kcal`, `balance_sign`, `warnings`) con su tipo; los nuevos son opcionales. `target_remaining_kcal == −target_difference_kcal` exacto también en mitades (7 casos). Cambios de significado declarados: `balance_kcal` cierra por política B y el aviso `intake_maybe_incomplete` desaparece (R4); las cifras de actividad cambian con #446 y por eso `energy/2` | OK (cambios declarados) |
| I10 | `energy/2` coherente | `ENERGY_METHOD = "energy/2"` en `DayEnergy`, `EnergyRange` y `EnergyBalance`; los 31 días de un rango lo dicen. Durante ~15 min (20:33–20:48 UTC, deploy de `23f3071`) producción sirvió los números de #446 aún como `energy/1` (R5) | OK ahora |
| I11 | Seguridad | `/energy` exige sesión (401 sin token y con token falso, en tests y en producción). Aislamiento: el plan todo dicho, el «no sé» y la semana «No» de otro usuario no cambian **nada** de mi día (`_plan_dicho` y `_dias_sin_apuntar` filtran por `user_id`; 3 pruebas). REST con dos cuentas reales: Alice no ve las entradas de Bob | OK |
| I12 | Una lectura por rango | `balance_days` hace **las mismas consultas** para 1 día que para 31 (contador de sentencias SQL, `test_balance_days_cost_does_not_grow_with_the_range`). La lectura de comida de `read_days` sigue siendo día a día (anterior a la épica, R3) | OK |
| I13 | Referencia: medida, fórmula, nula | Medido (14 días de 2900 en 3 comidas, peso estable): `reference_source: measured`, `reference_kcal 2900`, 1823 − 2900 → `−1080`, `te quedan 746`, peso `trend`. Un día de la ventana con una entrada sin kcal no hunde el medido (D3). Fórmula con una pesada: `formula`, `last`. Sin nada: `reference_unknown` y «te quedan» sigue saliendo | OK |
| I14 | Escenario en día cerrado, al lado del balance | Día pasado de 2 comidas sin plan: `balance_kcal` nulo (`too_few_meals`) y el escenario sale `closed` igualmente, con la misma referencia que `mean_expenditure_kcal`. Con 3 comidas, los dos salen y son independientes | OK |
| I15 | Entradas sin `meal_slot` | Tres entradas sin comida: hay ingesta (`intake_kcal 2400`, escenario calculado), pero no son tres comidas: `intake_completeness: unknown`, `too_few_meals`, nunca `no_entries` (unidad y REST) | OK (comportamiento declarado; ver S3) |
| I16 | Nada escribe al leer | `with_energy`/`balance_days`/`gasto_medio` sólo hacen `SELECT`; ninguna migración en la épica (`git diff d198d0b afbe7b2 -- backend/alembic` vacío) | OK |

## 3. Fallos y riesgos

| Id | Severidad | Qué | Cómo reproducir | Dueño |
|---|---|---|---|---|
| **F1** | Baja · **arreglado** | Entre las 00:00 y las 04:00 de Madrid, `get_day(day=<día civil de hoy>)` acepta un día alimentario que **aún no ha empezado** y lo sirve con `scenario.day_status: "open"` y `no_entries`; `GET /api/energy` rechaza ese mismo día con 422. Rompe la paridad REST/MCP en esa ventana y el «día futuro: rechazo» de §6. La aceptación es anterior a la épica (`read_day` no valida el futuro); lo nuevo es la etiqueta `open`. Sin `day`, `get_day` usa el día alimentario y va bien, así que sólo pasa si el chat manda la fecha civil de madrugada | `tests/step_defs/test_energia_v2_qa_mcp.py::test_at_two_am_get_day_refuses_the_food_day_that_has_not_started` (pasa desde el arreglo) | #449 (`mcp_server.get_day`) |
| R1 | Media-baja · **arreglado** | El peso del gasto habitual es la tendencia de **todas** las pesadas, sin límite de antigüedad (D5 sólo lo expone). Una pesada de hace 400 días mueve la referencia mientras el motor de actividad, con su límite de 30 días, ya no la usa (`active_coverage: none`). Mitigado: `reference_weight.date` sale y la regla 19 pide decirla | `test_stale_weighing_no_longer_moves_the_reference` | #447 (decisión de producto) |
| R2 | Baja | La referencia de un día pasado es el gasto medio **de hoy** (§2.8, declarado) | — | #447 si se hace histórica |
| R3 | Baja | `read_days` lee la comida día a día (~4 consultas por día; 31 días ≈ 125 en Neon). Anterior a la épica; sin medir en Neon (§4) | — | seguimiento |
| R4 | Baja | `warnings` ya no trae `intake_maybe_incomplete` (sustituido por `too_few_meals`, `plan_meal_unknown`, `week_answered_no`, `no_entries`). Sólo lo lee el chat; la app no consume `/api/energy` | — | #449 (declarado en `actividad.md` §8) |
| R5 | Baja, histórica | El deploy de `23f3071` (20:33–20:48 UTC) sirvió el descuento de pasos de #446 etiquetado aún `energy/1`; lo corrigió `afbe7b2`. Cifras de ese cuarto de hora no comparables con las de `energy/1` | Render, historial de deploys | — |
| R6 | Deuda | `energy_balance` importa `_plan_dicho`, `_dias_sin_apuntar`, `_peso` y `gasto_medio` de un **router** (`routers/targets.py`), privados y con import tardío. Funciona, pero acopla el motor a un router | — | #447/#449 |

Ningún fallo de seguridad, de aislamiento, de doble cómputo ni de «desconocido como
cero».

## 4. Lo que NO se ha ejecutado, y por qué

- **Smoke end-to-end en Fitit_dev: no ejecutado.** `fitit-dev` tiene auto-deploy
  apagado y está en `9a10192` (2026-12-04), anterior a toda la épica: `GET /api/energy`
  da **404** allí. Probarlo exige desplegar a mano una revisión (prohibido en este
  encargo) y las contraseñas de `qa-1`/`qa-2`, que no están en el repo ni en este
  entorno (`docs/entorno-dev.md`). La definición de hecho de la épica pedía este smoke
  **antes** de producción; no se hizo y la release ya está en producción.
- **Nada autenticado contra producción.** Sólo `GET` sin sesión (health, 401). Ni el
  conector MCP de Fitit (escribe/lee el diario real) ni la app con sesión.
- **Rendimiento en Neon**: no medido (R3).
- **Interoperabilidad con #441**: cubierta sólo por las pruebas existentes de series +
  bloques; #441 está cerrada y no se probó nada nuevo de ella.
- **`balance_days` sobre Postgres**: `tests/pg` no tiene un caso de `energy_balance`;
  las consultas nuevas (`_closures`) son las mismas de `_dias_medibles`, que ya corrían
  en producción para la propuesta de objetivo.
- **Frontend**: la épica no lo toca y la app no consume `/api/energy`; no hay pantalla
  que mirar.

## 5. Criterio de go/no-go y veredicto

**No-go** si cualquiera de: un desconocido se convierte en cero; el escenario suma la
actividad de hoy o se presenta como balance/pronóstico; doble cómputo de pasos, bloques
o series; un usuario lee algo de otro; `/api/energy` sin autenticación; REST y MCP
dicen cosas distintas en el caso normal; algún campo existente cambia de tipo; suite o
CI en rojo.

**Veredicto: GO — mantener `afbe7b2` en producción.** Ninguna condición de no-go se
cumple. F1 es un caso de madrugada con fecha explícita, sin cifras falsas (dice
`no_entries`, no un número), y los riesgos están declarados. Condición: F1 y R1 con
issue propia, y el smoke de Fitit_dev hecho en cuanto se despliegue allí `afbe7b2` (o
la revisión siguiente), con las cuentas `qa-1`/`qa-2`.

## 6. Rollback

La épica **no tiene migraciones** y sólo lee: no hay datos que deshacer ni que reparar.
Nada se congela con estas cifras (el objetivo sólo cambia al aceptarlo en la app).

1. **Rápido, sin git:** en Render, *Rollback* del servicio `fitit` al deploy de
   `d198d0b` (anterior a la épica). Vuelve `energy/1` con su balance de ≥ 3 comidas y
   la propuesta de objetivo de antes (vuelven D3 y D4). No hay que tocar la base.
   **No** volver a `23f3071`: tiene las cifras de #446 etiquetadas `energy/1` (R5).
2. **En git, para dejar `main` igual que el deploy:**
   1. `git revert afbe7b2` — integración #449: quita `scenario`, la política B en
      `balance_kcal`, `reference_weight`, la regla 19 nueva y `energy/2`.
   2. `git revert -m 1 23f3071` — el merge de #445/#446/#447: quita el descuento de
      pasos acotado (#446) y vuelve `routers/targets.py` a como estaba (D3, D4, D5 y el
      «no sé» fuera del medido). Tiene que ir **después** del 1 y **nunca solo** el 1:
      revertir sólo `afbe7b2` dejaría los números de #446 con la etiqueta `energy/1`.
   3. `ba08aa5` y `3a2dd9c` (#448, `intake_completeness.py` puro) y los documentos de
      #444 pueden quedarse: nada los importa tras el paso 1.
   La pre-commit y CI tienen que quedar verdes tras cada revert (los tests de la épica
   se van con su código).
3. **Parcial (preferible a 2 si sólo molesta el chat):** revertir únicamente la regla
   19 y los docstrings de `mcp_server.py` deja el campo ahí, opcional, y el chat deja de
   leerlo en voz alta. No cambia ninguna cifra.

## 7. Seguimiento

- **F1**: que `get_day` rechace un día alimentario posterior al de hoy, como
  `read_days` (dueño #449).
- **R1**: decidir la política de antigüedad del peso del gasto habitual (¿la misma de
  30 días del motor de actividad?) o al menos un aviso cuando la pesada es vieja.
- **Sesiones sólo de bloques aportan 0 al gasto por fórmula**: `_entreno_kcal_dia`
  cuenta duración desde `SetEntry`, así que una sesión del chat sin series no suma al
  `training_kcal_per_day` de la fórmula. Conocido; afecta a la referencia de quien no
  tiene gasto medido.
- **Revisión semanal y aceptar objetivo siguen con `date.today()`** (UTC) en
  `routers/targets.py` (`review_date`, `plan_started_on`, ventana de revisión): entre
  las 00:00 y la 01:00 (invierno) o las 02:00 (verano) de Madrid el servidor aún está
  en el día anterior, y una respuesta «No» se fecha un día antes, desplazando su
  periodo de siete días. D4 sólo arregló el gasto y la propuesta.
- **Entradas sin `meal_slot`**: cuentan como ingesta pero nunca como comida; quien
  apunta sin comida nunca llega a `inferred_from_meals`. Decidir si se asignan a una
  comida por hora o se deja así (hoy es coherente con `_dias_medibles`).
- **R3**: leer la comida del rango en una consulta y medir `get_days` de 31 días en
  Neon.
- **R6**: mover `_plan_dicho`, `_dias_sin_apuntar`, `_peso` y `gasto_medio` a un módulo
  sin router.
- **Smoke en Fitit_dev** con `afbe7b2` o posterior: `get_day` de hoy antes de cenar,
  un día cerrado de 2 comidas con plan dicho, un día vacío, y `GET /api/energy` de 31
  días con su tiempo.
- Un caso de `energy_balance` en `tests/pg`.

## Pruebas añadidas

- `backend/tests/unit/test_energia_v2_qa.py`: seguridad y aislamiento (plan, «no sé»,
  semana «No», REST con dos cuentas), desconocido ≠ 0, entradas sin `meal_slot`,
  03:59/04:00 y noches de cambio de hora, 31/32 días, consultas constantes por rango,
  pasos 0/`null` con cinta y series, propiedad del descuento de pasos, escenario en día
  cerrado junto al balance, referencia medida/fórmula/nula, pesada vieja, forma de los
  campos de siempre, «te quedan» = −diferencia.
- `backend/tests/step_defs/test_energia_v2_qa_mcp.py`: paridad `get_days`/REST en
  rango, día futuro rechazado por el chat, y F1 (xfail estricto).

## Seguimiento (2026-12-10)

- **F1 arreglado.** `get_day` rechaza un día alimentario posterior al de hoy con el
  mismo error que `get_days` (`_food_day_up_to_today` en `mcp_server.py`). El test
  deja de ser `xfail` y pasa.
- **R1 arreglado** (decisión del 2026-12-10). El peso del gasto habitual sólo usa
  pesadas de los últimos 30 días (`WEIGHT_MAX_AGE`), como el motor de actividad.
  Sin ninguna, el peso es desconocido: la fórmula no tiene con qué y el escenario
  sale `reference_unknown`. El gasto **medido** no cambia, porque ya se calcula con
  las pesadas de su ventana de 28 días.
