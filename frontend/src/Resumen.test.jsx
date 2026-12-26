import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import * as api from './api.js'
import { hoyIso, sumarDias } from './fases.js'
import { RepResumen } from './Resumen.jsx'
import { olvidarResumen } from './resumenGuardado.js'

// Resumen (#532): la media del peso manda, y debajo lo hecho en cuatro semanas.
vi.mock('./api.js')

const hoy = hoyIso()
const hace = (n) => sumarDias(hoy, -n)

const FASE = {
  kind: 'cut', started_on: '2026-07-27', ended_on: null, days: 153, start_kg: 101, end_kg: 97.8, change_kg: -1.9,
  logged_days: 43, full_days: 20, kcal_per_day: 2357, sessions: 81, kcal_training_days: 2400, kcal_rest_days: 2300,
}
const ANTERIOR = { ...FASE, kind: 'maintain', started_on: '2026-02-01', ended_on: '2026-07-26', days: 176, change_kg: -0.4, kcal_per_day: 2510, sessions: 54, kcal_training_days: 2690, kcal_rest_days: 2380 }
const pesada = (measured_on, kg, average_kg) => ({ measured_on, kg, average_kg })
const PESO = {
  kg: 98.9, averaged: 3, change_kg: -1.9, since: '2026-10-02', last: pesada('2026-12-22', 97.8, 98.9),
  weigh_ins: [pesada(hace(90), 101, null), pesada(hace(85), 100.5, 100.8), pesada(hace(72), 99.8, 100.3), pesada(hace(16), 99.9, null), pesada(hace(10), 99, 99.5), pesada(hace(4), 97.8, 98.9)],
}
const semana = (kcal_per_day, sessions, steps_per_day) => ({ start: hoy, kcal_per_day, sessions, steps_per_day })
const PERIODO = {
  start: hace(28), days: 28, kcal_per_day: 2567, full_days: 12, sessions: 10, previous_sessions: 11, steps_per_day: 7089,
  previous_steps_per_day: 6690, weeks: [semana(null, 2, 7935), semana(2364, 3, 7865), semana(2535, 3, 7670), semana(2760, 2, 4887)],
}
const TODO = { phase: FASE, weight: PESO, period: PERIODO, previous: [] }
const con = (cambios) => vi.mocked(api.getSummary).mockResolvedValue({ ...TODO, ...cambios })

beforeEach(() => {
  olvidarResumen()
  con({})
})
afterEach(() => vi.restoreAllMocks())

const texto = (b) => b.textContent.replace('›', '')
const filas = async () =>
  within(await screen.findByRole('list', { name: /^(Últimas|Desde)/ })).getAllByRole('button')

describe('Resumen: el peso', () => {
  it('arriba, tu media, contra qué y de dónde sale', async () => {
    render(<RepResumen onIr={() => {}} />)
    const peso = await screen.findByRole('button', { name: /98,9 kg/ })
    expect(screen.getByText('Bajar · desde el 27 de julio')).toBeInTheDocument()
    expect(peso).toHaveTextContent('1,9 kg menos que el 2 de octubre')
    expect(peso).toHaveTextContent('Media de 3 pesadas · la última, 97,8 el 22 dic')
  })

  it('el dibujo: un círculo por pesada, y la línea se corta donde no hubo', async () => {
    const { container } = render(<RepResumen onIr={() => {}} />)
    await screen.findByText('sin pesadas')
    expect(container.querySelectorAll('.curva-pesada')).toHaveLength(6)
    expect(container.querySelectorAll('.curva-media')).toHaveLength(2)
  })

  it('sube, se queda igual o acaba de empezar', async () => {
    con({ weight: { ...PESO, change_kg: 0.6 } })
    const una = render(<RepResumen onIr={() => {}} />)
    expect(await screen.findByText('0,6 kg más que el 2 de octubre')).toBeInTheDocument()
    una.unmount()
    con({ weight: { ...PESO, change_kg: 0 } })
    const otra = render(<RepResumen onIr={() => {}} />)
    expect(await screen.findByText('Igual que el 2 de octubre')).toBeInTheDocument()
    otra.unmount()
    con({ phase: { ...FASE, kind: 'gain', started_on: hoy, days: 1 }, weight: { ...PESO, change_kg: null, since: hace(4), weigh_ins: PESO.weigh_ins.slice(-1) } })
    const { container } = render(<RepResumen onIr={() => {}} />)
    expect(await screen.findByText('Con esto empiezas la fase')).toBeInTheDocument()
    expect(screen.getByText('Volumen · desde hoy')).toBeInTheDocument()
    expect(container.querySelector('.curva')).toBeNull()
  })

  it('una pesada no es una media: «—» y la última; sin ninguna, lo dice', async () => {
    con({ weight: { ...PESO, kg: null, averaged: 1, change_kg: null, since: null, weigh_ins: [PESO.last] } })
    const una = render(<RepResumen onIr={() => {}} />)
    const peso = await screen.findByRole('button', { name: /— kg/ })
    expect(peso).toHaveTextContent('Con otra pesada tendrás tu media')
    expect(peso).toHaveTextContent('La última, 97,8 el 22 dic')
    una.unmount()
    con({ weight: { kg: null, averaged: 0, change_kg: null, since: null, last: null, weigh_ins: [] } })
    render(<RepResumen onIr={() => {}} />)
    expect(await screen.findByText('Aún no te has pesado')).toBeInTheDocument()
  })
})

describe('Resumen: las cuatro semanas', () => {
  it('comida, entreno y pasos, con lo de antes al lado', async () => {
    render(<RepResumen onIr={() => {}} />)
    expect((await filas()).map(texto)).toEqual([
      'Comida12 días enteros2567kcal al día',
      'EntrenoAntes, 1110entrenos',
      'PasosAntes, 6.6907.089al día',
    ])
    expect(screen.getByRole('heading', { name: 'Últimas 4 semanas' })).toBeInTheDocument()
  })

  it('cada cosa lleva a su sitio', async () => {
    const onIr = vi.fn()
    render(<RepResumen onIr={onIr} />)
    for (const b of await filas()) await userEvent.click(b)
    await userEvent.click(screen.getByRole('button', { name: /98,9 kg/ }))
    expect(onIr.mock.calls.map(([a]) => a)).toEqual(['comida', 'entreno', 'cuerpo', 'cuerpo'])
  })

  it('lo que no se sabe es «—», y una fase corta dice desde cuándo', async () => {
    con({ period: { ...PERIODO, start: '2026-12-14', days: 12, kcal_per_day: null, full_days: 0, sessions: 1, previous_sessions: null, steps_per_day: null, previous_steps_per_day: null, weeks: [semana(null, 0, null), semana(null, 1, null)] } })
    render(<RepResumen onIr={() => {}} />)
    expect((await filas()).map(texto)).toEqual([
      'ComidaNingún día entero—kcal al día',
      'Entreno1entreno',
      'Pasos—al día',
    ])
    expect(screen.getByRole('heading', { name: 'Desde el 14 de diciembre' })).toBeInTheDocument()
  })

  it('el primer día de una fase cuenta desde mañana', async () => {
    con({ period: { ...PERIODO, days: 0, kcal_per_day: null, full_days: 0, sessions: null, previous_sessions: null, steps_per_day: null, previous_steps_per_day: null, weeks: [] } })
    render(<RepResumen onIr={() => {}} />)
    expect((await filas())[1]).toHaveTextContent('EntrenoCuenta desde mañana—entrenos')
    expect(screen.getByRole('heading', { name: 'Desde hoy' })).toBeInTheDocument()
  })
})

describe('Resumen: las fases de antes', () => {
  it('una fase anterior abre sus cifras en su sitio', async () => {
    con({ previous: [ANTERIOR] })
    render(<RepResumen onIr={() => {}} />)
    const fila = await screen.findByRole('button', { name: /Mantener · feb – jul/ })
    expect(fila).toHaveTextContent('−0,4 kg')
    await userEvent.click(fila)
    expect(within(screen.getByRole('list', { name: 'Mantener en cifras' })).getAllByRole('listitem').map((li) => li.textContent)).toEqual([
      'Días176', 'Kcal al día2510', 'Entrenos54', 'Días que entrenas2690 kcal', 'Días que no2380 kcal',
    ])
  })

  it('sin fase no hay subtítulo ni anteriores, y lo demás sigue', async () => {
    con({ phase: null })
    render(<RepResumen onIr={() => {}} />)
    expect(await screen.findByRole('button', { name: /98,9 kg/ })).toBeInTheDocument()
    expect(screen.queryByText(/^Bajar/)).not.toBeInTheDocument()
    expect(screen.queryByRole('list', { name: 'Fases anteriores' })).not.toBeInTheDocument()
  })
})

describe('Resumen: sin conexión', () => {
  it('enseña lo último guardado, lo dice, y se pone al día al volver la red', async () => {
    const primera = render(<RepResumen onIr={() => {}} />)
    await screen.findByRole('button', { name: /98,9 kg/ })
    primera.unmount()

    vi.mocked(api.getSummary).mockRejectedValue(new TypeError('Failed to fetch'))
    render(<RepResumen onIr={() => {}} />)
    expect(screen.getByRole('button', { name: /98,9 kg/ })).toBeInTheDocument()
    expect(await screen.findByText('Sin conexión')).toBeInTheDocument()

    con({ weight: { ...PESO, kg: 98.4 } })
    act(() => window.dispatchEvent(new Event('online')))
    expect(await screen.findByRole('button', { name: /98,4 kg/ })).toBeInTheDocument()
    await waitFor(() => expect(screen.queryByText('Sin conexión')).not.toBeInTheDocument())
  })

  it('si falla el servidor deja reintentar, con o sin nada guardado', async () => {
    vi.mocked(api.getSummary).mockRejectedValue(Object.assign(new Error(), { status: 500 }))
    render(<RepResumen onIr={() => {}} />)
    expect(await screen.findByText('No se ha podido cargar tu resumen')).toBeInTheDocument()
    con({})
    await userEvent.click(screen.getByRole('button', { name: 'Reintentar' }))
    expect(await screen.findByRole('button', { name: /98,9 kg/ })).toBeInTheDocument()
  })
})
