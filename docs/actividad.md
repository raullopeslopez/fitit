# Actividad física resumida y balance energético

Épica #427. Este documento es el ADR de #428: cómo se representa la actividad que
se cuenta en resumen, y las reglas que heredan #429–#433. El contrato vive en
`backend/app/activity.py` (`ACTIVITY_CONTRACT = "activity/1"`).

## 1. El problema

«Ayer hice 15 minutos de fuerza de pierna, 15 andando a 5–5,5 km/h y 15 corriendo
alternando 6,5–8,5 km/h.» Eso es una sesión real y no cabe en lo que hay:

| Lo que hay | Por qué no sirve para esto |
|---|---|
| `SetEntry` de fuerza | Exige repeticiones/peso: habría que inventarlos. Y las marcas y el progreso los leerían como series de verdad. |
| `SetEntry` de cardio | Tiene duración y distancia, pero no velocidad, rango, inclinación ni «estimado». Un rango 6,5–8,5 no tiene dónde ir. |
| `session_length` | Infiere la duración de las marcas de tiempo de las series. Una sesión contada a toro pasado no tiene marcas: su tiempo es el que se dice. |
| `DailySteps` | Total diario del móvil. No sabe de sesiones, y puede incluir ya la cinta. |
| `targets._entreno_kcal_dia` | 4 MET netos × horas inferidas, de media en 28 días; sesión sin duración = 45 min. Es gasto **medio**, no la estimación de un día. |

`hidrato_al_entreno` se dispara con la primera serie del día y mueve el hidrato del
plan. Pensado para entrenar ahora, no para apuntar ayer.

## 2. Decisión

**Un bloque es un tramo de un `Workout`, no un diario aparte.** Tabla nueva
`activity_blocks` colgada de `workouts` (como `sets`), con:

| Campo | Significado | Desconocido |
|---|---|---|
| `kind` | `strength` · `walk` · `run` · `cardio` | — (obligatorio) |
| `label` | lo que dijo el usuario («pierna», «cinta») | NULL |
| `duration_min_s`, `duration_max_s` | duración en rango; un número es `min = max` | — (obligatoria) |
| `duration_exact` | «15 min» frente a «unos 15» | — (un rango nunca es exacto) |
| `speed_min_kmh`, `speed_max_kmh` | rango de velocidad (sólo con movimiento) | NULL los dos |
| `distance_km` | si se conoce | NULL |
| `incline_pct` | pendiente de cinta | NULL |
| `intensity` | `low` · `moderate` · `high` | NULL |
| `in_step_count` | ¿lo contó el móvil en los pasos? | NULL = no se sabe |

No hay `reps`, `weight` ni `kcal`: el contrato los rechaza (`extra="forbid"`). El gasto
lo calcula Fitit (#431).

`workouts.source` (nuevo, nulo): `'chat'` para lo que apunta el MCP. El histórico queda
en NULL —«no consta»—, no en `'app'`.

`activity_changes` (nuevo): alta, corrección y retirada con los bloques de antes y
después en JSON, el canal y la `mcp_operation` que lo hizo. Nunca se reescribe.

Alternativas descartadas: (a) series sintéticas — inventan datos y contaminan marcas;
(b) columnas nuevas en `sets` — mezcla dos granos en una tabla que el móvil y las
marcas leen fila a fila; (c) tabla `activity_sessions` aparte — es el diario paralelo
que la épica prohíbe, y obligaría a conciliar dos listas de sesiones del mismo día.

## 3. Conciliación: nada se cuenta dos veces

1. **Dentro de una sesión, los bloques mandan.** Si un `Workout` tiene bloques, su
   tiempo es el de los bloques y las series son el detalle (reps/cargas). Si no tiene,
   se sigue como hasta ahora (`session_length`, duración de series de cardio).
   Duración explícita gana a la inferida; nunca se suman.
2. **Entre sesiones del mismo día**, una sesión del chat y otra de la app pueden ser la
   misma. `log_activity` no deduplica por parecido: devuelve los posibles duplicados
   (mismo día) y pide confirmación explícita para apuntar igualmente (#429).
3. **Pasos frente a bloques que andan o corren.** `in_step_count = true`: el gasto de
   ese bloque ya está en los pasos y sólo se añade la diferencia de intensidad (#431).
   `false`: se suma. `NULL`: solapamiento posible, y el resultado lo dice como rango o
   advertencia, no como precisión.
4. **Gasto medio frente a sesión real.** El TDEE medio (fórmula o medido) ya contiene la
   actividad habitual. Una sesión de hoy no se suma en bruto al objetivo ni al TDEE
   medio; #431–#432 la comparan con lo habitual o la muestran aparte. **El objetivo
   aceptado no cambia** y no hay redistribución retrospectiva de comidas.

## 4. Fechas

- La actividad va por **día civil de Madrid**, sin el corte de las 04:00
  (`activity_date()`), igual que pasos (`DailySteps.date`) y peso
  (`BodyWeight.measured_on`). Un paseo de la 01:00 es de ese día; la cena de la 01:00
  es del anterior. Probado en medianoche y en las dos noches de cambio de hora.
- Una sesión resumida guarda el **día**, no una hora: no se le atribuye un instante que
  nadie dijo. Por eso el balance (#432) empareja el día alimentario D con el día civil
  D y lo declara: lo hecho entre las 00:00 y las 04:00 cae en el día civil siguiente.
- **Peso a fecha** (`weight_on()`): la última pesada de ese día o anterior, como mucho
  de 30 días antes. Nunca una posterior. Sin ella, el peso es desconocido y el gasto
  también; se devuelve la fecha de la pesada usada.

## 5. Herramientas MCP (contrato de #429/#430)

- `log_activity(sessions, request_id)` — escritura (`app/mcp_activity.py`, sobre el
  servicio común `app/activity_log.py`). Una llamada puede traer varias sesiones
  (lote), **todas o ninguna**; `request_id` cubre la llamada entera con
  `mcp_operations` (repetirla devuelve lo mismo; misma clave con otra petición se
  rechaza). Sólo lo hecho: de hace 30 días a hoy, nunca el futuro (un plan no es una
  sesión). Escribe `source='chat'`, un nombre sacado de los bloques («Fuerza + andar +
  correr») y un `activity_changes` por sesión. **No** llama a `hidrato_al_entreno`.
  Si el día ya tiene entrenos, no escribe nada y los lista (id, nombre, series,
  bloques); el chat pregunta y repite con `workout_id` (es la misma: los bloques se
  unen a ese entreno, que no puede tener ya bloques) o con `confirm_new_session`.
- `get_activity(from_day, to_day?)` — lectura (#430), y `GET /api/activity?from=&to=`
  para la app: el mismo servicio, `app/activity_read.py`. Hasta 31 días, nunca el
  futuro, más antiguo primero. Por día: sesiones (bloques, número de series y sus
  ejercicios, minutos y `timed_by`: `blocks` si los tiene, `stated` si
  dijiste el total en la app (#519), `sets` si sólo se infiere de
  las series, null si no se sabe), minutos del día sumando sólo lo conocido y cuántas
  sesiones no tienen duración, pasos con `steps_status` (`synced`, `counting` hoy,
  `missing` sin fila = desconocido) y `activity_status` (`none_recorded` no es
  descanso). `finished: false` para hoy. Sin kcal: eso es #431. Cuatro o cinco
  consultas por llamada, las mismas para un día que para un mes.
- `correct_activity(workout_id, blocks | retire, request_id)` — herramienta
  **aparte**, marcada destructiva, porque reescribe lo apuntado. Sólo toca bloques
  (nunca series) y sólo de sesiones del propio usuario (una ajena contesta «no
  encontrada», igual que una que no existe); deja el antes y el después en
  `activity_changes`. Retirar una sesión sin series la borra (y el día, si se queda
  vacío); con series, sólo quita sus bloques.
- `log_sets(exercises, day | workout_id, confirm_new_session?, name?, request_id)` —
  escritura (#441, `app/activity_sets.py`). Series **de verdad**, en `sets`: cuentan
  en historial, marcas y progreso como las del móvil. Por ejercicio, sus series en
  orden con `reps`, y `load` + `unit` (`kg` o `lb`, que se guarda en kilos) sólo si se
  dijo: sin carga, `weight` NULL; carga sin unidad, rechazo. Se añaden **detrás** de
  las que tenga la sesión (`set_index` siguiente) sin tocarlas; con `day` y sin
  `workout_id` abre una sesión nueva (`source='chat'`), con la misma pregunta que
  `log_activity` si el día ya tiene entrenos. Ejercicios contra los tuyos
  (`find_exercise`): igual → ése; ninguno igual y alguno parecido (contiene sus
  palabras o casi se escribe igual) → no escribe nada y lista `exercise_id` y nombre
  para preguntar; nada parecido, o `new_exercise: true` → se crea de fuerza. Uno de
  cardio se rechaza (va como bloque). Todo o nada, `request_id`, `activity_changes`
  (`add_sets`). Cada serie lleva `sets.source = 'chat'`.
- **Las series del chat no cronometran.** Su `created_at` es la hora de la
  conversación, no la del gimnasio: `session_length.timing_moments` las deja fuera en
  los tres sitios que miden una sesión (`get_activity`/energía, `WorkoutOut` de la app
  y el gasto de `targets`). Con bloques mandan ellos (§3); si la medían sus series de
  la app, la siguen midiendo esas; una sesión sólo con series del chat no tiene
  duración (desconocida) hasta que se le une un bloque con `log_activity(workout_id)`.
- `correct_sets(workout_id, corrections, request_id)` — destructiva. Por `set_id`, la
  serie como debe quedar o `remove: true`, **sólo** de las que apuntó el chat: una de la
  app se rechaza («se corrige en la app»). Antes y después en `activity_changes`
  (`correct_sets`). Una sesión del chat que se queda sin series ni bloques se va.
- `get_activity(..., with_sets: true)` añade `set_list` a cada sesión: `set_id`,
  ejercicio, `set_index`, reps, `weight_kg`, RPE, nota y `source`. Sin pedirlo, null.
- Concurrencia (#433): toda escritura de actividad toma `pg_advisory_xact_lock(usuario,
  día)` hasta el commit. Dos llamadas distintas a la vez sobre el mismo día se ponen en
  fila: la segunda ve la sesión de la primera y pregunta; dos retiradas, una retira y la
  otra se entera. Probado en `tests/pg`.
- Permisos: lectura con grant `read`, escritura con `write` (`mcp_grants`).
- Pasos manuales: **diferidos** (#429). No hay escritura de pasos desde el chat;
  `DailySteps` sigue siendo sólo de Health Connect. Si llegan, serán un total diario
  con origen, Health Connect mandará sobre ellos y nunca se sumarán dos fuentes.
- En la app, hasta #430, una sesión del chat se ve como una sesión con nombre y sin
  series: `WorkoutOut` todavía no enseña bloques.

## 6. Compatibilidad y migración

- Migración `a7c3e91f5b20`, aditiva: una tabla de bloques, una de cambios y una
  columna nula. Sin backfill: el histórico no gana duraciones ni orígenes.
- REST y móvil no cambian en #428. Cuando `WorkoutOut` enseñe bloques (#430) será un
  campo nuevo, y un `Workout` sin series ya existe hoy (sesión recién abierta).
- `ACTIVITY_CONTRACT` sube de versión cuando cambie el significado de un campo, no al
  añadir uno opcional.

## 7. Gasto activo (#431)

Motor puro en `backend/app/energy.py` (`ENERGY_METHOD = "energy/2"` desde #449: los
pasos reales se reparten entre los bloques, #446; antes `energy/1`), lectura en
`backend/app/energy_read.py`. Todo **neto sobre reposo** y **en rango**; ninguna cifra
de kcal viene del chat.

| Qué | Cómo | Fuente |
|---|---|---|
| Andar / correr | VO2 neto = 0,1·v + 1,8·v·pendiente (andar), 0,2·v + 0,9·v·pendiente (correr), v en m/min; × kg × 5 kcal/L | Ecuaciones metabólicas ACSM (andar validada 3–6 km/h, correr > 8 km/h; fuera, extrapolada) |
| Velocidad no dicha | andar 4–6 km/h, correr 7–11 km/h, o distancia ÷ tiempo si hay distancia | supuesto declarado (`speed_assumed`, `speed_from_distance`) |
| Pendiente no dicha | llano (`flat_assumed`) | supuesto declarado |
| Fuerza | (MET − 1) × kg × h; MET 3,0–3,5 suave, 3,5–5,0 moderada, 5,0–6,0 alta, 3,0–6,0 sin decir | Compendium of Physical Activities 2024 (02054, 02056, 02052, 02050) |
| Cardio genérico | igual; MET 3,5–5,0 / 5,0–6,8 / 6,8–9,0, 3,5–9,0 sin decir | Compendium 2024 (bici estática, elíptica) |
| Pasos | 0,0005 kcal por paso y kg | `targets.KCAL_PASO_KG`, la misma que la propuesta |
| Peso | el de `weight_on()`: última pesada ≤ día, ≤ 30 días; sin él, todo nulo | §4 |

**Pasos frente a bloques.** Lo que el móvil ya contó de un bloque se estima con su
cadencia (andar 100–130 pasos/min, correr 150–180). `in_step_count = true`: el bloque
sólo añade lo que su ecuación supera a esos pasos (andar a 5 km/h no añade nada: ACSM
da menos que la constante de pasos). `false`: entero. Sin saberlo: rango entre las
dos cosas, nunca la suma de ambas.

**Cobertura del día.** `complete` sólo si el día terminó, hay pasos y todas las
sesiones tienen duración; si no, `partial` (la cifra es un suelo) con sus `gaps`; sin
peso, `none` y cifra nula.

**Gasto del día** (`daily_expenditure`, lo usa #432). Nunca gasto medio + todo lo del
día: el medio ya contiene la actividad de siempre.
1. Medio (medido o fórmula) + (actividad del día − actividad habitual), si hay al menos
   14 días completos en las 4 semanas anteriores (`active_baseline`).
2. Si no, basal × 1,2 + actividad del día (el camino de la fórmula con pasos).
3. Si no, o si el día no es completo, desconocido.

**Desviaciones respecto a `targets`, a propósito y sin tocarlo.** La propuesta de
objetivo sigue igual (compatibilidad): una sesión sin duración le cuesta 45 min y la
fuerza vale 4 MET netos fijos. El motor nuevo no supone los 45 min (sin duración es
desconocido) y da la fuerza en rango 2–5 MET netos, que contiene aquel 4. Unificarlos
cambiaría objetivos propuestos y es una decisión aparte.

## 8. Balance del día (#432)

`get_day`/`get_days` (MCP) llevan un campo nuevo `energy` en cada día, y
`GET /api/energy?from=&to=` lo da a la app; el mismo cálculo, `app/energy_balance.py`.
Sólo lee: no congela ni cambia el objetivo. Una lectura de actividad por llamada, sea
un día o 31.

| Campo | Qué es | Cuándo es `null` |
|---|---|---|
| `intake_kcal` | lo comido ese día alimentario | sin entradas |
| `target_difference_kcal` | comido − objetivo aceptado. **No es superávit**: el objetivo ya lleva el ritmo | sin objetivo o con kcal desconocidas |
| `active_kcal`, `active_coverage` | gasto activo neto (§7) y su cobertura | sin peso a fecha |
| `mean_expenditure_kcal`, `…_source` | el gasto medio de la propuesta (`targets.gasto_medio`, el de hoy) | sin datos ni perfil |
| `expenditure_kcal`, `expenditure_method` | gasto total de ese día (`daily_expenditure`) | día de actividad incompleto, o sin medio comparable ni basal |
| `balance_kcal` | comido − gasto del día. **Positivo: comiste más de lo que gastaste** | día no cerrado para el balance (abajo) o gasto desconocido |
| `intake_completeness` | ¿lo apuntado es todo? `declared` (plan con todo dicho) · `inferred_from_meals` (sin plan, ≥ 3 comidas) · `unknown` | nunca (siempre una de las tres) |
| `scenario` | comido hasta ahora − gasto **habitual** (`energia-v2.md` §2): «si el día acabara ahora y gastaras lo de siempre». Con el día abierto también. Ni pronóstico ni balance; no suma la actividad de hoy. Lleva `target_remaining_kcal` («te quedan») | `scenario.kcal` nulo sin entradas, con alguna kcal desconocida o sin gasto medio; `unknown_reasons` dice cuál |
| `reference_weight` | `kg`, `basis` (`trend`/`last`) y `date` del peso del gasto habitual (#447) | sin peso |
| `warnings` | por qué falta lo que falta | — |

**Cierre del día para el balance (política B, #448/#449).** El número de comidas ya no
decide solo. Un día cierra si terminó, no tiene kcal desconocidas y es exhaustivo: el
plan con todas sus comidas dichas, o sin eso ≥ 3 comidas; nunca una semana contestada
«No» ni un día con una comida del plan en «no sé». Es la misma puerta que el gasto
medido (`_dias_medibles`), leída con sus mismos lectores una vez por rango. Lo que falta
va a `warnings`: `food_day_not_finished`, `intake_has_unknown_kcal`, `no_entries`,
`week_answered_no`, `plan_meal_unknown`, `too_few_meals` (sustituyen a
`intake_maybe_incomplete`), más los de actividad y gasto de siempre.

Las estimaciones van en rango y redondeadas a 10 kcal (`energy_scenario.round10`, una
sola implementación). El gasto medio de referencia es
el de hoy, también para días pasados: es una aproximación, la misma ventana de 28 días
que usa la propuesta. Día alimentario D con día civil D (§4).

El chat (regla 19 de sus instrucciones) no llama superávit a pasarse del objetivo, no
suma el entreno al objetivo ni propone «comérselo», y cuando el balance es `null` dice
por qué en vez de calcular uno. El escenario lo dice como condición, nunca le suma la
actividad de hoy, dice de dónde sale el gasto habitual (medido o fórmula, y con qué
peso) y, si es nulo, por qué. Pruebas: `tests/features/energy_v2.feature`.
