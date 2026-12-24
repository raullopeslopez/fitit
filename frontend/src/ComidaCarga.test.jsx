// La pantalla mientras el día no está: cargando y sin red. La app abre en
// Comida, así que esto es lo primero que se ve cada vez.
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import Comida from './Comida.jsx'
import * as api from './api.js'

vi.mock('./api.js')

const NADA = { kcal: null, protein: null, fat: null, carbs: null, fiber: null }
const DIA = {
  date: '2026-08-31',
  entries: [],
  totals: NADA,
  unknown: { kcal: 0, protein: 0, fat: 0, carbs: 0, fiber: 0 },
  by_slot: ['desayuno', 'comida', 'cena', 'snack'].map((slot) => ({ slot, totals: NADA })),
  target_kcal: 2300,
  remaining_kcal: 2300,
}
const SEMANA = ['2026-08-30', '2026-08-31'].map((date) => ({ date, kcal: null, target_kcal: 2300 }))
const SIN_DECIR = {
  entries: [{ id: 1, log_date: '2026-08-30', slot: 'cena', dish_id: 7, dish_name: 'Merluza', status: null }],
}

beforeEach(() => {
  vi.resetAllMocks()
  vi.setSystemTime(new Date(2026, 7, 31, 12, 0))
  api.getFoodDay.mockResolvedValue(DIA)
  api.getFoodWeek.mockResolvedValue(SEMANA)
  api.frequentFoods.mockResolvedValue([])
  api.habitualFoods.mockResolvedValue([])
  api.listDishes.mockResolvedValue([])
  api.getPlan.mockResolvedValue(SIN_DECIR)
})
afterEach(() => vi.useRealTimers())

it('mientras carga dice en qué pantalla estás y no adelanta lo del pie', async () => {
  api.getFoodDay.mockReturnValue(new Promise(() => {}))
  render(<Comida />)
  expect(screen.getByRole('heading', { level: 1, name: 'Comida' })).toBeInTheDocument()
  expect(screen.getByRole('status', { name: 'Cargando el día' })).toBeInTheDocument()
  await waitFor(() => expect(api.listDishes).toHaveBeenCalled())
  expect(screen.queryByRole('heading', { name: /Sin decir/ })).not.toBeInTheDocument()
})

it('si el día no llega, «Reintentar» lo vuelve a pedir', async () => {
  api.getFoodDay.mockRejectedValueOnce(new Error('red'))
  render(<Comida />)
  expect(await screen.findByRole('alert')).toHaveTextContent('No se ha podido cargar el día.')
  expect(screen.getByRole('heading', { level: 1, name: 'Comida' })).toBeInTheDocument()
  expect(screen.queryByRole('status', { name: 'Cargando el día' })).not.toBeInTheDocument()

  await userEvent.click(screen.getByRole('button', { name: 'Reintentar' }))
  expect(await screen.findByText('kcal quedan')).toBeInTheDocument()
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

it('un día que no se ha podido cargar no enseña las cifras de otro', async () => {
  render(<Comida />)
  await screen.findByText('kcal quedan')
  api.getFoodDay.mockRejectedValueOnce(new Error('red'))
  await userEvent.click(await screen.findByRole('button', { name: /^domingo 30/ }))
  await screen.findByRole('alert')
  expect(screen.queryByText(/^kcal (quedan|por debajo)$/)).not.toBeInTheDocument()
})

it('la energía llega tarde y no mueve nada: está en «Tu día en cifras»', async () => {
  api.getDayEnergy.mockResolvedValue({
    projection: { method: 'projection/1', day_status: 'open', projected_expenditure_kcal: [2380, 2560],
      reasons: [], accumulated_reasons: [], accumulated_kcal: null, projected_balance_kcal: null, intake_kcal: null,
      basal: { rest_full_day_kcal: null }, activity: { assumptions: [], gaps: [], coverage: 'none' }, window: { as_of: '2026-08-31T12:00:00Z' } },
  })
  render(<Comida />)
  const cifras = await screen.findByRole('button', { name: 'Ver las cifras del día' })
  await waitFor(() => expect(api.getDayEnergy).toHaveBeenCalled())
  expect(screen.queryByRole('button', { name: /Energía del día/ })).not.toBeInTheDocument()
  await userEvent.click(cifras)
  await userEvent.click(await screen.findByRole('button', { name: /Energía del día/ }))
  // La sustituye: nunca una hoja encima de otra.
  expect(screen.getAllByRole('dialog')).toHaveLength(1)
})
