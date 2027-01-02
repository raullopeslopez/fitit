import { useEffect, useLayoutEffect, useRef, useState } from 'react'

import ConEstrella from './ConEstrella.jsx'
import { fold } from './format.js'
import { animar } from './muelles.js'
import { useAtras } from './useAtras.js'

// Elegir otra cosa dentro de la tarjeta que se está cambiando (#559): lo tuyo, tus
// favoritos y lo que más repites delante, y un buscador al pie. Nunca sale algo que
// no sea tuyo.
// Quien lo pone decide dónde; aquí no hay nada encima de nada.
const A_LA_VISTA = 4
const AL_BUSCAR = 20

/**
 * `opciones`: `[{ id, nombre, detalle, dato, favorito }]`, ya en orden, o `null`
 * mientras llegan. Buscar no lo cambia. `favorito` es opcional.
 * `onElegir(dato, el)`: `el` es el nombre tocado, por si tiene que ir a su sitio.
 * `aLaVista`: el título y «Cancelar» se ven; sin ello, el título sólo se oye.
 */
export default function ElegirEnSuSitio({ titulo, aLaVista = false, busca, vacio, sinNada, opciones, fallo, onReintentar, onElegir, onCerrar }) {
  const raiz = useRef(null)
  const caja = useRef(null)
  const [texto, setTexto] = useState('')
  // El alto de la lista al empezar a buscar: no cambia con cada letra.
  const [alto, setAlto] = useState(null)

  const buscado = fold(texto)
  const salen = (opciones ?? [])
    .filter((o) => !buscado || fold(o.nombre).includes(buscado))
    .slice(0, buscado ? AL_BUSCAR : A_LA_VISTA)

  useLayoutEffect(() => {
    const el = raiz.current
    // El botón que lo ha abierto ya no está: el foco viene aquí, no se pierde.
    const foco = document.activeElement
    if (!foco || foco === document.body || foco.closest('[hidden]')) el.focus({ preventScroll: true })
    animar(el, [{ opacity: 0 }, { opacity: 1 }], { ms: 260 })
  }, [])

  const alCerrar = useRef(onCerrar)
  alCerrar.current = onCerrar
  useAtras(true, () => alCerrar.current())
  useEffect(() => {
    const tecla = (e) => e.key === 'Escape' && alCerrar.current()
    document.addEventListener('keydown', tecla)
    return () => document.removeEventListener('keydown', tecla)
  }, [])

  return (
    <div ref={raiz} className="elegir" role="group" aria-label={titulo} tabIndex={-1}>
      {aLaVista && (
        <div className="elegir-arriba">
          <h3>{titulo}</h3>
          <button type="button" className="elegir-quitar" onClick={onCerrar}>
            Cancelar
          </button>
        </div>
      )}
      <div ref={caja} className="elegir-caja" style={buscado && alto ? { height: alto } : undefined}>
        {salen.length > 0 && (
          <ul className="elegir-lista">
            {salen.map((o) => (
              <li key={o.id}>
                <button type="button" onClick={(e) => onElegir(o.dato, e.currentTarget.firstElementChild)}>
                  <span className="elegir-nombre">
                    <ConEstrella texto={o.nombre} si={o.favorito} />
                  </span>
                  <span className="elegir-detalle">{o.detalle}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
        {fallo && (
          <p className="elegir-nota" role="alert">
            No se ha podido cargar.
            <button type="button" className="elegir-quitar" onClick={onReintentar}>
              Reintentar
            </button>
          </p>
        )}
        {!fallo && opciones == null && <p className="elegir-nota">Cargando…</p>}
        {opciones != null && salen.length === 0 && <p className="elegir-nota">{buscado ? vacio : sinNada}</p>}
      </div>
      <input
        type="search"
        className="elegir-busca"
        aria-label={busca}
        placeholder={busca}
        autoComplete="off"
        value={texto}
        onChange={(e) => {
          if (!buscado) setAlto(caja.current.offsetHeight)
          setTexto(e.target.value)
        }}
      />
    </div>
  )
}
