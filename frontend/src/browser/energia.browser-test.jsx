import { act, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { page } from '@vitest/browser/context'

import fixtures from '../../../backend/tests/fixtures/energy_projection_v1.json'
import { foodDayIso } from '../food.js'
import { settle } from './geometry.js'
import { FOOD_DAY, mountApp } from './screen.jsx'

it('abre Energía desde Hoy y simula la cena con una lectura GET en el teléfono', async () => {
  const { restore } = await mountApp({
    routes: [[/\/food-log$/, {
      ...FOOD_DAY,
      date: foodDayIso(),
      totals: { ...FOOD_DAY.totals, kcal: fixtures.open.projection.intake_kcal },
      target_kcal: fixtures.open.target_kcal,
      remaining_kcal: fixtures.open.energy_v2.target_remaining_kcal,
    }]],
  })
  const fetchApp = window.fetch
  const calls = []
  window.fetch = (input, options) => {
    const url = new URL(input, window.location.origin)
    if (!url.pathname.endsWith('/energy')) return fetchApp(input, options)
    calls.push({ method: options?.method ?? 'GET', query: Object.fromEntries(url.searchParams) })
    const projection = url.searchParams.has('preview_kcal') ? fixtures.preview.projection : fixtures.open.projection
    return Promise.resolve(Response.json([
      { date: foodDayIso(), energy: { projection, intake_completeness: 'unknown' } },
    ]))
  }

  try {
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: /^Comida$/ }))
    await user.click(await screen.findByRole('button', { name: 'Ver las cifras del día' }))
    const trigger = await screen.findByRole('button', { name: /Energía del día/ })
    expect(trigger.getBoundingClientRect().height).toBeGreaterThanOrEqual(44)
    await act(async () => page.getByRole('button', { name: /Energía del día/ }).click())
    const dialog = screen.getByRole('dialog', { name: 'Energía del día' })
    const view = within(dialog)
    await settle()
    expect(dialog.getBoundingClientRect().top).toBeGreaterThanOrEqual(0)
    expect(dialog.scrollWidth).toBeLessThanOrEqual(dialog.clientWidth)
    expect(view.getByText('Día abierto')).toBeVisible()
    expect(view.getByText('Objetivo fijo').nextSibling).toHaveTextContent('2569 kcal')
    expect(view.getByText('Margen hasta el objetivo').nextSibling).toHaveTextContent('1386 kcal')

    await act(async () => page.getByLabelText('Kcal de la cena').fill('973'))
    await act(async () => page.getByRole('button', { name: 'Probar una cena' }).click())
    expect(await view.findByText('Ingesta con la cena')).toBeVisible()
    expect(view.getByText('Gasto proyectado').nextSibling).toHaveTextContent('2280–2490 kcal')
    expect(calls).toEqual([
      { method: 'GET', query: { from: foodDayIso(), to: foodDayIso() } },
      { method: 'GET', query: { from: foodDayIso(), to: foodDayIso(), preview_kcal: '973' } },
    ])
    await act(async () => page.getByRole('button', { name: 'Cerrar' }).click())
    expect(view.queryByText('Día abierto')).not.toBeInTheDocument()
  } finally {
    restore()
  }
})
