// El mapa de Dónde compras en un navegador: MapLibre de verdad, sin el fondo (la red
// está simulada). Lo que se mide es lo que se toca y se lee encima.
import { afterEach, vi } from 'vitest'
import { page } from '@vitest/browser/context'

import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { mountTu } from './screen.jsx'
import { clearForcedTheme, forceTheme, overlap, paintedRect, settle, textContrastReport } from './geometry.js'

// El permiso ya dado y el teléfono en la Puerta del Sol.
beforeEach(() => {
  vi.spyOn(navigator.permissions, 'query').mockResolvedValue({ state: 'granted' })
  vi.spyOn(navigator.geolocation, 'getCurrentPosition').mockImplementation((ok) =>
    ok({ coords: { latitude: 40.4168, longitude: -3.7038, accuracy: 30 }, timestamp: Date.now() }),
  )
})

const tienda = (name, metres, lat, lon) => ({ name, metres, lat, lon })
const CERCA = [
  tienda('Lidl', 150, 40.418, -3.7035),
  // Pegada a la anterior: sus nombres se taparían.
  tienda('Mercado de abastos', 160, 40.41805, -3.7034),
  tienda('Mercadona', 600, 40.4125, -3.7085),
  tienda('Dia', 900, 40.4175, -3.695),
]

afterEach(async () => {
  vi.restoreAllMocks()
  clearForcedTheme()
  await page.viewport(430, 932)
})

describe.each(['light', 'dark'])('El mapa, %s', (tema) => {
  it('cabe, los nombres no se tapan y tocar uno lo marca en la lista', async () => {
    forceTheme(tema)
    await mountTu({ routes: [[/\/shops\/nearby$/, { shops: CERCA }]] })
    await userEvent.click(screen.getByRole('button', { name: /^Dónde compras/ }))
    await waitFor(() => expect(document.querySelectorAll('.mapa-tienda')).toHaveLength(CERCA.length), { timeout: 8000 })
    // La cámara llega volando a su sitio, y ahí se decide qué nombres caben.
    await waitFor(() => expect(document.querySelectorAll('.mapa-tienda.es-punto')).toHaveLength(1), { timeout: 8000 })
    await new Promise((r) => setTimeout(r, 1500))
    await settle()

    const hoja = screen.getByRole('dialog', { name: 'Dónde compras' })
    const mapa = paintedRect(hoja.querySelector('.mapa'))
    expect(mapa.height).toBe(256)
    expect(mapa.left).toBe(paintedRect(hoja).left)
    expect(mapa.right).toBe(paintedRect(hoja).right)

    const nombres = [...hoja.querySelectorAll('.mapa-tienda:not(.es-punto) .mapa-nombre')]
    nombres.forEach((a, i) => {
      for (const b of nombres.slice(i + 1)) {
        expect(overlap(paintedRect(a), paintedRect(b)), `${a.textContent} y ${b.textContent}`).toBeFalsy()
      }
    })
    expect(textContrastReport(hoja).filter((r) => r.ratio < r.floor)).toEqual([])

    const dia = nombres.find((n) => n.textContent === 'Dia').getBoundingClientRect()
    document.elementFromPoint(dia.left + dia.width / 2, dia.top + dia.height / 2).click()
    await waitFor(() => expect(screen.getByRole('button', { name: /^Dia/ })).toHaveAttribute('aria-pressed', 'true'))
    expect(hoja.querySelector('.mapa-tienda.es-puesta').textContent).toBe('Dia')
  })
})
