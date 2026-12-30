import { useRef, useState } from 'react'

import { minutosDe as minutosDelEntreno } from './daysHistory.js'
import { fechaLarga } from './entrenoModelo.js'
import Sheet from './ui/Sheet.jsx'
import { useAtras } from './useAtras.js'

// «Este entreno»: la fecha y la duración, las dos opcionales, repetirlo hoy
// si es de otro día, y borrarlo. Sin
// «Guardar»: cerrarla de cualquier forma guarda.
export default function HojaEntreno({ workout, hoy, onCerrar, onBorrar, onRepetir }) {
  const minutosDe = (w) => String(minutosDelEntreno(w) ?? '')
  const [fecha, setFecha] = useState(workout.date)
  const [minutos, setMinutos] = useState(minutosDe(workout))
  const campoFecha = useRef(null)

  function cerrar() {
    const campos = {}
    if (fecha && fecha !== workout.date) campos.date = fecha
    if (minutos !== minutosDe(workout)) {
      const n = parseInt(minutos, 10)
      campos.duration_seconds = n > 0 ? Math.min(n, 1440) * 60 : null
    }
    onCerrar(campos)
  }
  useAtras(true, cerrar)

  return (
    <Sheet open title="Este entreno" onClose={cerrar}>
      <button type="button" className="ent-hoja-hecho" onClick={cerrar}>
        Hecho
      </button>
      <div className="ent-grupo ent-campos">
        <label>
          <span>Fecha</span>
          <b>{fechaLarga(fecha, true)}</b>
          <input
            ref={campoFecha}
            type="date"
            aria-label="Fecha"
            max={hoy}
            value={fecha}
            onChange={(e) => e.target.value && setFecha(e.target.value)}
            onClick={() => {
              try {
                campoFecha.current.showPicker()
              } catch {
                // Sin selector propio, el campo se abre solo.
              }
            }}
          />
        </label>
        <label>
          <span>Duración</span>
          <input
            inputMode="numeric"
            aria-label="Duración en minutos"
            placeholder="Sin dato"
            value={minutos}
            onFocus={(e) => e.target.select()}
            onChange={(e) => setMinutos(e.target.value.replace(/\D/g, ''))}
            onKeyDown={(e) => e.key === 'Enter' && cerrar()}
          />
          <i>min</i>
        </label>
      </div>
      {onRepetir && (
        <button type="button" className="ent-hoja-repetir" onClick={onRepetir}>
          Repetir hoy
        </button>
      )}
      <button type="button" className="ent-hoja-borrar" onClick={onBorrar}>
        Borrar entreno
      </button>
    </Sheet>
  )
}
