import { foodDayIso, foodMomentIso } from './food.js'
import { clearToken, getToken, notifyUnauthorized, notifyUpdateRequired } from './auth.js'
import { apiUrl, clientHeaders } from './platform/http.js'

// Las puertas de entrar: mandan lo que sea y reciben un token nuestro. Sin
// sesión todavía, así que no pasan por `apiFetch`: ahí un 401 es «te has quedado
// fuera», y aquí es la respuesta. El `status` viaja en el error; sin él, fue la
// red (la pantalla no puede decir «contraseña mal» en los dos casos).
async function pideToken(path, body) {
  const res = await fetch(apiUrl(path), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...clientHeaders() },
    body: JSON.stringify(body),
  })
  if (!res.ok) {
    if (res.status === 426) notifyUpdateRequired()
    throw Object.assign(new Error(`${path} rejected`), { status: res.status })
  }
  return (await res.json()).access_token
}

export const login = (username, password) => pideToken('/auth/login', { username, password })

export const register = (username, password) => pideToken('/auth/register', { username, password })

// Trades the ID token Google handed the page for one of ours. Same shape of
// answer as login/register, so the caller cannot tell which door was used.
export const googleLogin = (credential) => pideToken('/auth/google', { credential })

// Cambia la sesión de ahora por otra que vuelve a durar siete días (sesion.js).
export async function renewSession() {
  return (await apiFetch('/auth/renew', { method: 'POST' })).access_token
}

// Authenticated request against the backend. Attaches the stored JWT and the
// client version, resolves the URL (platform/http.js), and on 401 drops the token + notifies the app to log out.
export async function apiFetch(path, options = {}) {
  const token = getToken()
  // Una subida multipart tiene que llevar su propio `Content-Type`, con el
  // `boundary` que genera el navegador. Ponérselo nosotros —aunque sea el
  // correcto— deja el boundary fuera y el servidor no encuentra las partes.
  const isForm = typeof FormData !== 'undefined' && options.body instanceof FormData
  const res = await fetch(apiUrl(path), {
    ...options,
    headers: {
      ...clientHeaders(),
      ...(isForm ? {} : { 'Content-Type': 'application/json' }),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...options.headers,
    },
  })

  // The status rides on the error. The outbox has to tell "no signal" (nothing
  // to read, keep the set and retry) from "the server judged this set and
  // refused it" (drop it, or it blocks every set behind it forever).
  if (res.status === 401) {
    clearToken()
    notifyUnauthorized()
    throw Object.assign(new Error('unauthorized'), { status: 401 })
  }
  if (!res.ok) {
    // Y el cuerpo también, cuando lo hay. El 409 de un renombrado no es sólo un
    // número: trae el ejercicio con el que chocaste —id, el nombre **como está
    // guardado**, su kind y cuántas series lleva—, que es lo único que permite
    // ofrecer la fusión sin volver a preguntarle al servidor ni rebuscar en una
    // lista que puede no contener esa fila. Tirarlo obligaba a adivinar el
    // choque con una búsqueda local, y una búsqueda local no ve un ejercicio
    // que esa pantalla nunca llegó a pedir.
    //
    // `status` sigue puesto pase lo que pase, y el `try` es justamente por eso:
    // un 500 con un HTML de proxy dentro no puede llevarse por delante el
    // número que la bandeja de salida lee para distinguir «no hay señal» de
    // «juzgada y rechazada».
    let detail
    try {
      detail = (await res.json())?.detail
    } catch {
      // Cuerpo vacío, no-JSON, o una respuesta que ni siquiera tiene `json`.
    }
    // 426: el servidor dice que esta versión ya no le entiende. La app entera
    // cambia a «hay que actualizar» (App escucha el aviso), no cada pantalla.
    if (res.status === 426) notifyUpdateRequired()
    // 429 del límite diario de llamadas al modelo (`backend/app/llm_quota.py`):
    // trae la misma forma que la cuota del día de Gemini, y se devuelve como
    // ella, en `refusal`. Cada pantalla ya sabe decir «hasta mañana» a su
    // manera, y «vuelve mañana» no es «algo se ha roto».
    if (res.status === 429 && detail?.refusal === 'quota') return detail
    throw Object.assign(new Error(`request failed: ${res.status}`), {
      status: res.status,
      detail,
    })
  }
  if (res.status === 204) {
    return null
  }
  return res.json()
}

// The launch probe. Public and tiny, so what it measures is the container being
// awake and nothing else — on the free tier that is a request the first launch
// of the day pays for and every other one doesn't. `options` carries the abort
// signal that lets the launch screen give up on an attempt.
export function checkHealth(options = {}) {
  return apiFetch('/health', options)
}

export function createWorkout({ name = null, date = null } = {}) {
  return apiFetch('/workouts', { method: 'POST', body: JSON.stringify({ name, date }) })
}

export function getWorkout(id) {
  return apiFetch(`/workouts/${id}`)
}

// Sólo cambia lo que recibe: `name`, `date` o `duration_seconds` (null vuelve a
// lo que midan las series).
export function patchWorkout(id, fields) {
  return apiFetch(`/workouts/${id}`, { method: 'PATCH', body: JSON.stringify(fields) })
}

export function deleteWorkout(id) {
  return apiFetch(`/workouts/${id}`, { method: 'DELETE' })
}

// Al salir de Entrenando sin nada apuntado: se va sólo si no tiene ni series ni
// bloques del chat. El servidor lo comprueba; aquí no se decide.
export function deleteEmptyWorkout(id) {
  return apiFetch(`/workouts/${id}?only_empty=true`, { method: 'DELETE' })
}

// Un entreno dictado → su texto. No guarda nada: lo lee `leerEntreno.js`.
export function hearWorkout(audio) {
  const form = new FormData()
  form.append('audio', audio, 'entreno.webm')
  return apiFetch('/workouts/voice', { method: 'POST', body: form })
}

export function listDays() {
  return apiFetch('/days')
}

export function deleteDay(id) {
  return apiFetch(`/days/${id}`, { method: 'DELETE' })
}

// Tus ejercicios con lo que necesita su fila en Entrenando —la última vez y las
// marcas por repeticiones—, el que más haces primero. `excludeWorkoutId` es el
// entreno abierto, que no es su propia «última vez».
// Spec: backend/tests/features/usual_exercises.feature
export function usualExercises(excludeWorkoutId = null) {
  const query = excludeWorkoutId != null ? `?exclude_workout_id=${excludeWorkoutId}` : ''
  return apiFetch(`/exercises/usual${query}`)
}

export function listExercises() {
  return apiFetch('/exercises')
}

// Override (or clear, with null) an exercise's muscle group.
export function setExerciseMuscle(exerciseId, muscleGroup) {
  return apiFetch(`/exercises/${exerciseId}`, {
    method: 'PATCH',
    body: JSON.stringify({ muscle_group: muscleGroup }),
  })
}

// Set (or clear, with null) the standing note on an exercise — the grip, the
// seat height, the shoulder that complains. One per exercise, shown on the card
// every session, unlike the per-set note which belongs to one row of one log.
export function setExerciseNote(exerciseId, note) {
  return apiFetch(`/exercises/${exerciseId}`, {
    method: 'PATCH',
    body: JSON.stringify({ note }),
  })
}

// Name, muscle and note in one request: the server changes only what is sent, and
// all of it or none — a refused name leaves the note alone too.
export function updateExercise(exerciseId, fields) {
  return apiFetch(`/exercises/${exerciseId}`, { method: 'PATCH', body: JSON.stringify(fields) })
}

// One with no sets yet, so it can carry a muscle and a note before the first.
export function createExercise(fields) {
  return apiFetch('/exercises', { method: 'POST', body: JSON.stringify(fields) })
}

// Rename an exercise in place; every past set follows (they reference it by id).
export function renameExercise(exerciseId, name) {
  return apiFetch(`/exercises/${exerciseId}`, {
    method: 'PATCH',
    body: JSON.stringify({ name }),
  })
}

// Delete an exercise and every set ever logged against it. There is no soft
// version: the sets reference it by id, so they go with it.
export function deleteExercise(exerciseId) {
  return apiFetch(`/exercises/${exerciseId}`, { method: 'DELETE' })
}

// Fold a duplicate into the real exercise — its sets move over, then it's gone.
// The way out of a name typed wrong, which renaming can't fix: the name you
// want is taken, which is the whole point.
export function mergeExercise(exerciseId, intoId) {
  return apiFetch(`/exercises/${exerciseId}/merge`, {
    method: 'POST',
    body: JSON.stringify({ into_id: intoId }),
  })
}

export function getExerciseHistory(name) {
  return apiFetch(`/exercises/history?name=${encodeURIComponent(name)}`)
}

// Best set per exercise, strongest first, with the gap to the record it beat.
export function getBestMarks() {
  return apiFetch('/exercises/records')
}

export function logSet(workoutId, set) {
  return apiFetch(`/workouts/${workoutId}/sets`, {
    method: 'POST',
    body: JSON.stringify(set),
  })
}

export function editSet(setId, set) {
  return apiFetch(`/workouts/sets/${setId}`, {
    method: 'PATCH',
    body: JSON.stringify(set),
  })
}

export function deleteSet(setId) {
  return apiFetch(`/workouts/sets/${setId}`, { method: 'DELETE' })
}

// --- Comida -----------------------------------------------------------------

// Busca en el catálogo: lo tuyo y lo compartido, mejor coincidencia primero.
// Sin `q` devuelve tus alimentos, que en una cuenta nueva es lo único que hay.
export function searchFoods(q = '') {
  const query = q ? `?q=${encodeURIComponent(q)}` : ''
  return apiFetch(`/foods${query}`)
}

// Lo de siempre: lo que más repites de los últimos noventa días, con la
// cantidad y la comida a la que suele ir. Las kcal que trae son la previsión de
// lo que se registraría al tocarlo, no una cifra congelada — quien congela es
// `logFood`, al escribir.
// Con `slot`, lo que sueles comer en esa comida, con la cantidad de esa
// comida (comida simple, «Otra cosa»).
export function frequentFoods(limit = 6, slot = null) {
  return apiFetch(`/foods/frequent?limit=${limit}${slot ? `&slot=${slot}` : ''}`)
}

// Tus alimentos (#559): los que has apuntado alguna vez, lo más repetido primero, y
// detrás los que diste de alta. Sin el catálogo compartido. Con la cantidad que
// repites, como `frequentFoods`.
export function myFoods() {
  return apiFetch('/foods/mine')
}

// Lo de siempre de cada comida (diseño nuevo, #474): lo que tomas en ella al
// menos el 40 % de los días que la apuntas, y tres días como mínimo. Cada uno
// trae su comida en `meal_slot`, su nombre corto y su familia de color.
export function habitualFoods() {
  return apiFetch('/foods/habitual')
}

// Marcar o quitar un favorito (#561). `que` es 'alimento' o 'plato'. Es tuyo aunque
// el alimento sea del catálogo compartido.
export function ponFavorito(que, id, favorito) {
  return apiFetch(`/${que === 'plato' ? 'dishes' : 'foods'}/${id}/favorite`, { method: favorito ? 'PUT' : 'DELETE' })
}

// Un alimento entero, con sus porciones: lo que la hoja de cantidad necesita
// cuando se llega desde un frecuente y no desde la búsqueda.
export function getFood(foodId) {
  return apiFetch(`/foods/${foodId}`)
}

// Las cantidades que repites para un alimento, la más repetida primero: lo que
// la hoja de «cuánto» propone en vez de cien gramos. Hasta tres, en gramos.
export function usualAmounts(foodId) {
  return apiFetch(`/foods/${foodId}/usual`)
}

// Da de alta un alimento a mano — el pan de la panadería, los piquillos de tu
// madre. Es la única puerta por la que se escribe en el catálogo: ni el
// escáner, ni un import, ni un parser pueden crear un alimento sin que alguien
// lo confirme en un formulario.
export function createFood(food) {
  return apiFetch('/foods', { method: 'POST', body: JSON.stringify(food) })
}

// El hueso típico de un nombre, según la tabla del servidor, antes de que el
// alimento exista: con qué proponer «Lleva hueso» en el alta. `refuse_pct`
// null es que la tabla no conoce el nombre, no que no lleve hueso.
export function boneReference(name) {
  return apiFetch(`/foods/bone-reference?name=${encodeURIComponent(name)}`)
}

// Lee la tabla nutricional de una foto y devuelve lo que **rellenaría** el
// formulario de alta. No da de alta nada: la puerta del catálogo sigue siendo
// `createFood`, con alguien mirando lo que hay escrito antes de guardarlo.
//
// Siempre contesta 200 salvo que la feature esté apagada. Cuando no ha podido
// leer, lo dice en `refusal` en vez de fallar — porque las tres salidas acaban
// en el mismo formulario y sólo cambia con cuánto viene puesto.
export function readLabel(file) {
  const form = new FormData()
  form.append('photo', file)
  return apiFetch('/foods/label', { method: 'POST', body: form })
}

// Una nota de voz → lo que oyó el modelo y las líneas casadas con tus alimentos.
// No guarda nada (docs/registro-por-voz.md): lo oído pasa por el modal.
export function hearVoice(audio) {
  const form = new FormData()
  form.append('audio', audio, 'nota.webm')
  return apiFetch('/food-log/voice', { method: 'POST', body: form })
}

// Una frase escrita → las mismas líneas que la voz, sin pasar por el oído
// (comida simple, «Apuntar lo que has escrito»). Tampoco guarda nada.
export function readText(text) {
  return apiFetch('/food-log/text', { method: 'POST', body: JSON.stringify({ text }) })
}

// Lo confirmado en el modal de la voz, todo de una vez: o entra todo o nada.
export function logVoice({ entries, mealSlot = null, loggedAt = null }) {
  return apiFetch('/food-log/batch', {
    method: 'POST',
    body: JSON.stringify({ entries, meal_slot: mealSlot, logged_at: loggedAt ?? foodMomentIso() }),
  })
}

// Una ración tuya sobre un alimento, también del catálogo: «unidad, 60 g».
export function addMyPortion(foodId, label, grams) {
  return apiFetch(`/foods/${foodId}/portions`, {
    method: 'POST',
    body: JSON.stringify({ label, grams }),
  })
}

// Resuelve un código de barras. La puerta barata: no gasta clave ni cuota, y
// cuando el producto ya es tuyo ni siquiera sale de la base de datos.
//
// Devuelve siempre 200 salvo que el código esté malformado. Los tres finales
// —ya lo tienes, propuesta de Open Food Facts, o nada— se distinguen por los
// campos que trae, no por el estado HTTP.
export function scanBarcode(ean) {
  return apiFetch(`/foods/barcode/${encodeURIComponent(ean)}`)
}

// Corrige un alimento tuyo. No toca nada de lo ya registrado: el diario congeló
// sus números al escribirlos.
export function correctFood(foodId, fields) {
  return apiFetch(`/foods/${foodId}`, { method: 'PATCH', body: JSON.stringify(fields) })
}

// Da por buenas, sin cambiar nada, las cifras de un alimento que trajo un chat
// (provisional): deja de estar marcado. No toca el diario.
export function confirmFood(foodId) {
  return apiFetch(`/foods/${foodId}/confirm`, { method: 'POST' })
}

// Vuelve a aplicar un alimento corregido a lo registrado de **un** día.
//
// La única excepción a que el diario congela sus cifras, y por eso viaja sola y
// con nombre propio: guardar una corrección no la llama: la llama la pantalla,
// después de preguntar, y sólo con el día que se está mirando.
export function recomputeFoodDay(foodId, dayIso) {
  return apiFetch('/food-log/recompute', {
    method: 'POST',
    body: JSON.stringify({ food_id: foodId, date: dayIso }),
  })
}

// Registra una cantidad. `logged_at` se manda con el offset del móvil porque es
// lo que decide en qué día alimentario cae — el servidor no tiene otro reloj
// con el que fechar una cena de la 01:30. El sello lo compone `foodMomentIso`,
// que vive junto a `foodDayIso` para que las dos mitades de la regla no puedan
// volver a separarse. `loggedAt` es la excepción: deshacer
// un borrado vuelve a escribir la entrada con su hora original, no con la de
// ahora, para que no cambie de día alimentario al recuperarse.
export function logFood({
  foodId,
  grams = null,
  portionId = null,
  // Una medida casera («cda»), con `quantity` de cuántas.
  measure = null,
  quantity = 1,
  mealSlot = null,
  loggedAt = null,
  // Los gramos son de la pieza con su hueso: el servidor descuenta lo que no
  // se come (o no, si las kcal de la etiqueta ya lo cuentan).
  withBone = false,
}) {
  return apiFetch('/food-log', {
    method: 'POST',
    body: JSON.stringify({
      food_id: foodId,
      grams,
      portion_id: portionId,
      measure,
      quantity,
      meal_slot: mealSlot,
      logged_at: loggedAt ?? foodMomentIso(),
      with_bone: withBone,
    }),
  })
}

// El hueso que sobró en el plato, pesado. Corrige la entrada y, si el alimento
// es tuyo, le deja ese hueso para la próxima vez. El catálogo no se toca.
export function weighLeftoverBone(entryId, boneGrams) {
  return apiFetch(`/food-log/${entryId}/bone`, {
    method: 'POST',
    body: JSON.stringify({ bone_grams: boneGrams }),
  })
}

// Un día del diario: sus entradas, sus totales y qué no ha podido sumarse.
export function getFoodDay(dayIso) {
  return apiFetch(`/food-log?date=${dayIso}`)
}

// La tira de la semana: los siete días que acaban en `endIso`, cada uno con lo
// comido y su objetivo. `kcal` nula es desconocida, no cero.
export function getFoodWeek(endIso) {
  return apiFetch(`/food-log/week?end=${endIso}`)
}

// Repesar o recolocar una entrada. Los nutrientes se reescalan desde lo
// congelado, nunca se releen del alimento.
export function correctFoodEntry(entryId, fields) {
  return apiFetch(`/food-log/${entryId}`, { method: 'PATCH', body: JSON.stringify(fields) })
}

// Llevar tomas a otra comida, sin tocar sus cifras (#562): todas o ninguna. Un plato
// entero sigue siéndolo; con `groupId`, un ingrediente vuelve al plato del que salió.
export function moveFoodEntries({ ids, mealSlot, groupId = null }) {
  return apiFetch('/food-log/move', {
    method: 'POST',
    body: JSON.stringify({ ids, meal_slot: mealSlot, group_id: groupId }),
  })
}

export function deleteFoodEntry(entryId) {
  return apiFetch(`/food-log/${entryId}`, { method: 'DELETE' })
}

// Un plato en el diario (#503): sus tomas comparten `group_id`. Cambiar las
// raciones, `{ servings }`, reescala lo congelado de cada una.
export function updateFoodGroup(groupId, changes) {
  return apiFetch(`/food-log/groups/${groupId}`, { method: 'PATCH', body: JSON.stringify(changes) })
}

// Una comida entera (#528). Sin `mealSlot`, lo que no se asignó a ninguna.
export function deleteMeal({ date, mealSlot = null }) {
  const de = mealSlot ? `&meal_slot=${mealSlot}` : ''
  return apiFetch(`/food-log/meals?date=${date}${de}`, { method: 'DELETE' })
}

// Deshacer un borrado: las tomas tal como se leyeron, todas o ninguna.
//
// El sello vuelve a salir con el reloj de pared del móvil. El servidor devuelve
// el instante en UTC, y mandárselo tal cual lo fechaba por un reloj que no era
// el tuyo: entre las 04:00 y las 04:00 más tu offset, deshacer un borrado movía
// la entrada al día anterior.
const DE_TOMA = [
  'food_id', 'grams', 'edible_grams', 'meal_slot', 'entry_source', 'measure', 'measure_count', 'measure_size',
  'quantity_source', 'quantity_estimated', 'weight_basis', 'volume_ml', 'dish_id', 'group_id', 'group_name',
  'group_servings',
]
const comoToma = (e) => ({
  ...Object.fromEntries(DE_TOMA.filter((k) => e[k] != null).map((k) => [k, e[k]])),
  // Lo que una receta llevaba y Fitit no reconoce sólo tiene nombre (#530).
  ...(e.food_id == null ? { food_name: e.food_name } : {}),
  logged_at: foodMomentIso(new Date(e.logged_at)),
})
export function restoreFood(entries) {
  return apiFetch('/food-log/restore', { method: 'POST', body: JSON.stringify({ entries: entries.map(comoToma) }) })
}

// Unas tomas por otras (#562), todas o ninguna: `remove` son ids y `add`, tomas.
// Devuelve las que entran, en su orden. Con el `group_id` de un plato del diario
// entran en él; con otro cualquiera, son un plato nuevo.
export function swapFoodEntries({ remove, add }) {
  return apiFetch('/food-log/swap', { method: 'POST', body: JSON.stringify({ remove, add: add.map(comoToma) }) })
}

// «Repetir hoy» (#524, #528): la comida entera de otro día, otra vez ahora. Toda o nada.
export function repeatMeal({ fromDate, mealSlot }) {
  return apiFetch('/food-log/repeat', {
    method: 'POST',
    body: JSON.stringify({ from_date: fromDate, meal_slot: mealSlot, logged_at: foodMomentIso() }),
  })
}

// --- Peso corporal -----------------------------------------------------------
// Lo que pesas un día. Pesarte dos veces el mismo día **corrige** la cifra en
// vez de añadir otra: las dos son medidas del mismo hecho.
export function logBodyWeight({ measured_on, kg }) {
  return apiFetch('/body-weight', {
    method: 'POST',
    body: JSON.stringify({ measured_on, kg }),
  })
}

// Los pasos del teléfono (Health Connect), un día por fila. Subir un día que ya
// estaba lo reescribe: los pasos del día sólo crecen, y la última lectura es la
// más completa.
export function putSteps(days) {
  return apiFetch('/steps', { method: 'PUT', body: JSON.stringify({ days }) })
}

// Los pasos entre dos fechas, ambas incluidas. Sólo vienen los días que tienen
// pasos: un día que falta es un día sin dato, no un día de cero.
export function getSteps(from, to) {
  return apiFetch(`/steps?from=${from}&to=${to}`)
}

// Las pesadas, de la más reciente a la más antigua. Todavía no la pinta nadie:
// la usará la curva de peso cuando exista.
export function listBodyWeights() {
  return apiFetch('/body-weight')
}

// La media reciente. `kg` viene a `null` cuando aún no hay tendencia, y eso es
// una respuesta — no se rellena con la última pesada. Trae además cuántas la
// sostienen y hasta cuándo está medida, porque una tendencia sobre dos y una
// sobre veinte no valen lo mismo.
export function weightTrend() {
  return apiFetch('/body-weight/trend')
}

// --- Platos ------------------------------------------------------------------
// Tus platos. Un plato **no es un alimento**: no sale en `searchFoods` y no se
// da de alta por `createFood`. Un alimento es una medida; un plato es una
// combinación tuya de medidas.
// `kind = 'fuera'` son tus sitios (registro sin huecos, fase 3), del último en
// que comiste al primero; sin él, tus platos de casa.
export function listDishes(q = '', kind = null) {
  const params = new URLSearchParams()
  if (q) params.set('q', q)
  if (kind) params.set('kind', kind)
  const query = params.toString()
  return apiFetch(`/dishes${query ? `?${query}` : ''}`)
}

export function createDish(dish) {
  return apiFetch('/dishes', { method: 'POST', body: JSON.stringify(dish) })
}

export function correctDish(dishId, fields) {
  return apiFetch(`/dishes/${dishId}`, { method: 'PATCH', body: JSON.stringify(fields) })
}

// Registra N raciones: el servidor congela **una entrada por ingrediente**, no
// una suma, así que esto devuelve una lista. El diario sigue siendo filas de
// alimento; el plato es de dónde salieron.
// `logged_at` sólo cuando se apunta en otro día: sin él, el servidor pone ahora.
export function logDish(dishId, { servings = 1, meal_slot = null, logged_at = undefined } = {}) {
  return apiFetch(`/dishes/${dishId}/log`, {
    method: 'POST',
    body: JSON.stringify({ servings, meal_slot, logged_at }),
  })
}

// Pide platos con lo que tienes. Los que se sostienen solos **ya están
// guardados** cuando esto contesta: el modelo propone qué combinar y nunca
// cuánto suma, así que no hay ninguna cifra inventada que revisar.
//
// Nunca falla por una cuota agotada: las cuatro formas de no haber podido
// vienen en `refusal`, porque «vuelve mañana» no es «algo se ha roto».
export function generateDishes({ methods = [], minutes = null, n = 6, slot = null } = {}) {
  return apiFetch('/dishes/generate', {
    method: 'POST',
    // `slot`: ideas para esa comida (épica de cuatro comidas, fase 5).
    body: JSON.stringify({ methods, minutes, n, slot }),
  })
}

// El Resumen en un pedido (#532): la media del peso, las cuatro semanas hasta
// ayer y las fases de antes. Lo que no se sabe viene a `null`, no a cero.
export function getSummary() {
  return apiFetch('/summary')
}

// --- Fases (#477) ------------------------------------------------------------
// La actual y las anteriores (la más reciente primero), cada una con sus
// cifras: peso, kcal al día, sesiones y comida cruzada con entreno. Lo que no
// se sabe viene a `null`, no a cero.
export function getPhases() {
  return apiFetch('/phases')
}

// Empieza una fase hoy, o con `startedOn` mueve el inicio de la actual (misma
// fase). Devuelve el historial ya cambiado. No toca el objetivo ni ningún día.
export function startPhase(kind, startedOn) {
  const body = startedOn ? { kind, started_on: startedOn } : { kind }
  return apiFetch('/phases', { method: 'POST', body: JSON.stringify(body) })
}

// «Aquí no»: este plato no va en esa comida, y se recuerda (fase 5). Con
// `here`, se deshace.
export function notHere(dishId, slot, here = false) {
  return apiFetch(`/dishes/${dishId}/not-here`, { method: 'PUT', body: JSON.stringify({ slot, here }) })
}

// --- Objetivo derivado --------------------------------------------------------
// Tu perfil: qué quieres que le pase a tu cuerpo y lo mínimo sobre él para
// poder estimar el gasto mientras no haya historial con el que medirlo.
export function getTargetProfile() {
  return apiFetch('/targets')
}

export function saveTargetProfile(fields) {
  return apiFetch('/targets', { method: 'PATCH', body: JSON.stringify(fields) })
}

// Las tiendas de alrededor. POST: dónde estás va en el cuerpo, no en la dirección.
export function getNearbyShops(lat, lon) {
  return apiFetch('/shops/nearby', { method: 'POST', body: JSON.stringify({ lat, lon }) })
}

// Fija tu objetivo diario; el servidor reparte sus macros.
export function acceptTarget(kcal) {
  return apiFetch('/targets/accept', { method: 'POST', body: JSON.stringify({ kcal }) })
}

// --- el plan de la semana ----------------------------------------------------

// El plan guardado de esa semana, o `null` si no hay ninguno. Un 404 aquí no es
// un fallo: es «esa semana todavía no se ha generado», y la pantalla tiene algo
// que decir al respecto.
export async function getPlan(weekStart) {
  try {
    return await apiFetch(`/plans/${weekStart}`)
  } catch (err) {
    if (err?.status === 404) return null
    throw err
  }
}

// Genera la semana y la guarda, pisando la que hubiera. Sin `seed` el servidor
// usa una derivada de la semana, para que pedir el mismo lunes dos veces no dé
// dos semanas distintas; mandarla es lo que permite «dame otra».
// La lista de la compra de una semana planificada: por pasillo, en gramos de
// compra y en envases cuando se sabe el del producto.
export function getShoppingList(weekStart) {
  return apiFetch(`/plans/${weekStart}/shopping`)
}

// Manda a Taski lo que falta de la lista, sin lo marcado «Lo tengo». La
// primera llamada despierta a Taski y puede tardar un minuto.
export function sendShoppingToTaski(weekStart, skipFoodIds) {
  return apiFetch(`/plans/${weekStart}/shopping/taski`, {
    method: 'POST',
    body: JSON.stringify({ skip_food_ids: skipFoodIds }),
  })
}

export function generatePlan(weekStart, seed = null) {
  return apiFetch('/plans', {
    method: 'POST',
    body: JSON.stringify(seed === null ? { week_start: weekStart } : { week_start: weekStart, seed }),
  })
}

// Lee un PDF de plan y devuelve los platos y la semana que ha identificado.
// No guarda nada. Como la etiqueta, contesta 200 aunque no haya podido leer, y
// lo dice en `refusal` ('unreadable' | 'quota').
export function importPlan(file) {
  const form = new FormData()
  form.append('document', file)
  return apiFetch('/plans/import', { method: 'POST', body: form })
}

// Un plan pegado como texto: el JSON que escribe Claude. Contesta lo mismo que
// `importPlan`, y tampoco guarda nada.
export function importPlanText(text) {
  return apiFetch('/plans/import/text', { method: 'POST', body: JSON.stringify({ text }) })
}

// El ticket de la compra (fase 6.1): las líneas de comida casadas con
// alimentos. No guarda nada; lo revisado va en `savePantry`.
export function readTicket(file) {
  const form = new FormData()
  form.append('document', file)
  return apiFetch('/pantry/ticket', { method: 'POST', body: form })
}

// Lo revisado del ticket, a lo que hay en casa. Contesta cómo fue la compra
// contra la lista de `weekStart`.
export function savePantry(items, weekStart) {
  return apiFetch('/pantry', { method: 'POST', body: JSON.stringify({ items, week_start: weekStart }) })
}

// Guarda lo revisado de una vez: los platos nuevos y la pauta.
export function saveImportedPlan(body) {
  return apiFetch('/plans/import/save', { method: 'POST', body: JSON.stringify(body) })
}

// Confirmar, saltar o cambiar una comida del plan. `done` escribe el diario con
// los gramos que el plan congeló. El sello va con el offset del móvil, igual
// que al registrar a mano: es lo que decide en qué día alimentario cae.
// Con `out`: `items` revisados (y `placeName` para guardarlos como sitio), o
// el `dishId` de uno de tus sitios.
export function setPlanEntry(
  entryId,
  status,
  dishId = null,
  loggedAt = foodMomentIso(),
  items = null,
  placeName = null,
) {
  return apiFetch(`/plans/entries/${entryId}`, {
    method: 'PATCH',
    body: JSON.stringify({ status, dish_id: dishId, logged_at: loggedAt, items, place_name: placeName }),
  })
}

// Apuntar una comida del plan con lo que has cambiado antes (#559): `status`
// (`done`, o `swapped` con otro `dish_id`), `name`, `servings` e `items`.
export function logPlanEntry(entryId, cambios) {
  return apiFetch(`/plans/entries/${entryId}`, {
    method: 'PATCH',
    body: JSON.stringify({ ...cambios, logged_at: foodMomentIso() }),
  })
}

// Pesar la olla (registro sin huecos, fase 5): el peso de la tanda cocinada,
// en el día alimentario del móvil.
export function weighBatch(dishId, cookedGrams, date = foodDayIso()) {
  return apiFetch(`/dishes/${dishId}/batches`, {
    method: 'POST',
    body: JSON.stringify({ cooked_grams: cookedGrams, date }),
  })
}

// Confirmar una comida del plan como una parte de su olla: el servidor congela
// esa fracción de la receta entera.
export function eatFromBatch(entryId, fraction, loggedAt = foodMomentIso()) {
  return apiFetch(`/plans/entries/${entryId}`, {
    method: 'PATCH',
    body: JSON.stringify({ status: 'done', fraction, logged_at: loggedAt }),
  })
}

// Una comida de fuera, en líneas casadas con alimentos. No guarda nada: lo que
// se guarda va en `setPlanEntry(…, 'out', …, items)` tras revisarlo.
export function estimateOut(description, hiddenFat) {
  return apiFetch('/plans/out/estimate', {
    method: 'POST',
    body: JSON.stringify({ description, hidden_fat: hiddenFat }),
  })
}

// Poner otro plato en un hueco que no ha pasado. **No es `swapped`**: aquel es
// «hoy comí otra cosa» y escribe el diario; esto cambia lo que el plan dice que
// vas a comer y la fila sigue por confirmar.
export function replanEntry(entryId, dishId, dayIso) {
  return apiFetch(`/plans/entries/${entryId}/dish`, {
    method: 'PUT',
    body: JSON.stringify({ dish_id: dishId, date: dayIso }),
  })
}

// Cuánto o qué lleva una comida del plan (#563): todas sus líneas. Ni la receta ni
// el diario cambian. `dayIso` es el día alimentario del móvil.
export function changePlanItems(entryId, { name, items }, dayIso) {
  return apiFetch(`/plans/entries/${entryId}/items`, {
    method: 'PUT',
    body: JSON.stringify({ name, items, date: dayIso }),
  })
}

// Cómo fue la semana, en las dos métricas. Un 404 es «esa semana no se
// planificó», que no es un fallo: es que no hay nada que medir.
export async function getAdherence(weekStart) {
  try {
    return await apiFetch(`/plans/${weekStart}/adherence`)
  } catch (err) {
    if (err?.status === 404) return null
    throw err
  }
}

// Quién eres, con tu objetivo aceptado y sus macros.
export function getMe() {
  return apiFetch('/auth/me')
}
