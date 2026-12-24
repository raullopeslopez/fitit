import { useEffect, useRef, useState } from 'react'

import { getDayEnergy } from './api.js'
import { formatMacro } from './food.js'
import { ListRow, Sheet } from './ui'

const COBERTURA = { complete: 'Completa', partial: 'Parcial', none: 'Sin cobertura' }
const NOTAS = {
  steps_missing: 'Faltan datos de pasos.',
  session_without_duration: 'Falta la duración de algún entreno.',
  day_not_finished: 'La actividad refleja lo que se ha sincronizado.',
  weight_stale: 'La última pesada es demasiado antigua para estimar el reposo.',
  weight_missing: 'Falta una pesada para estimar el reposo.',
  height_missing: 'Falta la altura para estimar el reposo.',
  age_missing: 'Falta el año de nacimiento para estimar el reposo.',
  sex_missing: 'Falta el sexo que usa la fórmula de reposo.',
  no_entries: 'No hay comidas registradas.',
  intake_has_unknown_kcal: 'Hay alimentos registrados sin kcal.',
  preview_kcal_unknown: 'Faltan las kcal de la cena.',
  intraday_coverage_unknown: 'La cobertura hasta esta hora es desconocida.',
  day_incomplete: 'Faltan datos de actividad para estimar el gasto al cierre.',
  no_mean_or_basal: 'Faltan datos para estimar el gasto al cierre.',
  step_overlap_unknown: 'No se sabe si la cinta ya contó como pasos.',
  already_in_steps: 'Parte del entreno ya está incluida en los pasos.',
}

const corte = new Intl.DateTimeFormat('es-ES', {
  timeZone: 'Europe/Madrid',
  day: 'numeric',
  month: 'short',
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
})

function kcal(value) {
  return value == null ? '—' : `${formatMacro(value)} kcal`
}

function signed(value) {
  if (value === 0) return '0'
  return `${value < 0 ? '−' : '+'}${formatMacro(Math.abs(value))}`
}

function rango(value, balance = false) {
  if (value == null) return '—'
  const [low, high] = value
  const cifra = balance ? signed : formatMacro
  const texto = low === high ? cifra(low) : `${cifra(low)}${balance ? ' a ' : '–'}${cifra(high)}`
  return `${texto} kcal`
}

function Dato({ label, value }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  )
}

// La lectura de energía del día, o `null` si no la hay. Se pide con el día para
// que la fila ya esté al abrir «Tu día en cifras».
export function useEnergia(day) {
  const [leida, setLeida] = useState(null)

  useEffect(() => {
    if (!day) return undefined
    const request = new AbortController()
    // Leer aparte para que un servidor anterior al contrato siga mostrando el diario.
    async function read() {
      let energy = null
      try {
        energy = await getDayEnergy(day.date, { signal: request.signal })
      } catch {
        // Sin lectura no hay fila.
      }
      if (!request.signal.aborted) setLeida({ date: day.date, energy })
    }
    read()
    return () => request.abort()
  }, [day])

  // La de otro día no vale para éste.
  const energy = leida != null && leida.date === day?.date ? leida.energy : null
  return energy?.projection?.method === 'projection/1' ? energy : null
}

export function FilaEnergia({ energy, onClick }) {
  const { projection } = energy
  const closed = projection.day_status === 'closed'
  return (
    <div className="energia-dia">
      <ListRow
        label="Energía del día"
        hint={closed ? 'Gasto estimado al cierre' : 'Gasto proyectado'}
        value={rango(closed ? projection.accumulated_kcal : projection.projected_expenditure_kcal)}
        onClick={onClick}
      />
    </div>
  )
}

export function HojaEnergia({ day, energy, onClose }) {
  return (
    <Sheet open title="Energía del día" onClose={onClose}>
      <Lectura day={day} energy={energy} onClose={onClose} />
    </Sheet>
  )
}

function Lectura({ day, energy, onClose }) {
  const registered = energy.projection
  const [input, setInput] = useState('')
  const [preview, setPreview] = useState(null)
  const [error, setError] = useState(false)
  const [loading, setLoading] = useState(false)
  const request = useRef(null)
  useEffect(() => () => request.current?.abort(), [])

  async function simular(event) {
    event.preventDefault()
    const extra = Number(input)
    if (loading || input.trim() === '' || !Number.isFinite(extra) || extra < 0) return
    const controller = new AbortController()
    request.current = controller
    setLoading(true)
    setError(false)
    try {
      const { projection } = await getDayEnergy(day.date, { previewKcal: extra, signal: controller.signal }) ?? {}
      if (controller.signal.aborted) return
      if (projection?.method === 'projection/1' && projection.intake_kind === 'preview') {
        setPreview({ projection, extra })
      } else {
        setError(true)
      }
    } catch {
      if (!controller.signal.aborted) setError(true)
    } finally {
      if (!controller.signal.aborted) setLoading(false)
    }
  }

  const projection = preview?.projection ?? registered
  const { activity, window, accumulated_kcal: accumulated } = projection
  const closed = projection.day_status === 'closed'
  const remaining = registered.intake_kcal == null ? null : day.remaining_kcal
  const notes = new Set([
    ...projection.reasons,
    ...activity.assumptions,
  ].map((reason) => NOTAS[reason]).filter(Boolean))
  const activityNotes = activity.gaps.map((reason) => NOTAS[reason]).filter((note) => note && !notes.has(note))
  const accumulatedNotes = projection.accumulated_reasons
    .map((reason) => NOTAS[reason]).filter((note) => note && !notes.has(note) && !activityNotes.includes(note))

  return (
    <div className="energia-lectura">
      <div className="energia-estado">
        <strong>{closed ? 'Día cerrado' : 'Día abierto'}</strong>
        <span>Lectura del <time dateTime={window.as_of}>{corte.format(new Date(window.as_of))}</time> (Madrid)</span>
      </div>

      <dl>
        <Dato label="Objetivo fijo" value={kcal(day.target_kcal)} />
        <Dato label="Ingesta registrada" value={kcal(registered.intake_kcal)} />
        <Dato
          label={remaining < 0 ? 'Por encima del objetivo' : 'Margen hasta el objetivo'}
          value={kcal(remaining == null ? null : Math.abs(remaining))}
        />
      </dl>

      <section>
        <h3>Proyección del día completo</h3>
        {!closed && (
          <form onSubmit={simular}>
            <label htmlFor="energia-cena">Kcal de la cena</label>
            <div className="energia-cena">
              <input
                id="energia-cena"
                type="number"
                min="0"
                step="any"
                inputMode="decimal"
                required
                value={input}
                onChange={(event) => setInput(event.target.value)}
              />
              <button type="submit" className="secondary" disabled={loading}>
                {loading ? 'Calculando…' : 'Probar una cena'}
              </button>
            </div>
          </form>
        )}
        {error && <p role="alert">No se ha podido calcular la cena.</p>}
        <div aria-live="polite">
          <dl>
            {preview && (
              <>
                <Dato label="Cena simulada" value={`${preview.extra.toLocaleString('es-ES', { maximumFractionDigits: 20 })} kcal`} />
                <Dato label="Ingesta con la cena" value={kcal(projection.intake_kcal)} />
              </>
            )}
            <Dato label="Gasto proyectado" value={rango(projection.projected_expenditure_kcal)} />
            <Dato label="Balance proyectado (ingesta − gasto)" value={rango(projection.projected_balance_kcal, true)} />
          </dl>
          {projection.projected_expenditure_kcal != null && (closed ? (
            <p>Estimación con solo la ingesta y la actividad que constan para ese día.</p>
          ) : (
            <p>
              {preview ? 'Si comes solo lo registrado y esta cena' : 'Si solo comes lo registrado'} y toda la
              actividad del día es la que consta. El rango refleja una estimación.
            </p>
          ))}
        </div>
        {energy.intake_completeness === 'unknown' && <p>Podrían faltar comidas por registrar.</p>}
        {[...notes].map((note) => <p key={note}>{note}</p>)}
        {preview && (
          <button type="button" className="secondary energia-volver" disabled={loading} onClick={() => {
            setPreview(null)
            setError(false)
          }}>
            Volver a lo registrado
          </button>
        )}
      </section>

      <section>
        <h3>Actividad</h3>
        <dl>
          <Dato label="Cobertura de actividad" value={COBERTURA[activity.coverage]} />
          <Dato label="Pasos registrados" value={formatMacro(activity.steps)} />
          <Dato label="Entrenos registrados" value={formatMacro(activity.sessions)} />
          <Dato label="Gasto neto de actividad" value={rango(activity.net_kcal)} />
        </dl>
        {activityNotes.map((note) => <p key={note}>{note}</p>)}
      </section>

      <section>
        <h3>Otros componentes estimados</h3>
        <dl>
          <Dato label="Reposo del día completo" value={kcal(projection.basal.rest_full_day_kcal)} />
          <Dato label="Digestión del escenario" value={rango(projection.tef_kcal)} />
        </dl>
      </section>

      <section>
        <h3>{closed ? 'Al cierre' : 'Hasta el corte'}</h3>
        <dl>
          <Dato label={closed ? 'Gasto estimado al cierre' : 'Gasto acumulado'} value={rango(accumulated)} />
          {closed && <Dato label="Balance al cierre (ingesta − gasto)" value={rango(energy.balance_kcal, true)} />}
        </dl>
        {accumulatedNotes.map((note) => <p key={note}>{note}</p>)}
      </section>

      <button type="button" className="secondary" onClick={onClose}>Cerrar</button>
    </div>
  )
}
