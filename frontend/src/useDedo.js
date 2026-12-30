import { useRef, useState } from 'react'

// Leer una gráfica con el dedo: se arrastra de lado y `dia` es el índice del
// punto más cercano; al soltar vuelve a ser `null`. Un toque no lee nada (es de
// quien envuelve la gráfica) y bajar la pantalla tampoco: la gráfica lleva
// `touch-action: pan-y` y el navegador se queda ese gesto.
const UMBRAL = 8
// El click que algunos navegadores mandan al soltar llega enseguida.
const RESACA_MS = 300

export function useDedo() {
  const [dia, setDia] = useState(null)
  const gesto = useRef(null)
  const fin = useRef(-Infinity)

  // `xs`: la x de cada punto, en las unidades del `viewBox`, que mide `ancho`.
  const gestos = (xs, ancho) => {
    const lee = (e) => {
      const caja = e.currentTarget.getBoundingClientRect()
      const x = ((e.clientX - caja.left) / caja.width) * ancho
      setDia(xs.reduce((mejor, xi, i) => (Math.abs(xi - x) < Math.abs(xs[mejor] - x) ? i : mejor), 0))
    }
    const suelta = () => {
      if (gesto.current?.leyendo) {
        fin.current = performance.now()
        setDia(null)
      }
      gesto.current = null
    }
    return {
      onPointerDown: (e) => {
        if (xs.length > 1 && !gesto.current) gesto.current = { id: e.pointerId, x: e.clientX, y: e.clientY, leyendo: false }
      },
      onPointerMove: (e) => {
        const g = gesto.current
        if (!g || g.id !== e.pointerId) return
        if (!g.leyendo) {
          const dx = Math.abs(e.clientX - g.x)
          const dy = Math.abs(e.clientY - g.y)
          if (Math.max(dx, dy) < UMBRAL) return
          if (dy > dx) {
            gesto.current = null
            return
          }
          g.leyendo = true
          try {
            e.currentTarget.setPointerCapture?.(e.pointerId)
          } catch {
            // El dedo ya se fue: sin captura se lee igual mientras siga encima.
          }
        }
        lee(e)
      },
      onPointerUp: suelta,
      onPointerCancel: suelta,
      onLostPointerCapture: suelta,
      // Sin captura todavía, salir de la gráfica es dejar el gesto.
      onPointerLeave: () => {
        if (!gesto.current?.leyendo) gesto.current = null
      },
    }
  }

  return { dia, gestos, acabaDeLeer: () => performance.now() - fin.current < RESACA_MS }
}
