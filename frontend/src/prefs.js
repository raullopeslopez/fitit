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

// El ejercicio de la plantilla cambia de nombre, o se va (`nuevo` nulo).
export function renameInRepeatTemplate(viejo, nuevo) {
  try {
    const stored = JSON.parse(storage.getItem(REPEAT_TEMPLATE_KEY))
    if (!stored?.names?.includes(viejo)) return
    const names = stored.names.map((n) => (n === viejo ? nuevo : n)).filter(Boolean)
    setRepeatTemplate(stored.workoutId, [...new Set(names)])
  } catch {
    // Una plantilla rota no se renombra: ya no vale para nada.
  }
}

// «Diseño nuevo» (E4.1–E4.6): fue un ajuste por dispositivo mientras el
// rediseño se probaba. Ahora es el único diseño; lo que quedara guardado se
// borra al abrir la app y no cambia nada.
const DISENO_NUEVO_KEY = 'fitit_diseno_nuevo'

export function olvidarDisenoViejo() {
  storage.removeItem(DISENO_NUEVO_KEY)
}
