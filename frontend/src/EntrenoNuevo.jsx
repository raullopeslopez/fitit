import { useState } from 'react'

import { autoWorkoutName } from './daysHistory.js'
import { formatDayStamp } from './format.js'
import { MUSCLE_GROUPS, muscleColor } from './muscles.js'
import { latestRecords, muscleRhythm, setsPerMuscle } from './stats.js'
import { bandState } from './volume.js'

// La pestaña Entreno con el diseño nuevo (E4.4, #476). Piezas elegidas en el
// canvas «Sistema de diseño Fitit» el 2026-12-12 (DESIGN.md → «Entreno»):
// 15B, Seguir / Empezar con un botón ancho; 16C, una lista por músculo que
// junta cuánto (series) y cada cuánto (ritmo), y los récords; la fila de
// entreno (14C) vive en Days.jsx con `nuevo`.

const conComa = (n) => String(n).replace('.', ',')
const plural = (n, uno, varios) => `${n} ${n === 1 ? uno : varios}`
const nombreDe = (w) => w.name || autoWorkoutName(w.sets ?? []) || 'Entreno'
const MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic']
const diaMes = (iso) => {
  const [, m, d] = iso.split('-').map(Number)
  return `${d} ${MESES[m - 1]}`
}
const haceCuanto = (n) => (n === 0 ? 'hoy' : n === 1 ? 'ayer' : `hace ${n} días`)

// ── Seguir / Empezar (15B) ─────────────────────────────────────────────────
// Un botón ancho en mandarina —el único sitio del acento en la pantalla— y
// encima una línea de hechos. Con el entreno de hoy empezado dice «Seguir» y
// lo que lleva; sin él, «Empezar» y cuál fue el último. Nada de lo que falta
// (rediseño §2, «Hechos, sin juicio»): eso lo cuenta la lista por músculo.
// Empezar y seguir son la misma puerta (`onTrain` → entrenoDeHoy.js): 1 toque.
export function SeguirEntreno({ days, hoy, onTrain }) {
  const [abriendo, setAbriendo] = useState(false)
  const [error, setError] = useState('')
  const lista = days ?? []
  const deHoy = lista.find((d) => d.date === hoy)?.workouts?.[0] ?? null
  const ultimo = deHoy
    ? null
    : [...lista]
        .filter((d) => d.date < hoy && (d.workouts ?? []).length > 0)
        .sort((a, b) => (a.date < b.date ? 1 : -1))[0] ?? null

  async function entrar() {
    if (abriendo) return
    setError('')
    setAbriendo(true)
    try {
      await onTrain()
    } catch {
      setError('No se pudo empezar el entreno.')
    } finally {
      setAbriendo(false)
    }
  }

  let linea = null
  if (deHoy) {
    const sets = deHoy.sets ?? []
    const ejercicios = new Set(sets.map((s) => s.exercise_name)).size
    linea = sets.length
      ? `${nombreDe(deHoy)} · ${plural(ejercicios, 'ejercicio', 'ejercicios')} · ${plural(sets.length, 'serie', 'series')}`
      : `${nombreDe(deHoy)} · sin series todavía`
  } else if (ultimo) {
    const [dia] = formatDayStamp(ultimo.date)
    linea = `El último: ${nombreDe(ultimo.workouts[0])} · ${dia.toLowerCase()}`
  }

  return (
    <section className="seguir" aria-label="Entrenar hoy">
      {linea && <p className="seguir-linea">{linea}</p>}
      {error && (
        <p role="alert" className="alert">
          {error}
        </p>
      )}
      <button type="button" className="seguir-boton" onClick={entrar} disabled={abriendo}>
        {deHoy ? 'Seguir' : 'Empezar'}
        <svg
          aria-hidden="true"
          width="22"
          height="22"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2.2"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <path d="M5 12h14M13 6l6 6-6 6" />
        </svg>
      </button>
    </section>
  )
}

// ── Por músculo (16C) ──────────────────────────────────────────────────────
// Una fila por músculo con las dos preguntas que antes vivían en dos
// secciones: cuánto (lo que falta a su mínimo esta semana, la misma lectura que
// Series) y cada cuánto (hace cuánto, la de Ritmo). Ordenada como Ritmo: lo
// más olvidado arriba, y lo nunca entrenado antes que todo.
export function filasPorMusculo(days, hoy) {
  const semana = setsPerMuscle(days ?? [], { period: 'week', index: 0, endDate: hoy })
  const porGrupo = Object.fromEntries(semana.rows.map((r) => [r.group, r]))
  const ritmo = muscleRhythm(days ?? [], { weeks: 4, endDate: hoy }).rows
  const desde = Object.fromEntries(ritmo.map((r) => [r.group, r.since]))
  const nunca = MUSCLE_GROUPS.filter((g) => !(g in desde))
  return [...nunca, ...ritmo.map((r) => r.group)].map((group) => {
    const row = porGrupo[group]
    const b = bandState(group, row?.sets ?? 0, row?.indirect ?? 0)
    // Un músculo con mínimo 0 (Glúteo, Core) está «en zona» sin hacer nada:
    // ahí «hecho» mentiría, así que dice sus series.
    const cuanto =
      b.state === 'bajo'
        ? `faltan ${conComa(b.gap)}`
        : b.state === 'zona' && b.direct > 0
          ? 'hecho'
          : b.state === 'sobre'
            ? 'por encima del máximo'
            : plural(Math.round(row?.sets ?? 0), 'serie', 'series')
    return { group, cuanto, desde: group in desde ? haceCuanto(desde[group]) : null }
  })
}

export function PorMusculo({ days, hoy, onAbrir, onVerTodos, todos = false }) {
  const filas = filasPorMusculo(days, hoy)
  const vistas = todos ? filas : filas.slice(0, 5)
  return (
    <section aria-labelledby="por-musculo-cab">
      <h2 id="por-musculo-cab" className="toma-cabecera entreno-cabecera">
        Por músculo · esta semana
      </h2>
      <ul className="rep-grupo entreno-grupo" aria-label="Por músculo">
        {vistas.map((f) => (
          <li key={f.group}>
            <button type="button" className="puerta" onClick={() => onAbrir(f.group)}>
              <span className="puerta-icono entreno-musculo" aria-hidden="true">
                <span className="entreno-punto" style={{ '--m': muscleColor(f.group) }} />
              </span>
              <span className="puerta-texto">
                <span className="puerta-nombre fila-nombre">{f.group}</span>
                <span className="entreno-sub">
                  {f.cuanto}
                  {f.desde && ` · ${f.desde}`}
                </span>
              </span>
              <span className="puerta-chevron" aria-hidden="true">
                ›
              </span>
            </button>
          </li>
        ))}
        {!todos && (
          <li>
            <button type="button" className="puerta entreno-mas" onClick={onVerTodos}>
              Ver los {filas.length}
            </button>
          </li>
        )}
      </ul>
    </section>
  )
}

// ── Récords (16C) ──────────────────────────────────────────────────────────
// Los tres últimos récords, con la copa en oro (el oro es sólo de récords).
// Cada fila abre su ejercicio —evolución, marcas y su editor, que es donde se
// renombra, fusiona o borra (mapa, «Por decidir» 5)—; «Todos los ejercicios»
// abre el mismo detalle con el buscador.
export function Records({ days, onAbrir, onVerTodos }) {
  const recs = latestRecords(days ?? [])
  return (
    <section aria-labelledby="records-cab">
      <h2 id="records-cab" className="toma-cabecera entreno-cabecera">
        Récords
      </h2>
      <ul className="rep-grupo entreno-grupo">
        {recs.map((r) => (
          <li key={r.name}>
            <button type="button" className="puerta" onClick={() => onAbrir(r.name)}>
              <span className="puerta-icono entreno-copa" aria-hidden="true">
                <svg
                  width="21"
                  height="21"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.8"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                >
                  <path d="M8 4h8v5a4 4 0 0 1-8 0zM8 6H5a3 3 0 0 0 3 4M16 6h3a3 3 0 0 1-3 4M12 13v4M8.5 20h7M10 17h4" />
                </svg>
              </span>
              <span className="puerta-texto">
                <span className="puerta-nombre">{r.name}</span>
                <span className="entreno-sub entreno-cifra">
                  {`${conComa(r.weight)} kg × ${r.reps} · ${diaMes(r.date)}`}
                </span>
              </span>
            </button>
          </li>
        ))}
        <li>
          <button type="button" className="puerta entreno-mas" onClick={onVerTodos}>
            Todos los ejercicios
          </button>
        </li>
      </ul>
    </section>
  )
}
