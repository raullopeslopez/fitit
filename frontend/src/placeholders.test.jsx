import { act, render, screen } from '@testing-library/react'

import Entrenando from './Entrenando.jsx'
import Progress from './Progress.jsx'
import * as api from './api.js'
import { SHOW_AFTER_MS } from './Skeleton.jsx'

vi.mock('./api.js')
vi.mock('./platform/wakelock.js')

// A request that never answers: the whole of what these screens draw while they
// wait, with nothing arriving to overwrite it.
const never = () => new Promise(() => {})

const tick = async (ms) => {
  await act(async () => {
    vi.advanceTimersByTime(ms)
  })
}

describe('placeholders de carga', () => {
  beforeEach(() => {
    vi.resetAllMocks()
    localStorage.clear()
    api.listExercises.mockImplementation(never)
    api.usualExercises.mockImplementation(never)
  })

  describe('Entrenando', () => {
    beforeEach(() => vi.useFakeTimers())
    afterEach(() => vi.useRealTimers())

    it('la cabecera ya está, con la vuelta, y dice que carga si tarda', async () => {
      api.getWorkout.mockImplementation(never)
      render(<Entrenando workoutId={1} onExit={() => {}} />)
      expect(screen.queryByText('Cargando…')).not.toBeInTheDocument()
      expect(screen.getByRole('button', { name: 'Volver' })).toBeInTheDocument()
      await tick(SHOW_AFTER_MS + 20)
      expect(screen.getByText('Cargando…')).toBeInTheDocument()
    })
  })

  describe('Progreso', () => {
    beforeEach(() => vi.useFakeTimers())
    afterEach(() => vi.useRealTimers())

    it('reserva la tarjeta de Músculos en vez de dejar la pantalla en blanco', async () => {
      api.listDays.mockImplementation(never)
      const { container } = render(<Progress partes={['musculos']} />)
      await tick(SHOW_AFTER_MS + 20)

      // Músculos reserva su tarjeta mientras llega el log.
      expect(screen.getByText('Series por músculo')).toBeInTheDocument()
      // La forma de la tarjeta de verdad: la cifra con su medidor y una lista
      // corta debajo. Ningún número inventado: sólo bloques.
      expect(container.querySelector('.sum-tally')).toBeInTheDocument()
      expect(container.querySelector('.sum-tally-n')).not.toBeInTheDocument()
      expect(container.querySelectorAll('.sum-item')).toHaveLength(3)
    })
  })
})
