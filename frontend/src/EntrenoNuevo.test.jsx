import { act, fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import * as api from './api.js'
import Days from './Days.jsx'
import { PorMusculo, Records, SeguirEntreno } from './EntrenoNuevo.jsx'
import { latestRecords } from './stats.js'

// E4.4 (#476): la pestaña Entreno con el diseño nuevo. Piezas elegidas en el
// canvas «Sistema de diseño Fitit»: 14C (fila de entreno), 15B (Seguir /
// Empezar) y 16C (una lista por músculo y los récords).
vi.mock('./api.js')

const HOY = '2026-12-12' // sábado

let nextId = 1
function set(exercise_name, muscle_group, weight, reps) {
  return {
    id: nextId++,
    exercise_name,
    muscle_group,
    kind: 'strength',
    weight,
    reps,
    set_index: nextId,
    secondary_groups: [],
    created_at: null,
  }
}
const sets = (n, ...args) => Array.from({ length: n }, () => set(...args))

function dia(id, date, workouts) {
  return { id, date, workouts }
}

const PUSH = { id: 40, name: 'Push', sets: [...sets(3, 'Press banca', 'Pecho', 60, 8), ...sets(2, 'Fondos', 'Tríceps', 0, 10)] }
const DIAS = [
  dia(1, '2026-12-10', [PUSH]),
  dia(2, '2026-12-08', [{ id: 41, name: null, sets: [...sets(2, 'Remo', 'Espalda', 50, 10), set('Curl', 'Bíceps', 12, 12)] }]),
]

beforeEach(() => {
  vi.resetAllMocks()
  localStorage.clear()
})

describe('Seguir / Empezar (15B)', () => {
  it('sin entreno hoy: «Empezar» y debajo el último, sin decir lo que falta', async () => {
    const onTrain = vi.fn().mockResolvedValue()
    render(<SeguirEntreno days={DIAS} hoy={HOY} onTrain={onTrain} />)

    expect(screen.getByText('El último: Push · jue 10', { normalizer: (t) => t.replace(/\s+/g, ' ').trim() })).toBeInTheDocument()
    expect(screen.queryByText(/te falta/i)).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Empezar' }))
    expect(onTrain).toHaveBeenCalledTimes(1)
  })

  it('con el entreno de hoy empezado: «Seguir», con lo que lleva, en un toque', async () => {
    const onTrain = vi.fn().mockResolvedValue()
    const hoy = [dia(9, HOY, [{ ...PUSH, id: 50 }]), ...DIAS]
    render(<SeguirEntreno days={hoy} hoy={HOY} onTrain={onTrain} />)

    expect(screen.getByText('Push · 2 ejercicios · 5 series', { normalizer: (t) => t.replace(/\s+/g, ' ').trim() })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Seguir' }))
    expect(onTrain).toHaveBeenCalledTimes(1)
  })

  it('sin ningún entreno todavía: sólo «Empezar»', () => {
    render(<SeguirEntreno days={[]} hoy={HOY} onTrain={vi.fn()} />)
    expect(screen.getByRole('button', { name: 'Empezar' })).toBeInTheDocument()
    expect(screen.queryByText(/El último/)).not.toBeInTheDocument()
  })

  it('si no se puede abrir, lo dice', async () => {
    render(<SeguirEntreno days={DIAS} hoy={HOY} onTrain={vi.fn().mockRejectedValue(new Error('x'))} />)
    await userEvent.click(screen.getByRole('button', { name: 'Empezar' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('No se pudo empezar el entreno.')
  })
})

describe('Por músculo (16C)', () => {
  it('una fila por músculo, lo más olvidado arriba: cuánto falta y hace cuánto', () => {
    render(<PorMusculo days={DIAS} hoy={HOY} onAbrir={vi.fn()} onVerTodos={vi.fn()} />)
    const filas = within(screen.getByRole('list', { name: 'Por músculo' })).getAllByRole('button')
    const nombres = filas.map((b) => b.querySelector('.fila-nombre')?.textContent)

    // Los nunca entrenados primero; luego Espalda y Bíceps (hace 4 días), y
    // Pecho y Tríceps (hace 2) al final.
    expect(nombres.slice(0, 5)).toHaveLength(5)
    expect(nombres).not.toContain('Pecho')
    expect(screen.getByRole('button', { name: 'Ver los 10' })).toBeInTheDocument()
  })

  it('la segunda línea dice lo que falta y hace cuánto', () => {
    const solo = [dia(2, '2026-12-08', [{ id: 41, name: null, sets: sets(2, 'Remo', 'Espalda', 50, 10) }])]
    // Con todo lo demás sin tocar nunca, Espalda queda la última: se ve con «Ver los 10».
    render(<PorMusculo days={solo} hoy={HOY} onAbrir={vi.fn()} onVerTodos={vi.fn()} todos />)
    const espalda = screen.getByRole('button', { name: /^Espalda/ })
    expect(espalda).toHaveTextContent(/faltan \d+(,\d)? · hace 4 días/)
  })

  it('un músculo sin mínimo y sin series no dice «hecho»: dice sus series', () => {
    render(<PorMusculo days={[]} hoy={HOY} onAbrir={vi.fn()} onVerTodos={vi.fn()} todos />)
    for (const b of within(screen.getByRole('list', { name: 'Por músculo' })).getAllByRole('button')) {
      expect(b).not.toHaveTextContent(/hecho/)
    }
    expect(screen.getByRole('button', { name: /^Glúteo/ })).toHaveTextContent('0 series')
  })

  it('tocar un músculo lo abre; «Ver los 10», la lista entera', async () => {
    const onAbrir = vi.fn()
    const onVerTodos = vi.fn()
    render(<PorMusculo days={DIAS} hoy={HOY} onAbrir={onAbrir} onVerTodos={onVerTodos} />)
    const primera = within(screen.getByRole('list', { name: 'Por músculo' })).getAllByRole('button')[0]
    await userEvent.click(primera)
    expect(onAbrir).toHaveBeenCalledWith(expect.any(String))
    await userEvent.click(screen.getByRole('button', { name: 'Ver los 10' }))
    expect(onVerTodos).toHaveBeenCalled()
  })
})

describe('Récords (16C)', () => {
  const SUBIDA = [
    dia(1, '2026-08-01', [{ id: 1, name: null, sets: [set('Abdominales Polea', 'Core', 20, 15)] }]),
    dia(2, '2026-08-21', [{ id: 2, name: null, sets: [set('Abdominales Polea', 'Core', 40, 15)] }]),
    dia(3, '2026-08-02', [{ id: 3, name: null, sets: [set('Curl', 'Bíceps', 10, 12)] }]),
    dia(4, '2026-08-10', [{ id: 4, name: null, sets: [set('Curl', 'Bíceps', 12.5, 12)] }]),
    // Una sola sesión no es un récord: es la primera marca.
    dia(5, '2026-09-01', [{ id: 5, name: null, sets: [set('Sentadilla', 'Cuádriceps', 80, 5)] }]),
  ]

  it('latestRecords: el último récord de cada ejercicio, el más nuevo primero', () => {
    expect(latestRecords(SUBIDA)).toEqual([
      { name: 'Abdominales Polea', date: '2026-08-21', weight: 40, reps: 15 },
      { name: 'Curl', date: '2026-08-10', weight: 12.5, reps: 12 },
    ])
  })

  it('cada fila: el ejercicio y su marca con la fecha; tocarla abre el ejercicio', async () => {
    const onAbrir = vi.fn()
    render(<Records days={SUBIDA} onAbrir={onAbrir} onVerTodos={vi.fn()} />)
    const fila = screen.getByRole('button', { name: /^Abdominales Polea/ })
    expect(fila).toHaveTextContent('40 kg × 15 · 21 ago')
    expect(screen.getByRole('button', { name: /^Curl/ })).toHaveTextContent('12,5 kg × 12 · 10 ago')
    await userEvent.click(fila)
    expect(onAbrir).toHaveBeenCalledWith('Abdominales Polea')
  })

  it('«Todos los ejercicios» abre el ejercicio sin elegir ninguno', async () => {
    const onVerTodos = vi.fn()
    render(<Records days={SUBIDA} onAbrir={vi.fn()} onVerTodos={onVerTodos} />)
    await userEvent.click(screen.getByRole('button', { name: 'Todos los ejercicios' }))
    expect(onVerTodos).toHaveBeenCalled()
  })
})

describe('Todos tus entrenos (14C)', () => {
  beforeEach(() => {
    api.listDays.mockResolvedValue(DIAS)
    api.getFoodDay.mockResolvedValue({ totals: { kcal: 2000 } })
    api.createWorkout.mockResolvedValue({ id: 99, date: HOY, name: 'Push', sets: [] })
  })

  it('cada entreno: fecha a la izquierda, nombre, sus músculos y las series; sin pasos ni kcal', async () => {
    render(<Days onOpenWorkout={vi.fn()} titulo="Tus entrenos" anidada nuevo />)
    const push = await screen.findByRole('button', { name: /^Push, jue 10/ })
    expect(push).toHaveTextContent('JUE')
    expect(push).toHaveTextContent('10')
    expect(push).toHaveTextContent('Pecho')
    expect(push).toHaveTextContent('Tríceps')
    expect(push).toHaveTextContent('5 series')
    expect(screen.queryByText(/kcal/)).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^Repetir/ })).not.toBeInTheDocument()
  })

  it('tocar abre el entreno', async () => {
    const onOpen = vi.fn()
    render(<Days onOpenWorkout={onOpen} titulo="Tus entrenos" anidada nuevo />)
    await userEvent.click(await screen.findByRole('button', { name: /^Push, jue 10/ }))
    expect(onOpen).toHaveBeenCalledWith(40, expect.objectContaining({ id: 40, date: '2026-12-10' }))
  })

  it('mantener pulsado abre «Repetir» y «Borrar día»; Repetir lo empieza hoy', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    try {
      const onOpen = vi.fn()
      render(<Days onOpenWorkout={onOpen} titulo="Tus entrenos" anidada nuevo />)
      const push = await screen.findByRole('button', { name: /^Push, jue 10/ })
      fireEvent.pointerDown(push)
      act(() => vi.advanceTimersByTime(600))
      fireEvent.pointerUp(push)
      const hoja = await screen.findByRole('dialog', { name: 'Acciones del entreno' })
      expect(within(hoja).getByRole('button', { name: 'Borrar día' })).toBeInTheDocument()
      fireEvent.click(within(hoja).getByRole('button', { name: 'Repetir' }))
      await vi.waitFor(() => expect(api.createWorkout).toHaveBeenCalledWith(expect.objectContaining({ name: 'Push' })))
      await vi.waitFor(() => expect(onOpen).toHaveBeenCalledWith(99, expect.anything()))
    } finally {
      vi.useRealTimers()
    }
  })
})
