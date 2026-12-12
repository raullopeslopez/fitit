import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import App from './App.jsx'
import * as api from './api.js'
import { setToken } from './auth.js'
import { foodDayIso } from './food.js'
import { getDisenoNuevo, setDisenoNuevo } from './prefs.js'

// E4.1 (#473): el interruptor «Diseño nuevo» y las cuatro pestañas con las
// pantallas de hoy recolocadas (docs/rediseno.md §3 y §7, docs/rediseno-mapa.md).
vi.mock('./api.js')
const launch = vi.hoisted(() => ({ listener: null }))
vi.mock('./platform/session.js', async (original) => {
  const real = await original()
  return {
    ...real,
    session: {
      ...real.session,
      onLaunch: vi.fn((listener) => {
        launch.listener = listener
        return () => {}
      }),
    },
  }
})
vi.mock('./offline.js', async (original) => ({
  ...(await original()),
  startNativeQueue: vi.fn(),
  stopNativeQueue: vi.fn(),
}))

const DIA_VACIO = {
  date: '2026-07-15',
  entries: [],
  totals: { kcal: null, protein: null, fat: null, carbs: null, fiber: null },
  unknown: { kcal: 0, protein: 0, fat: 0, carbs: 0, fiber: 0 },
}

function nombresDeLaBarra() {
  const nav = screen.getByRole('navigation', { name: 'Navegación principal' })
  return within(nav)
    .getAllByRole('button')
    .map((b) => b.textContent.trim())
}

beforeEach(() => {
  localStorage.clear()
  vi.resetAllMocks()
  launch.listener = null
  delete document.documentElement.dataset.diseno
  api.recentlyTrained.mockResolvedValue([])
  api.listDays.mockResolvedValue([])
  api.listExercises.mockResolvedValue([])
  api.getFoodDay.mockResolvedValue(DIA_VACIO)
  api.frequentFoods.mockResolvedValue([])
  api.habitualFoods.mockResolvedValue([])
  api.getFoodWeek.mockResolvedValue([])
  api.weightTrend.mockResolvedValue({ kg: null, weigh_ins: 0, up_to: null })
  api.getTargetProfile.mockResolvedValue({})
  api.getTargetProposal.mockResolvedValue(null)
  api.getPlan.mockResolvedValue(null)
  api.listDishes.mockResolvedValue([])
  api.getReview.mockResolvedValue({ due: false })
  setToken('tok')
})

describe('el ajuste «Diseño nuevo»', () => {
  it('viene apagado: la barra de siempre', async () => {
    render(<App />)
    await screen.findByRole('navigation', { name: 'Navegación principal' })

    expect(getDisenoNuevo()).toBe(false)
    expect(nombresDeLaBarra()).toEqual(['Hoy', 'Semana', 'Historial', 'Progreso', 'Tú'])
    expect(document.documentElement).not.toHaveAttribute('data-diseno')
  })

  it('se enciende en Tú con un toque y la barra pasa a las cuatro pestañas', async () => {
    render(<App />)
    await userEvent.click(await screen.findByRole('button', { name: 'Tú' }))

    const grupo = await screen.findByRole('group', { name: 'Diseño nuevo' })
    expect(within(grupo).getByRole('button', { name: 'No' })).toHaveAttribute('aria-pressed', 'true')
    await userEvent.click(within(grupo).getByRole('button', { name: 'Sí' }))

    expect(nombresDeLaBarra()).toEqual(['Resumen', 'Entreno', 'Comida', 'Tú'])
    // Sigues donde estabas: en Tú, con el ajuste ya encendido.
    expect(screen.getByRole('button', { name: 'Tú' })).toHaveAttribute('aria-current', 'page')
    expect(within(screen.getByRole('group', { name: 'Diseño nuevo' })).getByRole('button', { name: 'Sí' })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
    expect(document.documentElement).toHaveAttribute('data-diseno', 'nuevo')
    expect(getDisenoNuevo()).toBe(true)
  })

  it('se guarda en el dispositivo: la próxima vez abre ya con el diseño nuevo', async () => {
    setDisenoNuevo(true)
    render(<App />)
    await screen.findByRole('navigation', { name: 'Navegación principal' })

    expect(nombresDeLaBarra()).toEqual(['Resumen', 'Entreno', 'Comida', 'Tú'])
    expect(document.documentElement).toHaveAttribute('data-diseno', 'nuevo')
  })

  it('apagarlo devuelve la app de siempre, en Tú', async () => {
    setDisenoNuevo(true)
    render(<App />)
    await userEvent.click(await screen.findByRole('button', { name: 'Tú' }))
    const grupo = await screen.findByRole('group', { name: 'Diseño nuevo' })
    await userEvent.click(within(grupo).getByRole('button', { name: 'No' }))

    expect(nombresDeLaBarra()).toEqual(['Hoy', 'Semana', 'Historial', 'Progreso', 'Tú'])
    expect(screen.getByRole('button', { name: 'Tú' })).toHaveAttribute('aria-current', 'page')
    expect(document.documentElement).not.toHaveAttribute('data-diseno')
    expect(getDisenoNuevo()).toBe(false)
  })
})

describe('con el diseño nuevo', () => {
  beforeEach(() => setDisenoNuevo(true))

  // La app abre en Comida (elegido el 2026-12-12, #474). «Entrenar» ya no
  // está en Comida: su sitio es la pestaña Entreno, a un toque de la barra.
  it('abre en Comida, sin «Entrenar»; entrenar está en la pestaña Entreno', async () => {
    api.createWorkout.mockResolvedValue({ id: 12, date: foodDayIso(), name: null, sets: [] })
    api.getWorkout.mockResolvedValue({ id: 12, date: foodDayIso(), name: null, sets: [] })
    render(<App />)

    expect(await screen.findByRole('button', { name: 'Comida' })).toHaveAttribute('aria-current', 'page')
    expect(await screen.findByRole('heading', { level: 1, name: 'Comida' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^Entrenar$/ })).not.toBeInTheDocument()

    // Desde la pestaña, empezar (o seguir) cuesta un toque (E4.4: «Empezar»).
    await userEvent.click(screen.getByRole('button', { name: 'Entreno' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Empezar' }))

    expect(await screen.findByLabelText('Ejercicio')).toBeInTheDocument()
    // Entreno ocupa la pantalla, como siempre: sin barra.
    expect(document.querySelector('.container')).toHaveClass('is-workout')
  })

  it('Resumen: una puerta por dominio', async () => {
    render(<App />)
    await userEvent.click(await screen.findByRole('button', { name: 'Resumen' }))

    expect(await screen.findByRole('heading', { level: 1, name: 'Resumen' })).toBeInTheDocument()
    const puertas = screen.getByRole('list', { name: 'Tus apartados' })
    expect(within(puertas).getAllByRole('button').map((b) => b.querySelector('.puerta-nombre').textContent)).toEqual([
      'Entreno',
      'Comida',
      'Cuerpo',
    ])

    await userEvent.click(within(puertas).getByRole('button', { name: /^Entreno/ }))
    expect(screen.getByRole('button', { name: 'Entreno' })).toHaveAttribute('aria-current', 'page')

    await userEvent.click(screen.getByRole('button', { name: 'Resumen' }))
    await userEvent.click(within(screen.getByRole('list', { name: 'Tus apartados' })).getByRole('button', { name: /^Comida/ }))
    expect(screen.getByRole('button', { name: 'Comida' })).toHaveAttribute('aria-current', 'page')
  })

  it('la puerta Cuerpo abre el peso, los pasos y los días cuidados, y vuelve', async () => {
    render(<App />)
    await userEvent.click(await screen.findByRole('button', { name: 'Resumen' }))
    await userEvent.click(within(screen.getByRole('list', { name: 'Tus apartados' })).getByRole('button', { name: /^Cuerpo/ }))

    expect(await screen.findByRole('heading', { level: 1, name: 'Cuerpo' })).toBeInTheDocument()
    expect(document.getElementById('prog-cuerpo')).toBeInTheDocument()
    expect(document.getElementById('prog-ejercicio')).not.toBeInTheDocument()
    // Sigue siendo Resumen: es su detalle.
    expect(screen.getByRole('button', { name: 'Resumen' })).toHaveAttribute('aria-current', 'page')

    await userEvent.click(screen.getByRole('button', { name: 'Volver a Resumen' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Resumen' })).toBeInTheDocument()
  })

  it('Entreno (E4.4): seguir o empezar, por músculo, récords y todos tus entrenos', async () => {
    const legs = (id, date, weight) => ({
      id,
      date,
      workouts: [
        {
          id: id * 10,
          date,
          name: 'Legs',
          sets: [{ id, exercise_name: 'Sentadilla', muscle_group: 'Cuádriceps', kind: 'strength', weight, reps: 5, set_index: 1, secondary_groups: [] }],
        },
      ],
    })
    api.listDays.mockResolvedValue([legs(2, '2026-07-15', 90), legs(1, '2026-07-08', 80)])
    api.getWorkout.mockResolvedValue({ id: 20, date: '2026-07-15', name: 'Legs', sets: [] })
    render(<App />)
    await userEvent.click(await screen.findByRole('button', { name: 'Entreno' }))

    expect(await screen.findByRole('heading', { level: 1, name: 'Entreno' })).toBeInTheDocument()
    // El «Entreno» de debajo del título (la cabecera de la cuadrícula) ya no está.
    expect(screen.getAllByRole('heading', { name: 'Entreno' })).toHaveLength(1)
    expect(await screen.findByRole('button', { name: 'Empezar' })).toBeInTheDocument()
    expect(screen.getByRole('list', { name: 'Por músculo' })).toBeInTheDocument()
    expect(document.getElementById('prog-ejercicio')).not.toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Todos tus entrenos' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Anotar otra fecha' })).toBeInTheDocument()

    // Un músculo abre su detalle (series, ritmo con su calendario) y se vuelve.
    await userEvent.click(screen.getByRole('button', { name: 'Ver los 10' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Por músculo' })).toBeInTheDocument()
    expect(document.getElementById('prog-musculos')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Entreno' })).toHaveAttribute('aria-current', 'page')
    await userEvent.click(screen.getByRole('button', { name: 'Volver a Entreno' }))

    // El récord abre su ejercicio: evolución, marcas y su editor.
    await userEvent.click(await screen.findByRole('button', { name: /^Sentadilla/ }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Ejercicio' })).toBeInTheDocument()
    expect(document.getElementById('prog-ejercicio')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Volver a Entreno' }))

    // Un entreno de la lista se abre y, al salir, vuelves a Entreno.
    await userEvent.click(await screen.findByRole('button', { name: /^Legs, mié 15/ }))
    expect(await screen.findByLabelText('Ejercicio')).toBeInTheDocument()
    await userEvent.click(screen.getAllByRole('button', { name: 'Volver' })[0])
    expect(await screen.findByRole('heading', { level: 1, name: 'Entreno' })).toBeInTheDocument()
  })

  it('Comida: «Semana y compra» abre la semana del plan, y vuelve', async () => {
    render(<App />)
    await screen.findByRole('heading', { level: 1, name: 'Comida' })
    await userEvent.click(screen.getByRole('button', { name: /^Semana y compra/ }))

    expect(await screen.findByRole('heading', { level: 1, name: 'Semana' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Esta semana' })).toHaveAttribute('aria-current', 'true')
    expect(screen.getByRole('button', { name: 'Comida' })).toHaveAttribute('aria-current', 'page')

    await userEvent.click(screen.getByRole('button', { name: 'Volver a Comida' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Comida' })).toBeInTheDocument()
  })

  it('tocar la pestaña en la que estás vuelve a su raíz', async () => {
    render(<App />)
    await screen.findByRole('heading', { level: 1, name: 'Comida' })
    await userEvent.click(screen.getByRole('button', { name: /^Semana y compra/ }))
    await screen.findByRole('heading', { level: 1, name: 'Semana' })

    await userEvent.click(screen.getByRole('button', { name: 'Comida' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Comida' })).toBeInTheDocument()
  })

  it('Tú: tu objetivo, tus datos y los ajustes', async () => {
    render(<App />)
    await userEvent.click(await screen.findByRole('button', { name: 'Tú' }))
    expect(await screen.findByRole('heading', { name: 'Tu objetivo' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Apariencia' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /^salir$/i })).toBeInTheDocument()
  })

  it('al cambiar de pestaña no hay entrada lateral', async () => {
    const { container } = render(<App />)
    await userEvent.click(await screen.findByRole('button', { name: 'Tú' }))
    expect(container.querySelector('.app-main')).not.toHaveAttribute('data-dir')
  })

  describe('las órdenes del widget y la notificación', () => {
    it('«food» abre Comida', async () => {
      render(<App />)
      await userEvent.click(await screen.findByRole('button', { name: 'Tú' }))
      await vi.waitFor(() => expect(launch.listener).toBeTypeOf('function'))

      act(() => launch.listener({ action: 'food' }))

      expect(await screen.findByRole('heading', { level: 1, name: 'Comida' })).toBeInTheDocument()
      expect(screen.getByRole('button', { name: 'Comida' })).toHaveAttribute('aria-current', 'page')
    })

    it('«review» abre Semana y compra en la que viene', async () => {
      render(<App />)
      await vi.waitFor(() => expect(launch.listener).toBeTypeOf('function'))

      act(() => launch.listener({ action: 'review' }))

      expect(await screen.findByRole('button', { name: 'La que viene' })).toHaveAttribute('aria-current', 'true')
      expect(screen.getByRole('button', { name: 'Comida' })).toHaveAttribute('aria-current', 'page')
    })
  })
})
