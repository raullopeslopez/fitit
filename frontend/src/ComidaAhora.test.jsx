// «Ahora» y lo comido (2026-12-24): arriba, una sola tarjeta con la comida que
// toca por la hora; debajo, sólo las comidas que tienen algo.
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import Comida from './Comida.jsx'
import * as api from './api.js'

vi.mock('./api.js')

const NADA = { kcal: null, protein: null, fat: null, carbs: null, fiber: null }
const CERO = { kcal: 0, protein: 0, fat: 0, carbs: 0, fiber: 0 }
const toma = (id, meal_slot, food_name, extra = {}) => ({
  id, meal_slot, food_name, food_id: id, grams: 100, kcal: 100, protein: 1, fat: 1, carbs: 1, fiber: 1,
  logged_at: '2026-08-31T09:00:00', ...extra,
})
const dia = (entries = [], extra = {}) => ({
  date: '2026-08-31', entries, totals: NADA, unknown: CERO, target_kcal: 2300, remaining_kcal: 2000,
  by_slot: ['desayuno', 'comida', 'cena', 'snack', null].map((slot) => ({ slot, totals: NADA })), ...extra,
})
const siempre = (food_id, name, meal_slot) => ({ food_id, name, grams: 100, meal_slot })
const ahora = () => screen.findByRole('region', { name: /^Ahora/ })
const comidas = () => [...document.querySelectorAll('.toma-grupo')].map((g) => g.dataset.slot ?? 'sin')

beforeEach(() => {
  vi.resetAllMocks()
  vi.setSystemTime(new Date(2026, 7, 31, 14, 5))
  api.getFoodDay.mockResolvedValue(dia())
  api.getFoodWeek.mockResolvedValue(
    ['2026-08-30', '2026-08-31'].map((date) => ({ date, kcal: null, target_kcal: 2300 })),
  )
  api.frequentFoods.mockResolvedValue([])
  api.habitualFoods.mockResolvedValue([siempre(50, 'Arroz', 'comida'), siempre(51, 'Yogur', 'cena')])
  api.listDishes.mockResolvedValue([])
  api.getPlan.mockResolvedValue(null)
  api.logFood.mockResolvedValue({})
})
afterEach(() => vi.useRealTimers())

it('a las 14:05 la comida va arriba con lo de siempre, y «Otra cosa…» sale una sola vez', async () => {
  api.getFoodDay.mockResolvedValue(dia([toma(1, 'desayuno', 'Pan')]))
  render(<Comida />)
  const tarjeta = await ahora()
  expect(tarjeta).toHaveAccessibleName('Ahora · Comida')
  expect(await within(tarjeta).findByText('Arroz')).toBeInTheDocument()
  expect(screen.queryByText('Yogur')).not.toBeInTheDocument()
  expect(screen.getAllByRole('button', { name: 'Otra cosa…' })).toHaveLength(1)
  expect(comidas()).toEqual(['desayuno'])

  await userEvent.click(within(tarjeta).getByRole('button', { name: 'Otra cosa…' }))
  expect(screen.getByRole('button', { name: 'Destino: Comida' })).toHaveAttribute('aria-pressed', 'true')
})

it('apuntada la comida, baja a lo comido y arriba queda la siguiente', async () => {
  api.getFoodDay.mockResolvedValue(dia([toma(50, 'comida', 'Arroz')]))
  render(<Comida />)
  const tarjeta = await screen.findByRole('region', { name: 'Después · Cena' })
  expect(await within(tarjeta).findByText('Yogur')).toBeInTheDocument()
  expect(comidas()).toEqual(['comida'])
})

it.each([
  [9, [], 'Desayuno'],
  [18, [], 'Cena'],
  [18, [siempre(52, 'Nueces', 'snack')], 'Snack'],
  [22, [], 'Cena'],
])('a las %i, con %j de siempre, toca %s', async (hora, habituales, nombre) => {
  vi.setSystemTime(new Date(2026, 7, 31, hora, 0))
  api.habitualFoods.mockResolvedValue(habituales)
  render(<Comida />)
  await waitFor(() =>
    expect(screen.getByRole('region', { name: /^Ahora/ })).toHaveAccessibleName(`Ahora · ${nombre}`),
  )
})

it('fuera de las comidas se apunta desde «Otra cosa…», con «Sin asignar»', async () => {
  render(<Comida />)
  await userEvent.click(within(await ahora()).getByRole('button', { name: 'Otra cosa…' }))
  await userEvent.click(screen.getByRole('button', { name: 'Destino: Sin asignar' }))
  expect(screen.getByRole('button', { name: 'Destino: Sin asignar' })).toHaveAttribute('aria-pressed', 'true')
})

it('un día pasado no tiene «Ahora»: «Otra cosa…» al pie, en la primera comida sin apuntar', async () => {
  api.getFoodDay.mockImplementation(async (date) => dia(date === '2026-08-30' ? [toma(1, 'desayuno', 'Pan')] : [], { date }))
  render(<Comida />)
  await userEvent.click(await screen.findByRole('button', { name: /^domingo 30/ }))
  await screen.findByText('Pan')
  expect(screen.queryByRole('region', { name: /^Ahora/ })).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Otra cosa…' }))
  expect(screen.getByRole('button', { name: 'Destino: Comida' })).toHaveAttribute('aria-pressed', 'true')
})

it('la energía y lo que falta por medir viven en «Tu día en cifras»', async () => {
  api.getFoodDay.mockResolvedValue(
    dia([toma(1, 'desayuno', 'Pan', { fiber: null }), toma(2, 'comida', 'Pollo')], { unknown: { ...CERO, fiber: 1 } }),
  )
  api.getDayEnergy.mockResolvedValue({
    projection: { method: 'projection/1', day_status: 'open', projected_expenditure_kcal: [2380, 2560] },
  })
  render(<Comida />)
  await screen.findByText('Pan')
  expect(screen.queryByRole('button', { name: /Energía del día/ })).not.toBeInTheDocument()
  expect(screen.queryByText(/no es cero/)).not.toBeInTheDocument()

  await userEvent.click(screen.getByRole('button', { name: 'Ver las cifras del día' }))
  expect(await screen.findByRole('button', { name: /Energía del día/ })).toBeInTheDocument()
  // Tocar la nota cierra la hoja y deja sólo lo que hay que completar; la
  // misma nota, ya en la pantalla, lo deshace.
  await userEvent.click(screen.getByRole('button', { name: /no es cero/ }))
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  expect(screen.queryByText('Pollo')).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: /no es cero/ }))
  expect(screen.getByText('Pollo')).toBeInTheDocument()
  expect(screen.queryByText(/no es cero/)).not.toBeInTheDocument()
})

it('un doble toque en «Apuntar» no apunta también la cena', async () => {
  api.logFood.mockImplementation(async () => {
    api.getFoodDay.mockResolvedValue(dia([toma(50, 'comida', 'Arroz')]))
  })
  render(<Comida />)
  await userEvent.click(await screen.findByRole('button', { name: 'Apuntar' }))
  const cena = await screen.findByRole('region', { name: 'Después · Cena' })
  const apuntar = within(cena).getByRole('button', { name: 'Apuntar' })
  await userEvent.click(apuntar)
  expect(api.logFood).toHaveBeenCalledTimes(1)
  // Y enseguida vuelve a servir.
  await waitFor(() => expect(apuntar).toBeEnabled())
})
