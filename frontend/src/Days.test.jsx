import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import Days from './Days.jsx'
import * as api from './api.js'

vi.mock('./api.js')

function benchSet(overrides = {}) {
  return {
    id: 10,
    exercise_id: 2,
    exercise_name: 'Bench Press',
    set_index: 0,
    reps: 8,
    weight: 60,
    unit: 'kg',
    ...overrides,
  }
}

// Repetir y borrar el día salen al mantener pulsada la fila del entreno (14C).
// Real timers, because the press is timed on one.
async function longPressDay(container) {
  const block = container.querySelector('.entreno-fila')
  fireEvent.pointerDown(block)
  await new Promise((resolve) => setTimeout(resolve, 700))
  fireEvent.pointerUp(block)
}

describe('Days', () => {
  beforeEach(() => {
    localStorage.clear()
    vi.resetAllMocks()
    api.listDays.mockResolvedValue([])
    api.listExercises.mockResolvedValue([])
  })

  // 14C: una fila por entreno, con la fecha en columna a la izquierda y sus
  // series a la derecha.
  it('lists days with their workouts', async () => {
    api.listDays.mockResolvedValue([
      {
        id: 2,
        date: '2026-07-16',
        workouts: [{ id: 5, name: 'Push', sets: [benchSet(), benchSet({ id: 11 })] }],
      },
      { id: 1, date: '2026-07-15', workouts: [{ id: 4, name: 'Legs', sets: [] }] },
    ])
    render(<Days onOpenWorkout={() => {}} />)

    const push = await screen.findByRole('button', { name: /^Push, jue 16/ })
    expect(push).toHaveTextContent('JUE')
    expect(push).toHaveTextContent('16')
    expect(push).toHaveTextContent('2 series')
    expect(screen.getByRole('button', { name: /^Legs, mié 15/ })).toBeInTheDocument()
  })

  // Cada semana es un grupo con su cabecera y sus series a la derecha.
  it('groups the list by week, with each week’s totals', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date('2026-08-08T12:00:00'))
    try {
      api.listDays.mockResolvedValue([
        { id: 3, date: '2026-08-08', workouts: [{ id: 7, name: 'Pull', sets: [benchSet()] }] },
        {
          id: 2,
          date: '2026-08-06',
          workouts: [{ id: 6, name: 'Push', sets: [benchSet(), benchSet({ id: 11 })] }],
        },
        // Monday starts the week, so 2 Aug (a Sunday) belongs to the one before.
        { id: 1, date: '2026-08-02', workouts: [{ id: 5, name: 'Pierna', sets: [benchSet()] }] },
      ])
      const { container } = render(<Days onOpenWorkout={() => {}} />)

      await screen.findByText('ESTA SEMANA')
      const heads = [...container.querySelectorAll('.entreno-cabecera')].map((h) => h.textContent)
      expect(heads).toEqual(['ESTA SEMANA3 series', 'SEMANA ANTERIOR1 series'])
    } finally {
      vi.useRealTimers()
    }
  })

  // Días is the log: the days you trained, in order. Sets per muscle is a reading, not a thing you touch
  // mid-session, and it has a screen of its own — DESIGN.md, "Días carries only
  // what you touch mid-session". Opening the app on nine rows of analysis put
  // the day list, which is what this tab is for, below the fold.
  it('opens on the day list, with no volume block over it', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date('2026-08-08T12:00:00'))
    try {
      api.listDays.mockResolvedValue([
        {
          id: 3,
          date: '2026-08-08',
          workouts: [
            {
              id: 7,
              name: 'Pull',
              sets: [
                benchSet({ id: 20, muscle_group: 'Espalda', secondary_groups: ['Bíceps'] }),
                benchSet({ id: 21, muscle_group: 'Espalda', secondary_groups: ['Bíceps'] }),
              ],
            },
          ],
        },
      ])
      const { container } = render(<Days onOpenWorkout={() => {}} />)

      await screen.findByText('ESTA SEMANA')
      expect(container.querySelector('.sum-rows')).toBeNull()
      expect(container.querySelector('.sum-ref-week')).toBeNull()
      // Nothing of the block's copy is left behind either.
      expect(screen.queryByText('La zona es la de cada músculo, no la misma para todos.')).toBeNull()
      // The week's rule is immediately followed by the day it heads.
      const head = container.querySelector('.entreno-cabecera')
      const firstDay = container.querySelector('.entreno-fila')
      expect(head.compareDocumentPosition(firstDay) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    } finally {
      vi.useRealTimers()
    }
  })

  // A week with nothing logged in it used to explain itself here — "La semana
  // aún no tiene series", plus what last week closed with. That sentence belongs
  // to the volume block, and the block is on Progreso now: an empty week on
  // Días is a rule with no days under it, which is what an empty week is.
  it('says nothing about volume on a week with nothing logged', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date('2026-08-10T09:00:00')) // a Monday
    try {
      api.listDays.mockResolvedValue([
        {
          id: 2,
          date: '2026-08-06',
          workouts: [
            {
              id: 6,
              name: 'Pierna',
              sets: [benchSet({ id: 30, muscle_group: 'Cuádriceps', secondary_groups: [] })],
            },
          ],
        },
      ])
      const { container } = render(<Days onOpenWorkout={() => {}} />)

      await screen.findByText('SEMANA ANTERIOR')
      expect(screen.queryByText('La semana aún no tiene series.')).toBeNull()
      expect(container.querySelector('.sum-rows')).toBeNull()
    } finally {
      vi.useRealTimers()
    }
  })

  // The bug the redesign inherited: `weeksOf` built its rules out of the days
  // that exist, so a week with nothing logged in it had no rule at all and the
  // list opened on SEMANA ANTERIOR. A week is a calendar week, not a log entry
  // — and the Monday with nothing in it is the one that most needs answering.
  it('keeps ESTA SEMANA when nothing has been logged in it', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date('2026-08-10T09:00:00')) // a Monday
    try {
      api.listDays.mockResolvedValue([
        {
          id: 2,
          date: '2026-08-06',
          workouts: [
            {
              id: 6,
              name: 'Pierna',
              sets: [benchSet({ id: 30, muscle_group: 'Cuádriceps', secondary_groups: [] })],
            },
          ],
        },
      ])
      const { container } = render(<Days onOpenWorkout={() => {}} />)

      await screen.findByText('SEMANA ANTERIOR')
      const heads = [...container.querySelectorAll('.entreno-cabecera')]
      expect(heads.map((h) => h.firstChild.textContent)).toEqual(['ESTA SEMANA', 'SEMANA ANTERIOR'])
      // With nothing in it there is nothing to total, so the rule carries the
      // week's name and stops there.
      expect(heads[0].querySelector('.entreno-cabecera-cifra')).toBeNull()
    } finally {
      vi.useRealTimers()
    }
  })

  it('dates a week older than last one', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date('2026-08-08T12:00:00'))
    try {
      api.listDays.mockResolvedValue([
        { id: 1, date: '2026-07-22', workouts: [{ id: 5, name: 'Push', sets: [benchSet()] }] },
      ])
      render(<Days onOpenWorkout={() => {}} />)

      expect(await screen.findByText('SEMANA DEL 20 JUL')).toBeInTheDocument()
    } finally {
      vi.useRealTimers()
    }
  })

  // La sesión que sigue abierta dice «en curso» donde las demás dicen lo que
  // duraron: sólo una de las dos cosas es verdad a la vez.
  it('stamps the running session «en curso» instead of a length', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date('2026-08-08T12:00:00'))
    try {
      api.listDays.mockResolvedValue([
        {
          id: 2,
          date: '2026-08-08',
          workouts: [{ id: 6, name: 'Pull', duration_seconds: null, sets: [benchSet({ created_at: new Date().toISOString() })] }],
        },
      ])
      const { container } = render(<Days onOpenWorkout={() => {}} />)

      await screen.findByText('Pull')
      expect(container.querySelector('.entreno-fila-cifras').textContent).toBe('en curso1 serie')
      expect(screen.queryByText('HOY')).not.toBeInTheDocument()
    } finally {
      vi.useRealTimers()
    }
  })

  // The row already says how many series; how long they took is the other half
  // of "what was that session", and it costs no extra request — the day feed
  // carries it. Spec: backend tests/features/session_length.feature.
  //
  // They are two elements rather than one string because they are not equally
  // interesting: the count is the figure you scan a week of days for, the
  // duration is context. One mono blob gave them the same weight.
  it('says how long each session took, beside the series count', async () => {
    const hoursAgo = (h) => new Date(Date.now() - h * 3600_000).toISOString()
    api.listDays.mockResolvedValue([
      {
        id: 2,
        date: '2026-07-16',
        workouts: [
          {
            id: 5,
            name: 'Push',
            duration_seconds: 3900,
            sets: [
              benchSet({ created_at: hoursAgo(4) }),
              benchSet({ id: 11, created_at: hoursAgo(3) }),
            ],
          },
        ],
      },
    ])
    const { container } = render(<Days onOpenWorkout={() => {}} />)

    await screen.findByText('Push')
    // Total minutes with a prime, so a column of them keeps one width and stays
    // a number. `1h 05` lives on the session header, not here.
    const cifras = container.querySelector('.entreno-fila-cifras').children
    expect(cifras[0].textContent).toBe('65′')
    expect(cifras[1].textContent).toBe('2 series')
  })

  // A session with one set, or one typed in days later, has no length the
  // backend is willing to claim. The row then says what it always said.
  it('says only the series count when there is no length to report', async () => {
    api.listDays.mockResolvedValue([
      {
        id: 2,
        date: '2026-07-16',
        workouts: [{ id: 5, name: 'Push', duration_seconds: null, sets: [benchSet()] }],
      },
    ])
    const { container } = render(<Days onOpenWorkout={() => {}} />)

    await screen.findByText('Push')
    const cifras = container.querySelector('.entreno-fila-cifras').children
    expect(cifras[0].textContent).toBe('')
    expect(cifras[1].textContent).toBe('1 serie')
  })

  // Días already has the whole workout, sets included — hand it over so Entreno
  // can draw immediately instead of fetching what is already in memory.
  it('opens a workout when tapped, handing over the sets it already holds', async () => {
    const onOpen = vi.fn()
    const workout = { id: 4, name: 'Legs', sets: [benchSet()] }
    api.listDays.mockResolvedValue([{ id: 1, date: '2026-07-15', workouts: [workout] }])
    render(<Days onOpenWorkout={onOpen} />)

    await userEvent.click(await screen.findByRole('button', { name: /^Legs/ }))
    // Sets and all, plus the day's date, so Entreno can draw its header too.
    expect(onOpen).toHaveBeenCalledWith(4, { ...workout, date: '2026-07-15' })
  })

  // Una sesión sin nombre se llama por sus músculos, como en su cabecera.
  it('names an unnamed session after its muscles', async () => {
    const sq = { kind: 'strength', exercise_name: 'Sentadilla', muscle_group: 'Cuádriceps' }
    api.listDays.mockResolvedValue([
      {
        id: 2,
        date: '2026-07-14',
        workouts: [{ id: 5, name: null, sets: [{ id: 1, ...sq }, { id: 2, ...sq }] }],
      },
    ])
    render(<Days onOpenWorkout={() => {}} />)

    expect(await screen.findByText('Cuádriceps', { selector: '.puerta-nombre' })).toBeInTheDocument()
  })

  // Historial es para mirar: empezar el entreno vive en Hoy (?Entrenar?).
  // Aqu? no hay bot?n que lo empiece, y abrir la pantalla no crea nada.
  it('no empieza ning?n entreno: ni bot?n ni sesi?n creada al llegar', async () => {
    api.listDays.mockResolvedValue([
      { id: 2, date: '2026-07-14', workouts: [{ id: 5, name: 'Push', sets: [] }] },
    ])
    render(<Days onOpenWorkout={vi.fn()} />)

    expect(await screen.findByText('Push')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /entrenar|empezar|continuar/i })).toBeNull()
    expect(api.createWorkout).not.toHaveBeenCalled()
  })

  it('backfills a workout for a chosen date and opens it', async () => {
    const onOpen = vi.fn()
    api.createWorkout.mockResolvedValue({ id: 9, date: '2026-07-10', name: 'Morning', sets: [] })
    render(<Days onOpenWorkout={onOpen} />)

    // The backfill form is a sheet now, opened from a quiet link under the CTA:
    // a framed button beside the primary action read as half as important as
    // starting a session, and its form expanded upward over the list.
    await userEvent.click(screen.getByRole('button', { name: /anotar otra fecha/i }))
    await userEvent.clear(screen.getByLabelText('Fecha'))
    await userEvent.type(screen.getByLabelText('Fecha'), '2026-07-10')
    await userEvent.type(screen.getByLabelText(/^nombre/i), 'Morning')
    await userEvent.click(screen.getByRole('button', { name: /crear entreno/i }))

    expect(api.createWorkout).toHaveBeenCalledWith({ date: '2026-07-10', name: 'Morning' })
    expect(onOpen).toHaveBeenCalledWith(9, expect.objectContaining({ id: 9 }))
  })

  // The `⋯` charged every day 44px to hold one useful action and one
  // destructive one. The useful one moved onto the row; the destructive one is
  // irreversible and rare, so it goes behind a press and hold, still armed twice.
  it('deletes a day from a long press, after confirming', async () => {
    api.deleteDay.mockResolvedValue(null)
    api.listDays.mockResolvedValue([
      { id: 7, date: '2026-07-15', workouts: [{ id: 4, name: 'Legs', sets: [] }] },
    ])
    const { container } = render(<Days onOpenWorkout={() => {}} />)
    await screen.findByText('Legs')

    await longPressDay(container)
    await userEvent.click(await screen.findByRole('button', { name: /^borrar día$/i }))
    expect(api.deleteDay).not.toHaveBeenCalled()
    await userEvent.click(screen.getByRole('button', { name: /sí, borrar día/i }))

    await waitFor(() => expect(api.deleteDay).toHaveBeenCalledWith(7))
    expect(screen.queryByText('Legs')).not.toBeInTheDocument()
  })

  // Sus entrenos se van con él, y con ellos lo que el móvil guardaba de cada
  // uno: la copia que lo enseñaría como vivo al abrirlo desde un widget.
  it('forgets the workouts of a deleted day', async () => {
    localStorage.setItem('fitit_workout_cache', JSON.stringify({ id: 4, sets: [] }))
    api.deleteDay.mockResolvedValue(null)
    api.listDays.mockResolvedValue([
      { id: 7, date: '2026-07-15', workouts: [{ id: 4, name: 'Legs', sets: [] }] },
    ])
    const { container } = render(<Days onOpenWorkout={() => {}} />)
    await screen.findByText('Legs')

    await longPressDay(container)
    await userEvent.click(await screen.findByRole('button', { name: /^borrar día$/i }))
    await userEvent.click(screen.getByRole('button', { name: /sí, borrar día/i }))

    await waitFor(() => expect(screen.queryByText('Legs')).not.toBeInTheDocument())
    expect(localStorage.getItem('fitit_workout_cache')).toBeNull()
  })

  it('takes a day that is already gone as deleted', async () => {
    api.deleteDay.mockRejectedValue(Object.assign(new Error('gone'), { status: 404 }))
    api.listDays.mockResolvedValue([
      { id: 7, date: '2026-07-15', workouts: [{ id: 4, name: 'Legs', sets: [] }] },
    ])
    const { container } = render(<Days onOpenWorkout={() => {}} />)
    await screen.findByText('Legs')

    await longPressDay(container)
    await userEvent.click(await screen.findByRole('button', { name: /^borrar día$/i }))
    await userEvent.click(screen.getByRole('button', { name: /sí, borrar día/i }))

    await waitFor(() => expect(screen.queryByText('Legs')).not.toBeInTheDocument())
    expect(screen.queryByText(/no se pudo borrar ese día/i)).not.toBeInTheDocument()
  })

  // A tap is not a press: opening a session is the thing this row does forty
  // times a week, and it must survive the gesture that reaches the sheet.
  it('opens the session on a tap, not the delete sheet', async () => {
    const onOpen = vi.fn()
    api.listDays.mockResolvedValue([
      { id: 7, date: '2026-07-15', workouts: [{ id: 4, name: 'Legs', sets: [] }] },
    ])
    render(<Days onOpenWorkout={onOpen} />)

    await userEvent.click(await screen.findByRole('button', { name: /^Legs/ }))
    expect(onOpen).toHaveBeenCalled()
    expect(screen.queryByRole('button', { name: /^borrar día$/i })).not.toBeInTheDocument()
  })

  // Repetir el entreno que sigue abierto hoy sería empezar un segundo entreno
  // el mismo día: su hoja sólo ofrece borrar.
  it('keeps «Repetir» off the session already running', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date('2026-07-16T12:00:00'))
    try {
      api.listDays.mockResolvedValue([
        {
          id: 2,
          date: '2026-07-16',
          workouts: [{ id: 5, name: 'Push', sets: [benchSet({ created_at: new Date().toISOString() })] }],
        },
      ])
      const { container } = render(<Days onOpenWorkout={() => {}} />)

      await screen.findByText('Push')
      await longPressDay(container)
      const hoja = await screen.findByRole('dialog', { name: 'Acciones del entreno' })
      expect(within(hoja).queryByRole('button', { name: 'Repetir' })).not.toBeInTheDocument()
      expect(within(hoja).getByRole('button', { name: 'Borrar día' })).toBeInTheDocument()
    } finally {
      vi.useRealTimers()
    }
  })

  // The fastest session to log is one already written down — so it stops being
  // the thing hidden behind a menu and becomes a 44px glyph on the row itself.
  it('repeats a past session into today, exercises and all', async () => {
    const onOpen = vi.fn()
    api.listDays.mockResolvedValue([
      {
        id: 7,
        date: '2026-07-15',
        workouts: [
          {
            id: 4,
            name: 'Pull',
            sets: [
              benchSet({ id: 1, exercise_name: 'Dominadas' }),
              benchSet({ id: 2, exercise_name: 'Remo' }),
              benchSet({ id: 3, exercise_name: 'Dominadas' }),
            ],
          },
        ],
      },
    ])
    api.createWorkout.mockResolvedValue({ id: 12, date: '2026-07-24', name: 'Pull', sets: [] })
    const { container } = render(<Days onOpenWorkout={onOpen} />)
    await screen.findByText('Pull')

    await longPressDay(container)
    await userEvent.click(await screen.findByRole('button', { name: 'Repetir' }))

    await waitFor(() => expect(onOpen).toHaveBeenCalledWith(12, expect.objectContaining({ id: 12 })))
    expect(api.createWorkout).toHaveBeenCalledWith(
      expect.objectContaining({ name: 'Pull' }),
    )
    // Each exercise once, in the order it was worked, handed to Entreno.
    expect(JSON.parse(localStorage.getItem('fitit_repeat_template'))).toEqual({
      workoutId: 12,
      names: ['Dominadas', 'Remo'],
    })
  })

  // Bajo el nombre, hasta tres músculos con su punto de color, del más
  // trabajado al menos.
  it('names up to three muscles of the session, most worked first', async () => {
    const de = (n, grupo, desde) =>
      Array.from({ length: n }, (_, i) => benchSet({ id: desde + i, muscle_group: grupo }))
    api.listDays.mockResolvedValue([
      {
        id: 2,
        date: '2026-07-16',
        workouts: [
          {
            id: 5,
            name: 'Pull',
            sets: [...de(10, 'Espalda', 100), ...de(6, 'Bíceps', 200), ...de(4, 'Core', 300), ...de(1, 'Hombro', 400)],
          },
        ],
      },
    ])
    const { container } = render(<Days onOpenWorkout={() => {}} />)

    await screen.findByText('Pull')
    const musculos = [...container.querySelectorAll('.entreno-musculo-nombre')].map((m) => m.textContent)
    expect(musculos).toEqual(['Espalda', 'Bíceps', 'Core'])
    expect(api.listExercises).not.toHaveBeenCalled()
  })

  // El cardio y lo que no lleva grupo cuentan como series, pero no son
  // músculos.
  it('keeps cardio and untagged sets in the count, out of the muscles', async () => {
    api.listDays.mockResolvedValue([
      {
        id: 2,
        date: '2026-07-16',
        workouts: [
          {
            id: 5,
            name: 'Varios',
            sets: [
              benchSet({ muscle_group: 'Pecho' }),
              benchSet({ id: 11, muscle_group: null }),
              benchSet({ id: 12, kind: 'cardio', muscle_group: null, reps: null, weight: null }),
            ],
          },
        ],
      },
    ])
    const { container } = render(<Days onOpenWorkout={() => {}} />)

    await screen.findByText('Varios')
    expect([...container.querySelectorAll('.entreno-musculo-nombre')].map((m) => m.textContent)).toEqual(['Pecho'])
    expect(container.querySelector('.entreno-fila-cifras').lastChild.textContent).toBe('3 series')
  })

  it('leaves an empty session with no breakdown at all', async () => {
    api.listDays.mockResolvedValue([
      {
        id: 2,
        date: '2026-07-16',
        workouts: [{ id: 5, name: 'Vacío', sets: [] }],
      },
    ])
    const { container } = render(<Days onOpenWorkout={() => {}} />)

    await screen.findByText('Vacío')
    expect(container.querySelector('.entreno-musculos')).toBeNull()
  })

  // Con un año dentro, la lista entera eran cientos de filas del mismo peso. Lo
  // anterior a la semana pasada se pliega en una fila por semana, bajo el nombre
  // de su mes, y se abre en su sitio.
  it('folds older weeks into one row each, opened in place', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date('2026-10-12T12:00:00'))
    try {
      api.listDays.mockResolvedValue([
        { id: 3, date: '2026-10-06', workouts: [{ id: 7, name: 'Push', sets: [benchSet()] }] },
        {
          id: 1,
          date: '2026-09-16',
          workouts: [{ id: 5, name: 'Remo', sets: [benchSet({ muscle_group: 'Espalda' })] }],
        },
      ])
      const { container } = render(<Days onOpenWorkout={() => {}} />)

      await screen.findByText('Push')
      expect(screen.getByRole('heading', { name: /Septiembre/ })).toBeInTheDocument()
      // Una semana sin nada es una fila que lo dice, no un hueco.
      expect(screen.getByText('21–27 SEP').closest('.hist-week')).toHaveTextContent(
        'Sin entrenos',
      )
      expect(screen.queryByText('Remo')).not.toBeInTheDocument()

      const row = screen.getByRole('button', { name: /14–20 SEP/ })
      expect(row).toHaveAttribute('aria-expanded', 'false')
      // Siete casillas, de lunes a domingo; el miércoles fue de espalda.
      const ticks = [...row.querySelectorAll('.hist-tick')].map((t) => t.dataset.group ?? '')
      expect(ticks).toEqual(['', '', 'Espalda', '', '', '', ''])

      await userEvent.click(row)
      expect(row).toHaveAttribute('aria-expanded', 'true')
      expect(screen.getByText('Remo')).toBeInTheDocument()
    } finally {
      vi.useRealTimers()
    }
  })

  // Más atrás, un mes es una fila: cuántos entrenos y cuántas series. Abrirlo
  // enseña sus semanas, y una semana sus días.
  it('folds older months into one row each', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date('2026-10-12T12:00:00'))
    try {
      api.listDays.mockResolvedValue([
        { id: 3, date: '2026-10-06', workouts: [{ id: 7, name: 'Push', sets: [benchSet()] }] },
        { id: 1, date: '2026-07-15', workouts: [{ id: 5, name: 'Legs', sets: [benchSet()] }] },
      ])
      render(<Days onOpenWorkout={() => {}} />)

      await screen.findByText('Push')
      const julio = screen.getByRole('button', { name: /Julio/ })
      expect(julio).toHaveTextContent('1 entreno · 1 ser')
      expect(screen.queryByRole('button', { name: /13–19 JUL/ })).not.toBeInTheDocument()

      await userEvent.click(julio)
      await userEvent.click(screen.getByRole('button', { name: /13–19 JUL/ }))
      expect(screen.getByText('Legs')).toBeInTheDocument()
    } finally {
      vi.useRealTimers()
    }
  })

  // Racha and Exportar CSV are weekly glances that were charging rent on the
  // screen you touch forty times a session. They live in Progreso now.
  it('keeps the streak and the export off the logging path', async () => {
    api.listDays.mockResolvedValue([
      { id: 1, date: '2026-07-15', workouts: [{ id: 4, name: 'Legs', sets: [] }] },
    ])
    render(<Days onOpenWorkout={() => {}} />)
    await screen.findByText('Legs')

    expect(screen.queryByText(/racha/i)).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /exportar/i })).not.toBeInTheDocument()
  })

  it('shows an empty state when there are no days', async () => {
    render(<Days onOpenWorkout={() => {}} />)
    expect(await screen.findByText(/aún no hay días/i)).toBeInTheDocument()
  })
})
