import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import Entrenando from './Entrenando.jsx'
import * as api from './api.js'
import { olvidarConocidos } from './cambios.js'
import { foodDayIso } from './food.js'
import { readQueue } from './offline.js'
import { startRecording } from './platform/recorder.js'
import { holdScreenAwake } from './platform/wakelock.js'
import { setRepeatTemplate, setRestSeconds } from './prefs.js'

vi.mock('./api.js')
vi.mock('./platform/recorder.js', () => ({ canRecord: () => true, startRecording: vi.fn() }))
vi.mock('./platform/wakelock.js', () => ({ holdScreenAwake: vi.fn(() => () => {}) }))

const HOY = foodDayIso()
const veces = (n, reps, weight) => Array.from({ length: n }, () => ({ reps, weight, duration_seconds: null, distance: null }))
const ej = (id, name, muscle_group, last_sets, extra = {}) => ({
  id,
  name,
  muscle_group,
  kind: 'strength',
  note: null,
  last_date: '2026-01-02',
  last_sets,
  best_by_reps: last_sets.filter((s) => s.weight).map((s) => ({ reps: s.reps, weight: s.weight })),
  ...extra,
})
const MIOS = [
  ej(1, 'Dominadas', 'Espalda', veces(4, 15, null)),
  ej(2, 'Remo T', 'Espalda', veces(4, 15, 40), { note: 'Pecho apoyado' }),
  ej(3, 'Remo sentado', 'Espalda', veces(4, 15, 60)),
  ej(4, 'Curl predicador', 'Bíceps', veces(4, 10, 30)),
  ej(5, 'Cinta', null, [{ reps: null, weight: null, duration_seconds: 1200, distance: null }], { kind: 'cardio' }),
]

// Un servidor de mentira que guarda de verdad: lo que importa de esta pantalla
// es qué queda apuntado, no qué función se llamó.
let bd
let id
const grupo = (name) => MIOS.find((e) => e.name === name)?.muscle_group ?? null
const copia = () => structuredClone(bd)
const limpio = (t) => t.replaceAll('\u00a0', ' ').replaceAll('\u2060', '')
const hechas = () => bd.sets.map((s) => [s.exercise_name, s.reps, s.weight])

function servidor(sets = [], extra = {}) {
  id = 100
  bd = { id: 1, date: HOY, name: null, duration_seconds: null, duration_stated: false, sets: [], ...extra }
  for (const s of sets) meterSerie(s)
  api.getWorkout.mockImplementation(async () => copia())
  api.usualExercises.mockResolvedValue(MIOS)
  api.logSet.mockImplementation(async (_, s) => {
    meterSerie(s)
    return copia()
  })
  api.editSet.mockImplementation(async (sid, campos) => {
    Object.assign(bd.sets.find((s) => s.id === sid), campos, { muscle_group: grupo(campos.exercise_name) })
    return structuredClone(bd.sets.find((s) => s.id === sid))
  })
  api.deleteSet.mockImplementation(async (sid) => {
    bd.sets = bd.sets.filter((s) => s.id !== sid)
    return null
  })
  api.patchWorkout.mockImplementation(async (_, campos) => {
    Object.assign(bd, campos)
    if ('duration_seconds' in campos) bd.duration_stated = campos.duration_seconds != null
    return copia()
  })
  api.deleteEmptyWorkout.mockResolvedValue(null)
  api.deleteWorkout.mockResolvedValue(null)
  api.setExerciseNote.mockResolvedValue({})
}
function meterSerie(s) {
  id += 1
  bd.sets.push({ rpe: null, note: null, duration_seconds: null, distance: null, reps: null, weight: null, kind: 'strength', ...s, id, muscle_group: grupo(s.exercise_name) })
}
const remo = (reps, weight) => ({ exercise_name: 'Remo T', reps, weight })

async function abre(props = {}) {
  const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
  const onExit = vi.fn()
  const vista = render(<Entrenando workoutId={1} onExit={onExit} {...props} />)
  await screen.findByLabelText('Escribe o dicta tu entreno')
  await waitFor(() => expect(api.usualExercises).toHaveBeenCalled())
  await act(async () => {})
  return { user, onExit, ...vista }
}
const casilla = () => screen.getByLabelText('Escribe o dicta tu entreno')
const boton = (name) => screen.getByRole('button', { name })
const lista = () => screen.getByRole('list', { name: 'Lo de este entreno' })
const linea = (nombre) => within(lista()).getByRole('button', { name: new RegExp(`^${nombre}`), expanded: undefined })
const marcador = () => within(screen.getByRole('dialog'))
const escribe = async (user, texto) => {
  await user.type(casilla(), `${texto}{Enter}`)
}

beforeEach(() => {
  vi.resetAllMocks()
  holdScreenAwake.mockReturnValue(() => {})
  localStorage.clear()
  olvidarConocidos()
  vi.useFakeTimers({ shouldAdvanceTime: true })
  servidor()
})
afterEach(() => {
  vi.useRealTimers()
  Object.defineProperty(navigator, 'onLine', { value: true, configurable: true })
})

describe('abrir', () => {
  it('sin nada apuntado, tus ejercicios con su última vez', async () => {
    await abre()
    expect(screen.getByRole('heading', { name: 'Entreno de hoy' })).toBeVisible()
    expect(screen.getByRole('heading', { name: 'Lo que más haces' })).toBeVisible()
    expect(limpio(boton(/^Remo T ?Última vez/).textContent)).toBe('Remo TÚltima vez 4 × 15 · 40 kg')
  })

  it('con el entreno ya en la mano, se dibuja sin esperar al servidor', () => {
    api.getWorkout.mockReturnValue(new Promise(() => {}))
    meterSerie(remo(10, 55))
    render(<Entrenando workoutId={1} initialWorkout={copia()} onExit={() => {}} />)
    expect(linea('Remo T')).toBeVisible()
  })

  it('si ya no existe, vuelve', async () => {
    api.getWorkout.mockRejectedValue(Object.assign(new Error(), { status: 404 }))
    const onExit = vi.fn()
    render(<Entrenando workoutId={1} onExit={onExit} />)
    await waitFor(() => expect(onExit).toHaveBeenCalled())
  })

  it('«Repetir» pone delante los ejercicios de aquel día', async () => {
    setRepeatTemplate(1, ['Cinta', 'Curl predicador'])
    await abre()
    const filas = document.querySelectorAll('.ent-fila .ent-nombre')
    expect([...filas].slice(0, 3).map((f) => f.textContent)).toEqual(['Cinta', 'Curl predicador', 'Dominadas'])
  })
})

describe('escribir', () => {
  it('una línea: se apuntan sus series, y no cronometran', async () => {
    const { user } = await abre()
    await escribe(user, 'remo t 4x10 55')
    expect(limpio(linea('Remo T').textContent)).toContain('4 × 10 · 55 kg')
    expect(screen.getByRole('status')).toHaveTextContent('Remo T apuntado')
    expect(casilla()).toHaveValue('')
    await waitFor(() => expect(hechas()).toEqual(Array(4).fill(['Remo T', 10, 55])))
    expect(api.logSet.mock.calls.every(([, s]) => s.timed === false)).toBe(true)
  })

  it('el entreno entero, con su duración', async () => {
    const { user } = await abre()
    await escribe(user, 'dominadas 15 15 12 10, remo t 4x10 55, cinta 25 min 3 km, 45 min')
    expect(screen.getByRole('status')).toHaveTextContent('3 ejercicios apuntados')
    expect(screen.getByText('Hoy · 9 series · 45 min')).toBeVisible()
    await waitFor(() => expect(bd.duration_seconds).toBe(2700))
    expect(bd.sets).toHaveLength(9)
  })

  it('lo que no se entiende se queda en la casilla, sin apuntarse', async () => {
    const { user } = await abre()
    await escribe(user, 'remo t 4x10 55, curl predicador 15 12 10 8 30')
    expect(casilla()).toHaveValue('curl predicador 15 12 10 8 30')
    await waitFor(() => expect(bd.sets).toHaveLength(4))
  })

  it('deshacer lo quita, también del servidor', async () => {
    const { user } = await abre()
    await escribe(user, 'remo t 4x10 55')
    await waitFor(() => expect(bd.sets).toHaveLength(4))
    await user.click(boton('Deshacer'))
    expect(screen.queryByRole('list', { name: 'Lo de este entreno' })).not.toBeInTheDocument()
    await waitFor(() => expect(bd.sets).toHaveLength(0))
  })

  it('un nombre dudoso toma el que más haces, y los otros están a un toque', async () => {
    const { user } = await abre()
    await escribe(user, 'remo 4x12 45')
    expect(linea('Remo T')).toHaveTextContent('Escribiste «remo»')
    await user.click(linea('Remo T'))
    await user.click(boton('Remo sentado'))
    expect(linea('Remo sentado')).toBeVisible()
    await waitFor(() => expect(hechas()).toEqual(Array(4).fill(['Remo sentado', 12, 45])))
  })

  it('o no era ninguno: «Es otro» crea el que escribiste', async () => {
    const { user } = await abre()
    await escribe(user, 'remo 4x12 45')
    await user.click(linea('Remo T'))
    await user.click(boton('Es otro'))
    await waitFor(() => expect(hechas()[0][0]).toBe('Remo'))
  })
})

describe('el buscador', () => {
  it('salen todos los que encajan, con su última vez, y se esconde la lista', async () => {
    const { user } = await abre()
    await user.type(casilla(), 'remo')
    const filas = [...document.querySelectorAll('.ent-buscador .ent-nombre')].map((f) => f.textContent)
    expect(filas).toEqual(['Remo T', 'Remo sentado'])
    expect(document.querySelector('.ent-lista')).not.toBeVisible()
    expect(boton('Apuntar')).toBeDisabled()
  })

  it('el de hoy lo dice y no se puede apuntar dos veces sin querer', async () => {
    servidor([remo(10, 55)])
    const { user } = await abre()
    await user.type(casilla(), 'remo')
    expect(limpio(boton(/^Remo T ?Hoy/).textContent)).toBe('Remo THoy 1 × 10 · 55 kg')
    expect(screen.queryByRole('button', { name: 'Apuntar Remo T igual que la última vez' })).not.toBeInTheDocument()
  })

  it('con las series escritas, los otros se ven antes de apuntar', async () => {
    const { user } = await abre()
    await user.type(casilla(), 'remo 4x10 55')
    await user.click(boton('Remo sentado'))
    expect(casilla()).toHaveValue('Remo sentado 4x10 55')
    await user.click(boton('Apuntar'))
    expect(linea('Remo sentado')).not.toHaveTextContent('Escribiste')
  })

  it('uno que no tienes se crea y se empieza por la serie 1', async () => {
    const { user } = await abre()
    await user.type(casilla(), 'hip thrust')
    await user.click(boton('Crear «Hip thrust»'))
    await user.click(marcador().getByRole('button', { name: 'Más kg' }))
    await user.click(marcador().getByRole('button', { name: 'Apuntar serie 1' }))
    await user.click(marcador().getByRole('button', { name: 'Volver al entreno' }))
    expect(linea('Hip thrust')).toHaveTextContent('Nuevo')
    await waitFor(() => expect(hechas()).toEqual([['Hip thrust', 10, 2.5]]))
  })
})

describe('igual que la última vez', () => {
  it('un toque, y queda abierto por si hoy cambió', async () => {
    const { user } = await abre()
    await user.click(boton('Apuntar Remo T igual que la última vez'))
    expect(linea('Remo T')).toHaveAttribute('aria-expanded', 'true')
    await user.click(boton('Más Kg, todas'))
    await waitFor(() => expect(hechas()).toEqual(Array(4).fill(['Remo T', 15, 42.5])))
  })

  it('un cardio se apunta tocándolo: no tiene marcador', async () => {
    const { user } = await abre()
    await user.click(boton(/^Cinta ?Última vez/))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    await waitFor(() => expect(bd.sets[0]).toMatchObject({ exercise_name: 'Cinta', duration_seconds: 1200 }))
  })
})

describe('corregir una línea', () => {
  beforeEach(() => servidor([remo(10, 50), remo(10, 55), remo(8, 60)]))

  it('sin elegir serie, cambian todas y cada una desde lo suyo', async () => {
    const { user } = await abre()
    await user.click(linea('Remo T'))
    expect(screen.getByLabelText('Kg, todas')).toHaveValue('varios')
    await user.click(boton('Más Kg, todas'))
    await waitFor(() => expect(bd.sets.map((s) => s.weight)).toEqual([52.5, 57.5, 62.5]))
  })

  it('eligiendo una, sólo esa', async () => {
    const { user } = await abre()
    await user.click(linea('Remo T'))
    await user.click(boton('Serie 2'))
    await user.click(boton('Menos Reps, serie 2'))
    await waitFor(() => expect(bd.sets.map((s) => s.reps)).toEqual([10, 9, 8]))
  })

  it('escribiendo la cifra', async () => {
    const { user } = await abre()
    await user.click(linea('Remo T'))
    const kg = screen.getByLabelText('Kg, todas')
    await user.click(kg)
    fireEvent.change(kg, { target: { value: '62,5' } })
    fireEvent.blur(kg)
    await waitFor(() => expect(bd.sets.map((s) => s.weight)).toEqual([62.5, 62.5, 62.5]))
  })

  it('lo tocado desde que se abrió se deshace de una vez', async () => {
    const { user } = await abre()
    await user.click(linea('Remo T'))
    await user.click(boton('Más Kg, todas'))
    await user.click(boton('Serie 1'))
    await user.click(boton('Quitar serie 1'))
    expect(limpio(linea('Remo T').textContent)).toContain('2 × 8–10')
    await user.click(boton('Deshacer'))
    expect(limpio(linea('Remo T').textContent)).toContain('3 × 8–10 · 50–60 kg')
    await waitFor(() => expect(bd.sets.map((s) => s.weight)).toEqual([50, 55, 60]))
    expect(api.deleteSet).not.toHaveBeenCalled()
  })

  it('quitar el ejercicio espera a que no haya «Deshacer», y sale con lo siguiente', async () => {
    const { user } = await abre()
    await user.click(linea('Remo T'))
    await user.click(boton('Quitar Remo T del entreno'))
    expect(screen.getByRole('status')).toHaveTextContent('Remo T quitado')
    await act(async () => {})
    expect(api.deleteSet).not.toHaveBeenCalled()
    await escribe(user, 'dominadas 3x10')
    await waitFor(() => expect(hechas()).toEqual(Array(3).fill(['Dominadas', 10, null])))
  })

  it('cambiar de ejercicio mueve las series de hoy', async () => {
    const { user } = await abre()
    await user.click(linea('Remo T'))
    await user.click(boton('Es otro ejercicio'))
    await user.click(boton('Dominadas'))
    await waitFor(() => expect(bd.sets.every((s) => s.exercise_name === 'Dominadas')).toBe(true))
  })

  it('la nota se lee en la línea abierta; se cambia en la hoja del ejercicio', async () => {
    const { user } = await abre()
    await user.click(linea('Remo T'))
    expect(screen.getByText('Pecho apoyado')).toBeVisible()
  })

  it('el récord se dice en su línea, con datos frescos', async () => {
    await abre()
    expect(linea('Remo T')).toHaveTextContent('Récord')
  })
})

describe('el marcador', () => {
  beforeEach(() => servidor([remo(10, 55), remo(10, 55)]))
  const abreMarcador = async () => {
    const v = await abre()
    await v.user.click(linea('Remo T'))
    await v.user.click(boton('Añadir serie'))
    return v
  }

  it('la serie siguiente viene puesta y un toque la apunta, cronometrada', async () => {
    const { user } = await abreMarcador()
    expect(marcador().getByLabelText('kg')).toHaveValue('55')
    await user.click(marcador().getByRole('button', { name: 'Apuntar serie 3' }))
    expect(marcador().getByRole('button', { name: 'Apuntar serie 4' })).toBeVisible()
    await waitFor(() => expect(bd.sets).toHaveLength(3))
    expect(api.logSet.mock.calls[0][1]).toMatchObject({ reps: 10, weight: 55, timed: true })
  })

  it('la pantalla no se apaga mientras está abierto', async () => {
    await abreMarcador()
    expect(holdScreenAwake).toHaveBeenCalled()
  })

  it('el descanso arranca solo, se ajusta y se quita al acabar', async () => {
    const { user } = await abreMarcador()
    await user.click(marcador().getByRole('button', { name: 'Apuntar serie 3' }))
    expect(marcador().getByRole('timer')).toHaveTextContent('1:30')
    await user.click(marcador().getByRole('button', { name: 'Añadir 15 segundos' }))
    expect(marcador().getByRole('timer')).toHaveTextContent('1:4')
    await act(async () => vi.advanceTimersByTime(106_000))
    expect(marcador().queryByRole('timer')).not.toBeInTheDocument()
  })

  it('al apuntar la siguiente, empieza con lo que descansas en ése', async () => {
    const { user } = await abreMarcador()
    await user.click(marcador().getByRole('button', { name: 'Apuntar serie 3' }))
    await user.click(marcador().getByRole('button', { name: 'Añadir 15 segundos' }))
    await user.click(marcador().getByRole('button', { name: 'Saltar' }))
    await user.click(marcador().getByRole('button', { name: 'Apuntar serie 4' }))
    expect(marcador().getByRole('timer')).toHaveTextContent('1:45')
  })

  it('con «Sin descanso» en Tú no aparece', async () => {
    setRestSeconds(0)
    const { user } = await abreMarcador()
    await user.click(marcador().getByRole('button', { name: 'Apuntar serie 3' }))
    expect(marcador().queryByRole('timer')).not.toBeInTheDocument()
  })

  it('una serie hecha se corrige ahí mismo, y la siguiente conserva lo puesto', async () => {
    const { user } = await abreMarcador()
    await user.click(marcador().getByRole('button', { name: 'Más kg' }))
    await user.click(marcador().getByRole('button', { name: /^Corregir serie 1/ }))
    await user.click(marcador().getByRole('button', { name: 'Menos reps' }))
    await user.click(marcador().getByRole('button', { name: 'Seguir con la serie 3' }))
    expect(marcador().getByLabelText('kg')).toHaveValue('57,5')
    await waitFor(() => expect(hechas()).toEqual([['Remo T', 9, 55], ['Remo T', 10, 55]]))
  })

  it('quitar una serie se puede deshacer', async () => {
    const { user } = await abreMarcador()
    await user.click(marcador().getByRole('button', { name: /^Corregir serie 2/ }))
    await user.click(marcador().getByRole('button', { name: 'Quitar serie 2' }))
    expect(marcador().getByText('Serie 2 quitada')).toBeVisible()
    await user.click(marcador().getByRole('button', { name: 'Deshacer' }))
    expect(marcador().getByRole('button', { name: 'Apuntar serie 3' })).toBeVisible()
    expect(bd.sets).toHaveLength(2)
  })

  it('deshacer una serie apuntada se lleva también su descanso', async () => {
    const { user } = await abreMarcador()
    await user.click(marcador().getByRole('button', { name: 'Apuntar serie 3' }))
    await user.click(marcador().getByRole('button', { name: 'Deshacer' }))
    expect(marcador().queryByRole('timer')).not.toBeInTheDocument()
    await waitFor(() => expect(bd.sets).toHaveLength(2))
  })

  it('el gesto de atrás lo cierra, sin salir del entreno', async () => {
    const { onExit } = await abreMarcador()
    act(() => window.dispatchEvent(new PopStateEvent('popstate')))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(onExit).not.toHaveBeenCalled()
  })

  it('en un entreno de otro día no cronometra ni arranca el descanso', async () => {
    servidor([remo(10, 55)], { date: '2026-02-03' })
    const { user } = await abre()
    await user.click(linea('Remo T'))
    await user.click(boton('Añadir serie'))
    await user.click(marcador().getByRole('button', { name: 'Apuntar serie 2' }))
    expect(marcador().queryByRole('timer')).not.toBeInTheDocument()
    await waitFor(() => expect(api.logSet.mock.calls[0][1].timed).toBe(false))
  })
})

describe('sin conexión', () => {
  const corta = () => {
    Object.defineProperty(navigator, 'onLine', { value: false, configurable: true })
    for (const f of ['logSet', 'editSet', 'deleteSet', 'patchWorkout', 'getWorkout', 'usualExercises']) {
      api[f].mockRejectedValue(new TypeError('Failed to fetch'))
    }
  }

  it('se guarda en el móvil, lo dice la cabecera y dictar se apaga', async () => {
    const { user } = await abre()
    corta()
    act(() => window.dispatchEvent(new Event('offline')))
    await escribe(user, 'remo t 2x10 55')
    expect(linea('Remo T')).toBeVisible()
    await act(async () => vi.advanceTimersByTime(2100))
    expect(screen.getByText('Hoy · 2 series · sin enviar')).toBeVisible()
    expect(boton('Dictar necesita conexión')).toBeDisabled()
    expect(readQueue()).toHaveLength(2)
  })

  it('lo corregido sobre algo sin enviar sale al volver la red', async () => {
    const { user } = await abre()
    corta()
    await escribe(user, 'remo t 2x10 55')
    await user.click(linea('Remo T'))
    await user.click(boton('Más Kg, todas'))
    expect(limpio(linea('Remo T').textContent)).toContain('2 × 10 · 57,5 kg')
    servidor()
    Object.defineProperty(navigator, 'onLine', { value: true, configurable: true })
    await act(async () => window.dispatchEvent(new Event('online')))
    await waitFor(() => expect(hechas()).toEqual(Array(2).fill(['Remo T', 10, 57.5])))
  })

  it('una serie que el servidor no quiere se quita y se dice', async () => {
    const { user } = await abre()
    api.logSet.mockRejectedValueOnce(Object.assign(new Error(), { status: 422 }))
    await escribe(user, 'dominadas 1x10')
    expect(await screen.findByText('Una serie no se ha podido guardar. Apúntala otra vez')).toBeVisible()
    expect(readQueue()).toEqual([])
  })
})

describe('dictar', () => {
  const graba = () => {
    let acaba
    const done = new Promise((r) => (acaba = r))
    startRecording.mockResolvedValue({ stop: () => acaba(new Blob(['x'])), done })
  }

  it('dos toques: el entreno entero', async () => {
    graba()
    api.hearWorkout.mockResolvedValue({ transcript: 'Dominadas quince, quince, doce y diez. Remo T cuatro de diez con cincuenta y cinco.' })
    const { user } = await abre()
    await user.click(boton('Dictar entreno'))
    expect(await screen.findByText('Escuchando… 0:00')).toBeVisible()
    await user.click(boton('Terminar y apuntar'))
    await waitFor(() => expect(bd.sets).toHaveLength(8))
    expect(screen.getByRole('status')).toHaveTextContent('2 ejercicios apuntados')
  })

  it('si se corta la conexión, reintentar no te hace repetirlo', async () => {
    graba()
    api.hearWorkout.mockRejectedValueOnce(new TypeError()).mockResolvedValueOnce({ transcript: 'remo t 4x10 55' })
    const { user } = await abre()
    await user.click(boton('Dictar entreno'))
    await user.click(await screen.findByRole('button', { name: 'Terminar y apuntar' }))
    expect(await screen.findByText('Se cortó la conexión')).toBeVisible()
    await user.click(boton('Reintentar'))
    await waitFor(() => expect(bd.sets).toHaveLength(4))
    expect(startRecording).toHaveBeenCalledTimes(1)
  })

  it('lo que no se entiende queda escrito, para terminarlo a mano', async () => {
    graba()
    api.hearWorkout.mockResolvedValue({ transcript: 'hoy he hecho poca cosa' })
    const { user } = await abre()
    await user.click(boton('Dictar entreno'))
    await user.click(await screen.findByRole('button', { name: 'Terminar y apuntar' }))
    await waitFor(() => expect(casilla()).toHaveValue('hoy he hecho poca cosa'))
  })

  it('sin permiso para el micrófono, se dice', async () => {
    startRecording.mockRejectedValue(Object.assign(new Error(), { name: 'NotAllowedError' }))
    const { user } = await abre()
    await user.click(boton('Dictar entreno'))
    expect(await screen.findByText('Sin permiso para el micrófono')).toBeVisible()
  })
})

describe('este entreno', () => {
  beforeEach(() => servidor([remo(10, 55)]))

  it('la duración y la fecha se guardan al cerrar', async () => {
    const { user } = await abre()
    await user.click(boton('Fecha y duración'))
    await user.type(screen.getByLabelText('Duración en minutos'), '50')
    fireEvent.change(screen.getByLabelText('Fecha'), { target: { value: '2026-01-05' } })
    await user.click(boton('Hecho'))
    await waitFor(() => expect(bd).toMatchObject({ date: '2026-01-05', duration_seconds: 3000 }))
    await user.click(boton('Deshacer'))
    await waitFor(() => expect(bd).toMatchObject({ date: HOY, duration_seconds: null }))
  })

  it('cerrarla sin tocar nada no manda nada', async () => {
    const { user } = await abre()
    await user.click(boton('Fecha y duración'))
    await user.click(boton('Hecho'))
    expect(api.patchWorkout).not.toHaveBeenCalled()
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
  })

  it('borrarlo se deshace; al salir, ya no', async () => {
    const { user, onExit } = await abre()
    await user.click(boton('Fecha y duración'))
    await user.click(boton('Borrar entreno'))
    expect(screen.getByText('Entreno borrado')).toBeVisible()
    await user.click(boton('Deshacer'))
    expect(linea('Remo T')).toBeVisible()
    await user.click(boton('Fecha y duración'))
    await user.click(boton('Borrar entreno'))
    await user.click(boton('Volver'))
    await waitFor(() => expect(onExit).toHaveBeenCalled())
    expect(api.deleteWorkout).toHaveBeenCalledWith(1)
  })
})

describe('salir', () => {
  it('sin haber apuntado nada no deja un entreno vacío', async () => {
    const { user, onExit } = await abre()
    await user.click(boton('Volver'))
    await waitFor(() => expect(onExit).toHaveBeenCalled())
    expect(api.deleteEmptyWorkout).toHaveBeenCalledWith(1)
  })

  it('con algo apuntado no borra nada', async () => {
    servidor([remo(10, 55)])
    const { user, onExit } = await abre()
    await user.click(boton('Volver'))
    await waitFor(() => expect(onExit).toHaveBeenCalled())
    expect(api.deleteEmptyWorkout).not.toHaveBeenCalled()
  })

  it('lo quitado con «Deshacer» a la vista sale al irte', async () => {
    servidor([remo(10, 55), { exercise_name: 'Dominadas', reps: 10 }])
    const { user } = await abre()
    await user.click(linea('Remo T'))
    await user.click(boton('Quitar Remo T del entreno'))
    await user.click(boton('Volver'))
    await waitFor(() => expect(hechas()).toEqual([['Dominadas', 10, null]]))
  })
})

// Desde la pestaña Entreno (#526).
describe('abrirla ya haciendo algo', () => {
  it('escuchando: un toque desde la lista, y lo oído usa tus ejercicios aunque lleguen después', async () => {
    let acaba
    let llegan
    startRecording.mockResolvedValue({ stop: () => acaba(new Blob(['x'])), done: new Promise((r) => (acaba = r)) })
    api.usualExercises.mockImplementation(() => new Promise((r) => (llegan = r)))
    api.hearWorkout.mockResolvedValue({ transcript: 'remo t cuatro de diez con cincuenta y cinco' })
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
    render(<Entrenando workoutId={1} onExit={vi.fn()} dictar />)
    expect(await screen.findByText('Escuchando… 0:00')).toBeVisible()
    expect(startRecording).toHaveBeenCalledTimes(1)
    await act(async () => llegan(MIOS))
    await user.click(boton('Terminar y apuntar'))
    await waitFor(() => expect(hechas()).toEqual(Array(4).fill(['Remo T', 10, 55])))
  })

  it('repitiendo otro día: lo suyo, menos lo que ya está hoy, y se deshace', async () => {
    servidor([remo(12, 60)])
    const { user } = await abre({
      repetir: [
        { id: 1, kind: 'strength', exercise_name: 'Remo T', reps: 10, weight: 55 },
        { id: 2, kind: 'strength', exercise_name: 'Dominadas', reps: 12, weight: null },
        { id: 3, kind: 'strength', exercise_name: 'Dominadas', reps: 10, weight: null },
      ],
    })
    await waitFor(() => expect(hechas()).toEqual([['Remo T', 12, 60], ['Dominadas', 12, null], ['Dominadas', 10, null]]))
    expect(screen.getByRole('status')).toHaveTextContent('1 ejercicio apuntado')
    await user.click(boton('Deshacer'))
    await waitFor(() => expect(hechas()).toEqual([['Remo T', 12, 60]]))
  })
})

describe('lo que contaste al chat', () => {
  const tramo = (extra) => ({ id: 7, kind: 'run', label: null, minutes: [45, 45], duration_exact: true, speed_kmh: null, distance_km: 5, incline_pct: null, note: null, ...extra })

  it('se lee arriba: qué, cuánto y la nota, una cosa por línea', async () => {
    servidor([], { blocks: [tramo(), tramo({ id: 8, kind: 'strength', label: 'tren superior', distance_km: null, note: 'Jalón 4×90; curl 4×10×20' })] })
    await abre()
    const filas = within(screen.getByRole('list', { name: 'Lo que contaste al chat' })).getAllByRole('listitem')
    expect(filas[0]).toHaveTextContent('Correr45 min · 5 km')
    expect(filas[1].querySelector('.ent-detalle').textContent).toBe('Jalón 4×90\ncurl 4×10×20')
    expect(screen.getByText('Otros que haces')).toBeVisible()
    expect(screen.getByText(/90 min/)).toBeVisible()
  })

  it('sale en «Este entreno» con su duración, y mirarla no la guarda', async () => {
    servidor([], { blocks: [tramo()] })
    const { user } = await abre()
    await user.click(boton('Fecha y duración'))
    expect(screen.getByLabelText('Duración en minutos')).toHaveValue('45')
    await user.click(boton('Hecho'))
    expect(api.patchWorkout).not.toHaveBeenCalled()
  })
})

describe('«Repetir hoy», en Este entreno', () => {
  it('en el de otro día con series; en el de hoy, no', async () => {
    servidor([remo(10, 55)], { date: '2026-01-05' })
    const onRepetir = vi.fn().mockResolvedValue()
    const { user, unmount } = await abre({ onRepetir })
    await user.click(boton('Fecha y duración'))
    await user.click(boton('Repetir hoy'))
    expect(onRepetir).toHaveBeenCalledWith(expect.objectContaining({ id: 1 }))
    unmount()

    olvidarConocidos()
    servidor([remo(10, 55)])
    const hoy = await abre({ onRepetir })
    await hoy.user.click(boton('Fecha y duración'))
    expect(screen.queryByRole('button', { name: 'Repetir hoy' })).not.toBeInTheDocument()
  })
})
