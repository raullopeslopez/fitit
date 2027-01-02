import { useEffect, useRef, useState } from 'react'

import { ponFavorito } from './api.js'
import { isKnownOffline } from './platform/network.js'

// Favoritos (#561): lo marcado sale delante en todas las listas donde se elige qué
// comer. Se marca y se quita desde dentro —la hoja del alimento o la receta del
// plato—; en las listas, la estrella sólo informa.

export function Estrella({ llena = true }) {
  return (
    <svg className="estrella" viewBox="0 0 24 24" fill={llena ? 'currentColor' : 'none'} stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" aria-hidden="true">
      <path d="M12 3.2l2.7 5.6 6.1.8-4.5 4.2 1.1 6.1-5.4-3-5.4 3 1.1-6.1L3.2 9.6l6.1-.8z" />
    </svg>
  )
}

// Detrás del nombre, en una lista. Quien no ve la estrella, la oye.
export function EsFavorito({ si }) {
  if (!si) return null
  return (
    <span className="es-favorito">
      <Estrella />
      <span className="visually-hidden">, favorito</span>
    </span>
  )
}

// Favoritos delante, luego lo que más se repite y, a igualdad, el orden que traían.
export const favoritosPrimero = (lista) =>
  [...lista].sort((a, b) => Number(Boolean(b.favorite)) - Number(Boolean(a.favorite)) || (b.times ?? 0) - (a.times ?? 0))

/**
 * `que` es 'alimento' o 'plato'. Cambia al tocarlo y se guarda detrás;
 * `onCambio(favorito)` avisa cuando ya está guardado.
 */
export default function Favorito({ que, id, favorito, onCambio }) {
  const [puesto, setPuesto] = useState(Boolean(favorito))
  const [fallo, setFallo] = useState(false)
  // Lo que sabe el servidor, y lo último que se ha pedido aquí.
  const guardado = useRef(Boolean(favorito))
  const quiere = useRef(Boolean(favorito))
  const guardando = useRef(false)
  useEffect(() => {
    if (guardando.current) return
    guardado.current = Boolean(favorito)
    quiere.current = Boolean(favorito)
    setPuesto(Boolean(favorito))
  }, [favorito, id])

  async function tocar() {
    quiere.current = !quiere.current
    setPuesto(quiere.current)
    setFallo(false)
    // De uno en uno: el último toque manda, llegue cuando llegue el anterior.
    if (guardando.current) return
    guardando.current = true
    try {
      while (guardado.current !== quiere.current) {
        const ahora = quiere.current
        await ponFavorito(que, id, ahora)
        guardado.current = ahora
        onCambio?.(ahora)
      }
    } catch {
      quiere.current = guardado.current
      setPuesto(guardado.current)
      setFallo(true)
    } finally {
      guardando.current = false
    }
  }

  return (
    <span className="favorito-caja">
      {fallo && (
        <span className="favorito-fallo" role="alert">
          No se ha podido guardar.
        </span>
      )}
      <button type="button" className="favorito" aria-pressed={puesto} disabled={isKnownOffline()} onClick={tocar}>
        <Estrella llena={puesto} />
        Favorito
      </button>
    </span>
  )
}
