import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import * as api from './api.js'
import Comida from './Comida.jsx'
import { CASILLA, abreSemana } from './pruebaComida.js'

vi.mock('./api.js')

// «Añadir algo más» (#560, #561): la barra crece con lo de siempre, tus favoritos
// delante, y un «+» lo apunta. El catálogo entero, sólo si se pide.

const nada = { kcal: null, protein: null, fat: null, carbs: null, fiber: null }
const dia = (extra = {}) => ({
  date: '2026-08-31',
  entries: [],
  totals: nada,
  unknown: { kcal: 0, protein: 0, fat: 0, carbs: 0, fiber: 0 },
  by_slot: ['desayuno', 'comida', 'cena', 'snack', null].map((slot) => ({ slot, totals: nada, unknown: {} })),
  label_reading: true,
  ...extra,
})
const mio = (food_id, name, times, extra = {}) => ({
  food_id, name, short_name: null, brand: null, grams: 100, kcal: 90, meal_slot: null, times, with_bone: false, measure: null, measure_count: null, favorite: false, ...extra,
})
const MIOS = [
  mio(6, 'Plátano', 5, { favorite: true, grams: 120 }),
  mio(1, 'Leche semidesnatada', 30, { grams: 200, measure: 'vaso', measure_count: 1 }),
  mio(2, 'Aguacate', 9, { grams: 75 }),
  mio(3, 'Atún en agua', 8, { grams: 80 }),
  mio(4, 'Jamón serrano', 7, { grams: 40, with_bone: true }),
  mio(5, 'Mandarina', 2),
  mio(7, 'Cúrcuma', 0),
]
const plato = (id, name, extra = {}) => ({
  id, name, kind: 'casa', slots: ['cena'], servings: 1, per_serving: { kcal: 480 }, pending: [], notes: '', source_url: null, favorite: false, times: 0,
  ingredients: [{ id: 1, food_id: 1, food_name: 'Merluza', grams: 200, estimated: false }], ...extra,
})
const PLATOS = [plato(20, 'Merluza con patata', { times: 12 }), plato(21, 'Pizza casera', { favorite: true, times: 9 }), plato(22, 'Bar Pepe', { kind: 'fuera', times: 40 })]
const alimento = (id, name, extra = {}) => ({
  id, name, brand: null, kcal_100g: 61, protein_100g: 1, fat_100g: 0, carbs_100g: 15, fiber_100g: 3, portions: [], is_mine: false, refuse_pct: null, favorite: false, ...extra,
})

beforeEach(() => {
  vi.resetAllMocks()
  vi.setSystemTime(new Date(2026, 7, 31, 18, 0))
  api.getFoodDay.mockResolvedValue(dia())
  api.getFoodWeek.mockResolvedValue([])
  api.searchFoods.mockResolvedValue([])
  api.habitualFoods.mockResolvedValue([])
  api.usualAmounts.mockResolvedValue([])
  api.myFoods.mockResolvedValue(MIOS)
  api.listDishes.mockResolvedValue(PLATOS)
  api.getPlan.mockResolvedValue(null)
  api.logFood.mockResolvedValue({ id: 900 })
  api.logDish.mockResolvedValue([{ id: 901 }, { id: 902 }])
  api.deleteFoodEntry.mockResolvedValue(null)
  api.getFood.mockImplementation(async (id) => alimento(id, 'Plátano', { favorite: true }))
})
afterEach(() => vi.useRealTimers())

const panel = () => screen.getByRole('dialog', { name: 'Añadir algo más' })
const filas = () => within(panel()).queryAllByRole('listitem').map((li) => within(li).getAllByRole('button')[0].getAttribute('aria-label') ?? '')
const campo = () => within(panel()).getByRole('searchbox', { name: 'Busca alimentos o platos' })

async function abrir() {
  render(<Comida />)
  await userEvent.click(await screen.findByRole('button', { name: CASILLA }))
  await screen.findByRole('dialog', { name: 'Añadir algo más' })
  await waitFor(() => expect(filas().length).toBeGreaterThan(0))
}

it('se abre con lo de siempre: favoritos delante y luego lo que más se repite, platos incluidos', async () => {
  await abrir()
  expect(within(panel()).getByRole('heading', { name: 'Lo de siempre' })).toBeInTheDocument()
  expect(filas()).toEqual([
    'Abrir Pizza casera, favorito', 'Abrir Plátano, favorito', 'Abrir Leche semidesnatada', 'Abrir Merluza con patata',
    'Abrir Aguacate', 'Abrir Atún en agua', 'Abrir Jamón serrano', 'Abrir Mandarina',
  ])
  // Ni a qué comida, ni recetas: aquí se viene a apuntar.
  expect(within(panel()).queryByRole('button', { name: /^Destino|^Recetas/ })).not.toBeInTheDocument()
})

it('el «+» apunta con tu cantidad, según la hora, y se deshace', async () => {
  await abrir()
  await userEvent.click(within(panel()).getByRole('button', { name: 'Apuntar Leche semidesnatada' }))
  expect(api.logFood).toHaveBeenCalledWith(expect.objectContaining({ foodId: 1, measure: 'vaso', quantity: 1, mealSlot: 'snack' }))
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  await userEvent.click(await screen.findByRole('button', { name: 'Deshacer' }))
  expect(api.deleteFoodEntry).toHaveBeenCalledWith(900)
})

it('lo que se pesa con hueso se apunta con hueso', async () => {
  await abrir()
  await userEvent.click(within(panel()).getByRole('button', { name: 'Apuntar Jamón serrano' }))
  expect(api.logFood).toHaveBeenCalledWith(expect.objectContaining({ foodId: 4, grams: 40, withBone: true }))
})

it('un plato entra en la comida que toca', async () => {
  await abrir()
  await userEvent.click(within(panel()).getByRole('button', { name: 'Apuntar Pizza casera' }))
  expect(api.logDish).toHaveBeenCalledWith(21, expect.objectContaining({ servings: 1, meal_slot: 'cena' }))
})

it('buscar se queda con lo tuyo que coincide, por principio de palabra, y resalta lo escrito', async () => {
  await abrir()
  await userEvent.type(campo(), 'AGU')
  expect(filas()).toEqual(['Abrir Aguacate', 'Abrir Atún en agua'])
  expect(within(panel()).getByRole('heading', { name: 'En tus alimentos' })).toBeInTheDocument()
  expect([...panel().querySelectorAll('mark')].map((m) => m.textContent)).toEqual(['Agu', 'agu'])
  expect(api.searchFoods).not.toHaveBeenCalled()
  await userEvent.clear(campo())
  await userEvent.type(campo(), 'merl')
  expect(filas()).toEqual(['Abrir Merluza con patata'])
  // Lo que diste de alta y no has apuntado también es tuyo.
  await userEvent.clear(campo())
  await userEvent.type(campo(), 'curcuma')
  expect(filas()).toEqual(['Abrir Cúrcuma'])
  await userEvent.click(within(panel()).getByRole('button', { name: 'Borrar lo escrito' }))
  expect(campo()).toHaveValue('')
  expect(filas()).toHaveLength(8)
})

it('lo nuevo se busca en todos los alimentos sólo si se pide, y se apunta con 100 g', async () => {
  api.searchFoods.mockResolvedValue([alimento(50, 'Kiwi'), alimento(51, 'Kiwi amarillo', { favorite: true })])
  await abrir()
  await userEvent.type(campo(), 'kiwi')
  expect(within(panel()).getByText('No lo has comido antes.')).toBeInTheDocument()
  expect(api.searchFoods).not.toHaveBeenCalled()
  await userEvent.click(within(panel()).getByRole('button', { name: 'Buscar «kiwi» en todos los alimentos' }))
  expect(await within(panel()).findByRole('heading', { name: 'En todos los alimentos' })).toBeInTheDocument()
  await waitFor(() => expect(filas()).toEqual(['Abrir Kiwi amarillo, favorito', 'Abrir Kiwi']))
  await userEvent.click(within(panel()).getByRole('button', { name: 'Apuntar Kiwi' }))
  expect(api.logFood).toHaveBeenCalledWith(expect.objectContaining({ foodId: 50, grams: 100, mealSlot: 'snack' }))
})

it('aunque algo tuyo coincida, se puede buscar en todos', async () => {
  await abrir()
  await userEvent.type(campo(), 'leche')
  expect(filas()).toEqual(['Abrir Leche semidesnatada'])
  await userEvent.click(within(panel()).getByRole('button', { name: 'Buscar «leche» en todos los alimentos' }))
  await waitFor(() => expect(api.searchFoods).toHaveBeenCalledWith('leche'))
})

it('si tampoco está entre todos, se da de alta', async () => {
  await abrir()
  await userEvent.type(campo(), 'piquillos')
  await userEvent.click(within(panel()).getByRole('button', { name: /en todos los alimentos/ }))
  expect(await within(panel()).findByText('Ningún alimento se llama así.')).toBeInTheDocument()
  await userEvent.click(within(panel()).getByRole('button', { name: 'Crear «piquillos»' }))
  expect(await screen.findByLabelText('Nombre')).toHaveValue('piquillos')
})

it('sin red a media búsqueda lo dice y deja reintentar', async () => {
  api.searchFoods.mockRejectedValueOnce(new Error('red'))
  await abrir()
  await userEvent.type(campo(), 'kiwi')
  await userEvent.click(within(panel()).getByRole('button', { name: /en todos los alimentos/ }))
  expect(await within(panel()).findByText('No se ha podido buscar.')).toBeInTheDocument()
  api.searchFoods.mockResolvedValue([alimento(50, 'Kiwi')])
  await userEvent.click(within(panel()).getByRole('button', { name: 'Reintentar' }))
  await waitFor(() => expect(filas()).toEqual(['Abrir Kiwi']))
})

it('el nombre de un alimento abre su hoja, con «Favorito», y quitarlo lo baja en la lista', async () => {
  await abrir()
  await userEvent.click(within(panel()).getByRole('button', { name: 'Abrir Plátano, favorito' }))
  const hoja = await screen.findByRole('dialog', { name: 'Detalle del alimento' })
  const boton = within(hoja).getByRole('button', { name: 'Favorito' })
  expect(boton).toHaveAttribute('aria-pressed', 'true')
  api.myFoods.mockResolvedValue([...MIOS.slice(1, 5), { ...MIOS[0], favorite: false }, ...MIOS.slice(5)])
  await userEvent.click(boton)
  expect(api.ponFavorito).toHaveBeenCalledWith('alimento', 6, false)
  await userEvent.click(within(hoja).getByRole('button', { name: 'Cerrar' }))
  await waitFor(() => expect(filas().indexOf('Abrir Plátano')).toBe(6))
})

it('la ficha se abre con tu cantidad, sin preguntarla, y atrás vuelve a la lista', async () => {
  api.getFood.mockResolvedValue(alimento(1, 'Leche semidesnatada', { protein_100g: 3 }))
  await abrir()
  await userEvent.click(within(panel()).getByRole('button', { name: 'Abrir Leche semidesnatada' }))
  expect(await screen.findByRole('button', { name: 'Añadir 1 vaso' })).toBeInTheDocument()
  expect(api.usualAmounts).not.toHaveBeenCalled()
  await userEvent.keyboard('{Escape}')
  expect(panel()).toBeInTheDocument()
  await userEvent.click(within(panel()).getByRole('button', { name: 'Abrir Leche semidesnatada' }))
  await userEvent.click(await screen.findByRole('button', { name: 'Añadir 1 vaso' }))
  expect(api.logFood).toHaveBeenCalledWith(expect.objectContaining({ foodId: 1, grams: null, measure: 'vaso', quantity: 1, mealSlot: 'snack' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
})

it('el nombre de un plato abre su receta y de ella se vuelve a Añadir', async () => {
  await abrir()
  await userEvent.click(within(panel()).getByRole('button', { name: 'Abrir Merluza con patata' }))
  const receta = await screen.findByRole('dialog', { name: 'Merluza con patata' })
  expect(within(receta).getByText('Merluza')).toBeInTheDocument()
  await userEvent.click(within(receta).getByRole('button', { name: 'Añadir' }))
  expect(panel()).toBeInTheDocument()
})

it('sin favoritos no dice nada de ellos', async () => {
  api.myFoods.mockResolvedValue(MIOS.map((m) => ({ ...m, favorite: false })))
  api.listDishes.mockResolvedValue([PLATOS[0]])
  await abrir()
  expect(filas()[0]).toBe('Abrir Leche semidesnatada')
  expect(panel()).not.toHaveTextContent(/favorit/i)
})

it('sin nada apuntado todavía, lo dice y el buscador sirve', async () => {
  api.myFoods.mockResolvedValue([])
  api.listDishes.mockResolvedValue([])
  render(<Comida />)
  await userEvent.click(await screen.findByRole('button', { name: CASILLA }))
  expect(await within(panel()).findByText('Aquí saldrá lo que más comes.')).toBeInTheDocument()
  await userEvent.type(campo(), 'pan')
  expect(within(panel()).getByRole('button', { name: 'Buscar «pan» en todos los alimentos' })).toBeInTheDocument()
})

it('si tus alimentos no llegan, se puede reintentar', async () => {
  api.myFoods.mockRejectedValue(new Error('red'))
  api.listDishes.mockResolvedValue([])
  render(<Comida />)
  await userEvent.click(await screen.findByRole('button', { name: CASILLA }))
  expect(await within(panel()).findByText('No se ha podido cargar.')).toBeInTheDocument()
  api.myFoods.mockResolvedValue(MIOS)
  await userEvent.click(within(panel()).getByRole('button', { name: 'Reintentar' }))
  await waitFor(() => expect(filas()).toHaveLength(6))
})

it('en un día pasado apunta en ese día', async () => {
  const ayer = '2026-08-30'
  api.getFoodWeek.mockResolvedValue([{ date: ayer, kcal: 1, target_kcal: 2 }, { date: '2026-08-31', kcal: 1, target_kcal: 2 }])
  api.getFoodDay.mockImplementation(async (date) => dia({ date }))
  render(<Comida />)
  await abreSemana()
  await userEvent.click(await screen.findByRole('button', { name: /^domingo 30/ }))
  await userEvent.click(await screen.findByRole('button', { name: /^Añadir algo más para ayer/ }))
  await userEvent.click(await within(panel()).findByRole('button', { name: 'Apuntar Plátano' }))
  const { loggedAt, mealSlot } = api.logFood.mock.calls[0][0]
  expect(loggedAt).toMatch(/^2026-08-30T/)
  expect(mealSlot).toBe('desayuno')
})

it('se cierra tocando fuera, con Escape y con el gesto de atrás', async () => {
  await abrir()
  await userEvent.click(document.querySelector('.anadir-velo'))
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: CASILLA }))
  await userEvent.keyboard('{Escape}')
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: CASILLA }))
  act(() => window.dispatchEvent(new PopStateEvent('popstate')))
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
})

it('dictar y la cámara van en el buscador; escribiendo, dejan su sitio a borrar', async () => {
  await abrir()
  expect(within(panel()).getByRole('button', { name: 'Dictar' })).toBeInTheDocument()
  expect(within(panel()).getByLabelText('Abrir la cámara')).toBeInTheDocument()
  await userEvent.type(campo(), 'a')
  expect(within(panel()).queryByRole('button', { name: 'Dictar' })).not.toBeInTheDocument()
  expect(within(panel()).queryByLabelText('Abrir la cámara')).not.toBeInTheDocument()
})

it('dos que se llaman igual se distinguen', async () => {
  api.myFoods.mockResolvedValue([mio(1, 'Yogur', 3, { brand: 'Danone' }), mio(2, 'Yogur', 2, { brand: 'Hacendado' }), mio(3, 'Pan', 1, { brand: 'Bimbo' })])
  api.listDishes.mockResolvedValue([])
  await abrir()
  expect(panel()).toHaveTextContent('Danone')
  expect(panel()).toHaveTextContent('Hacendado')
  expect(panel()).not.toHaveTextContent('Bimbo')
})

it('de lo que nunca has apuntado y lleva hueso, el «+» abre su hoja', async () => {
  api.myFoods.mockResolvedValue([mio(9, 'Muslo de pollo', 0, { favorite: true })])
  api.getFood.mockResolvedValue(alimento(9, 'Muslo de pollo', { refuse_pct: 30, kcal_basis: 'edible' }))
  await abrir()
  await userEvent.click(within(panel()).getByRole('button', { name: 'Apuntar Muslo de pollo' }))
  expect(await screen.findByRole('button', { name: 'Pesado con hueso' })).toBeInTheDocument()
  expect(api.logFood).not.toHaveBeenCalled()
})

it('en todos los alimentos también va delante lo tuyo, con tu cantidad', async () => {
  api.searchFoods.mockResolvedValue([alimento(70, 'Aguacate, pulpa'), alimento(71, 'Aguacate mío', { is_mine: true }), alimento(2, 'Aguacate')])
  await abrir()
  await userEvent.type(campo(), 'aguacate')
  await userEvent.click(within(panel()).getByRole('button', { name: /en todos los alimentos/ }))
  await waitFor(() => expect(filas()).toEqual(['Abrir Aguacate', 'Abrir Aguacate mío', 'Abrir Aguacate, pulpa']))
  expect(within(panel()).getByText('75 g')).toBeInTheDocument()
})
