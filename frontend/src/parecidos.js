import { fold } from './format.js'

// Dos ejercicios que parecen el mismo: las mismas palabras una vez quitadas
// las de relleno («de», «con», «en»…), sin tildes ni mayúsculas, y sin el
// nombre exacto (ese es el choque de renombrar, que ya tiene su aviso).
const RELLENO = new Set(['de', 'del', 'la', 'el', 'las', 'los', 'con', 'en', 'a', 'al', 'y'])
const huella = (name) =>
  fold(name)
    .split(/[^a-z0-9ñ]+/)
    .filter((w) => w && !RELLENO.has(w))
    .sort()
    .join(' ')

export function pareceElMismo(current, exercises) {
  const suya = huella(current.name)
  if (!suya) return null
  return (
    exercises.find(
      (e) => e.id !== current.id && e.name !== current.name && (e.kind ?? 'strength') === (current.kind ?? 'strength') && huella(e.name) === suya,
    ) ?? null
  )
}
