import { fireEvent, render, screen, within } from '@testing-library/react'
import { useState } from 'react'
import { vi } from 'vitest'

import fixtures from '../../backend/tests/fixtures/energy_projection_v1.json'
import { getDayEnergy } from './api.js'
import { FilaEnergia, HojaEnergia, useEnergia } from './EnergiaDia.jsx'

vi.mock('./api.js', () => ({ getDayEnergy: vi.fn() }))

const open = fixtures.open.projection
const preview = fixtures.preview.projection
const date = open.window.day
const day = { date, target_kcal: 2300, remaining_kcal: 1117, totals: { kcal: 1183 } }

// La fila vive en «Tu día en cifras» y abre su hoja, como en Comida.
function EnergiaDia({ day }) {
  const energy = useEnergia(day)
  const [open, setOpen] = useState(false)
  if (!energy) return null
  return open ? (
    <HojaEnergia day={day} energy={energy} onClose={() => setOpen(false)} />
  ) : (
    <FilaEnergia energy={energy} onClick={() => setOpen(true)} />
  )
}

async function show(projection = open, fields = {}) {
  getDayEnergy.mockResolvedValue({ projection, intake_completeness: 'unknown', ...fields })
  render(<EnergiaDia day={day} />)
  fireEvent.click(await screen.findByRole('button', { name: /Energía del día/ }))
  return within(screen.getByRole('dialog', { name: 'Energía del día' }))
}

it('separa objetivo, margen, pasos y proyección condicional en el día sin entreno', async () => {
  const view = await show()
  expect(view.getByText('Objetivo fijo').nextSibling).toHaveTextContent('2300 kcal')
  expect(view.getByText('Margen hasta el objetivo').nextSibling).toHaveTextContent('1117 kcal')
  expect(view.getByText('Ingesta registrada').nextSibling).toHaveTextContent('1183 kcal')
  expect(view.getByText('Pasos registrados').nextSibling).toHaveTextContent('4844')
  expect(view.getByText('Entrenos registrados').nextSibling).toHaveTextContent('0')
  expect(view.getByText('Gasto proyectado').nextSibling).toHaveTextContent('2230–2350 kcal')
  expect(view.getByText('Balance proyectado (ingesta − gasto)').nextSibling).toHaveTextContent('−1170 a −1050 kcal')
  expect(view.getByText(/Si solo comes lo registrado/)).toBeInTheDocument()
  expect(view.getByText('Podrían faltar comidas por registrar.')).toBeInTheDocument()
  expect(view.getByText('Día abierto')).toBeInTheDocument()
  expect(view.getByText('Parcial')).toBeInTheDocument()
  expect(view.getByText(/18:00/)).toHaveAttribute('datetime', open.window.as_of)
})

it('muestra los entrenos y la actividad neta del servidor sin tratarla como solo pasos', async () => {
  const activity = {
    ...open.activity,
    steps: fixtures.treadmill[2].steps,
    net_kcal: fixtures.treadmill[2].net_kcal,
    sessions: 1,
    coverage: 'complete',
    gaps: [],
    assumptions: ['step_overlap_unknown'],
  }
  const view = await show({ ...open, activity })
  expect(view.getByText('Entrenos registrados').nextSibling).toHaveTextContent('1')
  expect(view.getByText('Gasto neto de actividad').nextSibling).toHaveTextContent('120–160 kcal')
  expect(view.getByText('Completa')).toBeInTheDocument()
  expect(view.getByText(/contó como pasos/)).toBeInTheDocument()
})

it('conserva los datos conocidos y deja el rango como desconocido si faltan pasos y kcal', async () => {
  const activity = { ...open.activity, ...fixtures.missing_steps, steps_kcal: null }
  const view = await show({
    ...open,
    activity,
    intake_kcal: null,
    projected_expenditure_kcal: null,
    projected_balance_kcal: null,
    reasons: ['steps_missing', 'intake_has_unknown_kcal'],
  })
  expect(view.getByText('Entrenos registrados').nextSibling).toHaveTextContent('0')
  expect(view.getByText('Pasos registrados').nextSibling).toHaveTextContent('—')
  expect(view.getByText('Ingesta registrada').nextSibling).toHaveTextContent('—')
  expect(view.getByText('Gasto proyectado').nextSibling).toHaveTextContent('—')
  expect(view.getByText('Faltan datos de pasos.')).toBeInTheDocument()
  expect(view.getByText('Hay alimentos registrados sin kcal.')).toBeInTheDocument()
})

it('previsualiza la cena y permite volver a lo registrado', async () => {
  const view = await show()
  getDayEnergy.mockResolvedValueOnce({ projection: preview })
  fireEvent.change(view.getByLabelText('Kcal de la cena'), { target: { value: '973' } })
  fireEvent.click(view.getByRole('button', { name: 'Probar una cena' }))
  expect(getDayEnergy).toHaveBeenLastCalledWith(date, { previewKcal: 973, signal: expect.any(AbortSignal) })
  expect((await view.findByText('Ingesta con la cena')).nextSibling).toHaveTextContent('2156 kcal')
  expect(view.getByText('Ingesta registrada').nextSibling).toHaveTextContent('1183 kcal')
  expect(view.getByText('Objetivo fijo').nextSibling).toHaveTextContent('2300 kcal')
  expect(view.getByText('Gasto proyectado').nextSibling).toHaveTextContent('2280–2490 kcal')
  expect(view.getByText(/Si comes solo lo registrado y esta cena/)).toBeInTheDocument()
  fireEvent.click(view.getByRole('button', { name: 'Volver a lo registrado' }))
  expect(view.queryByText('Ingesta con la cena')).not.toBeInTheDocument()
  expect(view.getByText('Gasto proyectado').nextSibling).toHaveTextContent('2230–2350 kcal')
})

it('distingue el gasto estimado al cierre del escenario y omite la cena', async () => {
  const close = fixtures.closed
  const view = await show({
    ...open,
    window: { ...open.window, as_of: close.as_of },
    day_status: 'closed',
    activity: { ...open.activity, coverage: close.coverage, gaps: [] },
    accumulated_kcal: close.accumulated_kcal,
    accumulated_reasons: [],
  }, { balance_kcal: [-900, -850], intake_completeness: 'inferred_from_meals' })
  expect(view.getByText('Día cerrado')).toBeInTheDocument()
  expect(view.getByText('Gasto estimado al cierre').nextSibling).toHaveTextContent('2550–2600 kcal')
  expect(view.getByText('Balance al cierre (ingesta − gasto)').nextSibling).toHaveTextContent('−900 a −850 kcal')
  expect(view.getByText('Gasto proyectado').nextSibling).toHaveTextContent('2230–2350 kcal')
  expect(view.queryByLabelText('Kcal de la cena')).not.toBeInTheDocument()
  expect(view.queryByText('Podrían faltar comidas por registrar.')).not.toBeInTheDocument()
})
