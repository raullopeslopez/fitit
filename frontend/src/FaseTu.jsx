import { useEffect, useRef, useState } from 'react'

import { startPhase } from './api.js'
import { FASES, ORDEN_FASES, desdeLargo, hoyIso, sumarDias } from './fases.js'

// La línea de fase (#537): «Bajar · desde el 27 de julio» abre el menú anclado
// 19C (E4.5, #477), con las tres fases y «Cambiar el inicio…». Cambiar de fase:
// 2 toques (la línea y la fase), y empieza hoy. No toca el objetivo ni ningún
// día ya vivido: cada día guarda el suyo (backend, `app/phases.py`).
//
// Las fases las trae quien la pinta: `onCambio` le da las nuevas. Sin red se
// lee, y no se toca.
export default function FaseTu({ fases, sinRed = false, onCambio = () => {}, onFallo = () => {} }) {
  const [menu, setMenu] = useState(false)
  const [fecha, setFecha] = useState(false)
  const caja = useRef(null)

  // Tocar fuera (o Escape, el Atrás de Android) cierra el menú, como un menú de iOS.
  useEffect(() => {
    if (!menu) return undefined
    const fuera = (e) => caja.current && !caja.current.contains(e.target) && setMenu(false)
    const escape = (e) => e.key === 'Escape' && setMenu(false)
    document.addEventListener('pointerdown', fuera)
    document.addEventListener('keydown', escape)
    return () => {
      document.removeEventListener('pointerdown', fuera)
      document.removeEventListener('keydown', escape)
    }
  }, [menu])

  const actual = fases?.current ?? null
  const anterior = fases?.previous?.[0] ?? null

  async function guardar(kind, startedOn) {
    try {
      const nuevas = await (startedOn ? startPhase(kind, startedOn) : startPhase(kind))
      onCambio(nuevas)
    } catch {
      // La línea sigue diciendo la fase que rige de verdad.
      onFallo()
    }
  }

  function elegir(kind) {
    setMenu(false)
    if (actual?.kind === kind) return
    guardar(kind)
  }

  function moverInicio(e) {
    const valor = e.target.value
    setFecha(false)
    if (!valor || !actual || valor === actual.started_on) return
    guardar(actual.kind, valor)
  }

  const texto = actual
    ? `${FASES[actual.kind]} · ${actual.started_on === hoyIso() ? 'desde hoy' : desdeLargo(actual.started_on)}`
    : 'Elegir fase'

  // Aún no se sabe, o no se puede cambiar: texto, no botón. Ocupa lo mismo.
  if (!fases || sinRed) return <p className="fase-linea">{actual ? texto : ''}</p>

  return (
    <div className="fase-tu" ref={caja}>
      <button
        type="button"
        className="fase-linea"
        aria-haspopup="menu"
        aria-expanded={menu}
        onClick={() => setMenu((m) => !m)}
      >
        {texto}
        <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24">
          <path d="M6 9.5l6 6 6-6" />
        </svg>
      </button>
      {fecha && actual && (
        <label className="fase-tu-fecha">
          <span>Desde</span>
          <input
            type="date"
            aria-label="Inicio de la fase"
            defaultValue={actual.started_on}
            min={anterior ? sumarDias(anterior.started_on, 1) : undefined}
            max={hoyIso()}
            autoFocus
            onBlur={moverInicio}
          />
        </label>
      )}
      {menu && (
        <div className="fase-menu" role="menu" aria-label="Fase">
          {ORDEN_FASES.map((kind) => (
            <button
              key={kind}
              type="button"
              role="menuitemradio"
              aria-checked={actual?.kind === kind}
              className="fase-menu-item"
              onClick={() => elegir(kind)}
            >
              <span className="fase-menu-check" aria-hidden="true">
                {actual?.kind === kind ? '✓' : ''}
              </span>
              {FASES[kind]}
            </button>
          ))}
          {actual && (
            <>
              <span className="fase-menu-separador" role="separator" />
              <button
                type="button"
                role="menuitem"
                className="fase-menu-item"
                onClick={() => {
                  setMenu(false)
                  setFecha(true)
                }}
              >
                <span className="fase-menu-check" aria-hidden="true" />
                Cambiar el inicio…
              </button>
            </>
          )}
        </div>
      )}
    </div>
  )
}
