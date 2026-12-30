import { useEffect, useRef } from 'react'

const PULSACION_MS = 450

// Tocar hace una cosa y mantener pulsado, otra: su menú. También con el botón
// derecho, que es como llega en Android y en un ordenador. Las dos reciben el
// elemento.
export function usePulsacion(onTocar, onMantener) {
  const reloj = useRef(null)
  const salio = useRef(false)
  const soltar = () => clearTimeout(reloj.current)
  useEffect(() => soltar, [])
  const sacar = (el) => {
    soltar()
    if (salio.current) return
    salio.current = true
    onMantener(el)
  }
  return {
    onPointerDown: (ev) => {
      const el = ev.currentTarget
      salio.current = false
      soltar()
      if (ev.button === 0) reloj.current = setTimeout(() => sacar(el), PULSACION_MS)
    },
    onPointerUp: soltar,
    onPointerLeave: soltar,
    onPointerCancel: soltar,
    onContextMenu: (ev) => {
      ev.preventDefault()
      sacar(ev.currentTarget)
    },
    onKeyDown: () => {
      salio.current = false
    },
    onClick: (ev) => {
      // El click con el que se suelta una pulsación larga no abre nada.
      const suelta = salio.current && ev.detail !== 0
      salio.current = false
      if (!suelta) onTocar(ev.currentTarget)
    },
  }
}
