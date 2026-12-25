import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('./platform/session.js', () => ({
  nativeSession: () => true,
  session: { avisarDescanso: vi.fn(() => Promise.resolve()), callarDescanso: vi.fn(() => Promise.resolve()) },
}))

import {
  ajustarDescanso,
  descansoDe,
  empezarDescanso,
  leerDescanso,
  quedan,
  quitarDescanso,
  renombrarDescanso,
} from './descanso.js'
import { session } from './platform/session.js'
import { setRestSeconds } from './prefs.js'

beforeEach(() => {
  localStorage.clear()
  vi.clearAllMocks()
  vi.useFakeTimers({ now: new Date('2026-12-25T11:00:00') })
})
afterEach(() => vi.useRealTimers())

describe('el descanso', () => {
  it('se calcula por la hora: el móvil dormido no lo frena', () => {
    empezarDescanso(1, 'Remo T')
    expect(quedan(leerDescanso())).toBe(90)
    vi.setSystemTime(new Date('2026-12-25T11:01:10'))
    expect(quedan(leerDescanso())).toBe(20)
    vi.setSystemTime(new Date('2026-12-25T11:01:31'))
    expect(leerDescanso()).toBeNull()
  })

  it('es uno para todo el entreno: la serie siguiente lo empieza de nuevo', () => {
    empezarDescanso(1, 'Remo T')
    vi.advanceTimersByTime(60_000)
    empezarDescanso(1, 'Dominadas')
    expect(leerDescanso()).toMatchObject({ ejercicio: 'Dominadas', total: 90 })
    expect(quedan(leerDescanso())).toBe(90)
  })

  it('lo que ajustas se recuerda en ese ejercicio y en ningún otro', () => {
    empezarDescanso(1, 'Remo T')
    ajustarDescanso(15)
    ajustarDescanso(15)
    expect(descansoDe('remo t')).toBe(120)
    expect(descansoDe('Dominadas')).toBe(90)
  })

  it('quitar más de lo que queda lo termina, sin recordar un descanso de cero', () => {
    empezarDescanso(1, 'Remo T')
    vi.advanceTimersByTime(80_000)
    expect(ajustarDescanso(-15)).toBeNull()
    expect(leerDescanso()).toBeNull()
    expect(descansoDe('Remo T')).toBe(75)
  })

  it('«Sin descanso» en Tú: no cuenta nada, tampoco lo recordado', () => {
    empezarDescanso(1, 'Remo T')
    ajustarDescanso(15)
    quitarDescanso()
    setRestSeconds(0)
    expect(empezarDescanso(1, 'Remo T')).toBeNull()
    expect(leerDescanso()).toBeNull()
  })

  it('el aviso del móvil va con él: se pone, se mueve y se quita', () => {
    const { fin } = empezarDescanso(1, 'Remo T')
    expect(session.avisarDescanso).toHaveBeenLastCalledWith(fin)
    ajustarDescanso(15)
    expect(session.avisarDescanso).toHaveBeenLastCalledWith(fin + 15_000)
    quitarDescanso()
    expect(session.callarDescanso).toHaveBeenCalled()
  })
})

describe('un ejercicio que cambia de nombre', () => {
  it('se lleva lo que descansas en él, y el que está en marcha', () => {
    empezarDescanso(1, 'Remo T')
    ajustarDescanso(30)
    renombrarDescanso('Remo T', 'Remo en punta')
    expect(descansoDe('Remo en punta')).toBe(120)
    expect(descansoDe('Remo T')).toBe(90)
    ajustarDescanso(15)
    expect(descansoDe('Remo en punta')).toBe(135)
  })

  it('juntado con otro que ya tenía lo suyo, manda el que se queda', () => {
    empezarDescanso(1, 'Remo sentado')
    ajustarDescanso(-30)
    empezarDescanso(1, 'Remo T')
    ajustarDescanso(30)
    renombrarDescanso('Remo T', 'Remo sentado')
    expect(descansoDe('Remo sentado')).toBe(60)
  })
})
