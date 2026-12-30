import { useEffect, useLayoutEffect, useRef, useState } from 'react'

import { animar } from './muelles.js'
import { useAtras } from './useAtras.js'

const ANCHO = 220
const HUECO = 12

// Un menú que sale de lo que has tocado: `ancla` es su caja en la pantalla.
// `lado` dice con qué borde se alinea. Debajo si cabe; si no, encima. Lo que
// vaya en `children` queda a la vista sobre el velo (la fila que se levanta).
// Se cierra tocando fuera, con Escape o con el gesto de atrás.
export default function Menu({ label, ancla, lado = 'izquierda', opciones, onCerrar, children }) {
  useAtras(true, onCerrar)
  const caja = useRef(null)
  const [arriba, setArriba] = useState(null)

  useLayoutEffect(() => {
    const alto = caja.current.offsetHeight
    const debajo = ancla.bottom + HUECO
    const cabe = debajo + alto <= window.innerHeight - HUECO
    setArriba(cabe ? debajo : Math.max(HUECO, ancla.top - HUECO - alto))
    caja.current.style.transformOrigin = `${lado === 'derecha' ? '100%' : '0'} ${cabe ? '0' : '100%'}`
    animar(caja.current, [{ opacity: 0, transform: 'scale(0.7)' }, { opacity: 1, transform: 'none' }], { ms: 260 })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // El foco entra en el menú y vuelve a donde estaba.
  useEffect(() => {
    const antes = document.activeElement
    caja.current.querySelector('button')?.focus({ preventScroll: true })
    return () => antes?.focus?.({ preventScroll: true })
  }, [])

  function teclas(ev) {
    if (ev.key === 'Escape') onCerrar()
    const paso = { ArrowDown: 1, ArrowUp: -1 }[ev.key]
    if (!paso) return
    ev.preventDefault()
    const botones = [...caja.current.querySelectorAll('button')]
    botones.at((botones.indexOf(document.activeElement) + paso) % botones.length).focus()
  }

  const x = lado === 'derecha' ? ancla.right - ANCHO : ancla.left
  return (
    <div className="menu-velo" onClick={(ev) => ev.target === ev.currentTarget && onCerrar()}>
      {children}
      <div
        ref={caja}
        className="menu"
        role="menu"
        aria-label={label}
        style={{ left: Math.max(HUECO, x), top: arriba ?? 0, width: ANCHO }}
        onKeyDown={teclas}
      >
        {opciones.map(({ texto, hacer, peligro }) => (
          <button key={texto} type="button" role="menuitem" className={peligro ? 'es-peligro' : undefined} onClick={hacer}>
            {texto}
          </button>
        ))}
      </div>
    </div>
  )
}
