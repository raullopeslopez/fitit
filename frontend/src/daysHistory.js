// El historial de Entreno, en datos (DESIGN.md → «Entreno», #526): de los
// entrenos que manda el servidor a lo que dice cada fila. Sin React.

import { cifra } from './entrenoModelo.js'
import { formatDayStamp } from './format.js'
import { MUSCLE_GROUPS } from './muscles.js'
import { weightPrs } from './stats.js'

const MESES = [
  'Enero',
  'Febrero',
  'Marzo',
  'Abril',
  'Mayo',
  'Junio',
  'Julio',
  'Agosto',
  'Septiembre',
  'Octubre',
  'Noviembre',
  'Diciembre',
]

// Series por músculo. Sólo músculos, en el orden en que se trabajaron.
export function muscleCounts(sets) {
  const counts = {}
  for (const set of sets) {
    if (set.kind === 'cardio' || !MUSCLE_GROUPS.includes(set.muscle_group)) continue
    counts[set.muscle_group] = (counts[set.muscle_group] || 0) + 1
  }
  return counts
}

// Los dos músculos con más series. En un empate, el que hiciste antes: el día de
// pierna que acaba con hombro es de pierna.
function principales(sets) {
  const counts = muscleCounts(sets)
  // `sort` es estable: un empate conserva el orden en que se trabajaron.
  return Object.entries(counts)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 2)
}

// El nombre de un entreno al que nadie se lo puso («Pecho · Tríceps»). No se
// guarda —es una lectura de las series, y cambia con ellas—; `null` cuando no hay
// ningún músculo que nombrar.
export function autoWorkoutName(sets) {
  return principales(sets).map(([g]) => g).join(' · ') || null
}

// Lo que el chat pone cuando nadie nombra el entreno es la lista de sus
// ejercicios («Fondos + Press + …»). Eso ya lo dice la segunda línea: dice más
// qué fue.
export const nombrePuesto = (w) => (w.name && !w.name.includes(' + ') ? w.name : null)
export const nombreEntreno = (w) => nombrePuesto(w) || autoWorkoutName(w.sets ?? []) || w.name || 'Entreno'

// ── Lo que apuntó el chat en resumen: tramos ───────────────────────────────
const TIPOS = { strength: 'Fuerza', walk: 'Andar', run: 'Correr', cardio: 'Cardio' }
export const nombreTramo = (b) => {
  const nombre = b.label || TIPOS[b.kind] || 'Actividad'
  return nombre.charAt(0).toUpperCase() + nombre.slice(1)
}
const rango = ([a, b]) => (a === b ? cifra(a) : `${cifra(a)}–${cifra(b)}`)
const minutos = (min, exacto) => `${exacto ? '' : '≈ '}${rango(min)} min`

// «45 min · 5 km · 6,5–8,5 km/h»: lo que se dijo y nada más.
export function textoTramo(b) {
  return [
    minutos(b.minutes, b.duration_exact),
    b.distance_km != null && `${cifra(b.distance_km)} km`,
    b.speed_kmh && `${rango(b.speed_kmh)} km/h`,
    b.incline_pct != null && `${cifra(b.incline_pct)} % de cuesta`,
  ]
    .filter(Boolean)
    .join(' · ')
}

// «Jalón 4×90; pull down 4×20» → «Jalón, pull down»: en la fila va qué hiciste;
// las cifras se leen al abrirlo.
function notaCorta(nota) {
  const partes = nota.split(';').map((p) => p.trim().replace(/\s*[:\d(].*$/, ''))
  return partes.length > 1 && partes.every(Boolean) ? partes.join(', ') : nota
}

const detalleTramo = (b, w) =>
  (b.note && w.sets.length === 0 && notaCorta(b.note)) ||
  (b.distance_km != null && `${cifra(b.distance_km)} km`) ||
  (nombreTramo(b) !== nombreEntreno(w) && nombreTramo(b)) ||
  ''

// La segunda línea: los ejercicios, cada uno una vez y en su orden, y los tramos.
export function detalleDe(w) {
  const ejercicios = [...new Set((w.sets ?? []).map((s) => s.exercise_name))]
  return [...ejercicios, ...(w.blocks ?? []).map((b) => detalleTramo(b, w))].filter(Boolean).join(', ')
}

// Cuánto duró, si alguien lo dijo con un número: tú, o el chat en sus tramos.
export function minutosDe(w) {
  if (w.duration_seconds && (w.duration_stated || !w.blocks?.length)) return Math.max(1, Math.round(w.duration_seconds / 60))
  const tramos = w.blocks ?? []
  if (!tramos.length || tramos.some((b) => b.minutes[0] !== b.minutes[1])) return null
  return tramos.reduce((n, b) => n + b.minutes[0], 0)
}

// Lo de la derecha: las series y, sin ninguna, lo que duró.
export function cifraDe(w) {
  const n = w.sets?.length ?? 0
  if (n) return n === 1 ? '1 serie' : `${n} series`
  const tramos = w.blocks ?? []
  if (!w.duration_stated && tramos.length) {
    const suma = [0, 1].map((i) => tramos.reduce((t, b) => t + b.minutes[i], 0))
    return minutos(suma, tramos.every((b) => b.duration_exact))
  }
  const dichos = minutosDe(w)
  return dichos ? `${dichos} min` : ''
}

// ── Cuánto hace de Pull, Push y Pierna ─────────────────────────────────────
const FAMILIAS = [
  ['Pull', ['Espalda', 'Bíceps']],
  ['Push', ['Pecho', 'Hombro', 'Tríceps']],
  ['Pierna', ['Cuádriceps', 'Femoral', 'Glúteo', 'Gemelo']],
]
const dia = (iso) => {
  const [y, m, d] = iso.split('-').map(Number)
  return Date.UTC(y, m - 1, d) / 86400000
}

// Un entreno cuenta para lo que fue —los mismos músculos que le dan nombre— y no
// para la serie suelta de otra cosa que cayó al final.
function deQueFue(w) {
  const [primero, segundo] = principales(w.sets ?? [])
  return [primero, segundo && segundo[1] * 2 >= primero[1] ? segundo : null].filter(Boolean).map(([g]) => g)
}

// `dias` es `null` si no consta: desconocido, nunca cero.
export function haceCuanto(entrenos, hoy) {
  return FAMILIAS.map(([familia, musculos]) => {
    const ultimo = entrenos
      .filter((w) => w.date <= hoy && deQueFue(w).some((g) => musculos.includes(g)))
      .reduce((max, w) => (max && max >= w.date ? max : w.date), null)
    return { familia, dias: ultimo ? dia(hoy) - dia(ultimo) : null }
  })
}

// ── Los récords ────────────────────────────────────────────────────────────
// Cada entreno con `record`: si aquel día levantaste más que nunca a esas
// repeticiones o a más. La misma regla que la etiqueta de Entrenando.
export function conRecords(entrenos) {
  const deEjercicio = new Map()
  for (const w of [...entrenos].sort((a, b) => (a.date === b.date ? a.id - b.id : a.date < b.date ? -1 : 1))) {
    for (const s of w.sets) {
      if (!deEjercicio.has(s.exercise_name)) deEjercicio.set(s.exercise_name, [])
      deEjercicio.get(s.exercise_name).push(s)
    }
  }
  const ids = new Set()
  for (const sets of deEjercicio.values()) for (const id of weightPrs(sets.filter((s) => s.weight > 0))) ids.add(id)
  return entrenos.map((w) => ({ ...w, record: w.sets.some((s) => ids.has(s.id)) }))
}

// ── Los meses ──────────────────────────────────────────────────────────────
const anterior = (mes) => {
  const [y, m] = mes.split('-').map(Number)
  return m === 1 ? `${y - 1}-12` : `${y}-${String(m - 1).padStart(2, '0')}`
}
const agrupar = (lista, clave) => {
  const grupos = new Map()
  for (const x of lista) {
    const k = clave(x)
    if (!grupos.has(k)) grupos.set(k, [])
    grupos.get(k).push(x)
  }
  return [...grupos]
}

// `entrenos` llega del más nuevo al más viejo. Este mes y el anterior van
// enteros, y también el de tu último entreno por viejo que sea; los demás, una
// fila por mes, y una por año en los años pasados.
export function historial(entrenos, hoy) {
  const desde = anterior(hoy.slice(0, 7))
  const ultimo = entrenos[0]?.date.slice(0, 7)
  const meses = agrupar(entrenos, (w) => w.date.slice(0, 7)).map(([key, suyos]) => {
    const [y, m] = key.split('-').map(Number)
    return { key, nombre: MESES[m - 1], conAno: `${MESES[m - 1]} ${y}`, entrenos: suyos }
  })
  const ano = hoy.slice(0, 4)
  const rotulo = (m) => ({ ...m, nombre: m.key.startsWith(ano) ? m.nombre : m.conAno })
  const abierto = (m) => m.key >= desde || m.key === ultimo
  const viejos = meses.filter((m) => !abierto(m))
  return {
    abiertos: meses.filter(abierto).map(rotulo),
    meses: viejos.filter((m) => m.key.startsWith(ano)),
    anos: agrupar(
      viejos.filter((m) => !m.key.startsWith(ano)),
      (m) => m.key.slice(0, 4),
    ).map(([key, suyos]) => ({ key, nombre: key, meses: suyos, n: suyos.reduce((n, m) => n + m.entrenos.length, 0) })),
  }
}

export const cuantos = (n) => `${n} ${n === 1 ? 'entreno' : 'entrenos'}`

// «MIÉ» y «23»; hoy dice «HOY».
export function fechaDe(iso, hoy) {
  const [dow, num] = formatDayStamp(iso)[0].split(' ')
  return [iso === hoy ? 'HOY' : dow, num]
}
