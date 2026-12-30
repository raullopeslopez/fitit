import { fold } from './format.js'
import { nativeSession, session } from './platform/session.js'
import { storage } from './platform/storage.js'
import { getRestSeconds } from './prefs.js'

// El descanso entre series: uno para todo el entreno, y vive en el marcador.
//
// Se guarda la **hora de fin**, no los segundos que quedan: un móvil que se
// duerme o una app que se cierra no lo frenan ni lo empiezan otra vez. Pasada la
// hora, ya no hay descanso: nunca se queda contando.
//
// En el APK el sistema avisa a esa hora si no estás mirando (`Descanso
// terminado`); en la web, sin app abierta, no hay quien avise.

const CLAVE = 'fitit_rest'
const POR_EJERCICIO = 'fitit_rest_by_exercise'

// { fin, total, ejercicio, workoutId } | null
export function leerDescanso() {
  try {
    const d = JSON.parse(storage.getItem(CLAVE))
    return Number.isFinite(d?.fin) && d.fin > Date.now() ? d : null
  } catch {
    return null
  }
}

function guardar(d) {
  if (d) storage.setItem(CLAVE, JSON.stringify(d))
  else storage.removeItem(CLAVE)
  if (nativeSession()) (d ? session.avisarDescanso(d.fin) : session.callarDescanso()).catch(() => {})
  return d
}

export const quedan = (d) => (d ? Math.max(0, Math.ceil((d.fin - Date.now()) / 1000)) : 0)

function recordados() {
  try {
    return JSON.parse(storage.getItem(POR_EJERCICIO)) ?? {}
  } catch {
    return {}
  }
}

// Lo que descansas en este ejercicio: lo último que ajustaste en él, o lo de Tú.
// Cero en Tú es «no cuentes nunca», y manda.
export function descansoDe(ejercicio) {
  const general = getRestSeconds()
  return general === 0 ? 0 : (recordados()[fold(ejercicio)] ?? general)
}

export function empezarDescanso(workoutId, ejercicio) {
  const total = descansoDe(ejercicio)
  if (!total) return null
  return guardar({ fin: Date.now() + total * 1000, total, ejercicio, workoutId })
}

export function ajustarDescanso(segundos) {
  const d = leerDescanso()
  if (!d) return null
  const total = Math.max(15, d.total + segundos)
  storage.setItem(POR_EJERCICIO, JSON.stringify({ ...recordados(), [fold(d.ejercicio)]: total }))
  const fin = d.fin + segundos * 1000
  return guardar(fin > Date.now() ? { ...d, fin, total } : null)
}

// Lo que descansas en un ejercicio va con él al renombrarlo. Al juntarlo con otro
// que ya tenía lo suyo, manda lo del que se queda.
export function renombrarDescanso(viejo, nuevo) {
  const { [fold(viejo)]: suyo, ...resto } = recordados()
  if (suyo != null) storage.setItem(POR_EJERCICIO, JSON.stringify({ [fold(nuevo)]: suyo, ...resto }))
  const d = leerDescanso()
  if (d?.ejercicio === viejo) storage.setItem(CLAVE, JSON.stringify({ ...d, ejercicio: nuevo }))
}

export function olvidarDescanso(ejercicio) {
  const { [fold(ejercicio)]: _, ...resto } = recordados()
  storage.setItem(POR_EJERCICIO, JSON.stringify(resto))
}

export function quitarDescanso() {
  return guardar(null)
}
