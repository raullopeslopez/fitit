import { storage } from './platform/storage.js'

// El último Resumen que dijo el servidor: con él se abre al momento, y sin
// conexión es lo que hay (#532).
const CLAVE = 'fitit_resumen'

export function leerResumen() {
  try {
    const r = JSON.parse(storage.getItem(CLAVE))
    return r?.weight && r?.period ? r : null
  } catch {
    return null
  }
}

export function guardarResumen(r) {
  try {
    storage.setItem(CLAVE, JSON.stringify(r))
  } catch {
    // Sin sitio: sin red no habrá nada que enseñar, y nada más.
    storage.removeItem(CLAVE)
  }
}

export const olvidarResumen = () => storage.removeItem(CLAVE)
