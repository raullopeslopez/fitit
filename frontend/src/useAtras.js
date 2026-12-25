import { useEffect, useRef } from 'react'

// El gesto de atrás de Android cierra lo que está abierto encima, en vez de
// sacarte del entreno: cada cosa que se abre mete su entrada en el historial.
//
// Con dos abiertas —la hoja de un ejercicio sobre su marcador— el gesto es de la
// de encima y de ninguna más, así que hay un solo oyente y una pila.
//
// Lo que se cierra por otra vía devuelve su entrada un instante después, por si
// algo se abre a la vez: entonces se queda con ella. (React en desarrollo monta
// dos veces, y es el mismo caso.) Esa vuelta la pedimos nosotros: su `popstate`
// no es un gesto y no cierra nada.
const pila = []
let nuestras = 0
let sobran = 0
let devolucion = null

function alVolver() {
  if (nuestras > 0) {
    nuestras -= 1
    return
  }
  const capa = pila.at(-1)
  if (!capa) return
  capa.consumida = true
  // Contesta con una pregunta en vez de cerrarse: sigue ahí, y necesita su entrada.
  if (capa.cerrar() === false) {
    window.history.pushState({ fititEncima: true }, '')
    capa.consumida = false
  }
}

function devolver() {
  sobran += 1
  clearTimeout(devolucion)
  devolucion = setTimeout(() => {
    nuestras += 1
    window.history.go(-sobran)
    sobran = 0
  })
}

export function useAtras(abierto, cerrar) {
  const alCerrar = useRef(cerrar)
  alCerrar.current = cerrar
  useEffect(() => {
    if (!abierto) return undefined
    window.addEventListener('popstate', alVolver)
    if (sobran > 0) {
      sobran -= 1
      if (sobran === 0) clearTimeout(devolucion)
    } else window.history.pushState({ fititEncima: true }, '')
    const capa = { consumida: false, cerrar: () => alCerrar.current() }
    pila.push(capa)
    return () => {
      pila.splice(pila.indexOf(capa), 1)
      if (!capa.consumida) devolver()
    }
  }, [abierto])
}
