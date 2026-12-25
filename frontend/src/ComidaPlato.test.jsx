import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import Comida from './Comida.jsx'
import * as api from './api.js'
import { abreComidas } from './pruebaComida.js'

vi.mock('./api.js')

// Comida → un plato apuntado es una fila que abre su hoja (#503).

function toma(id, overrides = {}) {
  return {
    id,
    logged_at: '2026-08-31T12:20:00Z',
    log_date: '2026-08-31',
    meal_slot: 'comida',
    food_id: id,
    food_name: `Alimento ${id}`,
    grams: 100,
    kcal: 100,
    protein: 5,
    fat: 5,
    carbs: 5,
    fiber: 1,
    entry_source: 'dish',
    dish_id: 7,
    group_id: 'g1',
    group_name: 'lentejas con chorizo',
    group_servings: 1,
    ...overrides,
  }
}

const LENTEJAS = [
  toma(1, { food_name: 'Lentejas pardinas', grams: 80, kcal: 280 }),
  toma(2, { food_name: 'Chorizo', grams: 30, kcal: 137 }),
]
const YOGUR = toma(3, { food_name: 'Yogur natural', dish_id: null, group_id: null, group_name: null, group_servings: null, entry_source: 'manual' })

function day(entries) {
  return {
    date: '2026-08-31',
    entries,
    totals: { kcal: 517, protein: 15, fat: 15, carbs: 15, fiber: 3 },
    unknown: { kcal: 0, protein: 0, fat: 0, carbs: 0, fiber: 0 },
    by_slot: ['desayuno', 'comida', 'cena', 'snack', null].map((slot) => ({ slot, totals: {}, unknown: {} })),
    label_reading: false,
  }
}

function swipeOpen(row) {
  fireEvent.pointerDown(row, { clientX: 200 })
  fireEvent.pointerMove(row, { clientX: 100 })
  fireEvent.pointerUp(row, { clientX: 100 })
}

const filaPlato = () => screen.findByRole('button', { name: /Lentejas con chorizo/ })

beforeEach(() => {
  vi.resetAllMocks()
  vi.setSystemTime(new Date(2026, 7, 31, 15, 0))
  api.getFoodDay.mockResolvedValue(day([...LENTEJAS, YOGUR]))
  api.getFoodWeek.mockResolvedValue([])
  api.searchFoods.mockResolvedValue([])
  api.frequentFoods.mockResolvedValue([])
  api.usualAmounts.mockResolvedValue([])
  api.listDishes.mockResolvedValue([])
  api.getTargetProfile.mockResolvedValue({})
  api.getPlan.mockResolvedValue(null)
  api.getAdherence.mockResolvedValue(null)
  api.getTargetProposal.mockResolvedValue({ kcal: null, source: null, days: 0, missing: [] })
  api.getReview.mockResolvedValue({ due: false })
  api.updateFoodGroup.mockResolvedValue([])
  api.deleteFoodGroup.mockResolvedValue(null)
  api.restoreFoodGroup.mockResolvedValue([])
  api.correctFoodEntry.mockResolvedValue({})
  api.deleteFoodEntry.mockResolvedValue(null)
})

afterEach(() => {
  vi.useRealTimers()
})

test('el plato es una fila con sus raciones; sus ingredientes no salen sueltos', async () => {
  render(<Comida />)
  await abreComidas()
  const fila = await filaPlato()
  expect(fila).toHaveTextContent('1 ración')
  expect(screen.queryByText('Chorizo')).toBeNull()
  expect(screen.getByText('Yogur natural')).toBeInTheDocument()
})

test('media ración más y cerrar: reescala el plato, con «Deshacer»', async () => {
  render(<Comida />)
  await abreComidas()
  await userEvent.click(await filaPlato())
  const hoja = screen.getByRole('dialog', { name: 'Editar Lentejas con chorizo' })
  await userEvent.click(within(hoja).getByRole('button', { name: 'Media ración más' }))
  await userEvent.click(within(hoja).getByRole('button', { name: 'Cerrar' }))
  expect(api.updateFoodGroup).toHaveBeenCalledWith('g1', { servings: 1.5 })
  const aviso = await screen.findByRole('status')
  expect(aviso).toHaveTextContent('Lentejas con chorizo: 1 ración → 1½ raciones')
  await userEvent.click(within(aviso).getByRole('button', { name: 'Deshacer' }))
  await waitFor(() => expect(api.updateFoodGroup).toHaveBeenLastCalledWith('g1', { servings: 1 }))
})

test('tocar un ingrediente entra en él en la misma hoja, y «‹» vuelve al plato guardando', async () => {
  render(<Comida />)
  await abreComidas()
  await userEvent.click(await filaPlato())
  await userEvent.click(screen.getByRole('button', { name: /^Chorizo/ }))
  expect(screen.queryByRole('dialog', { name: 'Editar Lentejas con chorizo' })).toBeNull()
  const hoja = screen.getByRole('dialog', { name: 'Editar Chorizo' })
  await userEvent.click(within(hoja).getByRole('button', { name: 'Diez gramos más' }))
  await userEvent.click(within(hoja).getByRole('button', { name: '‹ Lentejas con chorizo' }))
  expect(api.correctFoodEntry).toHaveBeenCalledWith(2, { grams: 40 })
  expect(await screen.findByRole('dialog', { name: 'Editar Lentejas con chorizo' })).toBeInTheDocument()
})

test('deslizar el plato lo borra entero, sin diálogo, con «Deshacer» en su sitio', async () => {
  render(<Comida />)
  await abreComidas()
  swipeOpen(await filaPlato())
  api.getFoodDay.mockResolvedValue(day([YOGUR]))
  await userEvent.click(screen.getByRole('button', { name: 'Borrar Lentejas con chorizo' }))
  expect(screen.queryByRole('alertdialog')).toBeNull()
  expect(api.deleteFoodGroup).toHaveBeenCalledWith('g1')
  expect(await screen.findByText('Lentejas con chorizo borrada.')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Deshacer el borrado de Lentejas con chorizo' }))
  expect(api.restoreFoodGroup).toHaveBeenCalledWith(
    expect.objectContaining({
      name: 'lentejas con chorizo',
      servings: 1,
      dishId: 7,
      mealSlot: 'comida',
      entries: LENTEJAS,
    }),
  )
})

test('lo de Tus platos de antes se borra toma a toma y sale con «—»', async () => {
  const antes = LENTEJAS.map((e) => ({ ...e, group_id: null, group_servings: null }))
  api.getFoodDay.mockResolvedValue(day(antes))
  render(<Comida />)
  await abreComidas()
  const fila = await filaPlato()
  expect(fila).toHaveTextContent('—')
  swipeOpen(fila)
  await userEvent.click(screen.getByRole('button', { name: 'Borrar Lentejas con chorizo' }))
  await waitFor(() => expect(api.deleteFoodEntry).toHaveBeenCalledTimes(2))
  expect(api.deleteFoodGroup).not.toHaveBeenCalled()
})

// Renombrar (#504): el chat le pone nombre al plato que le dictas sin decirlo,
// y aquí se cambia. Tocar el nombre lo deja escribir en su sitio; cerrar guarda.
test('tocar el nombre, escribir y cerrar: renombra el plato, con «Deshacer»', async () => {
  render(<Comida />)
  await abreComidas()
  await userEvent.click(await filaPlato())
  const hoja = screen.getByRole('dialog', { name: 'Editar Lentejas con chorizo' })
  await userEvent.click(within(hoja).getByRole('button', { name: 'Cambiar nombre de Lentejas con chorizo' }))
  const campo = within(hoja).getByRole('textbox', { name: 'Nombre del plato' })
  expect(campo).toHaveFocus()
  await userEvent.clear(campo)
  await userEvent.type(campo, 'Lentejas de la abuela')
  await userEvent.click(within(hoja).getByRole('button', { name: 'Cerrar' }))
  expect(api.updateFoodGroup).toHaveBeenCalledWith('g1', { name: 'Lentejas de la abuela' })
  const aviso = await screen.findByRole('status')
  expect(aviso).toHaveTextContent('Lentejas con chorizo → Lentejas de la abuela')
  await userEvent.click(within(aviso).getByRole('button', { name: 'Deshacer' }))
  await waitFor(() =>
    expect(api.updateFoodGroup).toHaveBeenLastCalledWith('g1', { name: 'lentejas con chorizo' }),
  )
})

test('Intro en el nombre cierra la hoja y guarda, con las raciones si cambiaron', async () => {
  render(<Comida />)
  await abreComidas()
  await userEvent.click(await filaPlato())
  const hoja = screen.getByRole('dialog', { name: 'Editar Lentejas con chorizo' })
  await userEvent.click(within(hoja).getByRole('button', { name: 'Media ración más' }))
  await userEvent.click(within(hoja).getByRole('button', { name: 'Cambiar nombre de Lentejas con chorizo' }))
  const campo = within(hoja).getByRole('textbox', { name: 'Nombre del plato' })
  await userEvent.clear(campo)
  await userEvent.type(campo, 'Lentejas{Enter}')
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(api.updateFoodGroup).toHaveBeenCalledWith('g1', { servings: 1.5, name: 'Lentejas' })
  expect(await screen.findByRole('status')).toHaveTextContent(
    'Lentejas con chorizo → Lentejas · 1 ración → 1½ raciones',
  )
})

test('un nombre vacío no renombra nada', async () => {
  render(<Comida />)
  await abreComidas()
  await userEvent.click(await filaPlato())
  const hoja = screen.getByRole('dialog', { name: 'Editar Lentejas con chorizo' })
  await userEvent.click(within(hoja).getByRole('button', { name: 'Cambiar nombre de Lentejas con chorizo' }))
  await userEvent.clear(within(hoja).getByRole('textbox', { name: 'Nombre del plato' }))
  await userEvent.click(within(hoja).getByRole('button', { name: 'Cerrar' }))
  expect(api.updateFoodGroup).not.toHaveBeenCalled()
})

test('lo de Tus platos de antes no se puede renombrar: no tiene grupo', async () => {
  api.getFoodDay.mockResolvedValue(day(LENTEJAS.map((e) => ({ ...e, group_id: null, group_servings: null }))))
  render(<Comida />)
  await abreComidas()
  await userEvent.click(await filaPlato())
  const hoja = screen.getByRole('dialog', { name: 'Editar Lentejas con chorizo' })
  expect(within(hoja).queryByRole('button', { name: /Cambiar nombre/ })).toBeNull()
  expect(within(hoja).getByRole('heading', { name: 'Lentejas con chorizo' })).toBeInTheDocument()
})
