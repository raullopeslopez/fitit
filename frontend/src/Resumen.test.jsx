import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import * as api from './api.js'
import { foodDayIso } from './food.js'
import { RepResumen } from './Resumen.jsx'

// E4.5 (#477): el Resumen con las puertas en fila y su cifra a la derecha (17B)
// y «Conocerte» con las cifras de la fase a la vista (18B).
vi.mock('./api.js')

const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
const hoy = iso(new Date())

const FASE = {
  kind: 'cut',
  started_on: '2026-12-01',
  ended_on: null,
  days: 12,
  start_kg: 83.0,
  end_kg: 82.4,
  change_kg: -0.6,
  logged_days: 10,
  kcal_per_day: 2240,
  sessions: 5,
  kcal_training_days: 2410,
  kcal_rest_days: 2130,
}
const ANTERIOR = {
  ...FASE,
  kind: 'maintain',
  started_on: '2026-07-27',
  ended_on: '2026-11-30',
  days: 127,
  change_kg: -0.4,
  logged_days: 90,
  kcal_per_day: 2510,
  sessions: 54,
  kcal_training_days: 2690,
  kcal_rest_days: 2380,
}

function entreno(date, sets = 1) {
  return { id: Math.random(), date, workouts: [{ id: Math.random(), sets: Array.from({ length: sets }, () => ({})) }] }
}

beforeEach(() => {
  vi.mocked(api.listDays).mockResolvedValue([entreno(hoy), entreno(hoy, 0)])
  vi.mocked(api.getFoodDay).mockResolvedValue({ date: foodDayIso(), target_kcal: 2569, remaining_kcal: 1635, totals: { kcal: 934 } })
  vi.mocked(api.listBodyWeights).mockResolvedValue([{ measured_on: hoy, kg: 82.4 }])
  vi.mocked(api.getSteps).mockResolvedValue([{ date: hoy, steps: 8400 }])
  vi.mocked(api.getPhases).mockResolvedValue({ current: FASE, previous: [ANTERIOR] })
})

const puerta = (nombre) => within(screen.getByRole('list', { name: 'Tus apartados' })).getByRole('button', { name: new RegExp(`^${nombre}`) })

describe('Resumen: las puertas (17B)', () => {
  it('cada puerta dice su cifra a la derecha', async () => {
    render(<RepResumen onIr={() => {}} />)
    expect(await screen.findByText('1635 kcal')).toBeInTheDocument()
    expect(puerta('Entreno')).toHaveTextContent('EntrenoEsta semana1')
    expect(puerta('Comida')).toHaveTextContent('ComidaQuedan hoy1635 kcal')
    expect(await within(puerta('Cuerpo')).findByText('82,4 kg')).toBeInTheDocument()
    expect(puerta('Cuerpo')).toHaveTextContent('Cuerpo8.400 pasos hoy82,4 kg')
  })

  it('sin objetivo dice lo comido; pasado, lo que sobra, sin color', async () => {
    vi.mocked(api.getFoodDay).mockResolvedValue({ target_kcal: null, remaining_kcal: null, totals: { kcal: 331 } })
    const { unmount } = render(<RepResumen onIr={() => {}} />)
    expect(await screen.findByText('331 kcal')).toBeInTheDocument()
    expect(puerta('Comida')).toHaveTextContent('ComidaHoy331 kcal')
    unmount()

    vi.mocked(api.getFoodDay).mockResolvedValue({ target_kcal: 2000, remaining_kcal: -39, totals: { kcal: 2039 } })
    render(<RepResumen onIr={() => {}} />)
    expect(await screen.findByText('39 kcal')).toBeInTheDocument()
    expect(puerta('Comida')).toHaveTextContent('ComidaPor encima hoy39 kcal')
  })

  it('sin dato, «—»; sin pasos de hoy, la fecha de la última pesada', async () => {
    vi.mocked(api.getFoodDay).mockResolvedValue({ target_kcal: 2000, remaining_kcal: null, totals: { kcal: null } })
    vi.mocked(api.getSteps).mockResolvedValue([])
    vi.mocked(api.listBodyWeights).mockResolvedValue([{ measured_on: '2026-12-10', kg: 82.4 }])
    render(<RepResumen onIr={() => {}} />)
    expect(await within(puerta('Cuerpo')).findByText('Pesado el 10 dic')).toBeInTheDocument()
    expect(puerta('Comida')).toHaveTextContent('ComidaQuedan hoy— kcal')
  })

  it('tocar una puerta lleva a su sitio', async () => {
    const onIr = vi.fn()
    render(<RepResumen onIr={onIr} />)
    await userEvent.click(puerta('Cuerpo'))
    expect(onIr).toHaveBeenCalledWith('cuerpo')
  })
})

describe('Resumen: la fase y «Conocerte» (18B)', () => {
  it('la fase bajo el título, y sus cifras a la vista', async () => {
    render(<RepResumen onIr={() => {}} />)
    expect(await screen.findByText('Bajar · desde el 1 de diciembre')).toBeInTheDocument()

    const cifras = screen.getByRole('list', { name: 'Tu fase en cifras' })
    expect(screen.getByText('12 días')).toBeInTheDocument()
    expect(within(cifras).getAllByRole('listitem').map((li) => li.textContent)).toEqual([
      'Peso−0,6 kg',
      'Kcal al día2240',
      'Días apuntados10 de 11',
      'Sesiones5',
    ])
    const cruce = screen.getByRole('list', { name: 'Comida y entreno' })
    expect(within(cruce).getAllByRole('listitem').map((li) => li.textContent)).toEqual([
      'Días que entrenas2410 kcal',
      'Días que no2130 kcal',
    ])
  })

  it('lo que no se sabe es «—», no cero', async () => {
    vi.mocked(api.getPhases).mockResolvedValue({
      current: { ...FASE, change_kg: null, kcal_per_day: null, logged_days: 0, kcal_training_days: null, kcal_rest_days: null },
      previous: [],
    })
    render(<RepResumen onIr={() => {}} />)
    const cifras = await screen.findByRole('list', { name: 'Tu fase en cifras' })
    expect(within(cifras).getAllByRole('listitem').map((li) => li.textContent)).toEqual([
      'Peso—',
      'Kcal al día—',
      'Días apuntados0 de 11',
      'Sesiones5',
    ])
    expect(screen.getByRole('list', { name: 'Comida y entreno' })).toHaveTextContent('Días que entrenas—Días que no—')
    expect(screen.queryByRole('list', { name: 'Fases anteriores' })).not.toBeInTheDocument()
  })

  it('el primer día de una fase no dice «0 de 0»: aún no hay días cerrados', async () => {
    vi.mocked(api.getPhases).mockResolvedValue({ current: { ...FASE, days: 1, logged_days: 0 }, previous: [] })
    render(<RepResumen onIr={() => {}} />)
    const cifras = await screen.findByRole('list', { name: 'Tu fase en cifras' })
    expect(within(cifras).queryByText('Días apuntados')).not.toBeInTheDocument()
    expect(screen.getByText('1 día')).toBeInTheDocument()
  })

  it('una fase anterior abre sus cifras en su sitio, para compararlas', async () => {
    render(<RepResumen onIr={() => {}} />)
    const anteriores = await screen.findByRole('list', { name: 'Fases anteriores' })
    const fila = within(anteriores).getByRole('button', { name: /Mantener · jul – nov/ })
    expect(fila).toHaveTextContent('Mantener · jul – nov−0,4 kg')
    expect(fila).toHaveAttribute('aria-expanded', 'false')

    await userEvent.click(fila)
    expect(fila).toHaveAttribute('aria-expanded', 'true')
    const suyas = screen.getByRole('list', { name: 'Mantener en cifras' })
    expect(within(suyas).getAllByRole('listitem').map((li) => li.textContent)).toEqual([
      'Días127',
      'Kcal al día2510',
      'Sesiones54',
      'Días que entrenas2690 kcal',
      'Días que no2380 kcal',
    ])
  })

  it('sin fase no hay «Conocerte» ni subtítulo, y las puertas siguen', async () => {
    vi.mocked(api.getPhases).mockResolvedValue({ current: null, previous: [] })
    render(<RepResumen onIr={() => {}} />)
    expect(await screen.findByText('1635 kcal')).toBeInTheDocument()
    expect(screen.queryByText(/desde el/)).not.toBeInTheDocument()
    expect(screen.queryByRole('list', { name: 'Tu fase en cifras' })).not.toBeInTheDocument()
  })
})
