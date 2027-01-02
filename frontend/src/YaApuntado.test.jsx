// Lo ya apuntado se corrige en su tarjeta (#562): cuánto, a qué comida, quitar y
// borrar. Cerrar guarda, y la línea dice qué se deshace.
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import Comida from './Comida.jsx'
import * as api from './api.js'
import { olvidarComida } from './comidaGuardada.js'

vi.mock('./api.js')

const HOY = '2026-08-31'
const NADA = { kcal: null, protein: null, fat: null, carbs: null, fiber: null }
const CERO = { kcal: 0, protein: 0, fat: 0, carbs: 0, fiber: 0 }
const toma = (id, food_name, extra = {}) => ({
  id, food_name, food_id: id, meal_slot: 'cena', grams: 100, kcal: 100, protein: 1, fat: 1, carbs: 1, fiber: 1,
  logged_at: `${HOY}T19:00:00Z`, log_date: HOY, ...extra,
})
const WRAP = { group_id: 'g1', group_name: 'wraps de carne', group_servings: 1, dish_id: 3 }
const CARNE = toma(1, 'Carne', { ...WRAP, grams: 150, kcal: 300 })
const ACEITE = toma(2, 'Aceite', { ...WRAP, grams: 13.65, kcal: 120, measure: 'cda', measure_count: 1 })
const YOGUR = toma(3, 'Yogur', { grams: 125, kcal: 80 })

const mio = (food_id, name, grams, kcal, extra = {}) => ({ food_id, name, short_name: null, grams, kcal, times: 3, measure: null, measure_count: null, with_bone: false, ...extra })
const MIOS = [mio(50, 'Arroz', 200, 260), mio(1, 'Carne', 150, 300), mio(60, 'Queso', 30, 120), mio(70, 'Tahini', 20, 130, { measure: 'cda', measure_count: 1 })]
const TOSTADA = {
  id: 9, name: 'Tostada de jamón', servings: 2, slots: [], kind: 'plato', pending: [],
  ingredients: [
    { food_id: 80, food_name: 'Pan', grams: 120, kcal_100g: 250 },
    { food_id: 81, food_name: 'Jamón', grams: 100, kcal_100g: 200 },
  ],
}

const dia = (entries) => ({
  date: HOY, entries, totals: { ...NADA, kcal: 500 }, unknown: CERO, target_kcal: 2300, remaining_kcal: 1800, label_reading: true,
  by_slot: ['desayuno', 'comida', 'cena', 'snack', null].map((slot) => {
    const de = entries.filter((e) => e.meal_slot === slot)
    return { slot, totals: { ...NADA, kcal: !de.length || de.some((e) => e.kcal == null) ? null : de.reduce((s, e) => s + e.kcal, 0) } }
  }),
})
const pon = (entries) => api.getFoodDay.mockResolvedValue(dia(entries))
const linea = (nombre) => screen.findByRole('button', { name: new RegExp(`^${nombre}, `) })
const boton = (name) => screen.getByRole('button', { name })
const deshacer = () => userEvent.click(screen.getByRole('button', { name: 'Deshacer' }))

async function abrir(entries, nombre = 'Cena') {
  pon(entries)
  render(<Comida />)
  await userEvent.click(await linea(nombre))
}
// Como con el teclado del móvil: tocar la cifra elegida y escribir otra.
async function pesar(cantidad, cifra) {
  await userEvent.click(boton(cantidad))
  await userEvent.keyboard('{Enter}')
  await userEvent.clear(screen.getByRole('textbox'))
  await userEvent.type(screen.getByRole('textbox'), `${cifra}{Enter}`)
}

beforeEach(() => {
  vi.resetAllMocks()
  olvidarComida()
  vi.setSystemTime(new Date(2026, 7, 31, 22, 0))
  api.getFoodWeek.mockResolvedValue([])
  api.frequentFoods.mockResolvedValue([])
  api.habitualFoods.mockResolvedValue([])
  api.listDishes.mockResolvedValue([])
  api.getPlan.mockResolvedValue(null)
  api.myFoods.mockResolvedValue(MIOS)
  // El servidor da un id a cada una de las que entran.
  api.swapFoodEntries.mockImplementation(async ({ add }) => add.map((e, i) => ({ ...e, id: 101 + i })))
  for (const f of ['correctFoodEntry', 'deleteFoodEntry', 'deleteMeal', 'updateFoodGroup', 'moveFoodEntries', 'restoreFood', 'weighLeftoverBone'])
    api[f].mockResolvedValue([])
})
afterEach(() => vi.useRealTimers())

test('un plato se abre con su nombre, sus raciones y lo que lleva, sin hojas', async () => {
  await abrir([CARNE, ACEITE])
  expect(await linea('Cena')).toHaveTextContent('Wraps de carneCena · 420 kcal')
  expect(boton('1 plato: cambiar cuánto')).toBeInTheDocument()
  expect(boton('Cantidad de carne: 150 g')).toBeInTheDocument()
  expect(boton('Cantidad de aceite: 1 cda')).toBeInTheDocument()
  expect(boton('Borrar cena')).toBeInTheDocument()
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(boton('Añadir ingrediente')).toBeInTheDocument()
  expect(boton('Cambiar plato')).toBeInTheDocument()
})

test('cambiar cuánto: las kcal al momento, cerrar guarda y la línea dice qué se deshace', async () => {
  await abrir([CARNE, ACEITE])
  await pesar('Cantidad de carne: 150 g', '75')
  expect(await linea('Cena')).toHaveTextContent('Cena · 270 kcal')
  expect(api.correctFoodEntry).not.toHaveBeenCalled()
  await userEvent.click(await linea('Cena'))
  expect(api.correctFoodEntry).toHaveBeenCalledWith(1, { grams: 75 })
  expect(screen.getByRole('status')).toHaveTextContent('Carne: 150 → 75 g')
  await deshacer()
  await waitFor(() => expect(api.correctFoodEntry).toHaveBeenLastCalledWith(1, { grams: 150 }))
  await waitFor(() => expect(screen.queryByText('Carne: 150 → 75 g')).toBeNull())
})

test('lo contado en cucharadas sigue en cucharadas', async () => {
  await abrir([CARNE, ACEITE])
  await pesar('Cantidad de aceite: 1 cda', '2')
  await userEvent.click(await linea('Cena'))
  expect(api.correctFoodEntry).toHaveBeenCalledWith(2, { measure_count: 2 })
  expect(screen.getByRole('status')).toHaveTextContent('Aceite: 1 → 2 cdas')
})

test('cerrar sin tocar nada no escribe ni avisa', async () => {
  await abrir([CARNE, ACEITE])
  await userEvent.click(await linea('Cena'))
  expect(api.correctFoodEntry).not.toHaveBeenCalled()
  expect(api.updateFoodGroup).not.toHaveBeenCalled()
  expect(screen.queryByRole('button', { name: 'Deshacer' })).toBeNull()
})

test('las raciones del plato mueven todo lo que lleva', async () => {
  await abrir([CARNE, ACEITE])
  await pesar('1 plato: cambiar cuánto', '1,5')
  expect(boton('Cantidad de carne: 225 g')).toBeInTheDocument()
  expect(boton('Cantidad de aceite: 1½ cdas')).toBeInTheDocument()
  await userEvent.click(await linea('Cena'))
  expect(api.updateFoodGroup).toHaveBeenCalledWith('g1', { servings: 1.5 })
  expect(api.correctFoodEntry).not.toHaveBeenCalled()
  expect(screen.getByRole('status')).toHaveTextContent('Wraps de carne: 1 → 1½ platos')
  await deshacer()
  await waitFor(() => expect(api.updateFoodGroup).toHaveBeenLastCalledWith('g1', { servings: 1 }))
})

test('varias cosas antes de cerrar: «Cena cambiada», y las devuelve todas', async () => {
  await abrir([CARNE, ACEITE, YOGUR])
  await pesar('Cantidad de carne: 150 g', '75')
  await userEvent.click(boton('Cambiar yogur'))
  await userEvent.click(boton('Quitar'))
  expect(screen.queryByRole('button', { name: 'Cambiar yogur' })).toBeNull()
  await userEvent.click(await linea('Cena'))
  await waitFor(() => expect(api.deleteFoodEntry).toHaveBeenCalledWith(3))
  expect(screen.getByRole('status')).toHaveTextContent('Cena cambiada')
  await deshacer()
  await waitFor(() => expect(api.restoreFood).toHaveBeenCalledWith([YOGUR]))
  expect(api.correctFoodEntry).toHaveBeenLastCalledWith(1, { grams: 150 })
})

test('mover la comida entera: se cierra, va a la otra y se deshace', async () => {
  await abrir([CARNE, ACEITE])
  await userEvent.click(boton('Mover'))
  const a = screen.getByRole('group', { name: 'Mover a' })
  expect(within(a).getAllByRole('button').map((b) => b.textContent)).toEqual(['Desayuno', 'Comida', 'Snack', 'Cena'])
  expect(within(a).getByRole('button', { name: 'Cena' })).toHaveAttribute('aria-pressed', 'true')
  expect(within(a).getByRole('button', { name: 'Cena' })).toHaveFocus()
  pon([CARNE, ACEITE].map((e) => ({ ...e, meal_slot: 'comida' })))
  await userEvent.click(within(a).getByRole('button', { name: 'Comida' }))
  expect(api.moveFoodEntries).toHaveBeenCalledWith({ ids: [1, 2], mealSlot: 'comida', groupId: null })
  expect(await screen.findByText('Movida a la comida', { selector: '.comida-que' })).toBeInTheDocument()
  expect(document.querySelector('[data-comida="comida"]')).toHaveTextContent('Movida a la comida')
  await deshacer()
  await waitFor(() => expect(api.moveFoodEntries).toHaveBeenLastCalledWith({ ids: [1, 2], mealSlot: 'cena', groupId: null }))
})

test('mover un ingrediente lo saca del plato, y deshacer lo devuelve a él', async () => {
  await abrir([CARNE, ACEITE])
  await userEvent.click(boton('Cambiar aceite'))
  await userEvent.click(screen.getAllByRole('button', { name: 'Mover' })[0])
  await userEvent.click(screen.getByRole('button', { name: 'Snack' }))
  await waitFor(() => expect(api.moveFoodEntries).toHaveBeenCalledWith({ ids: [2], mealSlot: 'snack', groupId: null }))
  expect(await screen.findByRole('status')).toHaveTextContent('Aceite: cena → snack')
  await deshacer()
  await waitFor(() => expect(api.moveFoodEntries).toHaveBeenLastCalledWith({ ids: [2], mealSlot: 'cena', groupId: 'g1' }))
})

test('borrar no pregunta: la línea lo dice donde estaba, y Deshacer la devuelve', async () => {
  await abrir([CARNE, ACEITE])
  pon([])
  await userEvent.click(boton('Borrar cena'))
  expect(api.deleteMeal).toHaveBeenCalledWith({ date: HOY, mealSlot: 'cena' })
  await waitFor(() => expect(document.querySelector('[data-comida="cena"]')).toHaveTextContent('Cena borrada'))
  await deshacer()
  expect(api.restoreFood).toHaveBeenCalledWith([CARNE, ACEITE])
})

test('quitar lo último que queda es borrar la comida', async () => {
  await abrir([YOGUR])
  await userEvent.click(boton('Cambiar yogur'))
  await userEvent.click(boton('Quitar'))
  await waitFor(() => expect(api.deleteMeal).toHaveBeenCalledWith({ date: HOY, mealSlot: 'cena' }))
  expect(await screen.findByText('Cena borrada', { selector: '.comida-que' })).toBeInTheDocument()
})

test('un plato y algo suelto: la comida da el nombre, y cada plato sus raciones', async () => {
  await abrir([CARNE, ACEITE, YOGUR])
  expect(await linea('Cena')).toHaveTextContent('Cena500 kcal')
  expect(screen.getByText('Wraps de carne')).toBeInTheDocument()
  expect(boton('Wraps de carne, 1 plato: cambiar cuánto')).toBeInTheDocument()
  expect(boton('Cantidad de yogur: 125 g')).toBeInTheDocument()
})

test('sin medir es «—», no cero, también al cambiar otra cosa', async () => {
  await abrir([CARNE, { ...ACEITE, kcal: null }])
  expect(await linea('Cena')).toHaveTextContent('Cena · — kcal')
  await pesar('Cantidad de carne: 150 g', '75')
  expect(await linea('Cena')).toHaveTextContent('Cena · — kcal')
})

test('lo de Tus platos de antes no tiene raciones que cambiar', async () => {
  await abrir([CARNE, ACEITE].map((e) => ({ ...e, group_id: null, group_servings: null })))
  expect(screen.queryByRole('button', { name: /cambiar cuánto/ })).toBeNull()
  expect(boton('Cantidad de carne: 150 g')).toBeInTheDocument()
})

test('lo pesado con hueso deja apuntar el que ha sobrado', async () => {
  await abrir([toma(5, 'Contramuslo', { grams: 300, edible_grams: 210 })])
  await userEvent.click(boton('Cambiar contramuslo'))
  await userEvent.type(screen.getByLabelText('Hueso que ha sobrado'), '60')
  await userEvent.click(await linea('Cena'))
  await waitFor(() => expect(api.weighLeftoverBone).toHaveBeenCalledWith(5, 60))
  expect(await screen.findByText('Contramuslo: hueso apuntado')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Deshacer' })).toBeNull()
})

test('irse de la app con algo cambiado lo guarda', async () => {
  await abrir([CARNE, ACEITE])
  await pesar('Cantidad de carne: 150 g', '75')
  const visible = vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('hidden')
  fireEvent(document, new Event('visibilitychange'))
  visible.mockRestore()
  await waitFor(() => expect(api.correctFoodEntry).toHaveBeenCalledWith(1, { grams: 75 }))
})

test('si no se puede guardar, lo dice y trae lo que hay', async () => {
  await abrir([CARNE, ACEITE])
  api.correctFoodEntry.mockRejectedValue(new Error('500'))
  await pesar('Cantidad de carne: 150 g', '75')
  await userEvent.click(await linea('Cena'))
  expect(await screen.findByText('No se ha podido guardar')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Deshacer' })).toBeNull()
})

// ── Cambiar qué ─────────────────────────────────────────────────────────────

const elegirEn = (titulo) => within(screen.getByRole('group', { name: titulo }))
const entra = (campos) => expect.objectContaining(campos)

test('cambiar un alimento por otro: en su fila, con tu cantidad, y en su plato', async () => {
  await abrir([CARNE, ACEITE])
  await userEvent.click(boton('Cambiar carne'))
  // Una decisión cada vez.
  expect(screen.queryByRole('button', { name: 'Borrar cena' })).toBeNull()
  expect(screen.queryByRole('button', { name: 'Añadir ingrediente' })).toBeNull()
  expect(boton('Mover')).toBeInTheDocument()
  // Lo que ya lleva no se ofrece.
  expect(elegirEn('En vez de carne').getAllByRole('listitem').map((l) => l.textContent)).toEqual(['Arroz200 g', 'Queso30 g', 'Tahini1 cda'])
  await userEvent.click(elegirEn('En vez de carne').getByRole('button', { name: /^Arroz/ }))
  expect(boton('Cantidad de arroz: 200 g')).toBeInTheDocument()
  expect(await linea('Cena')).toHaveTextContent('Cena · 380 kcal')
  expect(api.swapFoodEntries).not.toHaveBeenCalled()

  await userEvent.click(await linea('Cena'))
  expect(api.swapFoodEntries).toHaveBeenCalledWith({
    remove: [1],
    add: [entra({ food_id: 50, grams: 200, meal_slot: 'cena', logged_at: CARNE.logged_at, group_id: 'g1', dish_id: 3, group_servings: 1 })],
  })
  expect(screen.getByRole('status')).toHaveTextContent('Carne → Arroz')
  await deshacer()
  await waitFor(() => expect(api.swapFoodEntries).toHaveBeenLastCalledWith({ remove: [101], add: [CARNE] }))
})

test('el nombre del plato va con lo que lleva, y deshacer lo devuelve', async () => {
  const de = { ...WRAP, group_name: 'carne y patata' }
  await abrir([{ ...CARNE, ...de }, toma(4, 'Patata', de)])
  await userEvent.click(boton('Cambiar patata'))
  await userEvent.click(elegirEn('En vez de patata').getByRole('button', { name: /^Arroz/ }))
  expect(await linea('Cena')).toHaveTextContent('Carne y arroz')
  await userEvent.click(await linea('Cena'))
  await waitFor(() => expect(api.updateFoodGroup).toHaveBeenCalledWith('g1', { name: 'Carne y arroz' }))
  await deshacer()
  await waitFor(() => expect(api.updateFoodGroup).toHaveBeenLastCalledWith('g1', { name: 'carne y patata' }))
})

test('añadir un ingrediente entra en el plato con la cantidad que le pongas', async () => {
  await abrir([CARNE, ACEITE])
  await userEvent.click(boton('Añadir ingrediente'))
  await userEvent.click(elegirEn('Añadir a la cena').getByRole('button', { name: /^Tahini/ }))
  await pesar('Cantidad de tahini: 1 cda', '2')
  await userEvent.click(await linea('Cena'))
  expect(api.swapFoodEntries).toHaveBeenCalledWith({
    remove: [], add: [entra({ food_id: 70, grams: 40, measure: 'cda', measure_count: 2, group_id: 'g1' })],
  })
  expect(screen.getByRole('status')).toHaveTextContent('Añadido: Tahini')
  await deshacer()
  await waitFor(() => expect(api.deleteFoodEntry).toHaveBeenCalledWith(101))
})

test('sin un plato que lo lleve todo se añade suelto', async () => {
  await abrir([YOGUR])
  expect(screen.queryByRole('button', { name: 'Cambiar plato' })).toBeNull()
  await userEvent.click(boton('Añadir alimento'))
  await userEvent.click(elegirEn('Añadir a la cena').getByRole('button', { name: /^Queso/ }))
  await userEvent.click(await linea('Cena'))
  const [{ add }] = api.swapFoodEntries.mock.calls[0]
  expect(add).toEqual([entra({ food_id: 60, grams: 30, group_id: null, dish_id: null })])
})

test('añadir y quitarlo antes de cerrar no escribe nada', async () => {
  await abrir([CARNE, ACEITE])
  await userEvent.click(boton('Añadir ingrediente'))
  await userEvent.click(elegirEn('Añadir a la cena').getByRole('button', { name: /^Queso/ }))
  await userEvent.click(boton('Cambiar queso'))
  await userEvent.click(boton('Quitar'))
  await userEvent.click(await linea('Cena'))
  expect(api.swapFoodEntries).not.toHaveBeenCalled()
  expect(api.deleteFoodEntry).not.toHaveBeenCalled()
  expect(screen.queryByRole('button', { name: 'Deshacer' })).toBeNull()
})

test('cambiar el plato entero por otro tuyo: una ración, y se deshace', async () => {
  api.listDishes.mockResolvedValue([TOSTADA])
  await abrir([CARNE, ACEITE])
  await userEvent.click(boton('Cambiar plato'))
  expect(screen.queryByRole('list', { name: 'Lo que lleva' })).toBeNull()
  await userEvent.click(elegirEn('Otra cena').getByRole('button', { name: /^Tostada/ }))
  expect(await linea('Cena')).toHaveTextContent('Tostada de jamónCena · 250 kcal')
  await pesar('1 plato: cambiar cuánto', '2')
  await userEvent.click(await linea('Cena'))
  const [{ remove, add }] = api.swapFoodEntries.mock.calls[0]
  expect(remove).toEqual([1, 2])
  const suyo = { dish_id: 9, group_name: 'Tostada de jamón', group_servings: 2 }
  expect(add).toEqual([entra({ food_id: 80, grams: 120, ...suyo }), entra({ food_id: 81, grams: 100, ...suyo })])
  expect(add[0].group_id).toBe(add[1].group_id)
  expect(add[0].group_id).not.toBe('g1')
  expect(api.updateFoodGroup).not.toHaveBeenCalled()
  expect(screen.getByRole('status')).toHaveTextContent('Wraps de carne → Tostada de jamón')
  await deshacer()
  await waitFor(() => expect(api.swapFoodEntries).toHaveBeenLastCalledWith({ remove: [101, 102], add: [CARNE, ACEITE] }))
})

test('un plato entre otras cosas se cambia o se quita tocando su nombre', async () => {
  api.listDishes.mockResolvedValue([TOSTADA])
  await abrir([CARNE, ACEITE, YOGUR])
  await userEvent.click(boton('Cambiar wraps de carne'))
  expect(elegirEn('En vez de wraps de carne').getByRole('button', { name: /^Tostada/ })).toBeInTheDocument()
  await userEvent.click(boton('Quitar'))
  await waitFor(() => expect(screen.queryByRole('button', { name: 'Cambiar carne' })).toBeNull())
  await userEvent.click(await linea('Cena'))
  await waitFor(() => expect(api.deleteFoodEntry.mock.calls).toEqual([[1], [2]]))
  expect(screen.getByRole('status')).toHaveTextContent('Quitado: Wraps de carne')
})

test('dos platos y algo nuevo: lo que entra lo hace con las raciones de ahora', async () => {
  await abrir([CARNE, ACEITE])
  await pesar('1 plato: cambiar cuánto', '2')
  await userEvent.click(boton('Añadir ingrediente'))
  await userEvent.click(elegirEn('Añadir a la cena').getByRole('button', { name: /^Queso/ }))
  expect(boton('Cantidad de queso: 30 g')).toBeInTheDocument()
  await userEvent.click(await linea('Cena'))
  await waitFor(() => expect(api.swapFoodEntries).toHaveBeenCalledWith({ remove: [], add: [entra({ grams: 30, group_servings: 2 })] }))
  expect(api.updateFoodGroup.mock.invocationCallOrder[0]).toBeLessThan(api.swapFoodEntries.mock.invocationCallOrder[0])
})

test('mover la comida se lleva también lo que se acaba de añadir', async () => {
  await abrir([CARNE, ACEITE])
  await userEvent.click(boton('Añadir ingrediente'))
  await userEvent.click(elegirEn('Añadir a la cena').getByRole('button', { name: /^Queso/ }))
  await userEvent.click(boton('Mover'))
  await userEvent.click(screen.getByRole('button', { name: 'Comida' }))
  await waitFor(() => expect(api.moveFoodEntries).toHaveBeenCalledWith({ ids: [1, 2, 101], mealSlot: 'comida', groupId: null }))
})

test('sin medir lo que entra, las kcal son «—»', async () => {
  api.myFoods.mockResolvedValue([mio(50, 'Arroz', 200, null)])
  await abrir([CARNE, ACEITE])
  await userEvent.click(boton('Añadir ingrediente'))
  await userEvent.click(elegirEn('Añadir a la cena').getByRole('button', { name: /^Arroz/ }))
  expect(await linea('Cena')).toHaveTextContent('Cena · — kcal')
})
