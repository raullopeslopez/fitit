import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import Comida from './Comida.jsx'
import * as api from './api.js'
import { foodDayIso, shiftDay } from './food.js'

// E4.2 (#474): Comida con el diseño nuevo (docs/rediseno.md §4). Lo elegido en
// el canvas «Sistema de diseño Fitit»: fila de toma A (dos líneas), semana C
// (cada día contra su objetivo), número C (la fase bajo el título y una raya
// del día) y lo de siempre B (una fila con «Apuntar»).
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
  api.getCaredDays.mockResolvedValue({ days: [] })
  api.getDayEnergy.mockResolvedValue(null)
  api.logFood.mockResolvedValue({})
})

describe('Comida con el diseño nuevo: arriba, la fase y un número', () => {
  it('«Comida», la fase debajo y lo que queda, sin las faltas de cada macro', async () => {
    render(<Comida nuevo />)

    expect(await screen.findByRole('heading', { level: 1, name: 'Comida' })).toBeInTheDocument()
    expect(screen.getByText('Bajar')).toHaveClass('comida-fase')
    const numero = await screen.findByRole('button', {
      name: 'Ver las cifras del día',
    })
    expect(numero).toHaveTextContent('2238 kcal quedan')
    // La raya del día: lo comido sobre el objetivo, en gris y tinta.
    expect(within(numero).getByRole('img', { name: '331 de 2569 kcal' })).toBeInTheDocument()
    // Fuera de la vista: el marcador de siempre con sus «faltan».
    expect(screen.queryByText(/faltan/)).not.toBeInTheDocument()
  })

  it('tocar el número abre el desglose', async () => {
    render(<Comida nuevo />)
    await userEvent.click(await screen.findByRole('button', { name: 'Ver las cifras del día' }))
    expect(await screen.findByText('Tu día en cifras')).toBeInTheDocument()
  })

  it('pasado del objetivo, «kcal por encima», sin rojo', async () => {
    api.getFoodDay.mockResolvedValue(dia({ totals: { ...VACIO, kcal: 2608 }, remaining_kcal: -39 }))
    render(<Comida nuevo />)
    const numero = await screen.findByRole('button', {
      name: 'Ver las cifras del día',
    })
    await waitFor(() => expect(numero).toHaveTextContent('39 kcal por encima'))
  })

  it('sin objetivo, lo comido y nada más', async () => {
    api.getFoodDay.mockResolvedValue(dia({ target_kcal: null, remaining_kcal: null, goal: null }))
    render(<Comida nuevo />)
    const numero = await screen.findByRole('button', {
      name: 'Ver las cifras del día',
    })
    await waitFor(() => expect(numero).toHaveTextContent('331 kcal hoy'))
    expect(within(numero).queryByRole('img')).not.toBeInTheDocument()
    expect(screen.queryByText('Bajar')).not.toBeInTheDocument()
  })

  it('NULL no es 0: unas kcal que no se saben se escriben «—»', async () => {
    api.getFoodDay.mockResolvedValue(dia({ totals: VACIO, remaining_kcal: null }))
    render(<Comida nuevo />)
    const numero = await screen.findByRole('button', {
      name: 'Ver las cifras del día',
    })
    await waitFor(() => expect(numero).toHaveTextContent('— kcal quedan'))
  })
})

describe('la semana: cada día contra su objetivo', () => {
  it('siete días, hoy marcado; tocar uno lleva a él', async () => {
    render(<Comida nuevo />)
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
    render(<Comida nuevo />)
    const semana = await screen.findByRole('group', { name: 'Esta semana' })
    const [primero] = await within(semana).findAllByRole('button')
    expect(primero.getAttribute('aria-label')).toMatch(/sin datos/)
  })
})

describe('las tomas: icono de su familia, nombre corto y sólo la medida', () => {
  it('cabecera sin kcal, y en la fila el nombre corto y los gramos', async () => {
    api.getFoodDay.mockResolvedValue(dia({ entries: [entrada()] }))
    render(<Comida nuevo />)

    const fila = await screen.findByRole('button', {
      name: /Contramuslo de pollo/,
    })
    expect(fila).toHaveTextContent('Contramuslo de pollo290 g')
    expect(fila.querySelector('.toma-icono')).toHaveClass('familia-proteina')
    // Nada a la derecha: ni la proteína ni las kcal.
    expect(fila).not.toHaveTextContent(/P$|kcal/)
    const cabecera = screen.getByRole('heading', {
      level: 3,
      name: /^Comida · \d\d:\d\d$/,
    })
    expect(cabecera).not.toHaveTextContent(/kcal/)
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
    render(<Comida nuevo />)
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
    render(<Comida nuevo />)
    const fila = await screen.findByRole('button', { name: /Evocasein 2.0/ })
    expect(fila.querySelector('.toma-icono')).toHaveClass('familia-sin')
  })

  it('«Entrenar» ya no está en Comida: su sitio es la pestaña Entreno', async () => {
    render(<Comida nuevo onTrain={() => {}} />)
    await screen.findByRole('heading', { level: 1, name: 'Comida' })
    expect(screen.queryByRole('button', { name: /Entrenar/ })).not.toBeInTheDocument()
  })
})

describe('lo de siempre: un toque apunta la comida entera', () => {
  beforeEach(() => api.habitualFoods.mockResolvedValue([EVOCASEIN, LECHE]))

  it('en el desayuno vacío, una fila con lo de siempre y «Apuntar»: un toque', async () => {
    render(<Comida nuevo />)
    const fila = await screen.findByRole('group', {
      name: 'Lo de siempre en desayuno',
    })
    expect(fila).toHaveTextContent('Evocasein 2.0 · Leche entera sin lactosa')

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
    render(<Comida nuevo />)
    const fila = await screen.findByRole('group', {
      name: 'Lo de siempre en desayuno',
    })
    await userEvent.click(within(fila).getByRole('button', { name: /^Lo de siempre/ }))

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
    render(<Comida nuevo />)
    await screen.findByRole('button', { name: /Contramuslo de pollo/ })
    expect(screen.queryByRole('group', { name: 'Lo de siempre en desayuno' })).not.toBeInTheDocument()
  })

  it('ni lo que ya está apuntado hoy, aunque fuera en otra comida (desde el chat)', async () => {
    api.getFoodDay.mockResolvedValue(dia({ entries: [entrada({ food_id: 13639, meal_slot: 'snack' })] }))
    render(<Comida nuevo />)
    const fila = await screen.findByRole('group', {
      name: 'Lo de siempre en desayuno',
    })
    expect(fila).toHaveTextContent('Leche entera sin lactosa')
    expect(fila).not.toHaveTextContent('Evocasein')
  })

  it('en un día pasado no hay previsto', async () => {
    api.getFoodDay.mockImplementation(async (iso) => dia({ date: iso }))
    render(<Comida nuevo />)
    await screen.findByRole('group', { name: 'Lo de siempre en desayuno' })
    const semana = screen.getByRole('group', { name: 'Esta semana' })
    await userEvent.click(within(semana).getAllByRole('button')[2])
    await waitFor(() =>
      expect(screen.queryByRole('group', { name: 'Lo de siempre en desayuno' })).not.toBeInTheDocument(),
    )
  })
})
