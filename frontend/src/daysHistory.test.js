import {
  autoWorkoutName,
  cifraDe,
  conRecords,
  detalleDe,
  haceCuanto,
  historial,
  minutosDe,
  muscleCounts,
  nombreEntreno,
  textoTramo,
} from './daysHistory.js'

let id = 0
const set = (muscle_group, extra = {}) => ({ id: (id += 1), kind: 'strength', muscle_group, exercise_name: `E ${muscle_group}`, ...extra })
const varias = (n, ...a) => Array.from({ length: n }, () => set(...a))
const w = (date, sets = [], extra = {}) => ({ id: (id += 1), date, name: null, sets, blocks: [], ...extra })
const tramo = (extra = {}) => ({
  id: (id += 1),
  kind: 'run',
  label: null,
  minutes: [45, 45],
  duration_exact: true,
  speed_kmh: null,
  distance_km: null,
  incline_pct: null,
  note: null,
  ...extra,
})
const HOY = '2026-12-25'

describe('muscleCounts', () => {
  it('cuenta series por músculo, sin cardio ni lo que no tiene músculo', () => {
    expect(muscleCounts([set('Pecho'), set('Pecho'), set(null), set(null, { kind: 'cardio' })])).toEqual({ Pecho: 2 })
  })
})

describe('el nombre', () => {
  it('los dos músculos con más series; con uno solo, ése; sin ninguno, nada', () => {
    expect(autoWorkoutName([...varias(1, 'Hombro'), ...varias(3, 'Pecho'), ...varias(2, 'Tríceps')])).toBe('Pecho · Tríceps')
    expect(autoWorkoutName(varias(2, 'Espalda'))).toBe('Espalda')
    expect(autoWorkoutName([set(null)])).toBeNull()
  })

  it('en un empate manda lo que hiciste primero', () => {
    const sets = ['Cuádriceps', 'Glúteo', 'Hombro', 'Tríceps'].flatMap((g) => varias(5, g))
    expect(autoWorkoutName(sets)).toBe('Cuádriceps · Glúteo')
  })

  it('el tuyo se respeta; la lista de ejercicios que pone el chat no es un nombre', () => {
    expect(nombreEntreno(w(HOY, varias(2, 'Pecho'), { name: 'Push' }))).toBe('Push')
    expect(nombreEntreno(w(HOY, varias(2, 'Pecho'), { name: 'Fondos + Press + Elevación H' }))).toBe('Pecho')
    expect(nombreEntreno(w(HOY, [], { name: 'Fuerza + andar' }))).toBe('Fuerza + andar')
  })
})

describe('lo que dice una fila', () => {
  it('con series: los ejercicios, cada uno una vez, y cuántas series', () => {
    const uno = w(HOY, [...varias(2, 'Espalda', { exercise_name: 'Remo T' }), set('Bíceps', { exercise_name: 'Curl' })])
    expect(detalleDe(uno)).toBe('Remo T, Curl')
    expect(cifraDe(uno)).toBe('3 series')
    expect(cifraDe(w(HOY, varias(1, 'Pecho')))).toBe('1 serie')
  })

  it('correr, contado al chat: los km y lo que duró', () => {
    const correr = w(HOY, [], { name: 'Correr', blocks: [tramo({ distance_km: 5 })] })
    expect(detalleDe(correr)).toBe('5 km')
    expect(cifraDe(correr)).toBe('45 min')
    expect(minutosDe(correr)).toBe(45)
  })

  it('fuerza, contada al chat: qué hiciste, sin las cifras de la nota', () => {
    const nota = 'Jalón 4×90; pull down 4×20; press invertido y aperturas: 1×12 + 3×16 kg; abdominales 3×15×32,5.'
    const fuerza = w(HOY, [], { name: 'Fuerza', blocks: [tramo({ kind: 'strength', label: 'Fuerza: tren superior', note: nota })] })
    expect(detalleDe(fuerza)).toBe('Jalón, pull down, press invertido y aperturas, abdominales')
  })

  it('una nota que no es una lista se queda como está', () => {
    expect(detalleDe(w(HOY, [], { name: 'Andar', blocks: [tramo({ kind: 'walk', note: 'con Ana, suave' })] }))).toBe('con Ana, suave')
  })

  it('series y un tramo: los ejercicios y luego el tramo', () => {
    const mixto = w(HOY, varias(2, 'Pecho', { exercise_name: 'Fondos' }), { blocks: [tramo({ kind: 'cardio', label: 'cinta zona 2', note: 'zona 2' })] })
    expect(detalleDe(mixto)).toBe('Fondos, Cinta zona 2')
    expect(cifraDe(mixto)).toBe('2 series')
  })

  it('un rango o una estimación no se hacen pasar por un número', () => {
    const cardio = w(HOY, [], { blocks: [tramo({ minutes: [20, 30], duration_exact: false })] })
    expect(cifraDe(cardio)).toBe('≈ 20–30 min')
    expect(minutosDe(cardio)).toBeNull()
  })

  it('lo que dices tú manda; sin nada dicho, no dice nada', () => {
    expect(cifraDe(w(HOY, [], { duration_seconds: 3000, duration_stated: true, blocks: [tramo()] }))).toBe('50 min')
    expect(cifraDe(w(HOY))).toBe('')
  })

  it('un tramo entero, al abrirlo', () => {
    expect(textoTramo(tramo({ distance_km: 5, speed_kmh: [6.5, 8.5], incline_pct: 3 }))).toBe('45 min · 5 km · 6,5–8,5 km/h · 3 % de cuesta')
  })
})

describe('cuánto hace de cada cosa', () => {
  it('cuenta los días desde el último de Pull, Push y Pierna', () => {
    const lista = [
      w('2026-12-18', ['Cuádriceps', 'Glúteo', 'Hombro', 'Tríceps'].flatMap((g) => varias(5, g))),
      w('2026-12-16', [...varias(12, 'Pecho'), ...varias(6, 'Hombro')]),
      w('2026-12-14', [...varias(9, 'Espalda'), ...varias(4, 'Core')]),
    ]
    expect(haceCuanto(lista, HOY)).toEqual([
      { familia: 'Pull', dias: 11 },
      { familia: 'Push', dias: 9 },
      { familia: 'Pierna', dias: 7 },
    ])
  })

  it('una serie suelta de otra cosa no lo convierte en eso', () => {
    const [, push] = haceCuanto([w(HOY, [...varias(8, 'Cuádriceps'), set('Pecho')])], HOY)
    expect(push.dias).toBeNull()
  })

  it('lo que no consta es desconocido, no cero', () => {
    expect(haceCuanto([], HOY).map((x) => x.dias)).toEqual([null, null, null])
  })

  it('cruza un cambio de hora sin perder un día', () => {
    expect(haceCuanto([w('2026-03-28', varias(3, 'Espalda'))], '2026-03-30')[0].dias).toBe(2)
  })
})

describe('récords', () => {
  const remo = (weight, reps = 10) => set('Espalda', { exercise_name: 'Remo T', weight, reps })
  it('el día que levantaste más que nunca; la primera vez no lo es', () => {
    const lista = [w('2026-12-14', [remo(50)]), w('2026-12-07', [remo(55)]), w('2026-12-01', [remo(50)])]
    expect(conRecords(lista).map((x) => x.record)).toEqual([false, true, false])
  })
  it('sin peso no hay récord de peso', () => {
    expect(conRecords([w('2026-12-14', [remo(0, 15)]), w('2026-12-07', [remo(0, 10)])]).some((x) => x.record)).toBe(false)
  })
})

describe('los meses', () => {
  const lista = ['2026-12-23', '2026-12-21', '2026-11-30', '2026-10-30', '2026-10-26', '2026-09-05', '2025-12-30', '2025-10-01'].map((d) => w(d))
  it('este y el anterior, enteros; los demás, plegados por mes y por año', () => {
    const h = historial(lista, HOY)
    expect(h.abiertos.map((m) => [m.nombre, m.entrenos.length])).toEqual([['Diciembre', 2], ['Noviembre', 1]])
    expect(h.meses.map((m) => [m.nombre, m.entrenos.length])).toEqual([['Octubre', 2], ['Septiembre', 1]])
    expect(h.anos.map((a) => [a.nombre, a.n, a.meses.map((m) => m.nombre)])).toEqual([['2025', 2, ['Diciembre', 'Octubre']]])
  })
  it('en enero, diciembre sigue entero y dice su año', () => {
    expect(historial(lista, '2027-01-02').abiertos.map((m) => m.nombre)).toEqual(['Diciembre 2026'])
  })
  it('el mes de tu último entreno va entero por viejo que sea', () => {
    const h = historial([w('2026-05-03'), w('2026-04-01')], HOY)
    expect(h.abiertos.map((m) => m.nombre)).toEqual(['Mayo'])
    expect(h.meses.map((m) => m.nombre)).toEqual(['Abril'])
  })
})
