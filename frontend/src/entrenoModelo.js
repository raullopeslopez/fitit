import { autoWorkoutName, nombrePuesto } from './daysHistory.js'
import { weightPrs } from './stats.js'

// Entrenando, en datos: del entreno (una lista de series) a lo que se lee en la
// pantalla, y de lo que escribes a las series que se guardan. Sin React.

export const cifra = (n) => String(Math.round(n * 100) / 100).replace('.', ',')
export const numero = (t) => parseFloat(String(t).replace(',', '.'))

const NB = '\u00a0'
// El guion de un rango no puede partir la línea: «27,5–32,5» es una cifra.
function rango(valores) {
  const [min, max] = [Math.min(...valores), Math.max(...valores)]
  return min === max ? cifra(min) : `${cifra(min)}\u2060–\u2060${cifra(max)}`
}

// Una línea por ejercicio, en el orden en que empezaste cada uno.
export function lineasDe(sets) {
  const porNombre = new Map()
  for (const s of sets) {
    if (!porNombre.has(s.exercise_name)) {
      porNombre.set(s.exercise_name, { name: s.exercise_name, kind: s.kind ?? 'strength', sets: [] })
    }
    porNombre.get(s.exercise_name).sets.push(s)
  }
  return [...porNombre.values()]
}

const esCardio = (s) => s.reps == null && s.duration_seconds != null

export function textoDe(sets) {
  if (!sets?.length) return ''
  if (sets.every(esCardio)) {
    const segundos = sets.reduce((n, s) => n + s.duration_seconds, 0)
    const km = sets.reduce((n, s) => n + (s.distance ?? 0), 0)
    const tiempo = segundos < 60 ? `${segundos}${NB}s` : `${Math.round(segundos / 60)}${NB}min`
    return km ? `${tiempo} ·${NB}${cifra(km)}${NB}km` : tiempo
  }
  const pesos = sets.map((s) => s.weight).filter((w) => w != null)
  const series = `${sets.length}${NB}×${NB}${rango(sets.map((s) => s.reps))}`
  return pesos.length ? `${series} ·${NB}${rango(pesos)}${NB}kg` : series
}

export function fechaLarga(iso, corta = false) {
  const [y, m, d] = iso.split('-').map(Number)
  const texto = new Date(y, m - 1, d, 12).toLocaleDateString('es-ES', {
    weekday: 'long',
    day: 'numeric',
    month: corta ? 'short' : 'long',
  })
  return texto.charAt(0).toUpperCase() + texto.slice(1)
}

// Tu nombre, o los dos músculos que más series llevan. El grupo se mira por el
// nombre del ejercicio: una serie sin enviar, o recién cambiada, no lo trae.
export function tituloDe(workout, grupos, esHoy) {
  const sets = workout.sets.map((s) => ({ ...s, muscle_group: grupos[s.exercise_name] ?? s.muscle_group ?? null }))
  return nombrePuesto(workout) || autoWorkoutName(sets) || workout.name || (esHoy ? 'Entreno de hoy' : 'Entreno')
}

// ¿Alguna serie levanta más que nunca a esas repeticiones, o a más? Sin marcas
// anteriores no hay récord: es la primera vez.
export function traeRecord(sets, ejercicio) {
  const antes = ejercicio?.best_by_reps ?? []
  return antes.length > 0 && weightPrs(sets, { history: antes }).size > 0
}

export function seriesNuevas({ name, sets, minutes, km }) {
  if (minutes != null) {
    return [{ exercise_name: name, kind: 'cardio', duration_seconds: minutes * 60, distance: km ?? null }]
  }
  return sets.map(({ reps, weight }) => ({ exercise_name: name, kind: 'strength', reps, weight }))
}

export function igualQue({ name, kind, last_sets }) {
  return last_sets.map((s) =>
    kind === 'cardio'
      ? { exercise_name: name, kind, duration_seconds: s.duration_seconds, distance: s.distance ?? null }
      : { exercise_name: name, kind: 'strength', reps: s.reps, weight: s.weight ?? null },
  )
}
