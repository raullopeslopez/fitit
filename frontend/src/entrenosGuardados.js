import { conRecords } from './daysHistory.js'
import { storage } from './platform/storage.js'

// Tus entrenos, del más nuevo al más viejo, tal como los dijo el servidor la
// última vez. En memoria van todos, para que Entreno se pinte entera al volver;
// en el móvil quedan los tres últimos meses, para abrirla sin conexión. El año
// entero no cabe con holgura en el almacén, y sin red se mira lo reciente.

const CLAVE = 'fitit_entrenos'
const MESES = 3
const DE_SERIE = ['id', 'client_id', 'exercise_name', 'muscle_group', 'kind', 'reps', 'weight', 'duration_seconds', 'distance', 'created_at', 'timed']

// Los que has borrado y el servidor puede no saber todavía: una lista pedida
// antes no los puede devolver. Un número de entreno no se repite nunca.
export const borrados = new Set()

let memoria = null
// Lo que hay escrito en el móvil. Si alguien lo ha cambiado o borrado, la
// memoria ya no vale.
let escrito = null

export const aplanar = (days) =>
  (days ?? []).flatMap((d) => (d.workouts ?? []).map((w) => ({ ...w, date: d.date, sets: w.sets ?? [] })))

// De una serie, lo que hace falta para leerla. Lo que venga vacío, fuera.
const flaca = (s) => Object.fromEntries(DE_SERIE.filter((k) => s[k] != null).map((k) => [k, s[k]]))

function escribir() {
  const [y, m] = (memoria[0]?.date ?? '').split('-').map(Number)
  const desde = y ? new Date(Date.UTC(y, m - MESES, 1)).toISOString().slice(0, 10) : ''
  escrito = JSON.stringify(memoria.filter((w) => w.date >= desde).map((w) => ({ ...w, sets: w.sets.map(flaca) })))
  try {
    storage.setItem(CLAVE, escrito)
  } catch {
    // Sin sitio: sin red no habrá nada que enseñar, y nada más.
    storage.removeItem(CLAVE)
    escrito = null
  }
}

export function leerEntrenos() {
  const ahora = storage.getItem(CLAVE)
  if (memoria && ahora === escrito) return memoria
  escrito = ahora
  try {
    const guardado = JSON.parse(ahora)
    memoria = Array.isArray(guardado) ? guardado : null
  } catch {
    memoria = null
  }
  return memoria
}

export function guardarEntrenos(entrenos) {
  memoria = conRecords(entrenos)
  escribir()
  return memoria
}

// Uno que acaba de cambiar en Entrenando, para no esperar al servidor al volver.
export function ponerEntreno(w) {
  const lista = leerEntrenos()
  if (!lista || w?.id == null) return
  const antes = lista.find((x) => x.id === w.id)
  const nuevo = { ...w, sets: (w.sets ?? []).filter((s) => !s.pending), record: antes?.record ?? false }
  const otros = lista.filter((x) => x.id !== w.id)
  const sitio = otros.findIndex((x) => x.date <= w.date)
  memoria = antes?.date === w.date ? lista.map((x) => (x === antes ? nuevo : x)) : [...otros.slice(0, sitio < 0 ? otros.length : sitio), nuevo, ...(sitio < 0 ? [] : otros.slice(sitio))]
  escribir()
}

export function quitarEntreno(id) {
  const lista = leerEntrenos()
  if (!lista?.some((x) => x.id === id)) return
  memoria = lista.filter((x) => x.id !== id)
  escribir()
}

export function olvidarEntrenos() {
  borrados.clear()
  memoria = null
  escrito = null
  storage.removeItem(CLAVE)
}
