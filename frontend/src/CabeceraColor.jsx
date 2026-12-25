import { useEffect, useRef } from 'react'

import { ponTono } from './theme.js'

// La cabecera de un apartado en el color de la marca (DESIGN.md → Marca):
// Entreno en tomate, Comida en cobalto. Llega hasta arriba del todo, por debajo
// de la hora del teléfono, así que mientras está ahí la barra va con ella; al
// desplazarte y perderla de vista, vuelve la del tema.
export default function CabeceraColor({ tono, className = '', children }) {
  const ref = useRef(null)
  useEffect(() => {
    if (typeof window.IntersectionObserver !== 'function') return ponTono(tono)
    let quita = null
    // Sólo cuenta la franja de arriba: el resto de la pantalla se descarta.
    const mira = new window.IntersectionObserver(
      ([{ isIntersecting }]) => {
        if (isIntersecting) quita ??= ponTono(tono)
        else {
          quita?.()
          quita = null
        }
      },
      { rootMargin: '0px 0px -97% 0px' },
    )
    mira.observe(ref.current)
    return () => {
      mira.disconnect()
      quita?.()
    }
  }, [tono])
  return (
    <div ref={ref} className={`cabecera-color sobre-${tono}${className && ` ${className}`}`}>
      {children}
    </div>
  )
}
