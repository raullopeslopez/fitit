import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { createPortal, flushSync } from 'react-dom'

import { fold } from './format.js'
import { animar } from './muelles.js'
import { useAtras } from './useAtras.js'

// Elegir otra cosa en vez de la que has tocado (#559): la línea crece hasta ser un
// panel con lo tuyo, lo que más repites delante, y un buscador al pie. Nunca sale
// algo que no sea tuyo.
const A_LA_VISTA = 4
const AL_BUSCAR = 20
const MS = 380

// El hueco del que sale, recortado dentro del panel.
function recorte(panel, desde) {
  const p = panel.getBoundingClientRect()
  const r = desde?.isConnected ? desde.getBoundingClientRect() : null
  if (!r || !p.height) return 'inset(40% 0 0 0 round 36px)'
  const entre = (n, max) => Math.min(Math.max(0, n), max)
  const arriba = entre(r.top - p.top, p.height - 44)
  const abajo = entre(p.bottom - r.bottom, p.height - arriba - 44)
  return `inset(${arriba}px ${entre(p.right - r.right, 40)}px ${abajo}px ${entre(r.left - p.left, 40)}px round 14px)`
}

/**
 * `opciones`: `[{ id, nombre, detalle, dato }]`, o `null` mientras llegan.
 * `onElegir(dato)` y `onQuitar` cambian al momento; el panel se recoge después.
 */
export default function ElegirEnSuSitio({ titulo, busca, vacio, sinNada, opciones, fallo, desde, onReintentar, onElegir, onQuitar = null, onCerrar }) {
  const capa = useRef(null)
  const panel = useRef(null)
  const velo = useRef(null)
  const saliendo = useRef(false)
  const [texto, setTexto] = useState('')

  const buscado = fold(texto)
  const salen = (opciones ?? [])
    .filter((o) => !buscado || fold(o.nombre).includes(buscado))
    .slice(0, buscado ? AL_BUSCAR : A_LA_VISTA)

  useLayoutEffect(() => {
    const el = panel.current
    el.focus({ preventScroll: true })
    animar(velo.current, [{ opacity: 0 }, { opacity: 1 }], { ms: 200 })
    animar(el, [{ clipPath: recorte(el, desde) }, { clipPath: 'inset(0 0 0 0 round 36px)' }], { ms: MS })
  }, [desde])

  // Modal de verdad, como ExerciseEditor: nada de lo de detrás se toca ni se tabula.
  useLayoutEffect(() => {
    const detras = [...document.body.children].filter((el) => el !== capa.current && !el.hasAttribute('inert'))
    for (const el of detras) el.setAttribute('inert', '')
    return () => {
      for (const el of detras) el.removeAttribute('inert')
    }
  }, [])

  function cerrar(hacer) {
    if (saliendo.current) return
    saliendo.current = true
    hacer?.()
    const el = panel.current
    animar(velo.current, [{ opacity: 1 }, { opacity: 0 }], { ms: 220, sale: true })
    const a = animar(el, [{ clipPath: 'inset(0 0 0 0 round 36px)', opacity: 1 }, { clipPath: recorte(el, desde), opacity: 0 }], { ms: 220, sale: true })
    const fin = () => {
      flushSync(onCerrar)
      // El foco, a donde estaba, si sigue ahí.
      if (desde?.isConnected) desde.focus?.({ preventScroll: true })
    }
    if (a) a.finished.then(fin, fin)
    else fin()
  }
  const alCerrar = useRef(cerrar)
  alCerrar.current = cerrar
  useAtras(true, () => alCerrar.current())
  useEffect(() => {
    const tecla = (e) => e.key === 'Escape' && alCerrar.current()
    document.addEventListener('keydown', tecla)
    return () => document.removeEventListener('keydown', tecla)
  }, [])

  return createPortal(
    <div ref={capa} className="elegir">
      <div ref={velo} className="elegir-velo" onClick={() => cerrar()} />
      <div ref={panel} className="elegir-panel" role="dialog" aria-modal="true" aria-label={titulo} tabIndex={-1}>
        <div className="elegir-arriba">
          <h2>{titulo}</h2>
          {onQuitar && (
            <button type="button" className="elegir-quitar" onClick={() => cerrar(onQuitar)}>
              Quitar
            </button>
          )}
        </div>
        {salen.length > 0 && (
          <ul className="elegir-lista">
            {salen.map((o) => (
              <li key={o.id}>
                <button type="button" onClick={() => cerrar(() => onElegir(o.dato))}>
                  <span className="elegir-nombre">{o.nombre}</span>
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
        <input
          type="search"
          className="elegir-busca"
          aria-label={busca}
          placeholder={busca}
          autoComplete="off"
          value={texto}
          onChange={(e) => setTexto(e.target.value)}
        />
      </div>
    </div>,
    document.body,
  )
}
