import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import Entrenando from './Entrenando.jsx'
import * as api from './api.js'
import { olvidarConocidos } from './cambios.js'
import { foodDayIso } from './food.js'
import { fold } from './format.js'
import { setRestSeconds } from './prefs.js'

vi.mock('./api.js')
vi.mock('./platform/recorder.js', () => ({ canRecord: () => true, startRecording: vi.fn() }))
vi.mock('./platform/wakelock.js', () => ({ holdScreenAwake: vi.fn(() => () => {}) }))

// Editar, juntar y borrar un ejercicio sin salir de Entrenando (#520).
//
// El servidor de mentira se comporta como el de verdad en lo que aquí importa:
// busca el ejercicio de una serie por su nombre y, si no lo tiene, lo crea. Así,
// un nombre viejo que se escape de la pantalla deja un ejercicio de más en `bd`.
let bd
let siguiente
const HOY = foodDayIso()
const sinRed = () => Object.assign(new TypeError('Failed to fetch'))
const buscar = (name) => bd.ejercicios.find((e) => fold(e.name) === fold(name))
const crear = (name, extra = {}) => {
  siguiente += 1
  const e = { id: siguiente, name, kind: 'strength', muscle_group: null, note: null, antes: 0, ...extra }
  bd.ejercicios.push(e)
  return e
}
const series = (e) => e.antes + bd.sets.filter((s) => s.exercise_id === e.id).length
const pub = (s) => {
  const e = bd.ejercicios.find((x) => x.id === s.exercise_id)
  return { ...s, exercise_name: e.name, kind: e.kind, muscle_group: e.muscle_group }
}
const entreno = () => ({ id: 1, date: HOY, name: null, duration_seconds: null, duration_stated: false, sets: bd.sets.map(pub) })
const ficha = (e) => ({ id: e.id, name: e.name, kind: e.kind, muscle_group: e.muscle_group, note: e.note, set_count: series(e) })
const nombres = () => bd.ejercicios.map((e) => e.name)
const meter = (s) => {
  siguiente += 1
  const e = buscar(s.exercise_name) ?? crear(s.exercise_name, { kind: s.kind ?? 'strength' })
  bd.sets.push({ id: siguiente, exercise_id: e.id, client_id: s.client_id ?? null, reps: s.reps ?? null, weight: s.weight ?? null, duration_seconds: s.duration_seconds ?? null, distance: s.distance ?? null, rpe: null, note: null })
}
const remo = (reps = 10, weight = 55) => ({ exercise_name: 'Remo T', reps, weight })

function servidor(sets = []) {
  siguiente = 10
  bd = { ejercicios: [], sets: [] }
  crear('Remo T', { muscle_group: 'Espalda', note: 'Pecho apoyado', antes: 126 })
  crear('Remo en T', { muscle_group: 'Espalda', antes: 12 })
  crear('Remo sentado', { muscle_group: 'Pecho', antes: 42 })
  crear('Cinta', { kind: 'cardio', antes: 31 })
  sets.forEach(meter)
  api.getWorkout.mockImplementation(async () => entreno())
  api.usualExercises.mockImplementation(async () =>
    bd.ejercicios.map((e) => ({
      ...ficha(e),
      set_count: undefined,
      last_date: e.antes ? '2026-01-02' : null,
      last_sets: !e.antes ? [] : e.kind === 'cardio' ? [{ duration_seconds: 1200, distance: null }] : [{ reps: 15, weight: 40 }],
      best_by_reps: [],
    })),
  )
  api.listExercises.mockImplementation(async () => bd.ejercicios.map(ficha))
  api.logSet.mockImplementation(async (_, s) => {
    meter(s)
    return entreno()
  })
  api.editSet.mockImplementation(async (id, { exercise_name, ...campos }) => {
    const s = bd.sets.find((x) => x.id === id)
    Object.assign(s, campos, { exercise_id: (buscar(exercise_name) ?? crear(exercise_name)).id })
    return pub(s)
  })
  api.deleteSet.mockImplementation(async (id) => {
    bd.sets = bd.sets.filter((s) => s.id !== id)
    return null
  })
  api.patchWorkout.mockImplementation(async () => entreno())
  api.createExercise.mockImplementation(async (campos) => ficha(buscar(campos.name) ?? crear(campos.name, campos)))
  api.updateExercise.mockImplementation(async (id, campos) => {
    const e = bd.ejercicios.find((x) => x.id === id)
    const otro = campos.name && buscar(campos.name)
    if (otro && otro !== e) throw Object.assign(new Error(), { status: 409, detail: { exercise: ficha(otro) } })
    return ficha(Object.assign(e, campos))
  })
  api.mergeExercise.mockImplementation(async (sale, queda) => {
    const [a, b] = [sale, queda].map((id) => bd.ejercicios.find((e) => e.id === id))
    bd.sets.forEach((s) => s.exercise_id === sale && (s.exercise_id = queda))
    b.antes += a.antes
    b.note = b.note || a.note
    bd.ejercicios = bd.ejercicios.filter((e) => e !== a)
    return ficha(b)
  })
  api.deleteExercise.mockImplementation(async (id) => {
    bd.sets = bd.sets.filter((s) => s.exercise_id !== id)
    bd.ejercicios = bd.ejercicios.filter((e) => e.id !== id)
    return null
  })
}

async function abre() {
  const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
  render(<Entrenando workoutId={1} onExit={vi.fn()} />)
  await screen.findByRole('list', { name: 'Lo de este entreno' }).catch(() => {})
  await waitFor(() => expect(api.usualExercises).toHaveBeenCalled())
  await quieto()
  return user
}
const quieto = () => act(() => vi.advanceTimersByTimeAsync(50))
const boton = (name) => screen.getByRole('button', { name })
const marcador = () => within(screen.getByRole('dialog', { name: /Remo|Hip/ }))
const hoja = () => within(document.querySelector('.sheet'))
const cerrada = () => expect(document.querySelector('.sheet')).toBeNull()
const linea = (nombre) => within(screen.getByRole('list', { name: 'Lo de este entreno' })).getByRole('button', { name: new RegExp(`^${nombre}`), expanded: undefined })
const limpio = (t) => t.replaceAll('\u00a0', ' ').replaceAll('\u2060', '')

// Del marcador de Remo T, con dos series hechas, a su hoja: un toque.
async function enMarcador(user) {
  await user.click(linea('Remo T'))
  await user.click(boton('Añadir serie'))
}
async function abreHoja(user) {
  await enMarcador(user)
  await user.click(marcador().getByRole('button', { name: 'Editar Remo T' }))
  await quieto()
}
const escribe = async (user, campo, texto) => {
  const el = hoja().getByLabelText(campo)
  await user.clear(el)
  if (texto) await user.type(el, texto)
}

beforeEach(() => {
  vi.resetAllMocks()
  localStorage.clear()
  olvidarConocidos()
  vi.useFakeTimers({ shouldAdvanceTime: true })
  servidor([remo(), remo()])
})
afterEach(async () => {
  await quieto()
  vi.useRealTimers()
  Object.defineProperty(navigator, 'onLine', { value: true, configurable: true })
})

describe('cambiar el nombre, la nota y el músculo', () => {
  it('se renombra sin perder lo puesto ni parar el descanso', async () => {
    setRestSeconds(90)
    const user = await abre()
    await enMarcador(user)
    await user.click(boton('Apuntar serie 3'))
    await user.click(boton('Más reps'))
    await user.click(marcador().getByRole('button', { name: 'Editar Remo T' }))
    await escribe(user, 'Nombre', 'remo en punta')
    await user.click(boton('Hecho'))
    cerrada()
    expect(marcador().getByRole('heading', { name: /Remo en punta/ })).toBeVisible()
    expect(screen.getByLabelText('reps')).toHaveValue('11')
    expect(screen.getByRole('timer')).toBeVisible()
    expect(screen.getByRole('status')).toHaveTextContent('Cambiado')
    await quieto()
    expect(nombres()).toEqual(['Remo en punta', 'Remo en T', 'Remo sentado', 'Cinta'])
  })

  it('después, apuntar y corregir no levantan el ejercicio viejo', async () => {
    const user = await abre()
    await abreHoja(user)
    await escribe(user, 'Nombre', 'Remo en punta')
    await user.click(boton('Hecho'))
    await quieto()
    await user.click(boton('Apuntar serie 3'))
    await user.click(boton(/^Corregir serie 1/))
    await user.click(boton('Más kg'))
    await quieto()
    expect(nombres()).toEqual(['Remo en punta', 'Remo en T', 'Remo sentado', 'Cinta'])
    expect(entreno().sets.map((s) => [s.exercise_name, s.weight])).toEqual([
      ['Remo en punta', 57.5],
      ['Remo en punta', 55],
      ['Remo en punta', 55],
    ])
  })

  it('ni deshacer algo de antes', async () => {
    const user = await abre()
    await user.click(linea('Remo T'))
    await user.click(boton('Más Reps, todas'))
    await user.click(boton('Editar Remo T'))
    await escribe(user, 'Nombre', 'Remo en punta')
    await user.click(boton('Hecho'))
    await quieto()
    await user.click(boton('Más Reps, todas'))
    await user.click(boton('Deshacer'))
    await quieto()
    expect(nombres()).not.toContain('Remo T')
    expect(entreno().sets.map((s) => [s.exercise_name, s.reps])).toEqual([
      ['Remo en punta', 10],
      ['Remo en punta', 10],
    ])
  })

  it('lo que se apunta mientras el servidor contesta sale con el nombre nuevo', async () => {
    const user = await abre()
    await abreHoja(user)
    const de = api.updateExercise.getMockImplementation()
    let contesta
    api.updateExercise.mockImplementation(async (...x) => {
      await new Promise((r) => (contesta = r))
      return de(...x)
    })
    await escribe(user, 'Nombre', 'Remo en punta')
    await user.click(boton('Hecho'))
    await quieto()
    await user.click(boton('Apuntar serie 3'))
    await quieto()
    expect(bd.sets).toHaveLength(2)
    await act(async () => contesta())
    await quieto()
    expect(nombres()).toEqual(['Remo en punta', 'Remo en T', 'Remo sentado', 'Cinta'])
    expect(bd.sets).toHaveLength(3)
  })

  it('nota y músculo van en la misma petición, y «Deshacer» devuelve los dos', async () => {
    const user = await abre()
    await abreHoja(user)
    await escribe(user, 'Nota', 'Asiento en 4')
    await user.click(hoja().getByRole('radio', { name: 'Hombro' }))
    await user.click(boton('Hecho'))
    await quieto()
    expect(api.updateExercise).toHaveBeenCalledTimes(1)
    expect(buscar('Remo T')).toMatchObject({ note: 'Asiento en 4', muscle_group: 'Hombro' })
    expect(marcador().getByText('Asiento en 4')).toBeVisible()
    await user.click(boton('Deshacer'))
    await quieto()
    expect(buscar('Remo T')).toMatchObject({ note: 'Pecho apoyado', muscle_group: 'Espalda' })
    expect(marcador().getByText('Pecho apoyado')).toBeVisible()
  })

  it('vaciar la nota la quita, y vaciar el nombre lo deja como estaba', async () => {
    const user = await abre()
    await abreHoja(user)
    await escribe(user, 'Nota', '')
    await escribe(user, 'Nombre', '')
    await user.click(boton('Hecho'))
    await quieto()
    expect(buscar('Remo T')).toMatchObject({ note: null })
  })

  it('cerrarla sin tocar nada no manda ni dice nada', async () => {
    const user = await abre()
    await abreHoja(user)
    await user.click(document.querySelector('.sheet-scrim'))
    cerrada()
    expect(api.updateExercise).not.toHaveBeenCalled()
    expect(screen.queryByText('Cambiado')).toBeNull()
  })

  it('el cardio se edita desde su línea: es lo mismo, sin músculo', async () => {
    meter({ exercise_name: 'Cinta', kind: 'cardio', duration_seconds: 1500, distance: 3 })
    const user = await abre()
    await user.click(linea('Cinta'))
    await user.click(boton('Editar Cinta'))
    await quieto()
    expect(hoja().queryByRole('radiogroup')).toBeNull()
    await escribe(user, 'Nombre', 'Cinta inclinada')
    await user.keyboard('{Enter}')
    cerrada()
    expect(linea('Cinta inclinada')).toHaveAttribute('aria-expanded', 'true')
  })
})

describe('juntar', () => {
  it('ofrece el que parece el mismo y se queda el que más series tiene', async () => {
    const user = await abre()
    await abreHoja(user)
    await user.click(hoja().getByRole('button', { name: 'Juntar con Remo en T 12 series' }))
    expect(hoja().getByRole('heading', { name: 'Juntarlos en Remo T' })).toBeVisible()
    expect(hoja().getByText('128 series')).toBeVisible()
    expect(hoja().getByText('No se puede deshacer.')).toBeVisible()
    await user.click(boton('Juntar'))
    await quieto()
    expect(nombres()).toEqual(['Remo T', 'Remo sentado', 'Cinta'])
    expect(series(buscar('Remo T'))).toBe(140)
  })

  it('escrito a mano, se queda el nombre que has dicho, con las series de hoy', async () => {
    meter({ exercise_name: 'Remo sentado', reps: 12, weight: 60 })
    const user = await abre()
    await abreHoja(user)
    await escribe(user, 'Nombre', 'remo sentado')
    await user.click(boton('Hecho'))
    expect(hoja().getByRole('heading', { name: 'Ya tienes Remo sentado' })).toBeVisible()
    expect(hoja().getByText('Contarán en Pecho. No se puede deshacer.')).toBeVisible()
    await user.click(boton('Juntar'))
    await act(() => vi.advanceTimersByTimeAsync(2000))
    cerrada()
    expect(marcador().getByRole('heading', { name: /Remo sentado/ })).toBeVisible()
    expect(boton('Apuntar serie 4')).toBeVisible()
    expect(screen.getByRole('status')).toHaveTextContent('Juntados')
    expect(screen.queryByRole('button', { name: 'Deshacer' })).toBeNull()
    expect(nombres()).toEqual(['Remo en T', 'Remo sentado', 'Cinta'])
    expect(buscar('Remo sentado').note).toBe('Pecho apoyado')
  })

  it('al escribir salen los que encajan', async () => {
    const user = await abre()
    await abreHoja(user)
    await escribe(user, 'Nombre', 'remo sen')
    expect(hoja().getAllByRole('button', { name: /^Juntar con/ }).map((b) => b.textContent)).toEqual(['Juntar con Remo sentado 42 series'])
  })

  it('arrepentirse devuelve el nombre que tenía', async () => {
    const user = await abre()
    await abreHoja(user)
    await escribe(user, 'Nombre', 'Remo sentado')
    await user.click(boton('Hecho'))
    await user.click(boton('Cancelar'))
    expect(hoja().getByLabelText('Nombre')).toHaveValue('Remo T')
    await user.click(boton('Hecho'))
    cerrada()
    expect(api.mergeExercise).not.toHaveBeenCalled()
  })

  it('cardio y fuerza no se juntan', async () => {
    const user = await abre()
    await abreHoja(user)
    await escribe(user, 'Nombre', 'cinta')
    await user.click(boton('Hecho'))
    expect(hoja().getByRole('heading', { name: 'Ya tienes Cinta, de cardio' })).toBeVisible()
    await user.click(boton('Otro nombre'))
    expect(hoja().getByLabelText('Nombre')).toHaveValue('Remo T')
  })

  it('si falla, la pregunta sigue ahí y nada ha cambiado', async () => {
    const user = await abre()
    await abreHoja(user)
    await user.click(hoja().getByRole('button', { name: /^Juntar con Remo en T/ }))
    api.mergeExercise.mockRejectedValueOnce(sinRed())
    await user.click(boton('Juntar'))
    await quieto()
    expect(hoja().getByRole('alert')).toHaveTextContent('No se ha guardado')
    expect(nombres()).toHaveLength(4)
    await user.click(boton('Juntar'))
    await quieto()
    expect(nombres()).toEqual(['Remo T', 'Remo sentado', 'Cinta'])
  })
})

describe('borrar', () => {
  it('dice cuántas series se van, y al borrarlo vuelve a la lista', async () => {
    const user = await abre()
    await abreHoja(user)
    await user.click(boton('Borrar ejercicio'))
    expect(hoja().getByRole('heading', { name: '¿Borrar Remo T y sus 128 series?' })).toBeVisible()
    expect(hoja().getByText('De todos tus entrenos. No se puede deshacer.')).toBeVisible()
    await user.click(boton('Borrar'))
    await quieto()
    cerrada()
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(screen.getByRole('status')).toHaveTextContent('Remo T borrado')
    expect(screen.queryByRole('button', { name: 'Deshacer' })).toBeNull()
    expect(screen.queryByText('Remo T')).toBeNull()
    expect(nombres()).toEqual(['Remo en T', 'Remo sentado', 'Cinta'])
  })

  it('o sólo de este entreno, que se deshace y no toca el ejercicio', async () => {
    const user = await abre()
    await abreHoja(user)
    await user.click(boton('Borrar ejercicio'))
    await user.click(boton('Solo de este entreno'))
    await quieto()
    expect(screen.getByRole('status')).toHaveTextContent('Remo T quitado')
    await user.click(boton('Deshacer'))
    await quieto()
    expect(limpio(linea('Remo T').textContent)).toContain('2 × 10 · 55 kg')
    expect(api.deleteExercise).not.toHaveBeenCalled()
  })

  it('cuenta también lo que aún no ha salido del móvil', async () => {
    const user = await abre()
    await enMarcador(user)
    const de = api.logSet.getMockImplementation()
    api.logSet.mockRejectedValue(sinRed())
    await user.click(boton('Apuntar serie 3'))
    await user.click(marcador().getByRole('button', { name: 'Editar Remo T' }))
    await quieto()
    await user.click(boton('Borrar ejercicio'))
    expect(hoja().getByRole('heading', { name: '¿Borrar Remo T y sus 129 series?' })).toBeVisible()
    await user.click(boton('Borrar'))
    api.logSet.mockImplementation(de)
    await quieto()
    await act(async () => window.dispatchEvent(new Event('online')))
    await quieto()
    expect(nombres()).not.toContain('Remo T')
  })
})

describe('uno nuevo, todavía sin series', () => {
  const crearlo = async (user) => {
    await user.type(screen.getByLabelText('Escribe o dicta tu entreno'), 'hip thrust')
    await user.click(boton('Crear «Hip thrust»'))
    await user.click(marcador().getByRole('button', { name: 'Editar Hip thrust' }))
    await quieto()
  }

  it('no hay nada que borrar; el músculo y la nota esperan a la primera serie', async () => {
    const user = await abre()
    await crearlo(user)
    expect(screen.queryByRole('button', { name: 'Borrar ejercicio' })).toBeNull()
    await user.click(hoja().getByRole('radio', { name: 'Glúteo' }))
    await escribe(user, 'Nota', 'Con almohadilla')
    await user.click(boton('Hecho'))
    await quieto()
    expect(marcador().getByText('Con almohadilla')).toBeVisible()
    await user.click(boton('Apuntar serie 1'))
    await quieto()
    expect(buscar('Hip thrust')).toMatchObject({ muscle_group: 'Glúteo', note: 'Con almohadilla' })
    expect(nombres()).toHaveLength(5)
  })

  it('sólo el nombre no molesta al servidor', async () => {
    const user = await abre()
    await crearlo(user)
    await escribe(user, 'Nombre', 'Hip thrust banco')
    await user.click(boton('Hecho'))
    await quieto()
    expect(marcador().getByRole('heading', { name: /Hip thrust banco/ })).toBeVisible()
    expect(nombres()).toHaveLength(4)
  })

  it('si es uno que ya tienes, es ese', async () => {
    const user = await abre()
    await crearlo(user)
    await escribe(user, 'Nombre', 'remo sentado')
    await user.click(boton('Hecho'))
    await quieto()
    expect(marcador().getByRole('heading', { name: /Remo sentado/ })).toBeVisible()
    expect(api.updateExercise).not.toHaveBeenCalled()
  })
})

describe('cuando no se puede', () => {
  it('sin conexión se lee pero no se cambia', async () => {
    const user = await abre()
    Object.defineProperty(navigator, 'onLine', { value: false, configurable: true })
    await enMarcador(user)
    await user.click(marcador().getByRole('button', { name: 'Editar Remo T' }))
    expect(hoja().getByText('Sin conexión')).toBeVisible()
    expect(hoja().getByLabelText('Nombre')).toBeDisabled()
    expect(hoja().getByRole('radio', { name: 'Pecho' })).toBeDisabled()
    expect(boton('Borrar ejercicio')).toBeDisabled()
    await user.click(boton('Hecho'))
    cerrada()
    expect(screen.queryByText('Cambiado')).toBeNull()
  })

  it('si se corta al guardar, todo vuelve a estar como estaba y se puede reintentar', async () => {
    const user = await abre()
    await abreHoja(user)
    await escribe(user, 'Nombre', 'Remo en punta')
    await escribe(user, 'Nota', 'Asiento en 4')
    api.updateExercise.mockRejectedValueOnce(sinRed())
    await user.click(boton('Hecho'))
    await quieto()
    expect(marcador().getByRole('heading', { name: /Remo T/ })).toBeVisible()
    expect(marcador().getByText('Pecho apoyado')).toBeVisible()
    expect(screen.getByRole('status')).toHaveTextContent('No se ha guardado')
    await user.click(boton('Reintentar'))
    await quieto()
    expect(marcador().getByRole('heading', { name: /Remo en punta/ })).toBeVisible()
    expect(buscar('Remo en punta')).toMatchObject({ note: 'Asiento en 4' })
  })

  it('un nombre que ya existe y esta pantalla no conocía acaba en la misma pregunta', async () => {
    const user = await abre()
    await abreHoja(user)
    crear('Remo Pendlay', { muscle_group: 'Espalda', antes: 8 })
    await escribe(user, 'Nombre', 'Remo Pendlay')
    await user.click(boton('Hecho'))
    await quieto()
    expect(hoja().getByRole('heading', { name: 'Ya tienes Remo Pendlay' })).toBeVisible()
    expect(marcador().getByRole('heading', { name: /Remo T/ })).toBeInTheDocument()
  })
})
