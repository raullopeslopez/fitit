import { storage } from './platform/storage.js'

// Lo último que Tú supo del servidor: el perfil, tus macros (`yo`), la
// propuesta y las fases. Con ello se abre al momento, y sin conexión es lo que
// hay (#537).
const CLAVE = 'fitit_tu'

export function leerTu() {
  try {
    const t = JSON.parse(storage.getItem(CLAVE))
    return t && typeof t === 'object' && !Array.isArray(t) ? t : {}
  } catch {
    return {}
  }
}

export function guardarTu(tu) {
  try {
    storage.setItem(CLAVE, JSON.stringify(tu))
  } catch {
    // Sin sitio: sin red no habrá nada que enseñar, y nada más.
    storage.removeItem(CLAVE)
  }
}

export const olvidarTu = () => storage.removeItem(CLAVE)
