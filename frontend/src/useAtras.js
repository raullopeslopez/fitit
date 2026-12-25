import { useEffect, useRef } from 'react'

// El gesto de atrás de Android cierra lo que está abierto encima, en vez de
// sacarte del entreno. La entrada del historial se devuelve al cerrar por otra
// vía; si vino de `popstate`, el sistema ya la consumió.
//
// Se devuelve un instante después, por si algo se abre a la vez que esto se
// cierra: entonces se queda con la entrada, y el `popstate` de uno no cierra al
// otro. (React en desarrollo monta dos veces, y es el mismo caso.)
let devolucion = null
export function useAtras(abierto, cerrar) {
  const alCerrar = useRef(cerrar)
  alCerrar.current = cerrar
  useEffect(() => {
    if (!abierto) return undefined
    if (devolucion) {
      clearTimeout(devolucion)
      devolucion = null
    } else window.history.pushState({ fititEncima: true }, '')
    let consumida = false
    const onPop = () => {
      consumida = true
      alCerrar.current()
    }
    window.addEventListener('popstate', onPop)
    return () => {
      window.removeEventListener('popstate', onPop)
      if (consumida) return
      devolucion = setTimeout(() => {
        devolucion = null
        window.history.back()
      })
    }
  }, [abierto])
}
