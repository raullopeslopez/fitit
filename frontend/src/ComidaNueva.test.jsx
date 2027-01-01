import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import Comida from './Comida.jsx'
import * as api from './api.js'
import { abreComidas, abreSemana } from './pruebaComida.js'
import { foodDayIso, shiftDay } from './food.js'

// Comida: el día, una línea por comida (#524). La semana y los iconos por familia
// vienen de E4.2 (#474).
vi.mock('./api.js')

const HOY = foodDayIso()
const VACIO = {
  kcal: null,
  protein: null,
  fat: null,
  carbs: null,
  fiber: null,
}
const CERO = { kcal: 0, protein: 0, fat: 0, carbs: 0, fiber: 0 }
const SLOTS = ['desayuno', 'comida', 'cena', 'snack', null].map((slot) => ({
  slot,
  totals: VACIO,
  unknown: CERO,
}))

const conKcal = (slot, kcal) => SLOTS.map((s) => (s.slot === slot ? { ...s, totals: { ...VACIO, kcal } } : s))

function entrada(over = {}) {
  return {
    id: 1,
    logged_at: `${HOY}T12:20:00Z`,
    log_date: HOY,
    meal_slot: 'comida',
    food_id: 1343,
    food_name: 'Pollo, contramuslo, carne, crudo',
    short_name: 'Contramuslo de pollo',
    familia: 'proteina',
    grams: 290,
    kcal: 336,
    protein: 57,
    fat: 12,
    carbs: 0,
    fiber: null,
    entry_source: 'manual',
    measure: null,
    measure_count: null,
    quantity_estimated: false,
    ...over,
  }
}

function dia(over = {}) {
  return {
    date: HOY,
    entries: [],
    totals: { ...VACIO, kcal: 331 },
    unknown: CERO,
    by_slot: SLOTS,
    target_kcal: 2569,
    remaining_kcal: 2238,
    goal: 'cut',
    ...over,
  }
}

const SEMANA = [476, 1752, 1426, 2844, 2608, 1183, 331].map((kcal, i) => ({
  date: shiftDay(HOY, i - 6),
  kcal,
  target_kcal: 2569,
}))

const EVOCASEIN = {
  food_id: 13639,
  name: 'Evocasein 2.0',
  short_name: 'Evocasein 2.0',
  familia: null,
  grams: 60,
  meal_slot: 'desayuno',
  times: 7,
  with_bone: false,
  measure: null,
  measure_count: null,
}
const LECHE = {
  ...EVOCASEIN,
  food_id: 3732,
  name: 'Leche entera sin lactosa',
  short_name: 'Leche entera sin lactosa',
  familia: 'bebida',
  grams: 200,
  measure: 'vaso',
  measure_count: 1,
}

beforeEach(() => {
  vi.resetAllMocks()
  api.getFoodDay.mockResolvedValue(dia())
  api.getFoodWeek.mockResolvedValue(SEMANA)
  api.habitualFoods.mockResolvedValue([])
  api.frequentFoods.mockResolvedValue([])
  api.listDishes.mockResolvedValue([])
  api.getPlan.mockResolvedValue(null)
  api.logFood.mockResolvedValue({})
})

describe('arriba, el día y un número', () => {
  it('«Hoy» y lo que queda, sin la fase ni las faltas de cada macro', async () => {
    render(<Comida />)

    expect(await screen.findByRole('heading', { level: 1, name: /^Hoy/ })).toBeInTheDocument()
    const numero = await screen.findByRole('button', {
      name: 'Ver las cifras del día',
    })
    expect(numero).toHaveTextContent('2238 kcal quedan')
    // La raya del día: lo comido sobre el objetivo, en gris y tinta.
    expect(within(numero).getByRole('img', { name: '331 de 2569 kcal' })).toBeInTheDocument()
    // La fase vive en Resumen y Tú.
    expect(screen.queryByText('Bajar')).not.toBeInTheDocument()
    expect(screen.queryByText(/faltan/)).not.toBeInTheDocument()
  })

  it('tocar el número abre el desglose', async () => {
    render(<Comida />)
    await userEvent.click(await screen.findByRole('button', { name: 'Ver las cifras del día' }))
    expect(await screen.findByText('Tu día en cifras')).toBeInTheDocument()
  })

  it('pasado del objetivo, «kcal por encima», sin rojo', async () => {
    api.getFoodDay.mockResolvedValue(dia({ totals: { ...VACIO, kcal: 2608 }, remaining_kcal: -39 }))
    render(<Comida />)
    const numero = await screen.findByRole('button', {
      name: 'Ver las cifras del día',
    })
    await waitFor(() => expect(numero).toHaveTextContent('39 kcal por encima'))
  })

  it('sin objetivo, lo comido y nada más', async () => {
    api.getFoodDay.mockResolvedValue(dia({ target_kcal: null, remaining_kcal: null, goal: null }))
    render(<Comida />)
    const numero = await screen.findByRole('button', {
      name: 'Ver las cifras del día',
    })
    await waitFor(() => expect(numero).toHaveTextContent('331 kcal hoy'))
    expect(within(numero).queryByRole('img')).not.toBeInTheDocument()
  })

  it('NULL no es 0: unas kcal que no se saben se escriben «—»', async () => {
    api.getFoodDay.mockResolvedValue(dia({ totals: VACIO, remaining_kcal: null }))
    render(<Comida />)
    const numero = await screen.findByRole('button', {
      name: 'Ver las cifras del día',
    })
    await waitFor(() => expect(numero).toHaveTextContent('— kcal quedan'))
  })
})

describe('la semana: cada día contra su objetivo', () => {
  it('siete días, hoy marcado; tocar uno lleva a él', async () => {
    render(<Comida />)
    await abreSemana()
    const semana = await screen.findByRole('group', { name: 'Esta semana' })
    const dias = await within(semana).findAllByRole('button')
    expect(dias).toHaveLength(7)
    expect(dias[6]).toHaveAttribute('aria-current', 'date')

    await userEvent.click(dias[3])
    expect(api.getFoodDay).toHaveBeenLastCalledWith(SEMANA[3].date)
    await waitFor(() => expect(dias[3]).toHaveAttribute('aria-current', 'date'))
  })

  it('un día sin nada apuntado no es un día de cero', async () => {
    api.getFoodWeek.mockResolvedValue([{ ...SEMANA[0], kcal: null }, ...SEMANA.slice(1)])
    render(<Comida />)
    await abreSemana()
    const semana = await screen.findByRole('group', { name: 'Esta semana' })
    const [primero] = await within(semana).findAllByRole('button')
    expect(primero.getAttribute('aria-label')).toMatch(/sin datos/)
  })
})

describe('las tomas: icono de su familia, nombre corto y sólo la medida', () => {
  it('la comida lleva sus kcal; cada alimento, su nombre corto y sus gramos', async () => {
    api.getFoodDay.mockResolvedValue(dia({ entries: [entrada()], by_slot: conKcal('comida', 336) }))
    render(<Comida />)
    await abreComidas()

    const fila = await screen.findByRole('button', {
      name: /Contramuslo de pollo/,
    })
    expect(fila).toHaveTextContent('Contramuslo de pollo290 g')
    expect(fila.querySelector('.toma-icono')).toHaveClass('familia-proteina')
    // Nada a la derecha: ni la proteína ni las kcal.
    expect(fila).not.toHaveTextContent(/P$|kcal/)
    expect(screen.getByRole('button', { name: 'Comida, 336 kcal' })).toBeInTheDocument()
  })

  it('una medida casera se dice con la medida, y lo estimado con «≈»', async () => {
    api.getFoodDay.mockResolvedValue(
      dia({
        entries: [
          entrada({
            id: 2,
            short_name: 'Aceite de oliva',
            familia: 'grasa',
            measure: 'cda',
            measure_count: 2,
            grams: 30,
          }),
          entrada({
            id: 3,
            short_name: 'Patata nueva',
            familia: 'pan',
            grams: 340,
            quantity_estimated: true,
          }),
        ],
      }),
    )
    render(<Comida />)
    await abreComidas()
    expect(await screen.findByRole('button', { name: /Aceite de oliva/ })).toHaveTextContent('Aceite de oliva2 cdas')
    expect(screen.getByRole('button', { name: /Patata nueva/ })).toHaveTextContent('Patata nueva≈ 340 g')
  })

  it('sin familia, el icono gris; sin nombre corto, el de la entrada', async () => {
    api.getFoodDay.mockResolvedValue(
      dia({
        entries: [
          entrada({
            short_name: null,
            familia: null,
            food_name: 'Evocasein 2.0',
          }),
        ],
      }),
    )
    render(<Comida />)
    await abreComidas()
    const fila = await screen.findByRole('button', { name: /Evocasein 2.0/ })
    expect(fila.querySelector('.toma-icono')).toHaveClass('familia-sin')
  })

  it('«Entrenar» ya no está en Comida: su sitio es la pestaña Entreno', async () => {
    render(<Comida />)
    await screen.findByRole('heading', { level: 1, name: /^Hoy/ })
    expect(screen.queryByRole('button', { name: /Entrenar/ })).not.toBeInTheDocument()
  })
})

describe('lo de siempre: un toque apunta la comida entera', () => {
  beforeEach(() => {
    vi.setSystemTime(new Date(`${HOY}T08:00:00`))
    api.habitualFoods.mockResolvedValue([EVOCASEIN, LECHE])
  })
  afterEach(() => vi.useRealTimers())

  it('en el desayuno vacío, una fila con lo de siempre y «Apuntar»: un toque', async () => {
    render(<Comida />)
    const fila = await screen.findByRole('group', {
      name: 'Lo de siempre en desayuno',
    })
    expect(fila).toHaveTextContent('Evocasein 2.0, Leche entera sin lactosaDesayuno · lo de siempreApuntar')
    expect(
      within(fila).getByRole('button', { name: 'Desayuno, lo de siempre: Evocasein 2.0, Leche entera sin lactosa' }),
    ).toBeInTheDocument()

    await userEvent.click(within(fila).getByRole('button', { name: 'Apuntar' }))

    expect(api.logFood).toHaveBeenCalledTimes(2)
    expect(api.logFood).toHaveBeenCalledWith(
      expect.objectContaining({
        foodId: 13639,
        grams: 60,
        mealSlot: 'desayuno',
      }),
    )
    expect(api.logFood).toHaveBeenCalledWith(
      expect.objectContaining({
        foodId: 3732,
        measure: 'vaso',
        quantity: 1,
        mealSlot: 'desayuno',
      }),
    )
  })

  it('tocar la fila despliega cada alimento, apuntable por separado', async () => {
    render(<Comida />)
    const fila = await screen.findByRole('group', {
      name: 'Lo de siempre en desayuno',
    })
    await userEvent.click(within(fila).getByRole('button', { name: /^Desayuno, lo de siempre/ }))

    await userEvent.click(
      screen.getByRole('button', {
        name: 'Apuntar Leche entera sin lactosa, 1 vaso',
      }),
    )
    expect(api.logFood).toHaveBeenCalledTimes(1)
    expect(api.logFood).toHaveBeenCalledWith(expect.objectContaining({ foodId: 3732, mealSlot: 'desayuno' }))
  })

  it('no sale si la comida ya tiene algo', async () => {
    api.getFoodDay.mockResolvedValue(dia({ entries: [entrada({ meal_slot: 'desayuno' })] }))
    render(<Comida />)
    await screen.findByRole('button', { name: /Contramuslo de pollo/ })
    expect(screen.queryByRole('group', { name: 'Lo de siempre en desayuno' })).not.toBeInTheDocument()
  })

  it('ni lo que ya está apuntado hoy, aunque fuera en otra comida (desde el chat)', async () => {
    api.getFoodDay.mockResolvedValue(dia({ entries: [entrada({ food_id: 13639, meal_slot: 'snack' })] }))
    render(<Comida />)
    const fila = await screen.findByRole('group', {
      name: 'Lo de siempre en desayuno',
    })
    expect(
      within(fila).getByRole('button', { name: 'Desayuno, lo de siempre: Leche entera sin lactosa' }),
    ).toBeInTheDocument()
  })

  it('en un día pasado no hay previsto', async () => {
    api.getFoodDay.mockImplementation(async (iso) => dia({ date: iso }))
    render(<Comida />)
    await abreSemana()
    await screen.findByRole('group', { name: 'Lo de siempre en desayuno' })
    const semana = screen.getByRole('group', { name: 'Esta semana' })
    await userEvent.click(within(semana).getAllByRole('button')[2])
    await waitFor(() =>
      expect(screen.queryByRole('group', { name: 'Lo de siempre en desayuno' })).not.toBeInTheDocument(),
    )
  })
})

describe('una línea por comida (#524)', () => {
  const COMIDA = [
    entrada(),
    entrada({ id: 2, food_id: 5, short_name: 'Patata cocida', familia: 'pan', grams: 80, quantity_estimated: true }),
  ]

  it('cerrada: su nombre, sus kcal y qué llevaba, de más a menos kcal', async () => {
    api.getFoodDay.mockResolvedValue(dia({ entries: COMIDA, by_slot: conKcal('comida', 512) }))
    render(<Comida />)
    const comida = await screen.findByRole('button', {
      name: 'Comida, 512 kcal: Contramuslo de pollo, Patata cocida',
    })
    expect(comida).toHaveTextContent(/^ComidaContramuslo de pollo, Patata cocida512 kcal$/)
    expect(comida).toHaveAttribute('aria-expanded', 'false')
  })

  it('tocarla la abre en su sitio y tocarla otra vez la cierra; abrir una no cierra otra', async () => {
    api.getFoodDay.mockResolvedValue(
      dia({ entries: [...COMIDA, entrada({ id: 3, meal_slot: 'desayuno', short_name: 'Yogur' })] }),
    )
    render(<Comida />)
    await userEvent.click(await screen.findByRole('button', { name: /^Comida,/ }))
    await userEvent.click(screen.getByRole('button', { name: /^Desayuno,/ }))
    expect(screen.getByText('Patata cocida')).toBeInTheDocument()
    expect(screen.getByText('Yogur')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: /^Comida,/ }))
    expect(screen.queryByText('Patata cocida')).not.toBeInTheDocument()
    expect(screen.getByText('Yogur')).toBeInTheDocument()
  })

  it('en el orden en que se comen, con lo que no se asignó al final', async () => {
    api.getFoodDay.mockResolvedValue(
      dia({ entries: ['cena', null, 'snack', 'desayuno'].map((meal_slot, i) => entrada({ id: i + 1, meal_slot })) }),
    )
    render(<Comida />)
    await screen.findByRole('button', { name: /^Cena,/ })
    expect([...document.querySelectorAll('.comida-nombre')].map((e) => e.textContent)).toEqual([
      'Desayuno',
      'Snack',
      'Cena',
      'Sin asignar',
    ])
  })

  it('NULL no es 0: una comida con algo sin medir dice «— kcal»', async () => {
    api.getFoodDay.mockResolvedValue(dia({ entries: [entrada({ kcal: null })] }))
    render(<Comida />)
    expect(await screen.findByRole('button', { name: /^Comida, — kcal/ })).toBeInTheDocument()
  })
})

describe('la proteína, en la segunda línea (#524)', () => {
  const con = (over) => dia({ target_protein: 202, ...over })
  it.each([
    ['lo que queda', { totals: { ...VACIO, kcal: 1347, protein: 136.3 }, remaining_protein: 65.7 }, 'y 66 g de proteína'],
    [
      'con las kcal ya pasadas, dice que quedan',
      { totals: { ...VACIO, kcal: 2600, protein: 136 }, remaining_kcal: -31, remaining_protein: 66 },
      'Quedan 66 g de proteína',
    ],
    ['pasada', { totals: { ...VACIO, protein: 222.5 }, remaining_protein: -20.6 }, '21 g de proteína por encima'],
    ['sin medir, «—» y nunca 0', { entries: [entrada({ protein: null })], remaining_protein: 202 }, 'y — g de proteína'],
  ])('%s', async (_, over, texto) => {
    api.getFoodDay.mockResolvedValue(con(over))
    render(<Comida />)
    expect(await screen.findByText(texto)).toHaveClass('comida-proteina')
  })

  it('sin objetivo de proteína no hay línea', async () => {
    render(<Comida />)
    await screen.findByText('kcal quedan')
    expect(document.querySelector('.comida-proteina')).toBeNull()
  })
})

it('«Plan semanal», arriba, lleva a su pantalla', async () => {
  const onSemana = vi.fn()
  render(<Comida onSemana={onSemana} />)
  await userEvent.click(await screen.findByRole('button', { name: 'Plan semanal' }))
  expect(onSemana).toHaveBeenCalled()
})

// Lo apuntado es un dato y lo que toca, una acción, en el mismo sitio (2027-01-01).
describe('apuntado y por apuntar', () => {
  beforeEach(() => vi.setSystemTime(new Date(`${HOY}T21:00:00`)))
  afterEach(() => vi.useRealTimers())

  const CENA = entrada({ id: 77, meal_slot: 'cena', short_name: 'Merluza' })
  const planCon = (fila) => ({
    week_start: '2026-08-10',
    entries: [{ id: 9, log_date: HOY, slot: 'cena', dish_id: 4, dish_name: 'Merluza con patata', kcal: 640, status: null, items: [{ food_name: 'Merluza', grams: 180 }], ...fila }],
  })

  it('toca el plato del plan: su nombre, sus kcal y «Apuntar», que lo da por comido', async () => {
    api.habitualFoods.mockResolvedValue([{ ...LECHE, meal_slot: 'cena' }])
    api.getPlan.mockResolvedValue(planCon())
    api.setPlanEntry.mockImplementation(async () => {
      api.getFoodDay.mockResolvedValue(dia({ entries: [CENA], by_slot: conKcal('cena', 640) }))
      return {}
    })
    render(<Comida />)
    const fila = await screen.findByRole('group', { name: 'Del plan en cena' })
    expect(fila).toHaveTextContent('Merluza con patataCena · 640 kcalApuntar')
    // Lo que has planeado manda sobre la costumbre.
    expect(screen.queryByRole('group', { name: /^Lo de siempre/ })).not.toBeInTheDocument()

    await userEvent.click(within(fila).getByRole('button', { name: 'Apuntar' }))
    expect(api.setPlanEntry).toHaveBeenCalledWith(9, 'done')
    expect(api.logFood).not.toHaveBeenCalled()

    // «Deshacer» sale en su fila, donde estaba «Apuntar», y quita lo que ha escrito.
    const cena = (await screen.findByRole('button', { name: /^Cena, / })).closest('.toma-grupo')
    await userEvent.click(await within(cena).findByRole('button', { name: 'Deshacer' }))
    expect(api.deleteFoodEntry).toHaveBeenCalledWith(77)
  })

  it.each([
    ['sin plato', { cooking: true, dish_id: null }],
    ['en uno de tus sitios', { place: true }],
    ['ya confirmado', { status: 'skipped' }],
  ])('un hueco del plan %s no se apunta desde aquí: queda lo de siempre', async (_, fila) => {
    api.habitualFoods.mockResolvedValue([{ ...LECHE, meal_slot: 'cena' }])
    api.getPlan.mockResolvedValue(planCon(fila))
    render(<Comida />)
    expect(await screen.findByRole('group', { name: 'Lo de siempre en cena' })).toBeInTheDocument()
    expect(screen.queryByRole('group', { name: 'Del plan en cena' })).not.toBeInTheDocument()
  })

  it('abrir el plato del plan enseña lo que lleva', async () => {
    api.getPlan.mockResolvedValue(planCon())
    render(<Comida />)
    await userEvent.click(await screen.findByRole('button', { name: 'Cena, del plan: Merluza con patata, 640 kcal' }))
    expect(screen.getByText('180 g')).toBeInTheDocument()
  })
})
