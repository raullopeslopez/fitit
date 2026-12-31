// Dónde estás, para buscar tiendas cerca (docs/super-cercanos.md).
//
// El plugin habla con el navegador en la web y con Android en el APK, con la misma
// forma. La ubicación no se guarda: se pide, se busca con ella y se olvida.

import { Geolocation } from '@capacitor/geolocation'

import { isNative } from './native.js'

const concedido = (p) => p.location === 'granted' || p.coarseLocation === 'granted'

// ¿Ya diste permiso? Entonces se busca sin preguntar nada. Con la ubicación del
// teléfono apagada, Android lanza en vez de contestar: es que ahora no.
export async function canLocate() {
  try {
    return concedido(await Geolocation.checkPermissions())
  } catch {
    return false
  }
}

// `{ lat, lon, metros }`, con `metros` de margen, o `null` si dijiste que no.
// Cualquier otro fallo —ubicación apagada, sin señal— se lanza.
export async function locate() {
  if (isNative()) {
    let permiso = null
    try {
      permiso = await Geolocation.requestPermissions({ permissions: ['location'] })
    } catch {
      // Ubicación apagada: `getCurrentPosition` ofrece encenderla.
    }
    if (permiso && !concedido(permiso)) return null
  }
  try {
    const { coords } = await Geolocation.getCurrentPosition({
      enableHighAccuracy: false,
      timeout: 12000,
      maximumAge: 300000,
    })
    return { lat: coords.latitude, lon: coords.longitude, metros: coords.accuracy }
  } catch (error) {
    // 1 es `PERMISSION_DENIED` en el navegador; el otro, el mismo «no» en Android.
    if (error?.code === 1 || error?.code === 'OS-PLUG-GLOC-0003') return null
    throw error
  }
}
