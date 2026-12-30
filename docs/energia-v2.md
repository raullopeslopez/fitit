# Energy Engine V2: contrato, decisiones y reparto (#444)

Épica #443. Continúa `docs/actividad.md` (#427–#433), que sigue valiendo: aquí sólo
está lo que cambia o se añade. Este documento es la **Fase 0**, aprobada el 2026-12-10 (§7).

Auditoría sobre `main` en `d198d0b` (incluye #441, ya cerrada). No se ha tocado código
ni datos reales.

> **2026-12-29:** `GET /api/energy` y la proyección se quitaron. `energy` sólo lo lee el chat.

## 1. Qué hay hoy

`energy` en `get_day`/`get_days` y `GET /api/energy` (`app/energy_balance.py`, método
`energy/1`) da tres cifras que no se mezclan: `target_difference_kcal` (comido −
objetivo), `expenditure_kcal` (gasto de **ese** día, sólo con la actividad completa) y
`balance_kcal` (comido − gasto, sólo con el día terminado y la comida «completa»).

El hueco que motiva la épica: **antes de cenar no hay nada útil.** El día está abierto,
así que `expenditure_kcal` y `balance_kcal` son `null` (con razón: un suelo de
actividad no da un gasto). Lo único que sale es `target_difference_kcal`. La app no
consume `/api/energy` todavía; sólo el chat lo lee.

Defectos encontrados en la auditoría, comprobados con datos sintéticos:

| # | Dónde | Qué pasa | Efecto | Track |
|---|---|---|---|---|
| D1 | `energy._moving` | Con `in_step_count = true` descuenta los pasos que **supone** la cadencia (100–130 / 150–180 por min), no los que el móvil contó. 27 min corriendo a 8 km/h con 1 % de pendiente y 80 kg (≈300 kcal ACSM): con 0 pasos el día da **107–139** y se declara `complete`; con 2127 pasos, **192–224**. | Gasto activo infravalorado hasta la mitad, sin advertencia | #446 |
| D2 | `energy._moving` | Cada bloque descuenta por su cuenta: dos bloques pueden restar más pasos de los que hubo. | Igual que D1, acumulado | #446 |
| D3 | `routers/targets._dias_medibles` | `SUM(kcal)` ignora las entradas con kcal desconocidas: un día con una entrada sin medir cuenta como si esa entrada fuera 0. | El **gasto medido** sale sesgado a la baja → el escenario de §2 saldría más negativo de lo real | #447 |
| D4 | `routers/targets` | `date.today()` es la fecha del servidor (UTC), no el día alimentario de Madrid con corte a las 04:00. | Entre las 00:00 y las 04:00 la ventana de 28 días se desplaza un día | #447 |
| D5 | `routers/targets._peso` | Tendencia de **todas** las pesadas, sin límite de antigüedad ni fuente expuesta. El motor de actividad usa otra política (`weight_on`, ≤ 30 días). | Dos pesos distintos en el mismo `energy`, y ninguno dice de cuándo es | #447 |
| D6 | `energy_balance._balance` | «Comida completa» = 3 comidas o más (`dia_completo`). Dos comidas que eran todo cuentan como incompletas; cuatro con huecos, como completas. | `balance_kcal` nulo o falsamente cerrado | #448 |

## 2. El escenario condicional (#445): contrato

**Qué es:** lo que llevas comido hoy menos tu gasto **habitual**. Contesta «si el día
acabara ahora y gastaras lo de costumbre, ¿dónde estarías?». **No es** un pronóstico de
lo que vas a gastar hoy, ni el balance real, ni suma la actividad de hoy.

Campo nuevo y opcional `scenario` dentro de cada `energy`. Nada de lo que ya existe
cambia de nombre ni de significado, así que el método sigue en `energy/1` (la regla de
`actividad.md` §6: se sube al cambiar un significado, no al añadir un campo).
*Integrado (#449):* sale ya como `energy/2`, porque entró junto con #446 (§7.5).

```jsonc
"scenario": {
  "kind": "intake_minus_habitual",        // fijo; dice qué resta es
  "kcal": -1090,                          // ingesta − referencia, a 10 kcal. null si falta algo
  "intake_kcal": 1823,                    // lo registrado hasta ahora (= energy.intake_kcal)
  "reference_kcal": 2910,                 // gasto habitual, a 10 kcal (= mean_expenditure_kcal)
  "reference_source": "measured",         // measured · formula · null
  "reference_limitations": [],            // ver §4: p. ej. "measured_mean_unknown_kcal_as_zero"
  "target_remaining_kcal": 746,           // objetivo − ingesta, exacto. null sin objetivo
  "day_status": "open",                   // open (día alimentario en curso) · closed
  "assumptions": ["intake_as_recorded", "habitual_expenditure", "activity_not_added"],
  "unknown_reasons": []                   // por qué kcal es null
}
```

Reglas:

1. `kcal = intake − reference`, calculado con las cifras **sin redondear** y redondeado
   una sola vez a 10 kcal con el `_round10` existente (mitades a par, como ya hace el
   balance). *Integrado (#449):* hay una sola implementación,
   `energy_scenario.round10`, y el balance la importa. Ejemplo de la épica: 1823 − 2910 = −1087 → **−1090**.
2. **Signo igual que `balance_kcal`:** positivo = por encima de tu gasto habitual.
3. `target_remaining_kcal = objetivo − ingesta`, entero exacto. Es
   `−target_difference_kcal` con el signo que lee una persona («te quedan 746»). Sin
   objetivo es `null`, y **el escenario se sigue calculando**.
4. **Desconocido, con causa, nunca cero** (`unknown_reasons`, se pueden juntar):
   - `no_entries`: el día no tiene entradas. No es «0 comido».
   - `intake_has_unknown_kcal`: alguna entrada sin kcal. No es un suelo usable: decir
     «al menos −1090» invita a leerlo como −1090.
   - `reference_unknown`: sin gasto medio (ni medido ni fórmula).
5. **Funciona con el día abierto**, que es el caso para el que existe. Para días
   pasados también sale (`day_status: closed`), al lado de `balance_kcal`, sin
   sustituirlo.
6. **La actividad de hoy no entra.** `active_kcal` sigue al lado, con su rango y su
   cobertura (en el ejemplo, `[190, 450]` parcial), y el escenario no la toca. Sumarla
   al habitual sería contar dos veces lo que el habitual ya contiene (`actividad.md`
   §3.4); es la estimación intradía que la épica deja fuera.
7. **No toca nada:** ni objetivo, ni `balance_kcal`, ni `expenditure_kcal`. Sólo lee.
8. La referencia es el gasto medio **de hoy**, también para días pasados: la misma
   aproximación que ya declara `actividad.md` §8. Si #447 la hace histórica, cambia la
   cifra, no el contrato.

Interfaz que entrega #445 al integrador (función pura, sin base de datos ni FastAPI):

```python
# app/energy_scenario.py
def scenario(*, intake_kcal: float | None, unknown_kcal: int, has_entries: bool,
             target_kcal: float | None, reference_kcal: float | None,
             reference_source: str | None, reference_limitations: list[str],
             day_open: bool) -> Scenario   # pydantic, la forma de arriba
```

## 3. Integridad, exhaustividad y cierre (#448): son tres cosas

Hoy se resumen en «≥ 3 comidas». Por separado:

| Concepto | Pregunta | Fuente que **ya existe** |
|---|---|---|
| Integridad nutricional | ¿Todas las entradas tienen kcal? | `unknown.kcal` del día |
| Exhaustividad declarada | ¿Dijo el usuario que eso fue todo lo que comió? | El plan con todas sus comidas «dichas» (`registro-sin-huecos.md`, `_plan_dicho`), y el «No» de la revisión semanal (`_dias_sin_apuntar`) |
| Cierre temporal | ¿Ha terminado el día alimentario? | `log_date < hoy` (corte 04:00) |

El número de comidas no es ninguna de las tres: es un indicio. La épica dice que no
se infiera integridad de él. Opciones para `balance_kcal` (decisión 2 en §7):

- **A. No cambiar nada todavía.** #448 entrega el módulo con los tres conceptos y sus
  pruebas, y expone `intake_completeness` informativo. `balance_kcal` sigue exigiendo
  3 comidas.
- **B. (recomendada) La misma puerta que ya usa el gasto medido.** Exhaustivo =
  plan con todo dicho **o** (sin plan) ≥ 3 comidas, y además nunca una semana que
  respondiste «No». Es exactamente lo que hace `_dias_medibles` desde la fase 1 de
  registro sin huecos: el balance y el gasto medido dirían lo mismo del mismo día. Dos
  comidas «dichas» cierran el día; cuatro con un hueco declarado no. Las 3 comidas
  quedan sólo para quien no usa el plan, y se declara como
  `intake_completeness: "inferred_from_meals"`, frente a `"declared"`.
- **C. Botón «Cerrar día».** Es lo más honesto, pero necesita migración y UX nuevas, y la
  épica pide no añadirlas si no hacen falta. Lo dejaría para más adelante.

Campo nuevo y opcional en `energy`:
`intake_completeness: "declared" | "inferred_from_meals" | "unknown"`.

## 4. Gate de fiabilidad de la referencia

D3 sesga el gasto medido a la baja, y el escenario lo hereda entero. La épica permite
entregar el escenario antes que las correcciones, pero no presentar como fiable una
fuente sesgada. Propuesta:

- **El primer PR de #447 es sólo D3:** un día con alguna entrada sin kcal sale de la
  ventana del gasto medido, igual que los días «a medias». Es corto y lleva sus
  pruebas. **#449 no publica el escenario hasta que esté en `main`.**
- Si D3 se retrasa, #449 publica con
  `reference_limitations: ["measured_mean_unknown_kcal_as_zero"]` cuando la fuente sea
  `measured`, y el chat lo dice. Lo quita el mismo PR que arregla D3.
- D4 y D5 (fecha y peso) son mejoras de exactitud, no sesgos con signo: no bloquean.
  D5 añade a `Gasto` el peso usado, cómo se calculó (`trend`/`last`) y su fecha, y #449
  los expone como `reference_weight` (opcional).

## 5. Reparto: un dueño por archivo

Cada track trabaja en su rama/worktree desde `main` y abre un PR pequeño enlazado a su
issue. Un archivo que no está en la columna de un track **no se edita** desde ese
track; si hace falta, se pide aquí (en #444).

| Track | Archivos exclusivos | Entrega | Depende de |
|---|---|---|---|
| **E2.1** #445 escenario | `app/energy_scenario.py` (nuevo), `tests/unit/test_energy_scenario.py` (nuevo) | Función pura de §2 | Este contrato |
| **E2.2** #446 pasos/cardio | `app/energy.py`, `app/energy_read.py`, `tests/unit/test_energy.py`, `tests/test_energy_read.py` | D1, D2: descuento acotado a los pasos reales y repartido entre bloques; `0` ≠ `null` | Este contrato |
| **E2.3** #447 histórico | `app/routers/targets.py`, `app/targets.py`, `tests/features/derived_target.feature` y sus steps | D3 (primer PR), luego D4, D5 | Este contrato |
| **E2.4** #448 diario | `app/intake_completeness.py` (nuevo, extraído), `tests/unit/test_intake_completeness.py` (nuevo) | Los tres conceptos de §3 y la opción aprobada, como función | Decisión 2 |
| **E2.5** #449 integración | `app/energy_balance.py`, `app/schemas.py`, `app/mcp_food.py` (`with_energy`), `app/mcp_server.py` (docstrings y regla 19), `app/routers/energy.py`, `tests/features/mcp_activity.feature` y steps, `docs/actividad.md` §8 | Cablea §2–§4 en REST y MCP | #445, D3 (§4); #446–#448 según lleguen |
| **E2.6** #450 QA | `docs/energia-v2-validacion.md` (nuevo); sólo lectura del resto | Informe y go/no-go | #449 |

Choques previstos, resueltos:

- `targets.dia_completo` lo usan el balance (#449) y el gasto medido (#447). #448
  **no** lo edita: su módulo nuevo puede importar la constante. #449 cambia el import
  en `energy_balance.py`; #447 decide si `_dias_medibles` usa el módulo nuevo después.
  Así nadie toca `targets.py` a la vez.
- `_plan_dicho` y `_dias_sin_apuntar` viven en `routers/targets.py` (de #447). Si #448
  los necesita, #447 los mueve a un módulo sin router en un PR propio, sin cambiar su
  comportamiento, y #448 parte de ahí. Si no, #448 entrega una función que recibe esos
  datos ya leídos y #449 se los pasa.
- `tests/sinteticos.py` es de P0 (alimentos). Los fixtures de energía van en
  `tests/sinteticos_energia.py` (nuevo, de #445; los demás añaden por PR, sin reescribir
  lo ajeno).
- #441 está cerrada: las series del chat ya no cronometran (`actividad.md` §5). #446 no
  toca `session_length` ni `activity_sets`.

*Cómo quedó (#449):* `EnergyBalance` y `ReferenceWeight` viven en `energy_balance.py`,
así que `schemas.py` no se tocó. Las pruebas de integración van en un archivo propio,
`tests/features/energy_v2.feature` (+ steps), además del ajuste de `mcp_activity`.
`_plan_dicho` y `_dias_sin_apuntar` no se movieron: `energy_balance` los importa de
`routers/targets.py` (sólo lectura, una vez por rango). Subir a `energy/2` obligó a
cambiar una línea en `tests/unit/test_energy.py` y `tests/test_energy_read.py` (de
#446). `_dias_medibles` ya saca los días con «no sé» (#447), así que balance y gasto
medido coinciden también ahí (la nota de `intake_completeness.py` quedó vieja).

DAG: `#444 → {#445, #446, #447, #448} → #449 → #450`. #449 puede integrar sólo #445 (con
D3 o su limitación) y publicar; #446–#448 entran después, cada uno en su PR de
integración.

## 6. Fixtures sintéticos y casos límite

Todos inventados, usuario de prueba, 80 kg, nunca datos reales. Los fija este contrato
para que los tracks prueben lo mismo:

| Fixture | Datos | Debe dar |
|---|---|---|
| `antes_de_cenar` | día abierto, 1823 kcal en 2 comidas, objetivo 2569, medio medido 2910, actividad parcial 190–450 | `scenario.kcal −1090`, `target_remaining 746`, `balance_kcal null`, `active_kcal [190, 450]` intacto |
| `sin_entradas` | día abierto, 0 entradas | `scenario.kcal null`, `no_entries` |
| `kcal_desconocida` | 1823 + una entrada sin kcal | `null`, `intake_has_unknown_kcal` |
| `sin_objetivo` | como `antes_de_cenar`, sin objetivo | `scenario.kcal −1090`, `target_remaining null` |
| `sin_referencia` | sin pesadas ni perfil | `null`, `reference_unknown` |
| `dos_comidas_dichas` | día cerrado, 2 comidas, plan todo dicho | con B: `balance_kcal` sale, `declared` |
| `cuatro_con_hueco` | día cerrado, 4 comidas, una del plan «no sé» | con B: `balance_kcal null` |
| `cinta_2127` | carrera en cinta de 27 min, 8 km/h, 1 %, `in_step_count true`, 2127 pasos | descuento ≤ lo de 2127 pasos (D1) |
| `cinta_pasos_0` / `_null` | lo mismo con 0 pasos / sin fila | 0: no se descuenta nada; null: `partial` |
| `dos_bloques` | dos bloques andando, `in_step_count true`, pasos < suma de cadencias | descuento total ≤ pasos del día (D2) |
| `media_con_null` | ventana de 28 días con días que tienen una entrada sin kcal | esos días fuera del medido (D3) |

Fechas: 03:59 y 04:00 en Madrid (el día alimentario cambia; el civil, no), las dos
noches de cambio de hora, el primer y el último día de la ventana de 28, una pesada de
hace 30 y otra de hace 31 días, y un día futuro (rechazo, como hoy).

## 7. Decisiones (aprobadas el 2026-12-10)

1. **Escenario** como en §2: campo `scenario` dentro de `energy`, signo como
   `balance_kcal`, `null` con causa ante cualquier kcal desconocida (no un suelo),
   `energy/1` sin subir. *Integrado como `energy/2`* (decisión 5).
2. **Cierre: opción B** (§3). Exhaustivo = plan con todo dicho, o sin plan ≥ 3 comidas;
   nunca una semana respondida «No». `intake_completeness` lo declara.
3. **Gate** (§4): #449 no publica el escenario hasta que D3 esté en `main`.
   *Cumplido:* D3 entró con #447, y `reference_limitations` sale siempre `[]`.
4. **Fase 1 en paralelo**: un agente por track, cada uno en su worktree y su rama
   (`claude/e2-1-escenario`, `claude/e2-2-pasos`, `claude/e2-3-historico`,
   `claude/e2-4-cierre`), desde el commit de este contrato.

5. **`energy/2` al integrar #446** (decidido el 2026-12-10). Repartir los pasos reales
   entre los bloques cambia las cifras de actividad, y `ENERGY_METHOD` sube cuando cambia
   una ecuación. Lo sube el PR de integración de #446 (dueño: #449), no el track de
   #446. El escenario de la decisión 1 no lo sube por sí solo: si #445 se publica
   antes, sale aún como `energy/1`.

Precisión de reparto para que #448 no espere a #447: `intake_completeness.py` es
**puro**. Recibe lo ya leído (comidas apuntadas, comidas del plan, dichas y «no sé»,
si la semana se respondió «No», kcal desconocidas, día terminado) y no importa nada de
`routers/targets.py`. Leerlo de la base es trabajo de #449.

Fuera, como pide la épica: estimar el gasto acumulado dentro del día, pronosticar el
gasto de hoy, objetivo adaptativo, cálculo por LLM y UX nueva (salvo que #449 vea que
la app lo necesita, con su propio dueño de frontend).
