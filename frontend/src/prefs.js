import { storage } from './platform/storage.js'

// Sticky user preferences (localStorage).
//
// The weight and distance units used to live here. They are gone: a preference
// that is never changed but *can* be, silently, mid-session, is not a
// preference — it is a way to corrupt your own log. One flipped toggle turned a
// 90 lb pulldown into 90 kg and manufactured a record that never happened.
// Everything is kilos and kilometres now.

// How long to rest between sets. 0 = don't count at all — plenty of sessions
// (and every cardio one) have no business being timed.
const REST_SECONDS_KEY = 'fitit_rest_seconds'
export const REST_OPTIONS = [0, 60, 90, 120]

export function getRestSeconds() {
  // Check for absence BEFORE coercing: Number(null) is 0, and 0 is a real
  // choice here ("Sin descanso"), so coercing first silently defaults every
  // first-run user to no timer at all.
  const stored = storage.getItem(REST_SECONDS_KEY)
  if (stored == null) return 90
  return REST_OPTIONS.includes(Number(stored)) ? Number(stored) : 90
}

export function setRestSeconds(seconds) {
  const n = REST_OPTIONS.includes(Number(seconds)) ? Number(seconds) : 90
  storage.setItem(REST_SECONDS_KEY, String(n))
}

// Keep the screen lit while a session is open. On by default: a phone that
// locks itself between sets costs a wake, an unlock and a hunt for the card,
// which is the most expensive thing left in logging a set. Off is there for the
// session where the battery matters more than the trip.
const SCREEN_AWAKE_KEY = 'fitit_screen_awake'

export function getScreenAwake() {
  return storage.getItem(SCREEN_AWAKE_KEY) !== 'off'
}

export function setScreenAwake(on) {
  storage.setItem(SCREEN_AWAKE_KEY, on ? 'on' : 'off')
}

// The running timer is stored as an absolute deadline, not a remaining count:
// a phone that sleeps mid-set, or a tab switch to Días and back, must not slow
// the clock down or restart it. A deadline already in the past is simply gone.
const REST_UNTIL_KEY = 'fitit_rest_until'

export function getRestUntil() {
  const stored = Number(storage.getItem(REST_UNTIL_KEY))
  return Number.isFinite(stored) && stored > Date.now() ? stored : null
}

export function setRestUntil(timestamp) {
  if (timestamp == null) storage.removeItem(REST_UNTIL_KEY)
  else storage.setItem(REST_UNTIL_KEY, String(timestamp))
}

// The workout you currently have open. Reopening the PWA between sets used to
// drop you on Días, one tap and one fetch from the set you were about to log —
// so the open workout survives a relaunch. Stamped with the last time the app
// had it open, and only honoured inside RESUME_WINDOW_MS: a session you walked
// out on yesterday is history, not something to resume into.
const OPEN_WORKOUT_KEY = 'fitit_open_workout'
const RESUME_WINDOW_MS = 4 * 60 * 60 * 1000

export function getOpenWorkout() {
  try {
    const stored = JSON.parse(storage.getItem(OPEN_WORKOUT_KEY))
    if (!Number.isFinite(stored?.id) || !Number.isFinite(stored?.at)) return null
    return Date.now() - stored.at < RESUME_WINDOW_MS ? stored.id : null
  } catch {
    return null
  }
}

export function setOpenWorkout(id) {
  if (id == null) storage.removeItem(OPEN_WORKOUT_KEY)
  else storage.setItem(OPEN_WORKOUT_KEY, JSON.stringify({ id, at: Date.now() }))
}

// Repeating a past session hands Entreno the exercises it should stand up, by
// name. One slot, not a queue: you can only be inside one workout at a time,
// and it's keyed by workout id so a template never bleeds into a different one.
// It is not cleared once consumed — reopening a half-logged repeat has to find
// the exercises you haven't got to yet still waiting.
const REPEAT_TEMPLATE_KEY = 'fitit_repeat_template'

export function setRepeatTemplate(workoutId, names) {
  storage.setItem(REPEAT_TEMPLATE_KEY, JSON.stringify({ workoutId, names }))
}

export function getRepeatTemplate(workoutId) {
  try {
    const stored = JSON.parse(storage.getItem(REPEAT_TEMPLATE_KEY))
    return stored?.workoutId === workoutId && Array.isArray(stored.names) ? stored.names : null
  } catch {
    return null
  }
}

// Skipping one from the queue. Without it the card is back the next time the
// workout opens, because the template is exactly what stands it up again.
export function dropFromRepeatTemplate(workoutId, name) {
  const names = getRepeatTemplate(workoutId)
  if (names?.includes(name)) setRepeatTemplate(workoutId, names.filter((n) => n !== name))
}

// Exercises added to a workout that have no sets yet. The cards are rebuilt on
// every entry from the logged sets and the repeat template, and an exercise
// with neither was simply gone: add it, leave the app before its first set,
// come back and add it again. Same shape as the template — one slot, keyed by
// workout — with the kind kept, since a new exercise takes its Fuerza/Cardio
// from the toggle and nothing else remembers it until the first set.
const ADDED_KEY = 'fitit_added_exercises'

function readAdded() {
  try {
    const stored = JSON.parse(storage.getItem(ADDED_KEY))
    return stored && Array.isArray(stored.exercises) ? stored : null
  } catch {
    return null
  }
}

function writeAdded(workoutId, exercises) {
  if (exercises.length === 0) storage.removeItem(ADDED_KEY)
  else storage.setItem(ADDED_KEY, JSON.stringify({ workoutId, exercises }))
}

// [{ name, kind }], most recently added first.
export function getAddedExercises(workoutId) {
  const stored = readAdded()
  return stored?.workoutId === workoutId ? stored.exercises : []
}

export function rememberAddedExercise(workoutId, { name, kind }) {
  const rest = getAddedExercises(workoutId).filter((e) => e.name !== name)
  writeAdded(workoutId, [{ name, kind }, ...rest])
}

export function forgetAddedExercise(workoutId, name) {
  const list = getAddedExercises(workoutId)
  if (list.some((e) => e.name === name)) writeAdded(workoutId, list.filter((e) => e.name !== name))
}

export function renameAddedExercise(workoutId, from, to) {
  const list = getAddedExercises(workoutId)
  if (list.some((e) => e.name === from)) {
    writeAdded(workoutId, list.map((e) => (e.name === from ? { ...e, name: to } : e)))
  }
}


// «Diseño nuevo» (E4.1, docs/rediseno.md §7): las cuatro pestañas Resumen ·
// Entreno · Comida · Tú con la base común de DESIGN.md. Por dispositivo, como
// el tema: se prueba en producción con datos reales y apagado todo sigue como
// estaba. Se quita cuando el rediseño esté entero, y la APK no sale antes.
const DISENO_NUEVO_KEY = 'fitit_diseno_nuevo'

export function getDisenoNuevo() {
  return storage.getItem(DISENO_NUEVO_KEY) === 'on'
}

export function setDisenoNuevo(on) {
  if (on) storage.setItem(DISENO_NUEVO_KEY, 'on')
  else storage.removeItem(DISENO_NUEVO_KEY)
}
