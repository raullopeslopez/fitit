// La comida que toca (2026-12-24, #524): en su sitio del día, con lo de siempre o lo
// de ayer y un «Apuntar» que la registra entera.
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import Comida from './Comida.jsx'
import * as api from './api.js'
import { CASILLA, abreComidas } from './pruebaComida.js'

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

const previstas = () => [...document.querySelectorAll('.comida-prevista .comida-nombre')].map((e) => e.textContent)
const nombres = () => [...document.querySelectorAll('.comida-nombre')].map((e) => e.textContent)

it('a las 14:05 la comida va en su sitio, detrás del desayuno, y la casilla sale una sola vez', async () => {
  api.getFoodDay.mockResolvedValue(dia([toma(1, 'desayuno', 'Pan')]))
  render(<Comida />)
  expect(await screen.findByRole('group', { name: 'Lo de siempre en comida' })).toBeInTheDocument()
  expect(nombres()).toEqual(['Desayuno', 'Comida'])
  expect(previstas()).toEqual(['Comida'])
  expect(screen.getAllByRole('button', { name: CASILLA })).toHaveLength(1)

  await userEvent.click(screen.getByRole('button', { name: CASILLA }))
  expect(screen.getByRole('button', { name: 'Destino: Comida' })).toHaveAttribute('aria-pressed', 'true')
})

it('apuntada la comida, toca la siguiente', async () => {
  api.getFoodDay.mockResolvedValue(dia([toma(50, 'comida', 'Arroz')]))
  render(<Comida />)
  expect(await screen.findByRole('group', { name: 'Lo de siempre en cena' })).toBeInTheDocument()
  expect(nombres()).toEqual(['Comida', 'Cena'])
})

it.each([
  [9, [], 'Desayuno'],
  [18, [], 'Cena'],
  [18, [siempre(52, 'Nueces', 'snack')], 'Snack'],
  [22, [], 'Cena'],
])('a las %i, con %j de siempre, la casilla apunta en %s', async (hora, habituales, nombre) => {
  vi.setSystemTime(new Date(2026, 7, 31, hora, 0))
  api.habitualFoods.mockResolvedValue(habituales)
  render(<Comida />)
  await screen.findByRole('button', { name: CASILLA })
  if (habituales.length) await screen.findByRole('group', { name: /^Lo de siempre/ })
  await userEvent.click(screen.getByRole('button', { name: CASILLA }))
  expect(screen.getByRole('button', { name: `Destino: ${nombre}` })).toHaveAttribute('aria-pressed', 'true')
})

it('fuera de las comidas se apunta desde la casilla, con «Sin asignar»', async () => {
  render(<Comida />)
  await userEvent.click(await screen.findByRole('button', { name: CASILLA }))
  await userEvent.click(screen.getByRole('button', { name: 'Destino: Sin asignar' }))
  expect(screen.getByRole('button', { name: 'Destino: Sin asignar' })).toHaveAttribute('aria-pressed', 'true')
})

it('un día pasado lo dice el título, no propone nada y apunta en la primera comida vacía', async () => {
  api.getFoodDay.mockImplementation(async (date) => dia(date === '2026-08-30' ? [toma(1, 'desayuno', 'Pan')] : [], { date }))
  render(<Comida />)
  await userEvent.click(await screen.findByRole('button', { name: /^domingo 30/ }))
  expect(await screen.findByRole('heading', { level: 1, name: 'Ayer' })).toBeInTheDocument()
  await screen.findByRole('button', { name: /^Desayuno,/ })
  expect(previstas()).toEqual([])
  await userEvent.click(screen.getByRole('button', { name: CASILLA }))
  expect(screen.getByRole('button', { name: 'Destino: Comida' })).toHaveAttribute('aria-pressed', 'true')
})

describe('«Como ayer», cuando no hay costumbre', () => {
  const AYER = [
    toma(7, 'comida', 'Merluza', { familia: 'proteina' }),
    toma(8, 'comida', 'Aceite', { familia: 'grasa', measure: 'cda', measure_count: 1 }),
    toma(9, 'cena', 'Tortilla'),
  ]
  let hoy
  beforeEach(() => {
    hoy = dia()
    api.habitualFoods.mockResolvedValue([])
    api.getFoodDay.mockImplementation(async (date) => (date === '2026-08-30' ? dia(AYER, { date }) : hoy))
    api.repeatMeal.mockImplementation(async () => {
      hoy = dia([toma(21, 'comida', 'Merluza'), toma(22, 'comida', 'Aceite')])
      return hoy.entries
    })
    api.deleteFoodEntry.mockResolvedValue(null)
  })

  it('propone la comida de ayer; tocarla enseña qué se va a apuntar, con su medida', async () => {
    render(<Comida />)
    const fila = await screen.findByRole('group', { name: 'Como ayer en comida' })
    expect(fila.querySelectorAll('.is-previsto')).toHaveLength(2)
    await userEvent.click(within(fila).getByRole('button', { name: 'Comida, como ayer: Merluza, Aceite' }))
    expect(within(fila).getByText('Merluza')).toBeInTheDocument()
    expect(within(fila).getByText('1 cda')).toBeInTheDocument()
    expect(within(fila).queryByText('Tortilla')).not.toBeInTheDocument()
  })

  it('un toque la apunta entera, y «Deshacer» la quita entera', async () => {
    render(<Comida />)
    const fila = await screen.findByRole('group', { name: 'Como ayer en comida' })
    await userEvent.click(within(fila).getByRole('button', { name: 'Apuntar' }))
    expect(api.repeatMeal).toHaveBeenCalledWith({ fromDate: '2026-08-30', mealSlot: 'comida' })
    expect(api.logFood).not.toHaveBeenCalled()

    const aviso = await screen.findByRole('status')
    expect(aviso).toHaveTextContent('Comida apuntada')
    await userEvent.click(within(aviso).getByRole('button', { name: 'Deshacer' }))
    await waitFor(() => expect(api.deleteFoodEntry.mock.calls).toEqual([[21], [22]]))
  })

  it('si no se puede, lo dice y no queda nada apuntado', async () => {
    api.repeatMeal.mockRejectedValue(new Error('red'))
    render(<Comida />)
    await userEvent.click(await screen.findByRole('button', { name: 'Apuntar' }))
    expect(await screen.findByText('No se ha podido apuntar.')).toBeInTheDocument()
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
  })

  it('la costumbre va antes que ayer', async () => {
    api.habitualFoods.mockResolvedValue([siempre(50, 'Arroz', 'comida')])
    render(<Comida />)
    expect(await screen.findByRole('group', { name: 'Lo de siempre en comida' })).toBeInTheDocument()
    expect(screen.queryByRole('group', { name: /^Como ayer/ })).not.toBeInTheDocument()
  })

  it('si ayer no se apuntó esa comida, no propone nada', async () => {
    api.getFoodDay.mockImplementation(async (date) => dia([], { date }))
    render(<Comida />)
    expect(await screen.findByText('Nada apuntado')).toBeInTheDocument()
  })
})

it('la energía y lo que falta por medir viven en «Tu día en cifras»', async () => {
  api.getFoodDay.mockResolvedValue(
    dia([toma(1, 'desayuno', 'Pan', { fiber: null }), toma(2, 'comida', 'Pollo')], { unknown: { ...CERO, fiber: 1 } }),
  )
  api.getDayEnergy.mockResolvedValue({
    projection: { method: 'projection/1', day_status: 'open', projected_expenditure_kcal: [2380, 2560] },
  })
  render(<Comida />)
  await abreComidas()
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
  const cena = await screen.findByRole('group', { name: 'Lo de siempre en cena' })
  const apuntar = within(cena).getByRole('button', { name: 'Apuntar' })
  await userEvent.click(apuntar)
  expect(api.logFood).toHaveBeenCalledTimes(1)
  // Y enseguida vuelve a servir.
  await waitFor(() => expect(apuntar).toBeEnabled())
})
