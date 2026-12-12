import { useEffect, useState } from 'react'

import { listDays } from './api.js'
import { MUSCLE_GROUPS, muscleFill } from './muscles.js'
import { storage } from './platform/storage.js'
import { setsPerMuscle } from './stats.js'
import { bandState } from './volume.js'

// Semana → «Entreno · series que faltan»: los diez músculos, cada uno con lo
// que le falta a su mínimo semanal (o ✓), y la celda más llena cuanto más
// cerca. El mismo dibujo que Historial y Progreso.
export function weekCells(days) {
  const summary = setsPerMuscle(days, { period: 'week', index: 0 })
  const byGroup = Object.fromEntries(summary.rows.map((r) => [r.group, r]))
  return MUSCLE_GROUPS.map((group) => {
    const row = byGroup[group]
    const { direct, band } = bandState(group, row?.sets ?? 0, row?.indirect ?? 0)
    const goal = band?.mev ?? 0
    const left = Math.max(0, Math.ceil(goal - direct))
    const pct = goal > 0 ? Math.max(12, Math.round(Math.min(1, direct / goal) * 100)) : 100
    return { group, left, pct }
  })
}

// Las celdas se llenan una vez al día, la primera vez que abres Semana; al
// volver ya están llenas y no se mueven (lienzo «Movimiento»).
const LLENADO = 'fitit_semana_llenada'
function primeraVezHoy() {
  const hoy = new Date().toDateString()
  try {
    if (storage.getItem(LLENADO) === hoy) return false
    storage.setItem(LLENADO, hoy)
  } catch {
    return false
  }
  return true
}

export function SemanaEntreno() {
  const [cells, setCells] = useState(null)
  const [llenando] = useState(primeraVezHoy)

  useEffect(() => {
    let vivo = true
    // Sin backend que conteste (o sin `listDays` en un doble de prueba), la
    // banda se queda sin músculos, no tumba la pantalla.
    Promise.resolve()
      .then(() => listDays())
      .then((days) => vivo && setCells(weekCells(days ?? [])))
      .catch(() => vivo && setCells(null))
    return () => {
      vivo = false
    }
  }, [])

  if (!cells) return null
  return (
    <section className="semana-bloque" aria-label="Entreno" data-seccion>
      <div className="semana-bloque-head">
        <h2>Entreno</h2>
        <span>series que faltan</span>
      </div>
      <ul className={`semana-musculos${llenando ? ' is-llenando' : ''}`}>
        {cells.map((c, i) => (
          <li key={c.group}>
            <span
              className={`semana-celda${c.pct >= 55 ? ' is-llena' : ''}`}
              style={{ '--chip-fill': muscleFill(c.group), '--pct': `${c.pct}%`, '--i': i }}
              aria-label={c.left > 0 ? `${c.group}: faltan ${c.left}` : `${c.group}: hecho`}
            >
              {c.left > 0 ? `−${c.left}` : '✓'}
            </span>
            <span className="semana-musculo">{c.group}</span>
          </li>
        ))}
      </ul>
    </section>
  )
}
