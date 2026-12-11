# E3.0 · Proyección del gasto de hoy (#459, #460)

Contrato aditivo **projection/1**. El esquema importable es `app.energy_projection_contract`; los ejemplos JSON compartidos con la UI están en `backend/tests/fixtures/energy_projection_v1.json`. Las claves `open.projection` y `preview.projection` son respuestas completas. Los demás casos contienen entradas y expectativas puntuales. Los datos son sintéticos.

## Magnitudes y reloj

| Campo | Regla |
|---|---|
| `window` | Un único `as_of` real con zona por lectura. En Europe/Madrid se emparejan actividad civil D [00:00, 00:00 siguiente) y comida D [04:00, 04:00 siguiente). De 00:00 a 03:59 la comida de ayer sigue abierta con la actividad de ayer. Nunca repartir pasos diarios entre dos fechas ni reconstruir una lectura histórica a una hora arbitraria. |
| `basal` | Estimación de reposo de Mifflin–St Jeor (1990), reutilizando `targets.mifflin`, kcal por 24 h. Edad aproximada = año de D menos año de nacimiento. Sexo usado por la ecuación explícitamente male/female, altura en cm y peso medido en kg. Última pesada del usuario en [D−30 días, D] mediante `energy_read.read_energy` / `activity.weight_on`. Si caducó, conservar fecha y edad del dato, con kg y kcal nulos. Causas `weight_stale`, `weight_missing`, `height_missing`, `age_missing`, `sex_missing`. La tendencia de `routers.targets._peso_usado` anclada a hoy sigue perteneciendo a la referencia habitual. |
| Reposo hasta el corte / civil completo | Partir de la tasa por 86 400 segundos. Usar segundos físicos entre instantes UTC, acotando el corte a los extremos civiles. Así se cubren días civiles de 23 o 25 horas. El reposo hasta el corte es solo un componente. |
| `activity` | Adaptar el `DayEnergy` que ya calculó `steps_energy`, `blocks_energy` y `day_active`. Paso civil de Health Connect, sesiones registradas y duración por bloques o series. Propagar huecos e hipótesis, incluido solape de cinta, conservación del presupuesto de pasos entre sesiones y duración desconocida. `sessions=0` significa que no constan sesiones. Un dato ausente se conserva como null. Si no hay pasos ni sesión valorable, `net_kcal=null`; con cero pasos medidos puede valer [0,0]. |
| Gasto acumulado | La BD contiene totales diarios. La hora de escritura/subida tampoco acredita qué tramo cubrió el sensor. Hasta el cierre del día alimentario, `accumulated_kcal=null`, causa `intraday_coverage_unknown`. Tras el cierre, solo se expone el gasto estimado de cierre ya disponible en energy/2 para ese día civil completo. No sumar TEF de una comida hipotética al acumulado. Si falta el gasto de cierre, usar sus causas. |
| Proyección | Escenario explícito para todo el día civil. Se supone que la actividad registrada representa lo que se hizo, sin actividad neta adicional ni actividad residual no contabilizada en ese escenario (ambas [0,0]), y que se comerá solo la ingesta del escenario. Las cifras de estos dos componentes son hipótesis, nunca mediciones de inmovilidad. La condición debe acompañar al rango en UI/MCP. |
| Digestión | Banda de sensibilidad para dieta mixta del 5–15 % de la ingesta de escenario; no representa un intervalo de confianza ni la digestión transcurrida. Referencia: Westerterp, *Diet induced thermogenesis*, 2004, [doi:10.1186/1743-7075-1-5](https://doi.org/10.1186/1743-7075-1-5). |
| Composición | Sumar reposo civil completo + actividad **neta** documentada + los dos componentes condicionales + TEF. `SEDENTARIO=1.2` ya agrega un margen sedentario sin desglose de movimiento/TEF y puede solaparlos; no se puede aislar su residuo. Se conserva en `daily_expenditure` y `gasto_por_formula` de energy/2. En projection/1 solo entra reposo puro. No se usa objetivo, media habitual ni superávit histórico. |
| Balance proyectado | Ingesta del escenario menos gasto proyectado, invirtiendo los extremos. Para la cena, sumar una vez el extra resuelto al diario. Redondear cada resultado al final con `energy_scenario.round10`; el cálculo emplea el intervalo entero previo de `DayEnergy`, la tasa basal y la ingesta sin redondearlas a decenas. TEF y totales en kcal, ingesta mostrada al entero. |

**Puertas de cálculo.** Se admite actividad completa o parcial cuyo único hueco sea `day_not_finished` con pasos presentes. En este último caso el escenario se condiciona a lo sincronizado, sin extrapolarlo. Si faltan pasos, peso o duración de una sesión, se siguen viendo los componentes conocidos y sus causas, y ambos rangos proyectados quedan nulos. Añadir los motivos concretos de `basal.reasons` / `activity.gaps`. Un diario vacío se marca `no_entries`; una fila sin kcal, `intake_has_unknown_kcal`; una cena con incógnitas, `preview_kcal_unknown`. Con una cena conocida como única ingesta del escenario se admite el total de la cena y la hipótesis de que se come solo eso. Con kcal desconocidas en el diario nunca se da por conocido el total. La ingesta desconocida impide TEF y proyección. Un diario incompleto por comidas pendientes puede mostrar el condicional y debe decir que podrían faltar comidas. `day_status` expresa el cierre temporal alimentario; integridad y exhaustividad siguen en energy/2.

**Superficie pública.** En GET /api/energy y MCP get_day/get_days, `energy.projection: Projection`; sin cambios de significado en `energy.method`, `scenario`, `target_remaining_kcal`, `balance_kcal` ni `expenditure_kcal`. MCP preview_food devuelve el escenario con cena en `day.projection`. REST GET /api/energy admite `preview_kcal` opcional (finito, ≥0) con una sola fecha (`from=D&to=D`); reemplaza únicamente el escenario nuevo en esa lectura. Se puede consultar la cena desde Comida sin registrar ni modificar objetivo. Cada adaptador pasa el instante real; la fecha elegida para colocar una comida no es el reloj del sensor. Un cliente reconoce la capacidad por el campo nuevo.

## Interfaces de los tracks

Se usan objetos de esquema, no diccionarios con nombres alternativos. `DayEnergy` es la fila por fecha ya disponible en `energy_read`; `User` y `AsyncSession` son los tipos existentes. Las firmas son de módulo.

```python
# A · app.energy_basal
def day_window(day: date, as_of: datetime) -> DayWindow: ...
async def read_bmr_days(session: AsyncSession, user: User, days: list[DayEnergy],
                        *, windows: dict[date, DayWindow]) -> dict[date, Basal]: ...

# B · app.energy_net_activity
def net_activity(day: DayEnergy) -> NetActivity: ...

# C · app.energy_projection
def project_day(*, window: DayWindow, basal: Basal, activity: NetActivity,
                intake: ScenarioIntake, closed_expenditure_kcal: KcalRange | None,
                closure_reasons: list[str]) -> Projection: ...
```

A reutiliza el peso de `DayEnergy`. Para distinguir ausente de caducado al comienzo del rango, puede cargar una vez la última pesada anterior a la primera fecha, limitada al usuario, y avanzar por el rango ordenado. C determina `day_status` comparando el instante con `food_end`. D pasa el gasto y los motivos de *gasto* de energy/2, independientemente de si se puede cerrar el balance por ingesta. Para la lectura normal, `ScenarioIntake(kind="registered", extra_kcal=0, …)`; para una cena de kcal desconocidas, `kind="preview", extra_kcal=None`.

## Ownership y orden de integración

Rutas relativas a la raíz. Cada fila es exclusiva; los tracks leen los archivos de los demás. E3.0 crea también las tres firmas importables de A/B/C, desconectadas de las rutas productivas. Tras E3.0 solo su propietario sustituye el stub y crea su prueba. Los archivos comunes de E3.0 se congelan antes de abrir los cinco tracks.

| # | Lectura → entrega | Archivos que puede editar |
|---|---|---|
| 460 | Contrato y fixtures → cinco tracks | `docs/energia-proyeccion.md`, `backend/app/energy_projection_contract.py`, `backend/tests/fixtures/energy_projection_v1.json`, `backend/tests/unit/test_projection_contract.py` |
| 461 A | Rango ya leído, perfil, reloj → ventanas, BMR y causas | `backend/app/energy_basal.py`, `backend/tests/unit/test_energy_basal.py` |
| 462 B | DayEnergy legado → actividad nueva, solapes y cobertura | `backend/app/energy_net_activity.py`, `backend/tests/unit/test_energy_net_activity.py` |
| 463 C | A+B, escenario y gasto de cierre → Projection pura | `backend/app/energy_projection.py`, `backend/tests/unit/test_energy_projection.py` |
| 464 D | A/B/C → REST/MCP, lectura en lote y preview | Existentes `backend/app/energy_balance.py`, `backend/app/mcp_food.py`, `backend/app/mcp_server.py`, `backend/app/routers/energy.py`, `backend/app/food_day.py`. Nuevo `backend/tests/test_projection_api.py`. |
| 465 E | Respuestas JSON → Comida, actividad, cierre y cena | Existentes `frontend/src/Comida.jsx`, `frontend/src/api.js`, `frontend/src/styles.css`. Nuevos `frontend/src/EnergiaDia.jsx`, `frontend/src/EnergiaDia.test.jsx`, `frontend/src/browser/energia.browser-test.jsx`. |
| 466 | Integración → evidencia de regresión, CI y despliegue | Nuevos `backend/tests/features/energy_projection.feature`, `backend/tests/step_defs/test_energy_projection.py`. Existentes `CHANGELOG.md`, `frontend/package.json`, `frontend/package-lock.json` y `frontend/android/app/build.gradle` solo si lo exige el flujo de release. Conflictos resueltos exclusivamente en la rama de integración. |

Después de fijar la base de #460 y publicar esta matriz en #459, A/B/C/D/E pueden escribir en paralelo. A/B usan el motor existente de solo lectura; C importa solo el contrato; D puede probar sus adaptadores con funciones inyectadas y fixtures, completando el gate con A/B/C integrados; E usa los JSON antes de disponer del servicio. Integrar A y B → C → D → E → #466. D debe eliminar el bucle de consultas por día de `mcp_food.read_days` y verificar el número de consultas al aumentar el rango. #466 comprueba la misma fecha en REST/MCP/UI, cena sin escritura, caso de aceptación, peso histórico, solapes y DST; verifica la versión en producción antes de cerrar #459.
