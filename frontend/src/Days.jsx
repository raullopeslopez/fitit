import { useEffect, useRef, useState } from 'react'

import { createWorkout, deleteDay, listDays } from './api.js'
import { buildBootSummary } from './coldstart.js'
import { autoWorkoutName, buildHistory, CARDIO, muscleCounts } from './daysHistory.js'
import { formatDayStamp, sessionLength, sessionMinutes } from './format.js'
import { MUSCLE_GROUPS, muscleColor, UNGROUPED } from './muscles.js'
import { cacheBootSummary, forgetWorkout } from './offline.js'
import { setRepeatTemplate } from './prefs.js'
import { DaysSkeleton, useWaitFlag } from './Skeleton.jsx'
import { publishLastWorkout } from './widgetSummary.js'
import { foodDayIso } from './food.js'

// El día de entreno corta a las 04:00 locales, el mismo que el de comida: una
// sesión a la 01:30 es la del día que llevas despierto. Antes salía en UTC, y
// entre las 00:00 y las 02:00 en Madrid no se encontraba la sesión de hoy y la
// nueva se fechaba en ayer.
function todayISO() {
  return foodDayIso()
}

// How long a press has to last to mean "act on this day" rather than "open it".
// Long enough that a tap can't overshoot into it, short enough to be found by
// somebody who suspects it's there.
const LONG_PRESS_MS = 550

// The exercises a session worked, each once, in the order they were worked.
// That order is the plan: repeat the session and you start where you started.
function exerciseNames(workout) {
  return [...new Set(workout.sets.map((s) => s.exercise_name))]
}

const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`

// The muscle's colour at a strength that says how much of it there was: the
// biggest group in full, the smallest still clearly lit, none an empty outline.
function cellFill(group, sets, max) {
  return `color-mix(in srgb, ${muscleColor(group)} ${Math.round(35 + (65 * sets) / max)}%, var(--surface))`
}

// A folded month's line: sessions spelled out, series as the list's unit.
function monthTotals(item) {
  return `${plural(item.sessions, 'entreno', 'entrenos')} · ${item.sets} ser`
}

const ABBR = (group) => group.slice(0, 3).toUpperCase()

// What a day's tick is painted with: its main muscle's colour, cardio striped,
// untagged muted, a day off empty.
function tickStyle(part) {
  if (!part || part === CARDIO) return undefined
  return { background: part === UNGROUPED ? 'var(--muted)' : muscleColor(part) }
}

// «Todos tus entrenos», dentro de la pestaña Entreno: un h2 bajo su h1.
//
// La fila de entreno (E4.4, 14C): la fecha en columna a la izquierda, el
// nombre, sus músculos con su punto y, a la derecha, lo que duró y sus series.
// Cada semana es un grupo de iOS. Sin pasos ni kcal (van a Cuerpo y a Comida,
// mapa del rediseño) y sin ⟳: repetir, como borrar el día, sale al mantener
// pulsada la fila.
export default function Days({ onOpenWorkout }) {
  const [days, setDays] = useState(null)
  const [date, setDate] = useState(todayISO())
  const [name, setName] = useState('')
  const [creating, setCreating] = useState(false)
  const [backfill, setBackfill] = useState(false)
  // Which day has its sheet open, and whether its delete is armed. Deleting a
  // day is irreversible and rare, so it lives behind a press and hold rather
  // than paying 44px on every row for a control nobody touches in a month.
  const [menuFor, setMenuFor] = useState(null)
  const [menuEntreno, setMenuEntreno] = useState(null)
  const [confirmingDelete, setConfirmingDelete] = useState(false)
  const [error, setError] = useState('')
  // The folded rows opened in place: `w:` weeks, `m:` months, `y:` years.
  const [expanded, setExpanded] = useState(() => new Set())
  const toggle = (key) =>
    setExpanded((open) => {
      const next = new Set(open)
      if (next.has(key)) next.delete(key)
      else next.add(key)
      return next
    })

  // A press that became a hold must not also land as a tap on the row it was
  // held over: the sheet would open behind the session it just opened.
  const pressTimer = useRef(null)
  const heldRef = useRef(false)

  useEffect(() => {
    listDays()
      .then((loaded) => {
        setDays(loaded)
        // What the launch screen will have to show next time the backend is
        // asleep. Written here because this is the one place the whole log
        // passes through, and read on a launch where nothing has arrived yet.
        cacheBootSummary(buildBootSummary(loaded))
        // Y el widget de Android sin entreno: «Último: hace 2 días · Pierna».
        publishLastWorkout(loaded)
      })
      .catch(() => setError('No se pudieron cargar tus días.'))
  }, [])

  useEffect(() => () => clearTimeout(pressTimer.current), [])

  // `entreno` ({ day, w }): la fila que se mantuvo pulsada, para que la hoja ofrezca repetir ése.
  function startPress(dayId, entreno = null) {
    heldRef.current = false
    clearTimeout(pressTimer.current)
    pressTimer.current = setTimeout(() => {
      heldRef.current = true
      setConfirmingDelete(false)
      setMenuEntreno(entreno)
      setMenuFor(dayId)
    }, LONG_PRESS_MS)
  }

  function endPress() {
    clearTimeout(pressTimer.current)
  }

  function closeSheets() {
    setMenuFor(null)
    setConfirmingDelete(false)
    setBackfill(false)
  }

  // Historial es para mirar: empezar el entreno de hoy vive en Hoy
  // («Entrenar», entrenoDeHoy.js), la única puerta. The date+name form is only for backfilling a past session.
  async function handleCreate(event) {
    event.preventDefault()
    setError('')
    setCreating(true)
    try {
      const workout = await createWorkout({ date, name: name.trim() || null })
      setBackfill(false)
      onOpenWorkout(workout.id, workout)
    } catch {
      setError('No se pudo empezar el entreno.')
    } finally {
      setCreating(false)
    }
  }

  // The quickest session to log is one already written down: same name, same
  // exercises, standing and waiting in Entreno with their previous marks.
  async function handleRepeat(day, source = day.workouts[0]) {
    if (!source) return
    setError('')
    closeSheets()
    setCreating(true)
    try {
      const workout = await createWorkout({ date: todayISO(), name: source.name ?? null })
      setRepeatTemplate(workout.id, exerciseNames(source))
      onOpenWorkout(workout.id, workout)
    } catch {
      setError('No se pudo repetir ese entreno.')
    } finally {
      setCreating(false)
    }
  }

  async function handleDeleteDay(id) {
    setError('')
    closeSheets()
    try {
      await deleteDay(id)
    } catch (err) {
      // Already gone is what deleting asked for, not a failure to report.
      if (err?.status !== 404) {
        setError('No se pudo borrar ese día.')
        return
      }
    }
    // Its workouts went with it: nothing the phone kept of them is owed to
    // anyone, and in the APK the widget may still be pointing at one.
    const gone = days.find((d) => d.id === id)
    gone?.workouts.forEach((w) => forgetWorkout(w.id))
    setDays((list) => list.filter((d) => d.id !== id))
  }

  // El esqueleto de la lista, con su umbral: por debajo de un cuarto de
  // segundo no se dibuja nada, porque un bloque gris que parpadea se lee como
  // un fallo de pintado y no como una espera.
  const waiting = useWaitFlag(days === null)


  // The week you are in always has a rule, whether or not anything is written
  // under it: a Monday with nothing logged is the one morning the question
  // "what should today be" is live. Everything older than last week folds —
  // `daysHistory.js` says how far.
  const history = days ? buildHistory(days, todayISO()) : null

  // 14C: una fila por entreno, dentro del grupo de su semana.
  function renderFilaNueva(day, w) {
    const live = day.date === todayISO() && !sessionLength(w)
    const took = sessionMinutes(w)
    const counts = muscleCounts(w.sets)
    const named = MUSCLE_GROUPS.filter((g) => counts[g]).sort((a, b) => counts[b] - counts[a])
    const nombre = w.name || autoWorkoutName(w.sets) || 'Entreno'
    const [diaNum] = formatDayStamp(day.date)
    const [dow, num] = diaNum.split(' ')
    return (
      <li key={w.id}>
        <button
          type="button"
          className="puerta entreno-fila"
          aria-label={`${nombre}, ${dow.toLowerCase()} ${num}`}
          onPointerDown={() => startPress(day.id, { day, w })}
          onPointerUp={endPress}
          onPointerLeave={endPress}
          onPointerCancel={endPress}
          onContextMenu={(e) => e.preventDefault()}
          onClick={() => {
            if (heldRef.current) {
              heldRef.current = false
              return
            }
            onOpenWorkout(w.id, { ...w, date: day.date })
          }}
        >
          <span className="entreno-fecha" aria-hidden="true">
            <span className="entreno-fecha-dow">{dow}</span>
            <span className="entreno-fecha-num">{num}</span>
          </span>
          <span className="puerta-texto">
            <span className="puerta-nombre">{nombre}</span>
            {named.length > 0 && (
              <span className="entreno-sub entreno-musculos">
                {named.slice(0, 3).map((g) => (
                  <span key={g} className="entreno-musculo-nombre">
                    <span className="entreno-punto" style={{ '--m': muscleColor(g) }} aria-hidden="true" />
                    {g}
                  </span>
                ))}
              </span>
            )}
          </span>
          <span className="entreno-fila-cifras">
            <span>{live ? 'en curso' : took}</span>
            {w.sets.length > 0 && <span>{w.sets.length === 1 ? '1 serie' : `${w.sets.length} series`}</span>}
          </span>
        </button>
      </li>
    )
  }

  // The days of a week: a grouped list, one row per session.
  function renderDays(week) {
    return (
      <ul className="rep-grupo entreno-grupo">
        {week.days.flatMap((day) => day.workouts.map((w) => renderFilaNueva(day, w)))}
      </ul>
    )
  }

  // A finished week, per muscle: the ten cells with their names and series.
  function renderWeekMuscles(week) {
    if (week.sets === 0 || Object.keys(week.muscles).length === 0) return null
    const max = Math.max(...Object.values(week.muscles))
    return (
      <div className="week-muscles">
        {MUSCLE_GROUPS.map((g) => {
          const n = week.muscles[g] || 0
          return (
            <span className="wm" key={g}>
              <span className="wm-name">{ABBR(g)}</span>
              <span
                className={`wm-cell${n ? '' : ' is-empty'}`}
                style={n ? { background: cellFill(g, n, max) } : undefined}
              />
              <span className="wm-count">{n || ''}</span>
            </span>
          )
        })}
      </div>
    )
  }

  // An older week, folded to one row: its dates, a tick per day from Monday to
  // Sunday painted with that day's main muscle, its series. Tapping it opens the
  // week in place. A week with nothing in it says so and opens nothing.
  function renderWeekRow(week) {
    if (week.sessions === 0) {
      return (
        <div className="hist-week is-empty" key={week.key}>
          <span className="hist-range">{week.range}</span>
          <span className="hist-none">Sin entrenos</span>
        </div>
      )
    }
    const open = expanded.has(`w:${week.key}`)
    return (
      <div className={`hist-week-wrap${open ? ' is-open' : ''}`} key={week.key}>
        <button
          type="button"
          className="hist-week"
          aria-expanded={open}
          onClick={() => toggle(`w:${week.key}`)}
        >
          <span className="hist-range">{week.range}</span>
          <span className="hist-ticks" aria-hidden="true">
            {week.ticks.map((part, i) => (
              <span
                key={i}
                className={`hist-tick${part === CARDIO ? ' is-cardio' : ''}${part ? '' : ' is-off'}`}
                data-group={part ?? undefined}
                style={tickStyle(part)}
              />
            ))}
          </span>
          <span className="hist-sets">{week.sets}</span>
          <span className="hist-chevron" aria-hidden="true">›</span>
        </button>
        {open && (
          <div className="week hist-open">
            {renderWeekMuscles(week)}
            {renderDays(week)}
          </div>
        )}
      </div>
    )
  }

  // A month (or a year) further back, folded to one row: how many sessions and
  // series. A month opens into its weeks, a year into its months.
  function renderFoldRow(item, kind) {
    const open = expanded.has(`${kind}:${item.key}`)
    return (
      <div className={`hist-fold-wrap${open ? ' is-open' : ''}`} key={`${kind}:${item.key}`}>
        <button
          type="button"
          className="hist-fold"
          aria-expanded={open}
          onClick={() => toggle(`${kind}:${item.key}`)}
        >
          <span className="hist-fold-name">{item.label}</span>
          <span className="hist-totals">{monthTotals(item)}</span>
          <span className="hist-chevron" aria-hidden="true">›</span>
        </button>
        {open && (
          <div className="hist-fold-body">
            {kind === 'y'
              ? item.months.map((m) => renderFoldRow(m, 'm'))
              : item.weeks.map(renderWeekRow)}
          </div>
        )}
      </div>
    )
  }

  return (
    <section className="days">
      {/* Entrenar se empieza arriba, en «Empezar»; aquí sólo queda anotar un
          día pasado, con el «+» junto al titular. */}
      <header className="days-head">
        <h2 className="days-title">Todos tus entrenos</h2>
        <button
          type="button"
          className="days-add"
          aria-label="Anotar otra fecha"
          aria-expanded={backfill}
          onClick={() => setBackfill(true)}
        >
          +
        </button>
      </header>
      {error && (
        <p role="alert" className="alert">
          {error}
        </p>
      )}

      {days === null ? (
        // `Cargando…` decía que la app seguía viva y nada más: ni reservaba la
        // altura de la lista que venía ni decía en qué pantalla estabas, así
        // que la lista entera aparecía de golpe encima de una frase.
        waiting ? (
          <DaysSkeleton />
        ) : null
      ) : days.length === 0 ? (
        // Una cuenta nueva ve esta pantalla antes que ninguna otra, y la regla
        // de la semana es verdad tanto si hay algo debajo como si no: sin ella
        // la primera pantalla es una frase suelta sobre un fondo vacío. La
        // frase, en el mismo par que usa Progreso —qué pasa, en tinta, y en qué
        // se convierte esto, debajo y en muted— en lugar de una sola línea que
        // decía "abajo" sin decir para qué.
        <div className="week">
          <div className="week-head">
            <span className="week-label">ESTA SEMANA</span>
            <span className="week-totals"></span>
          </div>
          <div className="days-first">
            <p className="sum-empty">Aún no hay días registrados.</p>
            <p className="hint sum-handover">
              «Empezar», arriba, abre la primera sesión. Al cerrarla, aparece aquí con su fecha,
              sus músculos y sus series.
            </p>
          </div>
        </div>
      ) : (
        <>
          {history.detailed.map((week) => (
            <div className="week" key={week.key} data-seccion>
              {/* One rule per week, the one you are in included, naming it and
                  totalling it. A finished week also gets its muscles once,
                  under the rule — the panel that teaches what each cell in the
                  rows below stands for. The week in progress doesn't: it is
                  still filling, and mid-session it is not a reading you use. */}
              <h3 className="toma-cabecera entreno-cabecera">
                <span>{week.label}</span>
                {week.sets > 0 && <span className="entreno-cabecera-cifra">{week.sets} series</span>}
              </h3>
              {week.days.length > 0 && renderDays(week)}
            </div>
          ))}
          {history.months.filter((m) => m.open).map((month) => (
            <section className="hist-month" key={month.key} data-seccion>
              {/* The month's name rides the top of the screen while its weeks
                  scroll under it: deep in the list, "where am I" is a month. */}
              <div className="hist-month-head">
                <h2 className="hist-month-name">{month.label}</h2>
                <span className="hist-totals">{monthTotals(month)}</span>
              </div>
              {month.weeks.map(renderWeekRow)}
            </section>
          ))}
          {(history.months.some((m) => !m.open) || history.years.length > 0) && (
            <section className="hist-month" data-seccion>
              <div className="hist-month-head">
                <h2 className="week-label hist-before">ANTES</h2>
              </div>
              {history.months.filter((m) => !m.open).map((m) => renderFoldRow(m, 'm'))}
              {history.years.map((y) => renderFoldRow(y, 'y'))}
            </section>
          )}
        </>
      )}

      {backfill && (
        <div className="sheet-scrim" onClick={closeSheets}>
          <div
            className="sheet"
            role="dialog"
            aria-modal="true"
            aria-label="Anotar otra fecha"
            onClick={(e) => e.stopPropagation()}
          >
            <form className="backfill" onSubmit={handleCreate}>
              <div className="row">
                <div className="field">
                  <label htmlFor="workout-date">Fecha</label>
                  <input
                    id="workout-date"
                    type="date"
                    value={date}
                    onChange={(e) => setDate(e.target.value)}
                  />
                </div>
                <div className="field">
                  <label htmlFor="workout-name">Nombre (opcional)</label>
                  <input
                    id="workout-name"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="p. ej. Empuje"
                  />
                </div>
              </div>
              <button type="submit" className="primary btn-full" disabled={creating}>
                {creating ? 'Empezando…' : 'Crear entreno'}
              </button>
            </form>
          </div>
        </div>
      )}

      {menuFor != null && (
        <div className="sheet-scrim" onClick={closeSheets}>
          <div
            className="sheet"
            role="dialog"
            aria-modal="true"
            aria-label={menuEntreno ? 'Acciones del entreno' : 'Acciones del día'}
            onClick={(e) => e.stopPropagation()}
          >
            {menuEntreno && (menuEntreno.day.date !== todayISO() || sessionLength(menuEntreno.w)) && (
              <button
                type="button"
                className="sheet-item"
                disabled={creating}
                onClick={() => handleRepeat(menuEntreno.day, menuEntreno.w)}
              >
                Repetir
              </button>
            )}
            {/* Two taps to delete: the first only arms it. */}
            {confirmingDelete ? (
              <button
                type="button"
                className="sheet-item sheet-danger"
                onClick={() => handleDeleteDay(menuFor)}
              >
                Sí, borrar día
              </button>
            ) : (
              <button
                type="button"
                className="sheet-item sheet-danger"
                onClick={() => setConfirmingDelete(true)}
              >
                Borrar día
              </button>
            )}
            <button type="button" className="sheet-item" onClick={closeSheets}>
              Cancelar
            </button>
          </div>
        </div>
      )}
    </section>
  )
}
