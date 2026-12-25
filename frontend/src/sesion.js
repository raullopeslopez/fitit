import { renewSession } from './api.js'
import { getToken, getTokenSince, setToken } from './auth.js'

// La sesión caduca a los siete días. Renovarla cada día que abres la app hace
// que cuenten desde la última vez que la usaste, no desde que entraste.
const CADA_MS = 24 * 60 * 60 * 1000

// Devuelve el token nuevo, o `null` si no tocaba o no se ha podido: el de ahora
// sigue valiendo y la próxima apertura lo vuelve a intentar.
export async function renuevaSesion() {
  const token = getToken()
  if (!token || Math.abs(Date.now() - getTokenSince()) < CADA_MS) return null
  let nuevo = null
  try {
    nuevo = await renewSession()
  } catch {
    return null
  }
  // Si entretanto has salido, o has entrado con otra cuenta, llega tarde.
  if (!nuevo || getToken() !== token) return null
  setToken(nuevo)
  return nuevo
}
