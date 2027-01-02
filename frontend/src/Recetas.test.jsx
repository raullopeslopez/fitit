// Recetas (#530): encontrar una, cocinar con ella y apuntarla en la comida que
// toca. Todo desde Comida, que es donde vive el botón.
import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import Comida from './Comida.jsx'
import Recetas, { Receta } from './Recetas.jsx'
import * as api from './api.js'
import { CASILLA, abreRecetas, abreSemana } from './pruebaComida.js'
import { olvidarComida } from './comidaGuardada.js'
import { holdScreenAwake } from './platform/wakelock.js'

vi.mock('./api.js')
vi.mock('./platform/wakelock.js', () => ({ holdScreenAwake: vi.fn(() => () => {}) }))

const NADA = { kcal: null, protein: null, fat: null, carbs: null, fiber: null }
const HOY = '2026-08-31'
const dia = (date) => ({
  date, entries: [], totals: NADA, unknown: {}, target_kcal: 2300, remaining_kcal: 2300, label_reading: true,
  by_slot: ['desayuno', 'comida', 'cena', 'snack', null].map((slot) => ({ slot, totals: NADA })),
})
const ing = (id, short_name, grams, extra = {}) => ({ id, food_id: id, food_name: `${short_name}, crudo`, short_name, grams, estimated: false, ...extra })
const PIZZA = {
  id: 1, name: 'Pizza casera', servings: 2, kind: 'casa', slots: ['cena'], pending: [],
  ingredients: [ing(1, 'Masa', 250), ing(2, 'Mozzarella', 100), ing(3, 'Aceite', 10, { estimated: true })],
  per_serving: { ...NADA, kcal: 529 }, notes: '1. Calienta el horno.\n\nHornea 10 minutos.',
  source_url: 'https://www.youtube.com/watch?v=abcdefghijk', last_used_at: '2026-08-20T20:00:00Z',
}
const PESTO = {
  id: 2, name: 'Pasta al pestó', servings: 1, kind: 'casa', slots: ['comida'],
  ingredients: [ing(4, 'Pasta', 125)], pending: [{ name: 'Yuzu', grams: 10, estimated: true }],
  per_serving: NADA, notes: null, source_url: null, last_used_at: '2026-08-30T20:00:00Z',
}

let red = true
beforeEach(() => {
  vi.resetAllMocks()
  olvidarComida()
  red = true
  vi.spyOn(navigator, 'onLine', 'get').mockImplementation(() => red)
  vi.setSystemTime(new Date(2026, 7, 31, 21, 0))
  api.getFoodDay.mockImplementation(async (date) => dia(date))
  api.getFoodWeek.mockImplementation(async (fin) => [{ date: '2026-08-30', kcal: 1, target_kcal: 2 }, { date: fin, kcal: null, target_kcal: 2 }])
  api.frequentFoods.mockResolvedValue([])
  api.habitualFoods.mockResolvedValue([])
  api.listDishes.mockResolvedValue([PIZZA, PESTO])
  api.getPlan.mockResolvedValue(null)
  api.logDish.mockResolvedValue([{ id: 71 }, { id: 72 }])
  api.deleteFoodEntry.mockResolvedValue(null)
})
afterEach(() => vi.useRealTimers())

// Se abren al quedarse sin red, y la conexión vuelve con ellas abiertas.
const abreYVuelve = async () => {
  await screen.findByRole('button', { name: CASILLA })
  red = false
  await abreRecetas()
  red = true
  act(() => window.dispatchEvent(new Event('online')))
}
const abre = async () => {
  render(<Comida />)
  await abreYVuelve()
  return screen.findByRole('region', { name: 'Recetas' })
}
const abrePizza = async () => {
  const lista = await abre()
  await userEvent.click(await within(lista).findByRole('button', { name: /^Pizza casera/ }))
  return screen.findByRole('dialog', { name: 'Pizza casera' })
}

describe('la lista', () => {
  it('es una sola, con la última usada arriba, sus kcal y lo que lleva', async () => {
    const lista = await abre()
    const filas = await within(lista).findAllByRole('listitem')
    expect(filas.map((f) => f.textContent)).toEqual([
      'Pasta al pestó— kcal · Pasta, Yuzu+',
      'Pizza casera529 kcal · Masa, Mozzarella, Aceite+',
    ])
    expect(within(lista).queryByText(/cena|comida/i)).toBeNull()
  })

  it('se busca por el nombre o por un ingrediente, sin tildes', async () => {
    const lista = await abre()
    await within(lista).findAllByRole('listitem')
    const campo = within(lista).getByRole('searchbox', { name: 'Busca una receta' })
    await userEvent.type(campo, 'pesto')
    expect(within(lista).getAllByRole('listitem')).toHaveLength(1)
    await userEvent.clear(campo)
    await userEvent.type(campo, 'MOZZA')
    expect(within(lista).getByRole('listitem')).toHaveTextContent('Pizza casera')
    await userEvent.type(campo, 'x')
    expect(within(lista).getByText('Ninguna receta con «MOZZAx».')).toBeInTheDocument()
  })

  it('«+» apunta una ración en la comida que toca, vuelve al día y se deshace', async () => {
    const lista = await abre()
    await userEvent.click(await within(lista).findByRole('button', { name: 'Apuntar Pizza casera' }))
    expect(api.logDish).toHaveBeenCalledWith(1, { servings: 1, meal_slot: 'cena', logged_at: expect.stringMatching(/^2026-08-31T21:00/) })
    expect(screen.queryByRole('region', { name: 'Recetas' })).toBeNull()
    expect(await screen.findByText('Apuntado: Pizza casera')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Deshacer' }))
    await waitFor(() => expect(api.deleteFoodEntry.mock.calls.map(([id]) => id)).toEqual([71, 72]))
  })

  it('sin ninguna, dice cómo se hacen', async () => {
    api.listDishes.mockResolvedValue([])
    const lista = await abre()
    expect(await within(lista).findByText('Aún no tienes recetas.')).toBeInTheDocument()
    expect(within(lista).getByText('Piénsala en el chat y, cuando te guste, dile «guárdala».')).toBeInTheDocument()
    expect(within(lista).queryByRole('searchbox')).toBeNull()
  })

  it('si no llegan, se puede reintentar, y no dice que no hay', async () => {
    api.listDishes.mockRejectedValue(new Error('500'))
    const lista = await abre()
    expect(await within(lista).findByText('No se han podido cargar tus recetas.')).toBeInTheDocument()
    expect(within(lista).queryByText('Aún no tienes recetas.')).toBeNull()
    api.listDishes.mockResolvedValue([PIZZA])
    await userEvent.click(within(lista).getByRole('button', { name: 'Reintentar' }))
    expect(await within(lista).findByText('Pizza casera')).toBeInTheDocument()
  })
})

describe('la receta abierta', () => {
  it('dice con qué se cocina, a cuánto y cuánto rato, antes de los ingredientes', async () => {
    api.listDishes.mockResolvedValue([{ ...PIZZA, cooking: [
      { how: 'Horno', heat: '250 °C', time: '12 min' }, { how: 'Sartén', heat: null, time: '≈ 5 min' }, { how: 'En crudo', heat: null, time: null },
    ] }])
    const receta = await abrePizza()
    const cocina = within(receta).getByRole('list', { name: 'Cómo se cocina' })
    expect(within(cocina).getAllByRole('listitem').map((li) => li.textContent)).toEqual(['Horno 250 °C · 12 min', 'Sartén ≈ 5 min', 'En crudo'])
    expect(cocina.compareDocumentPosition(within(receta).getByRole('heading', { name: 'Ingredientes' })) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it.each([[undefined], [[]]])('si no se sabe cómo se cocina (%j), no sale nada', async (cooking) => {
    api.listDishes.mockResolvedValue([{ ...PIZZA, cooking }])
    expect(within(await abrePizza()).queryByRole('list', { name: 'Cómo se cocina' })).toBeNull()
  })

  it('trae las cantidades de sus raciones, y cambiarlas las cambia', async () => {
    const receta = await abrePizza()
    const cantidades = () => [...receta.querySelectorAll('.receta-cantidad')].map((e) => e.textContent)
    expect(within(receta).getByText('529 kcal por ración')).toBeInTheDocument()
    expect(cantidades()).toEqual(['250 g', '100 g', '≈ 10 g'])
    await userEvent.click(within(receta).getByRole('button', { name: 'Una ración más' }))
    expect(cantidades()).toEqual(['375 g', '150 g', '≈ 15 g'])
    await userEvent.click(within(receta).getByRole('button', { name: 'Una ración menos' }))
    await userEvent.click(within(receta).getByRole('button', { name: 'Una ración menos' }))
    expect(cantidades()).toEqual(['125 g', '50 g', '≈ 5 g'])
    expect(within(receta).getByRole('button', { name: 'Una ración menos' })).toBeDisabled()
  })

  it('los pasos, uno por línea y sin su número; el enlace, según de dónde es', async () => {
    const receta = await abrePizza()
    const pasos = within(receta).getByRole('list', { name: 'Pasos' })
    expect(within(pasos).getAllByRole('listitem').map((p) => p.textContent)).toEqual(['Calienta el horno.', 'Hornea 10 minutos.'])
    expect(within(receta).getByRole('link', { name: /Ver el vídeo/ })).toHaveAttribute('href', PIZZA.source_url)
  })

  it('tocar un paso lo marca, tocar otro pasa la marca, y tocarlo otra vez la quita', async () => {
    const receta = await abrePizza()
    const [uno, dos] = within(within(receta).getByRole('list', { name: 'Pasos' })).getAllByRole('button')
    const marcados = () => [uno, dos].map((b) => b.getAttribute('aria-pressed'))
    expect(marcados()).toEqual(['false', 'false'])
    await userEvent.click(uno)
    expect(marcados()).toEqual(['true', 'false'])
    await userEvent.click(dos)
    expect(marcados()).toEqual(['false', 'true'])
    await userEvent.click(dos)
    expect(marcados()).toEqual(['false', 'false'])
  })

  it('la pantalla no se apaga mientras está abierta, y al cerrarla sí', async () => {
    const suelta = vi.fn()
    holdScreenAwake.mockReturnValue(suelta)
    const lista = await abre()
    expect(holdScreenAwake).not.toHaveBeenCalled()
    await userEvent.click(await within(lista).findByRole('button', { name: /^Pizza casera/ }))
    expect(holdScreenAwake).toHaveBeenCalledTimes(1)
    expect(suelta).not.toHaveBeenCalled()
    await userEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Recetas' }))
    expect(suelta).toHaveBeenCalledTimes(1)
  })

  it('apunta tu ración, aunque cocines para tres', async () => {
    const receta = await abrePizza()
    await userEvent.click(within(receta).getByRole('button', { name: 'Una ración más' }))
    await userEvent.click(within(receta).getByRole('button', { name: 'Apuntar 1 ración en Cena' }))
    expect(api.logDish).toHaveBeenCalledWith(1, expect.objectContaining({ servings: 1, meal_slot: 'cena' }))
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(screen.queryByRole('region', { name: 'Recetas' })).toBeNull()
  })

  it('lo que Fitit no reconoce va sin cifras y se dice', async () => {
    const lista = await abre()
    await userEvent.click(await within(lista).findByRole('button', { name: /^Pasta al pestó/ }))
    const receta = await screen.findByRole('dialog', { name: 'Pasta al pestó' })
    expect(within(receta).getByText('— kcal por ración')).toBeInTheDocument()
    expect(within(receta).getByText('Yuzu')).toBeInTheDocument()
    expect(within(receta).getByText('Fitit no conoce Yuzu y no puede sumar las kcal. Pídele al chat que lo arregle.')).toBeInTheDocument()
    expect(within(receta).queryByRole('list', { name: 'Pasos' })).toBeNull()
  })

  it('atrás vuelve a la lista, y otra vez al día', async () => {
    const receta = await abrePizza()
    await userEvent.click(within(receta).getByRole('button', { name: 'Recetas' }))
    expect(screen.queryByRole('dialog')).toBeNull()
    await userEvent.click(within(screen.getByRole('region', { name: 'Recetas' })).getByRole('button', { name: 'Hoy' }))
    expect(screen.queryByRole('region', { name: 'Recetas' })).toBeNull()
  })
})

it('sin conexión se leen las guardadas, y apuntar dice por qué no', async () => {
  const { unmount } = render(<Comida />)
  await waitFor(() => expect(localStorage.getItem('fitit_recetas')).toContain('Pizza'))
  unmount()
  red = false
  for (const f of ['listDishes', 'getFoodDay', 'getFoodWeek']) api[f].mockRejectedValue(new TypeError('sin red'))
  render(<Comida />)
  await abreRecetas()
  await userEvent.click(await screen.findByRole('button', { name: /^Pizza casera/ }))
  const receta = screen.getByRole('dialog', { name: 'Pizza casera' })
  expect(within(receta).getByText('250 g')).toBeInTheDocument()
  expect(within(receta).getByRole('button', { name: 'Apuntar necesita conexión' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Apuntar Pizza casera', hidden: true })).toBeDisabled()
})

it('en otro día dice en cuál apunta, y con esa fecha', async () => {
  render(<Comida />)
  await abreSemana()
  await userEvent.click(await screen.findByRole('button', { name: /domingo 30|Ayer/i }))
  await abreYVuelve()
  await userEvent.click(await screen.findByRole('button', { name: /^Pizza casera/ }))
  await userEvent.click(await screen.findByRole('button', { name: 'Apuntar 1 ración en Desayuno, ayer' }))
  expect(api.logDish).toHaveBeenCalledWith(1, { servings: 1, meal_slot: 'desayuno', logged_at: expect.stringMatching(/^2026-08-30T12:00/) })
})

// Favoritos (#561): se marca desde dentro de la receta, y en la lista va delante.
describe('favoritos', () => {
  it('se marca junto a las kcal, y avisa de cuál y cómo queda', async () => {
    const onFavorito = vi.fn()
    render(<Receta receta={PIZZA} donde="Cena" onApuntar={() => {}} onFavorito={onFavorito} onCerrar={() => {}} />)
    await userEvent.click(screen.getByRole('button', { name: 'Favorito', pressed: false }))
    expect(api.ponFavorito).toHaveBeenCalledWith('plato', 1, true)
    await waitFor(() => expect(onFavorito).toHaveBeenCalledWith(1, true))
    expect(screen.getByRole('button', { name: 'Favorito', pressed: true })).toBeInTheDocument()
  })

  it('para consultar: vuelve a donde se le diga y no ofrece apuntar', async () => {
    const onCerrar = vi.fn()
    render(<Receta receta={PIZZA} volver="Añadir" onCerrar={onCerrar} />)
    expect(screen.queryByRole('button', { name: /^Apuntar/ })).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: 'Añadir' }))
    expect(onCerrar).toHaveBeenCalled()
  })

  const AVENA = { ...PIZZA, id: 3, name: 'Avena', last_used_at: '2026-08-01T08:00:00Z' }
  const nombres = (lista) => within(lista).getAllByRole('listitem').map((li) => li.textContent.replace(/(— |\d+ )kcal.*/, ''))
  const abreLista = (recetas, props) => {
    render(<Recetas recetas={recetas} estado={null} dia="Hoy" comida="Cena" onApuntar={() => {}} onCerrar={() => {}} {...props} />)
    return screen.getByRole('region', { name: 'Recetas' })
  }

  it('en la lista van delante y lo dicen; luego lo más repetido y la última usada', () => {
    const lista = abreLista([PIZZA, { ...PIZZA, id: 4, name: 'Lentejas', times: 5 }, PESTO, { ...AVENA, favorite: true }])
    expect(nombres(lista)).toEqual(['Avena, favorito', 'Lentejas', 'Pasta al pestó', 'Pizza casera'])
  })

  it('sin dónde apuntar, la lista sólo se consulta: ni «+» ni pie, y el favorito sí', async () => {
    const onFavorito = vi.fn()
    const lista = abreLista([PIZZA], { dia: 'Tú', onApuntar: undefined, onFavorito })
    expect(within(lista).getByRole('button', { name: 'Tú' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^Apuntar/ })).toBeNull()
    await userEvent.click(within(lista).getByRole('button', { name: /^Pizza casera/ }))
    const receta = screen.getByRole('dialog', { name: 'Pizza casera' })
    expect(within(receta).getByRole('button', { name: 'Recetas' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^Apuntar/ })).toBeNull()
    await userEvent.click(within(receta).getByRole('button', { name: 'Favorito' }))
    await waitFor(() => expect(onFavorito).toHaveBeenCalledWith(1, true))
  })
})
