import { describe, expect, it } from 'vitest'

import { fechaLarga, igualQue, lineasDe, seriesNuevas, textoDe, tituloDe, traeRecord } from './entrenoModelo.js'

const s = (id, name, reps, weight, extra = {}) => ({ id, exercise_name: name, kind: 'strength', reps, weight, ...extra })
const NB = '\u00a0'
const limpio = (t) => t.replaceAll(NB, ' ').replaceAll('\u2060', '')

describe('las líneas del día', () => {
  it('una por ejercicio, en el orden en que empezaste cada uno', () => {
    const lineas = lineasDe([s(1, 'Remo T', 10, 55), s(2, 'Dominadas', 15, null), s(3, 'Remo T', 8, 60)])
    expect(lineas.map((l) => [l.name, l.sets.map((x) => x.id)])).toEqual([
      ['Remo T', [1, 3]],
      ['Dominadas', [2]],
    ])
  })

  it('dice las series, y de cuánto a cuánto si cambiaron', () => {
    const t = (sets) => limpio(textoDe(sets))
    expect(t([s(1, 'a', 10, 55), s(2, 'a', 10, 55)])).toBe('2 × 10 · 55 kg')
    expect(t([s(1, 'a', 15, 27.5), s(2, 'a', 12, 32.5)])).toBe('2 × 12–15 · 27,5–32,5 kg')
    expect(t([s(1, 'a', 15, null)])).toBe('1 × 15')
  })

  it('cardio: minutos y kilómetros', () => {
    const c = (duration_seconds, distance) => [{ kind: 'cardio', duration_seconds, distance }]
    expect(limpio(textoDe(c(1500, 3)))).toBe('25 min · 3 km')
    expect(limpio(textoDe(c(1500, null)))).toBe('25 min')
    expect(limpio(textoDe(c(45, null)))).toBe('45 s')
    expect(limpio(textoDe([...c(600, 1), ...c(900, 2.5)]))).toBe('25 min · 3,5 km')
  })
})

describe('el título', () => {
  const grupos = { 'Remo T': 'Espalda', Plancha: 'Core', Cinta: null }
  it('los dos músculos que más series llevan; el nombre tuyo manda', () => {
    const sets = [s(1, 'Plancha', 10, null), s(2, 'Remo T', 10, 55), s(3, 'Remo T', 10, 55)]
    expect(tituloDe({ name: null, sets }, grupos, true)).toBe('Espalda · Core')
    expect(tituloDe({ name: 'Tirón', sets }, grupos, true)).toBe('Tirón')
  })
  it('sin nada apuntado', () => {
    expect(tituloDe({ name: null, sets: [] }, grupos, true)).toBe('Entreno de hoy')
    expect(tituloDe({ name: null, sets: [] }, grupos, false)).toBe('Entreno')
  })
  it('la fecha', () => {
    expect(fechaLarga('2026-12-25')).toBe('Viernes, 25 de diciembre')
    expect(fechaLarga('2026-12-22', true)).toBe('Martes, 22 dic')
  })
})

describe('el récord', () => {
  const best = [{ reps: 10, weight: 50 }]
  it('más peso que nunca a esas reps o más', () => {
    expect(traeRecord([s(1, 'a', 10, 55)], { best_by_reps: best })).toBe(true)
    expect(traeRecord([s(1, 'a', 10, 50)], { best_by_reps: best })).toBe(false)
  })
  it('sin marcas anteriores no hay nada que batir', () => {
    expect(traeRecord([s(1, 'a', 10, 55)], { best_by_reps: [] })).toBe(false)
    expect(traeRecord([s(1, 'a', 10, 55)], undefined)).toBe(false)
  })
})

describe('lo que se apunta', () => {
  it('de una línea leída, una serie por cada una', () => {
    expect(seriesNuevas({ name: 'Remo T', sets: [{ reps: 10, weight: 55 }, { reps: 8, weight: null }] })).toEqual([
      { exercise_name: 'Remo T', kind: 'strength', reps: 10, weight: 55 },
      { exercise_name: 'Remo T', kind: 'strength', reps: 8, weight: null },
    ])
    expect(seriesNuevas({ name: 'Cinta', minutes: 25, km: 3 })).toEqual([
      { exercise_name: 'Cinta', kind: 'cardio', duration_seconds: 1500, distance: 3 },
    ])
  })
  it('igual que la última vez', () => {
    expect(igualQue({ name: 'Remo T', kind: 'strength', last_sets: [{ reps: 15, weight: 40 }] })).toEqual([
      { exercise_name: 'Remo T', kind: 'strength', reps: 15, weight: 40 },
    ])
  })
})
