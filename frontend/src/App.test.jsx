import { act, fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import App from './App.jsx'
import * as api from './api.js'
import { getToken, notifyUnauthorized, notifyUpdateRequired, setToken } from './auth.js'
import { conocer, conocido } from './cambios.js'
import { leerDescanso } from './descanso.js'
import * as offline from './offline.js'
import { foodDayIso } from './food.js'

vi.mock('./api.js')
// El puente con el APK. `onLaunch` es la orden con la que el widget o un
// aviso abrieron la app; el resto no hace nada, como en la web.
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
// Sólo lo que habla con el nativo; el resto de la cola funciona de verdad.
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

// Lo que Perfil pide al abrirse, con respuestas tranquilas.
function stubPerfil() {
  api.weightTrend.mockResolvedValue({ kg: null, weigh_ins: 0, up_to: null })
  api.getTargetProfile.mockResolvedValue({})
  api.getTargetProposal.mockResolvedValue(null)
}

describe('App', () => {
  beforeEach(() => {
    localStorage.clear()
    vi.resetAllMocks()
    api.usualExercises.mockResolvedValue([])
    // La app abre en Comida: lo que pide, con respuestas tranquilas.
    api.getFoodDay.mockResolvedValue(DIA_VACIO)
    api.frequentFoods.mockResolvedValue([])
    api.habitualFoods.mockResolvedValue([])
    api.getFoodWeek.mockResolvedValue([])
    api.listDishes.mockResolvedValue([])
  })

  // En el APK la cola la envía el nativo, también con la app cerrada, y para eso
  // necesita el token. En la web estas dos llamadas no hacen nada (offline.js).
  describe('el token, también para el nativo', () => {
    beforeEach(() => {
      api.listDays.mockResolvedValue([])
    })

    it('se lo da al abrir la app con la sesión ya iniciada', async () => {
      setToken('tok')
      render(<App />)

      expect(offline.startNativeQueue).toHaveBeenCalledWith('tok')
    })

    it('no le da nada sin sesión', () => {
      render(<App />)

      expect(offline.startNativeQueue).not.toHaveBeenCalled()
    })

    it('se lo quita al salir', async () => {
      setToken('tok')
      stubPerfil()
      render(<App />)

      // «Salir» vive en Perfil, al final: es lo más raro que se hace.
      await userEvent.click(await screen.findByRole('button', { name: 'Tú' }))
      await userEvent.click(await screen.findByRole('button', { name: /^salir$/i }))

      expect(offline.stopNativeQueue).toHaveBeenCalled()
    })

    it('al salir no queda un descanso contando ni el entreno de quien estaba', async () => {
      setToken('tok')
      stubPerfil()
      localStorage.setItem(
        'fitit_rest',
        JSON.stringify({ fin: Date.now() + 60_000, total: 90, ejercicio: 'Remo T', workoutId: 1 }),
      )
      conocer({ id: 1, sets: [] })
      render(<App />)

      await userEvent.click(await screen.findByRole('button', { name: 'Tú' }))
      await userEvent.click(await screen.findByRole('button', { name: /^salir$/i }))

      expect(leerDescanso()).toBeNull()
      expect(conocido(1)).toBeNull()
    })
  })

  // Tocar el widget o un aviso abre la app con una orden.
  // Spec: docs/widgets-entreno.md.
  describe('abrir desde el widget o un aviso', () => {
    // El «hoy» de la app: corta a las 04:00 locales. Con la fecha local a
    // secas esta prueba fallaba cada noche entre las 00:00 y las 04:00.
    const todayISO = () => foodDayIso()

    beforeEach(() => {
      launch.listener = null
      api.listExercises.mockResolvedValue([])
    })

    it('«Empezar entreno» continúa el de hoy si ya lo hay', async () => {
      setToken('tok')
      api.listDays.mockResolvedValue([
        { id: 1, date: todayISO(), workouts: [{ id: 9, date: todayISO(), name: null, sets: [] }] },
      ])
      api.getWorkout.mockResolvedValue({ id: 9, date: todayISO(), name: null, sets: [] })
      render(<App />)
      await vi.waitFor(() => expect(launch.listener).toBeTypeOf('function'))

      act(() => launch.listener({ action: 'start' }))

      expect(await screen.findByLabelText('Escribe o dicta tu entreno')).toBeInTheDocument()
      expect(api.getWorkout).toHaveBeenCalledWith(9)
      expect(api.createWorkout).not.toHaveBeenCalled()
    })

    it('«Empezar entreno» crea el de hoy si no lo hay', async () => {
      setToken('tok')
      api.listDays.mockResolvedValue([])
      api.createWorkout.mockResolvedValue({ id: 12, date: todayISO(), name: null, sets: [] })
      api.getWorkout.mockResolvedValue({ id: 12, date: todayISO(), name: null, sets: [] })
      render(<App />)
      await vi.waitFor(() => expect(launch.listener).toBeTypeOf('function'))

      act(() => launch.listener({ action: 'start' }))

      expect(await screen.findByLabelText('Escribe o dicta tu entreno')).toBeInTheDocument()
      expect(api.createWorkout).toHaveBeenCalledTimes(1)
    })

    // «food», la pantalla Comida del widget.
    it.each(['food'])('«%s» abre Comida', async (action) => {
      setToken('tok')
      api.listDays.mockResolvedValue([])
      api.listExercises.mockResolvedValue([])
      api.getFoodDay.mockResolvedValue({
        date: '2026-07-15',
        entries: [],
        totals: { kcal: null, protein: null, fat: null, carbs: null, fiber: null },
        unknown: { kcal: 0, protein: 0, fat: 0, carbs: 0, fiber: 0 },
      })
      api.frequentFoods.mockResolvedValue([])
      api.habitualFoods.mockResolvedValue([])
      api.getFoodWeek.mockResolvedValue([])
      stubPerfil()
      render(<App />)
      // Desde otra pestaña, para que se vea que la orden la cambia.
      await userEvent.click(await screen.findByRole('button', { name: 'Tú' }))
      await vi.waitFor(() => expect(launch.listener).toBeTypeOf('function'))

      act(() => launch.listener({ action }))

      expect(await screen.findByRole('heading', { level: 1, name: 'Hoy' })).toBeInTheDocument()
      expect(screen.getByRole('button', { name: 'Comida' })).toHaveAttribute('aria-current', 'page')
    })

    // «review», el aviso de la revisión semanal: la revisión vive al planificar
    // la semana que viene, en Comida → Semana y compra.
    it('«review» abre Semana y compra, en la semana que viene', async () => {
      setToken('tok')
      api.listDays.mockResolvedValue([])
      api.getPlan.mockResolvedValue(null)
      api.listDishes.mockResolvedValue([])
      api.getReview.mockResolvedValue({ due: false })
      api.getTargetProfile.mockResolvedValue({})
      render(<App />)
      await vi.waitFor(() => expect(launch.listener).toBeTypeOf('function'))

      act(() => launch.listener({ action: 'review' }))

      expect(await screen.findByRole('button', { name: 'La que viene' })).toHaveAttribute('aria-current', 'true')
      expect(screen.getByRole('button', { name: 'Comida' })).toHaveAttribute('aria-current', 'page')
    })

    // Al salir del entreno empezado desde el widget se vuelve a Entreno, que es
    // donde vive «Empezar»: Comida ya no tiene «Entrenar».
    it('al salir del entreno del widget, vuelves a Entreno', async () => {
      setToken('tok')
      api.listDays.mockResolvedValue([])
      api.createWorkout.mockResolvedValue({ id: 12, date: todayISO(), name: null, sets: [] })
      api.getWorkout.mockResolvedValue({ id: 12, date: todayISO(), name: null, sets: [] })
      render(<App />)
      await vi.waitFor(() => expect(launch.listener).toBeTypeOf('function'))

      act(() => launch.listener({ action: 'start' }))
      expect(await screen.findByLabelText('Escribe o dicta tu entreno')).toBeInTheDocument()
      await userEvent.click(screen.getAllByRole('button', { name: 'Volver' })[0])

      expect(await screen.findByRole('heading', { level: 1, name: 'Entreno' })).toBeInTheDocument()
      expect(screen.getByRole('button', { name: 'Entreno' })).toHaveAttribute('aria-current', 'page')
    })

    it('sin sesión no escucha: la orden espera a que entres', () => {
      render(<App />)
      expect(launch.listener).toBeNull()
    })
  })

  // Estados (Marcador): un 426 en cualquier petición lleva a la pantalla de
  // actualizar, la única entera en mandarina.
  it('una versión que el servidor ya no acepta pasa a «Actualizar»', async () => {
    setToken('tok')
    api.listDays.mockResolvedValue([])
    render(<App />)
    act(() => notifyUpdateRequired())
    expect(await screen.findByRole('heading', { name: 'Esta versión ya no habla con el servidor' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Actualizar' })).toHaveAttribute(
      'href',
      'https://github.com/raullopeslopez/fitit/releases/latest',
    )
  })

  it('shows the login screen when there is no token', () => {
    render(<App />)
    expect(screen.getByLabelText('Usuario')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Entrar' })).toBeInTheDocument()
    expect(screen.queryByText('Sesión caducada')).toBeNull()
  })

  it('al entrar abre la app', async () => {
    api.login.mockResolvedValue('tok')
    render(<App />)
    await userEvent.type(screen.getByLabelText('Usuario'), 'raul')
    await userEvent.type(screen.getByLabelText('Contraseña'), 's3cret')
    await userEvent.click(screen.getByRole('button', { name: 'Entrar' }))
    expect(await screen.findByRole('navigation', { name: 'Navegación principal' })).toBeInTheDocument()
    expect(screen.queryByLabelText('Usuario')).toBeNull()
    expect(getToken()).toBe('tok')
  })

  it('cuando el servidor da la sesión por caducada, la pantalla de entrar lo dice', async () => {
    setToken('tok')
    render(<App />)
    await screen.findByRole('navigation', { name: 'Navegación principal' })
    act(() => notifyUnauthorized())
    expect(screen.getByText('Sesión caducada')).toBeInTheDocument()
    expect(screen.getByLabelText('Usuario')).toBeInTheDocument()
  })

  // Un día después de la última vez, abrir la app estrena sesión, y el nativo
  // —que envía las series con la app cerrada— se queda con la nueva.
  it('al abrir renueva la sesión y se la da al nativo', async () => {
    localStorage.setItem('fitit_token', 'tok-viejo')
    api.renewSession.mockResolvedValue('tok-nuevo')
    render(<App />)
    await vi.waitFor(() => expect(offline.startNativeQueue).toHaveBeenLastCalledWith('tok-nuevo'))
    expect(getToken()).toBe('tok-nuevo')
  })

  it('switches to the register screen and back', async () => {
    render(<App />)

    await userEvent.click(screen.getByRole('button', { name: /crear cuenta/i }))
    expect(screen.getByRole('button', { name: /ya tengo cuenta/i })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^entrar$/i })).not.toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: /ya tengo cuenta/i }))
    expect(screen.getByRole('button', { name: /entrar/i })).toBeInTheDocument()
  })

  // Reopening the app between sets used to land on Días — a tap and a fetch
  // away from the set you were about to log. The open workout is the state you
  // were in, so it survives the relaunch.
  it('reopens the workout you were logging', async () => {
    setToken('tok')
    localStorage.setItem('fitit_open_workout', JSON.stringify({ id: 4, at: Date.now() }))
    api.getWorkout.mockResolvedValue({ id: 4, date: '2026-07-15', name: 'Legs', sets: [] })
    api.listExercises.mockResolvedValue([])
    render(<App />)

    expect(await screen.findByLabelText('Escribe o dicta tu entreno')).toBeInTheDocument()
    expect(api.getWorkout).toHaveBeenCalledWith(4)
  })

  it('does not reopen a workout you left hours ago', async () => {
    setToken('tok')
    const fiveHoursAgo = Date.now() - 5 * 60 * 60 * 1000
    localStorage.setItem('fitit_open_workout', JSON.stringify({ id: 4, at: fiveHoursAgo }))
    api.listDays.mockResolvedValue([])
    api.listExercises.mockResolvedValue([])
    render(<App />)

    expect(await screen.findByRole('heading', { level: 1, name: 'Hoy' })).toBeInTheDocument()
    expect(api.getWorkout).not.toHaveBeenCalled()
  })

  // The launch screen is for the launch that has to wake the backend, and for
  // no other. On the normal open it must never be seen — not even for a frame.
  it('goes straight into the app when the first request lands fast', async () => {
    setToken('tok')
    api.checkHealth.mockResolvedValue({ status: 'ok' })
    api.listDays.mockResolvedValue([])
    api.listExercises.mockResolvedValue([])
    render(<App />)

    expect(await screen.findByRole('heading', { level: 1, name: 'Hoy' })).toBeInTheDocument()
    expect(screen.queryByText('Tu primera sesión')).not.toBeInTheDocument()
    // Ni el logo de arranque: con la app puesta, la capa cobalto ya no está.
    expect(document.querySelector('.arranque')).toBeNull()
  })

  // Quien acaba de entrar ya esperó lo suyo: no hay nada que arrancar.
  it('no enseña el arranque sin sesión', () => {
    render(<App />)
    expect(document.querySelector('.arranque')).toBeNull()
  })

  it('waits on the logo, and adds something to read only if the wait goes on', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    setToken('tok')
    let wake
    api.checkHealth.mockReturnValue(
      new Promise((resolve) => {
        wake = resolve
      }),
    )
    api.listDays.mockResolvedValue([])
    api.listExercises.mockResolvedValue([])
    render(<App />)

    await act(async () => {
      await vi.advanceTimersByTimeAsync(700)
    })
    // Desde el primer instante hay algo: el disco sobre cobalto, sin una palabra.
    expect(document.querySelector('.arranque')).not.toBeNull()
    expect(screen.queryByText('Tu primera sesión')).not.toBeInTheDocument()

    await act(async () => {
      await vi.advanceTimersByTimeAsync(200)
    })
    await act(async () => {
      await vi.advanceTimersByTimeAsync(4000)
    })
    expect(screen.getByText('Tu primera sesión')).toBeInTheDocument()

    // …and it gets out of the way the moment the backend answers.
    await act(async () => {
      wake({ status: 'ok' })
      await vi.advanceTimersByTimeAsync(10)
    })
    expect(screen.queryByText('Tu primera sesión')).not.toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 1, name: 'Hoy' })).toBeInTheDocument()
    vi.useRealTimers()
  })

  it('gives up after a minute and offers the way out', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    setToken('tok')
    api.checkHealth.mockReturnValue(new Promise(() => {}))
    api.listDays.mockResolvedValue([])
    api.listExercises.mockResolvedValue([])
    render(<App />)

    await act(async () => {
      await vi.advanceTimersByTimeAsync(60000)
    })
    expect(screen.getByText('No hemos podido cargar tu sesión')).toBeInTheDocument()

    // Logging on the device is always an option: the app already keeps sets in
    // an outbox, so the way out is the app itself, not a lesser copy of it.
    await act(async () => {
      screen.getByRole('button', { name: /empezar a registrar ya/i }).click()
      await vi.advanceTimersByTimeAsync(10)
    })
    expect(screen.getByRole('heading', { level: 1, name: 'Hoy' })).toBeInTheDocument()
    vi.useRealTimers()
  })

  it('forgets the open workout once you leave it', async () => {
    setToken('tok')
    api.listDays.mockResolvedValue([
      {
        id: 1,
        date: '2026-07-15',
        // The API nests the day's date on each workout too; the seed handed to
        // Entreno needs it to render its header before the fetch lands.
        workouts: [{ id: 4, date: '2026-07-15', name: 'Legs', sets: [] }],
      },
    ])
    api.getWorkout.mockResolvedValue({ id: 4, date: '2026-07-15', name: 'Legs', sets: [] })
    api.listExercises.mockResolvedValue([])
    const { unmount } = render(<App />)

    await userEvent.click(await screen.findByRole('button', { name: 'Entreno' }))
    await userEvent.click(await screen.findByRole('button', { name: /Legs/ }))
    await screen.findByLabelText('Escribe o dicta tu entreno')
    await userEvent.click(screen.getAllByRole('button', { name: 'Volver' })[0])
    await screen.findByRole('heading', { level: 1, name: 'Entreno' })
    unmount()

    render(<App />)
    expect(await screen.findByRole('heading', { level: 1, name: 'Hoy' })).toBeInTheDocument()
  })
})

describe('las cuatro pestañas', () => {
  beforeEach(() => {
    localStorage.clear()
    vi.resetAllMocks()
    api.usualExercises.mockResolvedValue([])
    api.getFoodDay.mockResolvedValue(DIA_VACIO)
    api.frequentFoods.mockResolvedValue([])
    api.habitualFoods.mockResolvedValue([])
    api.getFoodWeek.mockResolvedValue([])
    api.listDishes.mockResolvedValue([])
    launch.listener = null
    api.listDays.mockResolvedValue([])
    api.listExercises.mockResolvedValue([])
    api.weightTrend.mockResolvedValue({ kg: null, weigh_ins: 0, up_to: null })
    api.getTargetProfile.mockResolvedValue({})
    api.getTargetProposal.mockResolvedValue(null)
    api.getPlan.mockResolvedValue(null)
    api.getReview.mockResolvedValue({ due: false })
    setToken('tok')
  })

  // La app abre en Comida (elegido el 2026-12-12, #474). «Entrenar» ya no
  // está en Comida: su sitio es la pestaña Entreno, a un toque de la barra.
  it('abre en Comida, sin «Entrenar»; entrenar está en la pestaña Entreno', async () => {
    api.createWorkout.mockResolvedValue({ id: 12, date: foodDayIso(), name: null, sets: [] })
    api.getWorkout.mockResolvedValue({ id: 12, date: foodDayIso(), name: null, sets: [] })
    render(<App />)

    expect(await screen.findByRole('button', { name: 'Comida' })).toHaveAttribute('aria-current', 'page')
    expect(await screen.findByRole('heading', { level: 1, name: 'Hoy' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^Entrenar$/ })).not.toBeInTheDocument()

    // Desde la pestaña, apuntar (o seguir) cuesta un toque (#526).
    await userEvent.click(screen.getByRole('button', { name: 'Entreno' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Apuntar entreno' }))

    expect(await screen.findByLabelText('Escribe o dicta tu entreno')).toBeInTheDocument()
    // Entreno ocupa la pantalla, como siempre: sin barra.
    expect(document.querySelector('.container')).toHaveClass('is-workout')
  })

  const RESUMEN = {
    phase: null,
    weight: { kg: 80, averaged: 2, change_kg: null, since: null, last: { measured_on: '2026-07-10', kg: 80, average_kg: 80 }, weigh_ins: [] },
    period: { start: '2026-06-18', days: 28, kcal_per_day: null, full_days: 0, sessions: 0, previous_sessions: 0, steps_per_day: null, previous_steps_per_day: null, weeks: [] },
    previous: [],
  }

  it('Resumen: cada fila lleva a lo suyo', async () => {
    api.getSummary.mockResolvedValue(RESUMEN)
    render(<App />)
    await userEvent.click(await screen.findByRole('button', { name: 'Resumen' }))

    expect(await screen.findByRole('heading', { level: 1, name: 'Resumen' })).toBeInTheDocument()
    await userEvent.click(await screen.findByRole('button', { name: /^Entreno.*entrenos/ }))
    expect(screen.getByRole('button', { name: 'Entreno' })).toHaveAttribute('aria-current', 'page')

    await userEvent.click(screen.getByRole('button', { name: 'Resumen' }))
    await userEvent.click(await screen.findByRole('button', { name: /^Comida.*kcal/ }))
    expect(screen.getByRole('button', { name: 'Comida' })).toHaveAttribute('aria-current', 'page')
  })

  it('el peso abre Cuerpo, sin días cuidados, y vuelve', async () => {
    api.getSummary.mockResolvedValue(RESUMEN)
    render(<App />)
    await userEvent.click(await screen.findByRole('button', { name: 'Resumen' }))
    await userEvent.click(await screen.findByRole('button', { name: /80,0 kg/ }))

    expect(await screen.findByRole('heading', { level: 1, name: 'Cuerpo' })).toBeInTheDocument()
    expect(document.getElementById('prog-cuerpo')).toBeInTheDocument()
    expect(document.getElementById('prog-ejercicio')).not.toBeInTheDocument()
    expect(screen.queryByText(/días cuidados/i)).not.toBeInTheDocument()
    // Sigue siendo Resumen: es su detalle.
    expect(screen.getByRole('button', { name: 'Resumen' })).toHaveAttribute('aria-current', 'page')

    await userEvent.click(screen.getByRole('button', { name: 'Volver a Resumen' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Resumen' })).toBeInTheDocument()
  })

  it('Entreno (#526): los días, los ejercicios, tus entrenos y volver', async () => {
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
    expect(await screen.findByRole('button', { name: 'Apuntar entreno' })).toBeInTheDocument()
    expect(document.getElementById('prog-ejercicio')).not.toBeInTheDocument()

    // Los días sin entrenar abren «Por músculo», y se vuelve.
    await userEvent.click(screen.getByRole('button', { name: /^Por músculo/ }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Por músculo' })).toBeInTheDocument()
    expect(document.getElementById('prog-musculos')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Entreno' })).toHaveAttribute('aria-current', 'page')
    await userEvent.click(screen.getByRole('button', { name: 'Volver a Entreno' }))

    // «Ejercicios» abre el detalle de un ejercicio, y se vuelve.
    await userEvent.click(screen.getByRole('button', { name: 'Ejercicios' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Ejercicio' })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Volver a Entreno' }))

    // Un entreno de la lista se abre y, al salir, vuelves a Entreno.
    await userEvent.click(await screen.findByRole('button', { name: /^MIÉ 15 ?Legs/ }))
    expect(await screen.findByLabelText('Escribe o dicta tu entreno')).toBeInTheDocument()
    await userEvent.click(screen.getAllByRole('button', { name: 'Volver' })[0])
    expect(await screen.findByRole('heading', { level: 1, name: 'Entreno' })).toBeInTheDocument()
  })

  it('«Repetir hoy» deja apuntadas en el de hoy las series de otro día', async () => {
    const serie = { id: 1, exercise_name: 'Sentadilla', muscle_group: 'Cuádriceps', kind: 'strength', weight: 90, reps: 5 }
    const vacio = { id: 30, date: foodDayIso(), name: null, sets: [], blocks: [] }
    api.listDays.mockResolvedValue([{ id: 1, date: '2026-07-15', workouts: [{ id: 20, name: 'Legs', sets: [serie, { ...serie, id: 2 }] }] }])
    api.createWorkout.mockResolvedValue(vacio)
    api.getWorkout.mockResolvedValue(vacio)
    api.usualExercises.mockResolvedValue([])
    api.logSet.mockImplementation(() => new Promise(() => {}))
    render(<App />)
    await userEvent.click(await screen.findByRole('button', { name: 'Entreno' }))
    fireEvent.contextMenu(await screen.findByRole('button', { name: /Legs/ }))
    await userEvent.click(screen.getByRole('menuitem', { name: 'Repetir hoy' }))

    expect(await screen.findByText('1 ejercicio apuntado')).toBeInTheDocument()
    expect(api.logSet).toHaveBeenCalledWith(30, expect.objectContaining({ exercise_name: 'Sentadilla', weight: 90, reps: 5, timed: false }))
  })

  it('Comida: «Semana y compra» abre la semana del plan, y vuelve', async () => {
    render(<App />)
    await screen.findByRole('heading', { level: 1, name: 'Hoy' })
    await userEvent.click(screen.getByRole('button', { name: /^Semana y compra/ }))

    expect(await screen.findByRole('heading', { level: 1, name: 'Semana' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Esta semana' })).toHaveAttribute('aria-current', 'true')
    expect(screen.getByRole('button', { name: 'Comida' })).toHaveAttribute('aria-current', 'page')

    await userEvent.click(screen.getByRole('button', { name: 'Volver a Comida' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Hoy' })).toBeInTheDocument()
  })

  it('tocar la pestaña en la que estás vuelve a su raíz', async () => {
    render(<App />)
    await screen.findByRole('heading', { level: 1, name: 'Hoy' })
    await userEvent.click(screen.getByRole('button', { name: /^Semana y compra/ }))
    await screen.findByRole('heading', { level: 1, name: 'Semana' })

    await userEvent.click(screen.getByRole('button', { name: 'Comida' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Hoy' })).toBeInTheDocument()
  })

  it('Tú: tu objetivo, tus datos y los ajustes', async () => {
    render(<App />)
    await userEvent.click(await screen.findByRole('button', { name: 'Tú' }))
    expect(await screen.findByText('kcal al día')).toBeInTheDocument()
    for (const name of ['Tus datos', 'Ajustes']) expect(screen.getByRole('heading', { name })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /^salir$/i })).toBeInTheDocument()
  })

  it('al cambiar de pestaña no hay entrada lateral', async () => {
    const { container } = render(<App />)
    await userEvent.click(await screen.findByRole('button', { name: 'Tú' }))
    expect(container.querySelector('.app-main')).not.toHaveAttribute('data-dir')
  })
})

// E4.6 (#478): el ajuste «Diseño nuevo» ya no existe. Lo que quedara guardado
// en el dispositivo no cambia nada y se borra.
describe('sin el ajuste «Diseño nuevo»', () => {
  beforeEach(() => {
    localStorage.clear()
    vi.resetAllMocks()
    api.usualExercises.mockResolvedValue([])
    api.getFoodDay.mockResolvedValue(DIA_VACIO)
    api.frequentFoods.mockResolvedValue([])
    api.habitualFoods.mockResolvedValue([])
    api.getFoodWeek.mockResolvedValue([])
    api.listDishes.mockResolvedValue([])
    api.listDays.mockResolvedValue([])
    stubPerfil()
    setToken('tok')
  })

  it('la barra es siempre Resumen · Entreno · Comida · Tú', async () => {
    render(<App />)
    const nav = await screen.findByRole('navigation', { name: 'Navegación principal' })
    expect(within(nav).getAllByRole('button').map((b) => b.textContent.trim())).toEqual([
      'Resumen',
      'Entreno',
      'Comida',
      'Tú',
    ])
  })

  it.each(['on', 'off'])('lo guardado («%s») se ignora y se borra', async (valor) => {
    localStorage.setItem('fitit_diseno_nuevo', valor)
    render(<App />)
    expect(await screen.findByRole('heading', { level: 1, name: 'Hoy' })).toBeInTheDocument()
    expect(localStorage.getItem('fitit_diseno_nuevo')).toBeNull()
  })

  it('Tú ya no tiene la fila «Diseño nuevo»', async () => {
    render(<App />)
    await userEvent.click(await screen.findByRole('button', { name: 'Tú' }))
    expect(await screen.findByRole('heading', { name: 'Ajustes' })).toBeInTheDocument()
    expect(screen.queryByRole('group', { name: 'Diseño nuevo' })).not.toBeInTheDocument()
    expect(screen.queryByText('Diseño nuevo')).not.toBeInTheDocument()
  })
})
