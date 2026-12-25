import { describe, expect, it } from 'vitest'

import { buscarEjercicios, leerEntreno } from './leerEntreno.js'

// Los que más haces primero: es el orden en que los da el servidor.
const MIOS = [
  { name: 'Dominadas', kind: 'strength' },
  { name: 'Remo T', kind: 'strength' },
  { name: 'Abdominales polea', kind: 'strength' },
  { name: 'Remo sentado', kind: 'strength' },
  { name: 'Remo polea neutro', kind: 'strength' },
  { name: 'Curl predicador', kind: 'strength' },
  { name: 'Elevación lateral', kind: 'strength' },
  { name: 'Press 45', kind: 'strength' },
  { name: 'Cinta', kind: 'cardio' },
]
const leer = (texto) => leerEntreno(texto, MIOS)
const series = (reps, weight, n = 1) => Array.from({ length: n }, () => ({ reps, weight }))
const una = (texto) => {
  const { lineas, resto } = leer(texto)
  expect(resto).toBe('')
  expect(lineas).toHaveLength(1)
  return lineas[0]
}

describe('lo que escribes', () => {
  it('series por reps y peso', () => {
    expect(una('remo t 4x10 55')).toMatchObject({ name: 'Remo T', sets: series(10, 55, 4) })
    expect(una('Remo T 4 x 10 55kg').sets).toEqual(series(10, 55, 4))
    expect(una('remo t 4×10 con 55,5').sets).toEqual(series(10, 55.5, 4))
  })

  it('sin peso es sin peso, no cero', () => {
    expect(una('dominadas 4x15').sets).toEqual(series(15, null, 4))
  })

  it('cada serie con sus reps', () => {
    expect(una('dominadas 15 15 12 10').sets.map((s) => s.reps)).toEqual([15, 15, 12, 10])
    expect(una('dominadas 15, 15, 12, 10').sets.map((s) => s.reps)).toEqual([15, 15, 12, 10])
  })

  it('cada serie con su peso', () => {
    expect(una('abdominales polea 4x15 27,5, 30, 32,5, 32,5').sets).toEqual(
      [27.5, 30, 32.5, 32.5].map((weight) => ({ reps: 15, weight })),
    )
    expect(una('remo t 10 8 6 con 50 55 60').sets).toEqual([
      { reps: 10, weight: 50 },
      { reps: 8, weight: 55 },
      { reps: 6, weight: 60 },
    ])
    expect(una('remo t 10x50 8x55 6x60').sets).toEqual([
      { reps: 10, weight: 50 },
      { reps: 8, weight: 55 },
      { reps: 6, weight: 60 },
    ])
  })

  it('cardio, con distancia o sin ella', () => {
    expect(una('cinta 25 min 3 km')).toMatchObject({ name: 'Cinta', minutes: 25, km: 3 })
    expect(una('cinta 25 min')).toMatchObject({ name: 'Cinta', minutes: 25, km: null })
  })

  it('un tiempo solo es lo que duró el entreno', () => {
    expect(una('45 min')).toEqual({ duration: 45 })
    expect(una('1 h 10 min')).toEqual({ duration: 70 })
    expect(una('hora y media')).toEqual({ duration: 90 })
  })

  it('el entreno entero, separado por comas, puntos o líneas', () => {
    const texto = 'dominadas 15 15 12 10, remo t 4x10 55\ncinta 25 min 3 km. 45 min'
    const { lineas, resto } = leer(texto)
    expect(resto).toBe('')
    expect(lineas.map((l) => l.name ?? l.duration)).toEqual(['Dominadas', 'Remo T', 'Cinta', 45])
  })

  it('un nombre con número se reconoce si ya es tuyo', () => {
    expect(una('press 45 4x10 100')).toMatchObject({ name: 'Press 45', sets: series(10, 100, 4) })
  })

  it('sin acentos ni mayúsculas', () => {
    expect(una('ELEVACION LATERAL 3x15 10').name).toBe('Elevación lateral')
  })
})

describe('un nombre que encaja con varios', () => {
  it('toma el que más haces y guarda los otros', () => {
    expect(una('remo 4x12 45')).toMatchObject({
      name: 'Remo T',
      escrito: 'remo',
      otros: ['Remo sentado', 'Remo polea neutro'],
    })
  })

  it('con el nombre entero no hay duda', () => {
    expect(una('remo sentado 4x12 45').otros).toEqual([])
  })
})

describe('uno que no tenías', () => {
  it('se crea con lo escrito', () => {
    expect(una('hip thrust 3x12 80')).toMatchObject({
      name: 'Hip thrust',
      nuevo: true,
      sets: series(12, 80, 3),
    })
  })
})

// Lo ambiguo no se apunta: se queda en la casilla. Un dato mal puesto en
// silencio es peor que un toque más.
describe('lo que no se entiende se queda', () => {
  it.each([
    ['curl predicador 15 12 10 8 30', '¿la quinta serie o el peso?'],
    ['remo t 10 50', '¿dos series o reps y peso?'],
    ['remo t 10x50', '¿diez series de cincuenta o diez reps con cincuenta?'],
    ['remo t 4x10 50 55', 'cuatro series y dos pesos'],
    ['remo t 0x10 50', 'cero series'],
    ['remo t', 'sin series'],
    ['cinta 3x10', 'series en un cardio'],
    ['dominadas 20 min', 'minutos en uno de fuerza'],
    ['remo t 4x10 5000', 'más peso del que cabe'],
    ['press inclinado 30 grados', 'palabras después del número'],
  ])('%s (%s)', (texto) => {
    expect(leer(texto)).toEqual({ lineas: [], resto: texto })
  })

  it('apunta lo claro y deja lo demás', () => {
    const { lineas, resto } = leer('remo t 4x10 55, curl predicador 15 12 10 8 30')
    expect(lineas.map((l) => l.name)).toEqual(['Remo T'])
    expect(resto).toBe('curl predicador 15 12 10 8 30')
  })

  it('vacío no es nada', () => {
    expect(leer('  ')).toEqual({ lineas: [], resto: '' })
  })
})

describe('lo que dictas', () => {
  it('los números en letra', () => {
    expect(una('Remo T cuatro de diez con cincuenta y cinco').sets).toEqual(series(10, 55, 4))
    expect(una('Dominadas quince, quince, doce y diez.').sets.map((s) => s.reps)).toEqual([15, 15, 12, 10])
    expect(una('Remo T cuatro series de diez con ciento veinte kilos').sets).toEqual(series(10, 120, 4))
    expect(una('Abdominales polea tres de quince con treinta y dos y medio').sets).toEqual(series(15, 32.5, 3))
    expect(una('Remo T tres por ocho con sesenta coma cinco').sets).toEqual(series(8, 60.5, 3))
  })

  it('las palabras de relleno', () => {
    expect(una('Remo T 4 series de 10 repeticiones con 55 kilos').sets).toEqual(series(10, 55, 4))
    expect(una('Remo T, 4 series de 10 con 55 kg.').sets).toEqual(series(10, 55, 4))
    expect(una('Dominadas 4 series de 15 sin peso').sets).toEqual(series(15, null, 4))
    expect(una('Cinta veinticinco minutos, tres kilómetros')).toMatchObject({ minutes: 25, km: 3 })
  })

  it('una sesión seguida', () => {
    const { lineas, resto } = leer(
      'Dominadas quince, quince, doce y diez. Luego remo T cuatro de diez con cincuenta y cinco. ' +
        'Después abdominales polea 4x15 con 30 kilos y cinta 25 minutos. En total 45 minutos.',
    )
    expect(resto).toBe('')
    expect(lineas.map((l) => l.name ?? l.duration)).toEqual([
      'Dominadas',
      'Remo T',
      'Abdominales polea',
      'Cinta',
      45,
    ])
  })
})

describe('buscar', () => {
  const nombres = (q) => buscarEjercicios(q, MIOS).map((e) => e.name)
  it('por el principio de cualquiera de sus palabras, el que más haces primero', () => {
    expect(nombres('re')).toEqual(['Remo T', 'Remo sentado', 'Remo polea neutro'])
    expect(nombres('polea')).toEqual(['Abdominales polea', 'Remo polea neutro'])
    expect(nombres('remo se')).toEqual(['Remo sentado'])
    expect(nombres('elevacion')).toEqual(['Elevación lateral'])
  })
  it('nada escrito, nada', () => {
    expect(nombres(' ')).toEqual([])
  })
})
