// Abrir lo que toca para cambiarlo antes de apuntarlo (#559).
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import Comida from './Comida.jsx'
import * as api from './api.js'

vi.mock('./api.js')

const HOY = '2026-08-12'
const NADA = { kcal: null, protein: null, fat: null, carbs: null, fiber: null }
const dia = (entries = []) => ({
  date: HOY, entries, totals: NADA, unknown: {}, target_kcal: 2300, remaining_kcal: 850,
  by_slot: ['desayuno', 'comida', 'cena', 'snack', null].map((slot) => ({ slot, totals: NADA })),
})
const FILA = {
  id: 9, log_date: HOY, slot: 'cena', dish_id: 4, dish_name: 'Contramuslo, patata y judía verde', kcal: 640, status: null,
  items: [
    { food_id: 1, food_name: 'Pollo, contramuslo', short_name: 'Contramuslo', grams: 200, kcal_100g: 200 },
    { food_id: 2, food_name: 'Patata, cruda', short_name: 'Patata', grams: 200, kcal_100g: 80 },
    { food_id: 3, food_name: 'Judía verde, cruda', short_name: 'Judía verde', grams: 200, kcal_100g: 40 },
  ],
}
const MIOS = [
  { food_id: 2, name: 'Patata', grams: 200, kcal: 160, times: 30 },
  { food_id: 51, name: 'Plátano', grams: 120, kcal: 107, times: 20, measure: null },
  { food_id: 50, name: 'Arroz cocido', grams: 150, kcal: 195, times: 12 },
  { food_id: 52, name: 'Pan', grams: 60, kcal: 150, times: 9 },
  { food_id: 53, name: 'Mandarina', grams: 80, kcal: null, times: 5 },
  { food_id: 54, name: 'Aguacate', grams: 70, kcal: 112, times: 1 },
]
const PLATOS = [
  { id: 4, name: 'Contramuslo, patata y judía verde', servings: 1, kind: 'casa', slots: null, ingredients: [], pending: [] },
  { id: 7, name: 'Wraps de carne', servings: 2, kind: 'casa', slots: ['cena'], pending: [], ingredients: [{ food_id: 8, food_name: 'Carne', grams: 300, kcal_100g: 200 }] },
  { id: 8, name: 'Tostada', servings: 1, kind: 'casa', slots: ['desayuno'], ingredients: [], pending: [] },
  { id: 10, name: 'A medias', servings: 1, kind: 'casa', slots: null, ingredients: [], pending: [{ name: 'x', grams: 1 }] },
]

beforeEach(() => {
  vi.resetAllMocks()
  vi.setSystemTime(new Date(`${HOY}T21:00:00`))
  api.getFoodDay.mockResolvedValue(dia())
  api.getFoodWeek.mockResolvedValue([])
  api.frequentFoods.mockResolvedValue([])
  api.habitualFoods.mockResolvedValue([])
  api.listDishes.mockResolvedValue(PLATOS)
  api.getPlan.mockResolvedValue({ week_start: '2026-08-10', entries: [FILA] })
  api.myFoods.mockResolvedValue(MIOS)
  api.setPlanEntry.mockResolvedValue({})
  api.logPlanEntry.mockResolvedValue({})
})
afterEach(() => vi.useRealTimers())
// «Apuntar» descansa 600 ms: que el último acabe antes de desmontar el banco.
afterAll(() => new Promise((ok) => setTimeout(ok, 700)))

const fila = () => screen.getByRole('group', { name: 'Del plan en cena' })
async function abrir() {
  render(<Comida />)
  await userEvent.click(await screen.findByRole('button', { name: /^Cena, del plan/ }))
}
const toca = (name) => userEvent.click(screen.getByRole('button', { name }))
const apuntar = () => userEvent.click(within(fila()).getByRole('button', { name: 'Apuntar' }))

it('sin cambiar nada, «Apuntar» con la comida abierta manda lo del plan', async () => {
  await abrir()
  expect(screen.getByRole('button', { name: 'Cantidad de patata: 200 g' })).toBeInTheDocument()
  expect(within(fila()).getAllByRole('button', { name: 'Apuntar' })).toHaveLength(1)
  await apuntar()
  expect(api.setPlanEntry).toHaveBeenCalledWith(9, 'done')
  expect(api.logPlanEntry).not.toHaveBeenCalled()
})

it('medio plato, en un toque, baja todo a la mitad', async () => {
  await abrir()
  await toca('1 plato: cambiar a medio')
  expect(fila()).toHaveTextContent('Cena · 320 kcal')
  expect(screen.getByRole('button', { name: 'Cantidad de patata: 100 g' })).toBeInTheDocument()
  await apuntar()
  expect(api.logPlanEntry).toHaveBeenCalledWith(9, expect.objectContaining({ status: 'done', servings: 0.5 }))
})

it('cerrada sin apuntar conserva lo cambiado, y se apunta así', async () => {
  await abrir()
  await toca('1 plato: cambiar a medio')
  await toca(/^Cena, del plan/)
  expect(screen.queryByRole('button', { name: /^Cantidad de patata/ })).not.toBeInTheDocument()
  expect(fila()).toHaveTextContent('Cena · ½ plato · 320 kcal')
  await apuntar()
  expect(api.logPlanEntry).toHaveBeenCalled()
})

it('la cifra abre la rueda, de 10 en 10, y las kcal van con ella', async () => {
  await abrir()
  await toca('Cantidad de patata: 200 g')
  const rueda = screen.getByRole('spinbutton', { name: 'Cantidad de patata' })
  expect(rueda).toHaveAttribute('aria-valuetext', '200 g')
  fireEvent.keyDown(rueda, { key: 'ArrowUp' })
  expect(rueda).toHaveAttribute('aria-valuetext', '190 g')
  expect(fila()).toHaveTextContent('632 kcal')
})

it('hasta 50 g va de 1 en 1, y desde ahí de 10 en 10', async () => {
  api.getPlan.mockResolvedValue({
    week_start: '2026-08-10',
    entries: [{ ...FILA, items: [...FILA.items, { food_id: 4, food_name: 'Aceite', short_name: 'Aceite', grams: 13, kcal_100g: 900 }] }],
  })
  await abrir()
  await toca('Cantidad de aceite: 13 g')
  const rueda = screen.getByRole('spinbutton')
  fireEvent.keyDown(rueda, { key: 'ArrowDown' })
  expect(rueda).toHaveAttribute('aria-valuetext', '14 g')
  for (let i = 0; i < 37; i += 1) fireEvent.keyDown(rueda, { key: 'ArrowDown' })
  expect(rueda).toHaveAttribute('aria-valuetext', '60 g')
})

it('tocar la cifra elegida deja teclearla', async () => {
  await abrir()
  await toca('Cantidad de patata: 200 g')
  await userEvent.click(within(screen.getByRole('spinbutton')).getByText('200'))
  const campo = screen.getByRole('textbox', { name: 'Cantidad de patata, en g' })
  await userEvent.clear(campo)
  await userEvent.type(campo, '125{Enter}')
  expect(screen.getByRole('button', { name: 'Cantidad de patata: 125 g' })).toBeInTheDocument()
  expect(fila()).toHaveTextContent('580 kcal')
})

it('borrar lo tecleado no apunta 0: se queda lo que había', async () => {
  await abrir()
  await toca('Cantidad de patata: 200 g')
  await userEvent.click(within(screen.getByRole('spinbutton')).getByText('200'))
  await userEvent.clear(screen.getByRole('textbox', { name: /^Cantidad de patata/ }))
  await userEvent.keyboard('{Enter}')
  expect(screen.getByRole('button', { name: 'Cantidad de patata: 200 g' })).toBeInTheDocument()
})

const lista = (name) => screen.findByRole('group', { name })
const cerrada = () => waitFor(() => expect(screen.queryByRole('searchbox')).not.toBeInTheDocument())

it('el nombre cambia qué, debajo de su fila: cuatro tuyos, sin los que ya lleva, y el plato se pone al día', async () => {
  await abrir()
  await toca('Cambiar patata')
  const panel = await lista('En vez de patata')
  await waitFor(() => expect(within(panel).getAllByRole('listitem')).toHaveLength(4))
  expect(within(panel).queryByText('Patata')).not.toBeInTheDocument()
  await userEvent.click(within(panel).getByRole('button', { name: /^Arroz cocido/ }))
  await cerrada()
  expect(fila()).toHaveTextContent('Contramuslo, arroz y judía verde')
  expect(fila()).toHaveTextContent('675 kcal')
  await apuntar()
  const [, cuerpo] = api.logPlanEntry.mock.calls[0]
  expect(cuerpo.name).toBe('Contramuslo, arroz y judía verde')
  expect(cuerpo.items.map((i) => [i.food_id, i.grams])).toEqual([[1, 200], [50, 150], [3, 200]])
})

it('se elige dentro de la tarjeta: nada encima, lo demás a la vista y una sola decisión', async () => {
  await abrir()
  await toca('Cambiar patata')
  const panel = await lista('En vez de patata')
  expect(fila()).toContainElement(panel)
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Cantidad de judía verde: 200 g' })).toBeVisible()
  for (const name of ['Apuntar', 'Añadir ingrediente', 'Cambiar plato']) {
    expect(within(fila()).queryByRole('button', { name })).not.toBeInTheDocument()
  }
  // Tocar el nombre otra vez lo deja como estaba.
  expect(screen.getByRole('button', { name: 'Cambiar patata' })).toHaveAttribute('aria-expanded', 'true')
  await toca('Cambiar patata')
  await cerrada()
  expect(within(fila()).getByRole('button', { name: 'Apuntar' })).toBeEnabled()
  expect(fila()).toHaveTextContent('640 kcal')
})

it('tocar otro nombre pasa la lista a su fila', async () => {
  await abrir()
  await toca('Cambiar patata')
  await toca('Cambiar contramuslo')
  expect(await lista('En vez de contramuslo')).toBeInTheDocument()
  expect(screen.getAllByRole('searchbox')).toHaveLength(1)
})

it('se busca sólo en lo tuyo, sin tildes, y dice si no hay', async () => {
  await abrir()
  await toca('Cambiar patata')
  const panel = await lista('En vez de patata')
  const busca = within(panel).getByRole('searchbox', { name: 'Busca en tus alimentos' })
  await userEvent.type(busca, 'platano')
  expect(await within(panel).findByRole('button', { name: /^Plátano/ })).toBeInTheDocument()
  expect(within(panel).getAllByRole('listitem')).toHaveLength(1)
  await userEvent.type(busca, 'zz')
  expect(within(panel).getByText('Ningún alimento tuyo se llama así.')).toBeInTheDocument()
  expect(api.searchFoods).not.toHaveBeenCalled()
})

it('«Quitar» lo quita, y sin nada no hay qué apuntar', async () => {
  await abrir()
  for (const n of ['contramuslo', 'patata', 'judía verde']) {
    await toca(`Cambiar ${n}`)
    await toca('Quitar')
    await cerrada()
  }
  expect(fila()).toHaveTextContent('— kcal')
  expect(within(fila()).getByRole('button', { name: 'Apuntar' })).toBeDisabled()
})

it('añadir algo sin medir deja las kcal en «—»', async () => {
  await abrir()
  await toca('Añadir ingrediente')
  const panel = await lista('Añadir a la cena')
  expect(within(panel).queryByRole('button', { name: 'Quitar' })).not.toBeInTheDocument()
  await userEvent.click(await within(panel).findByRole('button', { name: /^Mandarina/ }))
  await waitFor(() => expect(fila()).toHaveTextContent('Contramuslo, patata, judía verde y mandarina'))
  expect(fila()).toHaveTextContent('Cena · — kcal')
})

it('otro plato, donde estaban los ingredientes: sólo los tuyos de esa comida, y dice que se cambió', async () => {
  await abrir()
  await toca('Cambiar plato')
  const panel = await lista('Otra cena')
  expect(fila()).toContainElement(panel)
  expect(screen.queryByRole('button', { name: 'Cambiar patata' })).not.toBeInTheDocument()
  expect(within(panel).getAllByRole('listitem')).toHaveLength(1)
  await userEvent.click(within(panel).getByRole('button', { name: /^Wraps de carne/ }))
  await waitFor(() => expect(fila()).toHaveTextContent('Cena · 300 kcal'))
  expect(screen.getByRole('button', { name: 'Cambiar carne' })).toBeInTheDocument()
  await apuntar()
  expect(api.logPlanEntry).toHaveBeenCalledWith(9, expect.objectContaining({ status: 'swapped', dish_id: 7 }))
})

it.each(['Cambiar plato', 'Añadir ingrediente'])('«%s» se cancela sin cambiar nada, y el foco vuelve', async (name) => {
  await abrir()
  await toca(name)
  await toca('Cancelar')
  await cerrada()
  expect(fila()).toHaveTextContent('640 kcal')
  expect(screen.getByRole('button', { name })).toHaveFocus()
})

it('Escape cierra la lista sin cambiar nada, y el foco vuelve al nombre', async () => {
  await abrir()
  await toca('Cambiar patata')
  await userEvent.click(screen.getByRole('searchbox'))
  await userEvent.keyboard('{Escape}')
  await cerrada()
  expect(fila()).toHaveTextContent('640 kcal')
  expect(screen.getByRole('button', { name: 'Cambiar patata' })).toHaveFocus()
})

it('cerrar la comida a media elección no la deja eligiendo', async () => {
  await abrir()
  await toca('Cambiar plato')
  await toca(/^Cena, del plan/)
  await toca(/^Cena, del plan/)
  expect(screen.queryByRole('searchbox')).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Cambiar patata' })).toBeInTheDocument()
})

it('si tus alimentos no llegan, lo dice y deja reintentar', async () => {
  // La primera lectura es la del panel de añadir; la segunda, la de esta tarjeta.
  api.myFoods.mockResolvedValueOnce(MIOS).mockRejectedValueOnce(new Error('red'))
  await abrir()
  await toca('Cambiar patata')
  const panel = await lista('En vez de patata')
  await userEvent.click(await within(panel).findByRole('button', { name: 'Reintentar' }))
  expect(await within(panel).findByRole('button', { name: /^Arroz cocido/ })).toBeInTheDocument()
})

// Favoritos (#561): delante, con su estrella, y también entre lo que coincide al buscar.
const nombres = (panel) => within(panel).getAllByRole('listitem').map((li) => li.querySelector('button').firstChild.textContent)

it('otro plato: tus favoritos primero, luego lo que más repites, y siguen siendo cuatro', async () => {
  const de = (id, name, over) => ({ id, name, servings: 1, kind: 'casa', slots: ['cena'], ingredients: [], pending: [], ...over })
  api.listDishes.mockResolvedValue([
    de(20, 'Ramen'), de(21, 'Lentejas', { times: 4 }), de(22, 'Tortilla', { times: 1 }), de(23, 'Lubina'), de(24, 'Lentejas con arroz', { favorite: true }),
  ])
  await abrir()
  await toca('Cambiar plato')
  const panel = await lista('Otra cena')
  expect(nombres(panel)).toEqual(['Lentejas con arroz, favorito', 'Lentejas', 'Tortilla', 'Ramen'])
  await userEvent.type(within(panel).getByRole('searchbox'), 'lent')
  expect(nombres(panel)).toEqual(['Lentejas con arroz, favorito', 'Lentejas'])
})

it('otro ingrediente: los favoritos, como los manda el servidor, llevan su estrella', async () => {
  api.myFoods.mockResolvedValue([{ ...MIOS[5], favorite: true }, ...MIOS.slice(0, 5)])
  await abrir()
  await toca('Cambiar patata')
  const panel = await lista('En vez de patata')
  await waitFor(() => expect(nombres(panel)).toEqual(['Aguacate, favorito', 'Plátano', 'Arroz cocido', 'Pan']))
  await userEvent.click(within(panel).getByRole('button', { name: /^Aguacate/ }))
  await cerrada()
  expect(screen.getByRole('button', { name: 'Cambiar aguacate' })).toBeInTheDocument()
})
