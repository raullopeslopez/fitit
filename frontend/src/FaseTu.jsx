import { useEffect, useRef, useState } from 'react'

import { getPhases, startPhase } from './api.js'
import { FASES, ORDEN_FASES, desdeCorto, hoyIso, sumarDias } from './fases.js'

// La fase en Tú (E4.5, #477), opción 19C del canvas «Sistema de diseño Fitit»:
// la fila «Fase · Bajar · desde 1 dic» abre un menú anclado con las tres fases
// y «Cambiar el inicio…». Cambiar de fase: 2 toques (la fila y la fase), y
// empieza hoy. No toca el objetivo ni ningún día ya vivido: cada día guarda el
// suyo (backend, `app/phases.py`).
export default function FaseTu({ onCambio = () => {} }) {
  const [fases, setFases] = useState(undefined)
  const [menu, setMenu] = useState(false)
  const [fecha, setFecha] = useState(false)
  const caja = useRef(null)

  useEffect(() => {
    let vivo = true
    Promise.resolve()
      .then(() => getPhases())
      .then((f) => vivo && setFases(f ?? { current: null, previous: [] }))
      .catch(() => vivo && setFases({ current: null, previous: [] }))
    return () => {
      vivo = false
    }
  }, [])

  // Tocar fuera cierra el menú, como un menú de iOS.
  useEffect(() => {
    if (!menu) return undefined
    const fuera = (e) => caja.current && !caja.current.contains(e.target) && setMenu(false)
    document.addEventListener('pointerdown', fuera)
    return () => document.removeEventListener('pointerdown', fuera)
  }, [menu])

  const actual = fases?.current ?? null
  const anterior = fases?.previous?.[0] ?? null

  async function guardar(kind, startedOn) {
    try {
      const nuevas = await (startedOn ? startPhase(kind, startedOn) : startPhase(kind))
      if (nuevas) setFases(nuevas)
      onCambio()
    } catch {
      // Sin red, la fila sigue diciendo la fase que rige de verdad.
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

  const valor = actual ? `${FASES[actual.kind]} · ${desdeCorto(actual.started_on)}` : fases === undefined ? '' : 'Sin elegir'

  return (
    <section className="fase-tu" aria-labelledby="tu-fase">
      <h2 id="tu-fase" className="toma-cabecera">
        Tu fase
      </h2>
      <div className="rep-grupo fase-tu-grupo" ref={caja}>
        <button
          type="button"
          className="puerta rep-fila"
          aria-haspopup="menu"
          aria-expanded={menu}
          onClick={() => setMenu((m) => !m)}
        >
          <span className="rep-cifra-nombre">Fase</span>
          <span className="fase-tu-valor">{valor}</span>
          <span className="puerta-chevron" aria-hidden="true">
            ›
          </span>
        </button>
        {fecha && actual && (
          <label className="rep-fila fase-tu-fecha">
            <span className="rep-cifra-nombre">Desde</span>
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
    </section>
  )
}
