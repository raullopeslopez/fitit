# Validación de la actividad física y el balance: plan y resultado (#433)

Épica #427 (#428–#432). Diseño y reglas en `docs/actividad.md`. Lo que se prueba en
este repo pasa en CI; lo que necesita el conector de Claude o producción está abajo
como guion, **sin ejecutar** hasta que alguien lo haga.

## Matriz y resultado

Abreviaturas: `act` = `tests/features/mcp_activity.feature`, `pg` =
`tests/pg/test_activity_pg.py` (Postgres real), `en` = `tests/unit/test_energy.py`,
`er` = `tests/test_energy_read.py`, `ar` = `tests/test_activity_read.py`,
`ac` = `tests/unit/test_activity_contract.py`.

| # | Caso | Dónde | Resultado |
|---|---|---|---|
| A1 | Caso de aceptación: fuerza + andar + correr en cinta, reintento con el mismo id, balance | `act::Strength, walking and running on the treadmill…` | Verde |
| A2 | Sesión mixta en una llamada, sin series, nombre derivado, rastro | `act::A mixed session is logged in one call…` | Verde |
| A3 | Desconocido ≠ 0; rango estimado | `act::What nobody said stays unknown`, `ac` | Verde |
| A4 | Retroactivo (hasta 30 días), futuro rechazado, lote todo o nada | `act::A planned session…`, `A day too far back…`, `Several sessions…` | Verde |
| A5 | Reintento y misma clave con otra petición | `act::Repeating a call…`, `The same request id…` | Verde |
| A6 | Reintentos **a la vez** | `pg::test_two_retries_at_once_log_once` | Verde |
| A7 | Dos sesiones distintas a la vez en un día vacío | `pg::test_two_different_sessions_at_once…` | **Fallaba** (500 por clave única de `days` y duplicado sin preguntar); arreglado con `pg_advisory_xact_lock` por usuario y día |
| A8 | Dos retiradas a la vez | `pg::test_two_take_backs_at_once_retire_once` | **Fallaba** (violación de FK al escribir el rastro); arreglado con el mismo bloqueo |
| A9 | Posible duplicado: pregunta, sesión nueva o unirse; series intactas | `act::A day that already has a workout…` y siguientes | Verde |
| A10 | Corregir y retirar, auditado; nunca series | `act::Correcting…`, `Taking back…` | Verde |
| A11 | Permisos: lectura no escribe; cliente sin permiso; aislamiento | `act::Reading does not let…`, `…someone else's…`, `ar::test_each_user_reads_only_their_own` | Verde |
| A12 | No mueve el hidrato del plan | `act::A session told to the chat does not move the plan's carbs` | Verde |
| A13 | Lectura: sesión contada una vez (bloques sobre series), pasos, ausencia ≠ descanso, hoy sin terminar, 31 días | `act` lectura, `ar` | Verde |
| A14 | Sin N+1 | `ar::test_reading_a_month_costs_the_same_queries_as_a_day` | Verde |
| A15 | Medianoche y cambios de hora | `ac::test_activity_date_is_the_madrid_calendar_day` (7 instantes), `ar::test_just_after_midnight…` | Verde |
| A16 | Gasto: fuerza, intervalos, pendiente, distancia, cardio sin intensidad | `en` | Verde |
| A17 | Cinta dentro de los pasos / solapamiento desconocido / fuera del móvil | `en::test_a_treadmill_in_the_steps…`, `…unknown_overlap…`, `…off_the_phone…` | Verde |
| A18 | Sin peso a fecha; peso posterior no vale | `en`, `er::test_without_a_weight_up_to_that_day…`, `pg::test_energy_reads_the_same_on_postgres` | Verde |
| A19 | Por encima / por debajo de la media; factor de actividad; caída a basal | `en::test_measured_mean_moves…`, `…below_the_usual…`, `…activity_factor…`, `…falls_to_sedentary…` | Verde |
| A20 | Balance: sobre objetivo con gasto desconocido; estimado; día sin terminar; ingesta incompleta | `act` balance | Verde |
| A21 | `get_day` = `get_days` = `GET /api/energy` | `act::Several days carry the same energy as one` | Verde |
| A22 | Objetivo intacto, nada escrito al leer | `act::Over the target…` (sin `daily_targets`, sin `mcp_operations`) | Verde |
| A23 | Propuesta de objetivo sin cambios | escenarios de objetivos (`derived_target`, revisión) tras extraer `gasto_medio` | Verde |
| A24 | Migración de ida y vuelta en Postgres; CHECK; `ON DELETE SET NULL` del rastro | `pg::test_the_migration_goes_down_and_up_again`, `…refuses_what_the_contract_refuses` (×4), `…keeps_its_trail` | Verde |
| A25 | Regresión P0/P1 entera | suite completa (SQLite) + `tests/pg` en CI | Verde |

**Ninguna duplicación en los casos cubiertos:** reintentos (A5, A6), sesiones (A7, A9),
series frente a bloques (A13), cinta frente a pasos (A1, A17) y gasto medio frente al
del día (A19).

## Métricas

`scripts/bench_activity.py` sobre Postgres 16 local, sin red (usuario sintético, 31 días
con pasos y pesadas, 50 sesiones):

| Llamada | n | p50 ms | p95 ms |
|---|---|---|---|
| `log_activity` (1 sesión, 3 bloques) | 50 | 9,2 | 11,4 |
| `get_activity` (31 días) | 50 | 10,1 | 14,0 |
| gasto activo (31 días) | 50 | 12,2 | 15,7 |
| `get_days` + `energy` (31 días) | 10 | 85,7 | 100,3 |

Consultas: `get_activity` y el gasto, constantes por llamada (A14); `energy` añade a
`get_days` una lectura de actividad para todo el rango más el gasto medio y la media
habitual. Lo caro de `get_days` es la lectura de comida **día a día que ya existía**: en
Neon cada consulta paga la latencia de red, así que 31 días serán varias veces lo de la
tabla. Medirlo en `fitit_dev` es el paso 4 del guion.

## Logs

Ningún módulo nuevo (`activity*.py`, `energy*.py`, `mcp_activity.py`, `routers/activity.py`,
`routers/energy.py`) escribe logs. El log de acceso sólo ve rutas con fechas
(`/api/activity?from=…`); el de OAuth ya oculta la petición firmada
(`test_the_access_log_never_keeps_the_signed_oauth_request`). Sin datos personales ni
credenciales.

## Rollback

- **Código:** volver a desplegar el SHA anterior en Render. Las tablas nuevas se quedan
  y no estorban: el código anterior no las lee, y `workouts.source` es nula.
- **Base:** `alembic downgrade e5b9d3a7c418` (probado en Postgres, A24) **borra los
  bloques y su rastro**: sólo si hay que deshacer el esquema, nunca como primer paso.
  Una sesión del chat sin series quedaría como entreno vacío con nombre.
- **Bloqueo:** `pg_advisory_xact_lock` vive dentro de la transacción y se suelta al
  terminar; no hay nada que limpiar.

## Cliente móvil

- `GET /api/days`, `/api/workouts`, `PUT /api/steps`: **sin cambios** de contrato.
  Health Connect sigue siendo la única fuente de pasos.
- Una sesión del chat se ve en Entreno → Días como sesión con nombre («Fuerza + andar +
  correr») y **sin series**; borrarla en la app borra sus bloques y deja el rastro.
- Hoy, una sesión del chat cuenta como «entreno empezado» para la banda de «toca
  entrenar» (`tocaEntrenar`). Pendiente del paso de pantalla.
- `GET /api/activity` y `GET /api/energy` existen; la app todavía no los pinta.

## Guion en `fitit_dev` (sin ejecutar)

Montaje y cuentas en `docs/entorno-dev.md`. Todo como `qa-1`; nunca el diario real.

1. **Desplegar** el SHA de `main` en `fitit-dev` y anotarlo. Comprobar
   `select version_num from alembic_version` = `a7c3e91f5b20`.
2. **Refresh MCP:** en Claude, desconectar y volver a conectar `fitit-dev` (o «Refresh»
   en el conector) y comprobar que `tools/list` trae `log_activity`, `correct_activity` y
   `get_activity`, y que `get_day` describe `energy`.
3. **Por el chat**, una conversación:
   - «Ayer hice 15 minutos de fuerza de pierna, 15 andando a 5–5,5 km/h y 15 corriendo
     alternando 6,5–8,5 km/h, en la cinta con el móvil en el bolsillo.» → una sesión,
     tres bloques, sin series ni kcal inventadas.
   - Repetirlo tal cual → el chat debe preguntar si es la misma sesión (posible
     duplicado), no apuntarla otra vez.
   - «En realidad corrí 10 minutos» → `correct_activity`, antes y después.
   - «¿Qué hice ayer?» → `get_activity`, 45 → 40 min.
   - «¿Cómo voy de balance ayer?» → `get_day` con `energy`; el chat no llama superávit a
     pasarse del objetivo y, si el balance es `null`, dice por qué.
   - «Quítalo» → retirada; el día queda sin sesiones.
4. **Medir** el tiempo de `get_days` de 31 días en `fitit-dev` (Neon) y anotarlo.
5. **Aislamiento con `qa-2`:** `get_activity` de ayer no ve nada de `qa-1`.
6. Anotar resultados y SHA en #433.

## Humo de producción, sólo lectura (sin ejecutar)

Con `https://fitit-n4q0.onrender.com`. **No se escribe nada**: prohibidas
`log_activity` y `correct_activity`, además de las de P0.

- [ ] `GET /api/health` → `ok`; `alembic_version` = `a7c3e91f5b20`.
- [ ] `select count(*)` de `workouts`, `activity_blocks`, `activity_changes`,
      `mcp_operations` **antes**.
- [ ] Refresh del conector: están las tres herramientas nuevas.
- [ ] `get_activity` de la última semana: sesiones y pasos cuadran con Entreno → Días.
- [ ] `get_day` de ayer: `energy` con `warnings` coherentes; objetivo sin cambios.
- [ ] Los `count(*)` del principio, **idénticos**.

## Limitaciones de las estimaciones

- Todo gasto es **estimación en rango**: METs del Compendium (población adulta media),
  ecuaciones ACSM extrapoladas fuera de su rango (correr < 8 km/h, andar > 6 km/h),
  velocidad y pendiente supuestas cuando no se dicen.
- Los pasos cuestan una constante por paso y kilo; andar con el móvil encima no añade
  nada a sus pasos porque ACSM da menos que esa constante.
- Para días pasados, el gasto medio de referencia es el **de hoy**.
- El día alimentario (corte 04:00) se empareja con el día civil: lo de 00:00–04:00 cae
  en el civil siguiente.
- La propuesta de objetivo conserva sus 45 min por sesión sin duración y 4 MET fijos de
  fuerza; el motor nuevo no.
- Una sesión sin duración es desconocida y deja el día parcial: sin balance.

## Go / no-go

**Go** para producción cuando:
1. CI verde en `main`, incluido `tests/pg`.
2. Guion de `fitit_dev` completo sin fallos de duplicado, de invención de datos o de
   balance mal llamado.
3. `get_days` de 31 días en Neon por debajo de unos segundos.

**No-go** si el chat, en `fitit_dev`: apunta una sesión dos veces sin preguntar, pone
kcal, series o cargas que no se dijeron, llama superávit a la diferencia con el objetivo
o rellena un balance `null`.
