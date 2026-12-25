import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import Comida from './Comida.jsx'
import * as api from './api.js'
import { abreComidas } from './pruebaComida.js'

vi.mock('./api.js')

// Lo que dio de alta un chat (MCP, `create_food`) se apunta ya y queda
// provisional hasta que lo revisas aquí: la fila lo dice, y su hoja enseña las
// cifras y la fuente con «Confirmar cifras» o «Corregir alimento»
// (docs/mcp-diseno.md §8).

const vacio = { kcal: null, protein: null, fat: null, carbs: null, fiber: null }

const QUESO = {
  id: 7,
  name: 'Queso batido',
  brand: 'Hacendado',
  source: 'chat',
  kcal_100g: 46,
  protein_100g: 8,
  fat_100g: 0.2,
  carbs_100g: 3.4,
  fiber_100g: null,
  portions: [],
  is_mine: true,
  needs_review: true,
  source_note: 'https://tienda.mercadona.es/product/queso-batido',
}

function entry(overrides = {}) {
  return {
    id: 30,
    logged_at: '2026-08-31T10:00:00Z',
    log_date: '2026-08-31',
    meal_slot: 'desayuno',
    food_id: 7,
    food_name: 'Queso batido',
    grams: 200,
    kcal: 92,
    protein: 16,
    fat: 0.4,
    carbs: 6.8,
    fiber: null,
    entry_source: 'manual',
    ...overrides,
  }
}

function day(overrides = {}) {
  return {
    date: '2026-08-31',
    entries: [entry()],
    provisional_food_ids: [7],
    totals: { ...vacio, kcal: 92, protein: 16 },
    unknown: { kcal: 0, protein: 0, fat: 0, carbs: 0, fiber: 1 },
    by_slot: ['desayuno', 'comida', 'cena', 'snack', null].map((slot) => ({ slot, totals: vacio, unknown: {} })),
    label_reading: true,
    ...overrides,
  }
}

async function abrirFila() {
  await userEvent.click(await screen.findByRole('button', { name: /Queso batido/ }))
}

describe('Alimento provisional de un chat', () => {
  beforeEach(() => {
    vi.resetAllMocks()
    vi.setSystemTime(new Date(2026, 7, 31, 12, 0))
    api.getFoodDay.mockResolvedValue(day())
    api.getFood.mockResolvedValue(QUESO)
    api.searchFoods.mockResolvedValue([])
    api.frequentFoods.mockResolvedValue([])
    api.usualAmounts.mockResolvedValue([])
    api.listDishes.mockResolvedValue([])
    api.getTargetProfile.mockResolvedValue({})
    api.getPlan.mockResolvedValue(null)
    api.getAdherence.mockResolvedValue(null)
    api.getTargetProposal.mockResolvedValue({ kcal: null, source: null, days: 0, missing: [] })
    api.getReview.mockResolvedValue({ due: false })
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('la fila lo dice junto a la cantidad', async () => {
    render(<Comida />)
    await abreComidas()
    const nota = await waitFor(() => {
      const n = document.querySelector('.toma .toma-nota')
      expect(n).not.toBeNull()
      return n
    })
    expect(nota).toHaveTextContent('· provisional')
  })

  it('una fila de un alimento ya revisado no lo dice', async () => {
    api.getFoodDay.mockResolvedValue(day({ provisional_food_ids: [] }))
    render(<Comida />)
    await abreComidas()
    expect(await screen.findByText('200 g')).toBeInTheDocument()
    expect(screen.queryByText(/provisional/)).not.toBeInTheDocument()
  })

  it('su hoja enseña las cifras por 100 g y de dónde salen', async () => {
    render(<Comida />)
    await abreComidas()
    await abrirFila()
    expect(await screen.findByText('Provisional: lo dio de alta un chat.')).toBeInTheDocument()
    // Lo desconocido se dice con «—», no con un cero.
    expect(screen.getByText('46 kcal · 8 P · 0,2 G · 3,4 H · — fibra por 100 g')).toBeInTheDocument()
    expect(screen.getByText(`Fuente: ${QUESO.source_note}`)).toBeInTheDocument()
    expect(api.getFood).toHaveBeenCalledWith(7)
  })

  it('«Confirmar cifras» lo da por bueno y recarga el día', async () => {
    api.confirmFood.mockResolvedValue({ ...QUESO, needs_review: false })
    render(<Comida />)
    await abreComidas()
    await abrirFila()
    api.getFoodDay.mockResolvedValue(day({ provisional_food_ids: [] }))
    await userEvent.click(await screen.findByRole('button', { name: 'Confirmar cifras' }))
    expect(api.confirmFood).toHaveBeenCalledWith(7)
    await waitFor(() => expect(screen.queryByText(/provisional/)).not.toBeInTheDocument())
    expect(screen.getByText('200 g')).toBeInTheDocument()
  })

  it('«Corregir alimento» avisa de que rehace lo apuntado y no pregunta por el día', async () => {
    api.correctFood.mockResolvedValue({ ...QUESO, kcal_100g: 60, needs_review: false, recomputed: 2 })
    render(<Comida />)
    await abreComidas()
    await abrirFila()
    await userEvent.click(await screen.findByRole('button', { name: 'Corregir alimento' }))
    expect(
      screen.getByText('Es provisional: al guardar, todo lo que apuntaste con él se rehace con estas cifras.'),
    ).toBeInTheDocument()
    expect(screen.queryByText('Corregir un alimento no cambia nada de lo que ya registraste.')).not.toBeInTheDocument()
    const kcal = screen.getByLabelText('Kcal por 100 g')
    await userEvent.clear(kcal)
    await userEvent.type(kcal, '60')
    api.getFoodDay.mockResolvedValue(day({ provisional_food_ids: [], entries: [entry({ kcal: 120 })] }))
    await userEvent.click(screen.getByRole('button', { name: 'Guardar alimento' }))
    expect(api.correctFood).toHaveBeenCalledWith(7, expect.objectContaining({ kcal_100g: 60 }))
    // El servidor ya lo rehizo todo: nada de «Actualizar» este día.
    expect(api.recomputeFoodDay).not.toHaveBeenCalled()
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  })

  it('la hoja de un alimento revisado no lo ofrece', async () => {
    api.getFoodDay.mockResolvedValue(day({ provisional_food_ids: [] }))
    render(<Comida />)
    await abreComidas()
    await abrirFila()
    expect(await screen.findByRole('button', { name: 'Escribir los gramos' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Confirmar cifras' })).not.toBeInTheDocument()
    expect(api.getFood).not.toHaveBeenCalled()
  })
})
