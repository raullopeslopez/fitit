import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('./api.js', () => ({
  deleteSet: vi.fn(),
  editSet: vi.fn(),
  getWorkout: vi.fn(),
  logSet: vi.fn(),
  patchWorkout: vi.fn(),
}))

import { deleteSet, editSet, getWorkout, logSet, patchWorkout } from './api.js'
import {
  alEnviar,
  cancelarBorrado,
  conCambios,
  conocer,
  corregirEntreno,
  corregirSerie,
  enviar,
  olvidarConocidos,
  quitarSerie,
  soltarBorrados,
} from './cambios.js'
import { enqueueSet, forgetWorkout, readQueue } from './offline.js'

const serie = (id, extra = {}) => ({
  id,
  exercise_id: 1,
  exercise_name: 'Remo T',
  kind: 'strength',
  reps: 10,
  weight: 55,
  rpe: 8,
  note: 'lento',
  duration_seconds: null,
  distance: null,
  client_id: null,
  ...extra,
})
const entreno = (sets, extra = {}) => ({ id: 1, date: '2026-12-25', name: null, duration_seconds: null, sets, ...extra })
const sinRed = () => Object.assign(new TypeError('Failed to fetch'))
const rechazo = () => Object.assign(new Error('no'), { status: 422 })
const guardado = () => JSON.parse(localStorage.getItem('fitit_set_changes') ?? '[]')

beforeEach(() => {
  localStorage.clear()
  olvidarConocidos()
  vi.resetAllMocks()
  editSet.mockImplementation((id, body) => Promise.resolve({ ...serie(id), ...body }))
  deleteSet.mockResolvedValue(null)
  patchWorkout.mockImplementation((id, f) => Promise.resolve(entreno([], f)))
})

describe('corregir una serie', () => {
  it('se ve antes de que el servidor conteste', () => {
    const w = entreno([serie(1), serie(2)])
    corregirSerie(1, w.sets[1], { weight: 60 })
    expect(conCambios(w).sets.map((s) => s.weight)).toEqual([55, 60])
  })

  it('manda la serie entera: el PATCH la sustituye y no puede perder la nota', async () => {
    const w = entreno([serie(1)])
    conocer(w)
    corregirSerie(1, w.sets[0], { weight: 60 })
    await enviar()
    expect(editSet).toHaveBeenCalledWith(1, {
      exercise_name: 'Remo T',
      kind: 'strength',
      reps: 10,
      weight: 60,
      rpe: 8,
      note: 'lento',
      duration_seconds: null,
      distance: null,
    })
    expect(guardado()).toEqual([])
  })

  it('varios toques seguidos son una corrección, no varias', async () => {
    const w = entreno([serie(1)])
    conocer(w)
    corregirSerie(1, w.sets[0], { weight: 57.5 })
    corregirSerie(1, w.sets[0], { weight: 60 })
    corregirSerie(1, w.sets[0], { reps: 8 })
    await enviar()
    expect(editSet).toHaveBeenCalledTimes(1)
    expect(editSet.mock.calls[0][1]).toMatchObject({ weight: 60, reps: 8 })
  })

  it('sin red se queda en el móvil y sale después', async () => {
    const w = entreno([serie(1)])
    conocer(w)
    editSet.mockRejectedValueOnce(sinRed())
    corregirSerie(1, w.sets[0], { weight: 60 })
    await enviar()
    expect(guardado()).toHaveLength(1)
    await enviar()
    expect(guardado()).toEqual([])
  })

  it('lo que se corrige mientras la anterior viaja sale en la vuelta siguiente', async () => {
    const w = entreno([serie(1)])
    conocer(w)
    let contesta
    editSet.mockImplementationOnce((id, body) => new Promise((r) => (contesta = () => r({ ...serie(id), ...body }))))
    corregirSerie(1, w.sets[0], { weight: 60 })
    const ida = enviar()
    await vi.waitFor(() => expect(contesta).toBeTypeOf('function'))
    corregirSerie(1, w.sets[0], { weight: 65 })
    contesta()
    await ida
    expect(editSet.mock.calls.map((c) => c[1].weight)).toEqual([60, 65])
    expect(guardado()).toEqual([])
  })

  it('una serie aún sin enviar se corrige cuando el servidor la devuelve con su id', async () => {
    enqueueSet({ tmpId: 'tmp-1', workoutId: 1, payload: { exercise_name: 'Remo T', kind: 'strength', reps: 10, weight: 55, client_id: 'c1' } })
    const w = entreno([])
    conocer(w)
    const [pendiente] = conCambios(w).sets
    corregirSerie(1, pendiente, { weight: 60 })
    expect(conCambios(w).sets[0]).toMatchObject({ pending: true, weight: 60 })

    logSet.mockResolvedValue(entreno([serie(9, { client_id: 'c1' })]))
    await enviar()
    expect(readQueue()).toEqual([])
    expect(editSet).toHaveBeenCalledWith(9, expect.objectContaining({ weight: 60 }))
  })

  it('la que el servidor rechaza se suelta y se dice', async () => {
    const w = entreno([serie(1)])
    conocer(w)
    const oido = vi.fn()
    const dejar = alEnviar(oido)
    editSet.mockRejectedValueOnce(rechazo())
    corregirSerie(1, w.sets[0], { weight: 5000 })
    await enviar()
    dejar()
    expect(guardado()).toEqual([])
    expect(oido).toHaveBeenCalledWith(expect.objectContaining({ rechazado: true }))
  })
})

describe('quitar una serie', () => {
  it('deja de verse, y no se borra mientras se pueda deshacer', async () => {
    const w = entreno([serie(1), serie(2)])
    conocer(w)
    quitarSerie(1, w.sets[0])
    expect(conCambios(w).sets.map((s) => s.id)).toEqual([2])
    await enviar()
    expect(deleteSet).not.toHaveBeenCalled()
    cancelarBorrado(1, w.sets[0])
    expect(conCambios(w).sets.map((s) => s.id)).toEqual([1, 2])
  })

  it('se borra al soltarla', async () => {
    const w = entreno([serie(1)])
    conocer(w)
    quitarSerie(1, w.sets[0])
    soltarBorrados()
    await enviar()
    expect(deleteSet).toHaveBeenCalledWith(1)
    expect(guardado()).toEqual([])
  })

  it('ya no estaba: es lo que se pedía, no un fallo', async () => {
    const w = entreno([serie(1)])
    conocer(w)
    const oido = vi.fn()
    const dejar = alEnviar(oido)
    deleteSet.mockRejectedValueOnce(Object.assign(new Error(), { status: 404 }))
    quitarSerie(1, w.sets[0])
    soltarBorrados()
    await enviar()
    dejar()
    expect(guardado()).toEqual([])
    expect(oido).not.toHaveBeenCalledWith(expect.objectContaining({ rechazado: true }))
  })
})

describe('el entreno', () => {
  it('la fecha y la duración se ven ya, y salen cuando haya red', async () => {
    const w = entreno([serie(1)])
    conocer(w)
    patchWorkout.mockRejectedValueOnce(sinRed())
    corregirEntreno(1, { duration_seconds: 2700 })
    corregirEntreno(1, { date: '2026-12-24' })
    expect(conCambios(w)).toMatchObject({ date: '2026-12-24', duration_seconds: 2700 })
    await enviar()
    expect(guardado()).toHaveLength(1)
    await enviar()
    expect(patchWorkout).toHaveBeenLastCalledWith(1, { duration_seconds: 2700, date: '2026-12-24' })
    expect(guardado()).toEqual([])
  })
})

describe('de dónde se venía', () => {
  it('una corrección de otro entreno pregunta por él antes de salir', async () => {
    getWorkout.mockResolvedValue(entreno([serie(1)]))
    corregirSerie(1, serie(1), { weight: 60 })
    await enviar()
    expect(getWorkout).toHaveBeenCalledWith(1)
    expect(editSet).toHaveBeenCalledTimes(1)
  })

  it('si el entreno ya no existe, no se debe nada', async () => {
    getWorkout.mockRejectedValue(Object.assign(new Error(), { status: 404 }))
    corregirSerie(1, serie(1), { weight: 60 })
    await enviar()
    expect(guardado()).toEqual([])
  })

  it('olvidar un entreno se lleva sus correcciones', () => {
    corregirSerie(1, serie(1), { weight: 60 })
    corregirSerie(2, serie(5), { weight: 60 })
    forgetWorkout(1)
    expect(guardado().map((c) => c.workoutId)).toEqual([2])
  })

  it('las respuestas de «¿cuántas te quedaban?» de la versión anterior no se pierden', async () => {
    localStorage.setItem('fitit_rir_outbox', JSON.stringify([{ workoutId: 1, setId: 1, rpe: 9 }]))
    conocer(entreno([serie(1)]))
    await enviar()
    expect(editSet).toHaveBeenCalledWith(1, expect.objectContaining({ rpe: 9, weight: 55 }))
    expect(localStorage.getItem('fitit_rir_outbox')).toBeNull()
  })
})

describe('las series', () => {
  it('salen en orden y se paran en la primera sin señal', async () => {
    for (const n of [1, 2]) enqueueSet({ tmpId: `t${n}`, workoutId: 1, payload: { exercise_name: 'Remo T', reps: n } })
    logSet.mockRejectedValueOnce(sinRed())
    await enviar()
    expect(logSet).toHaveBeenCalledTimes(1)
    expect(readQueue()).toHaveLength(2)
  })

  it('la rechazada se suelta, se dice y no frena a la siguiente', async () => {
    const oido = vi.fn()
    const dejar = alEnviar(oido)
    for (const n of [1, 2]) enqueueSet({ tmpId: `t${n}`, workoutId: 1, payload: { exercise_name: 'Remo T', reps: n } })
    logSet.mockRejectedValueOnce(rechazo()).mockResolvedValueOnce(entreno([serie(1)]))
    await enviar()
    dejar()
    expect(readQueue()).toEqual([])
    expect(oido).toHaveBeenCalledWith(expect.objectContaining({ rechazado: true }))
    expect(oido).toHaveBeenCalledWith(expect.objectContaining({ workout: expect.objectContaining({ id: 1 }) }))
  })
})
