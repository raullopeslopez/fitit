// El mapa de Dónde compras en un navegador: MapLibre de verdad, sin el fondo (la red
// está simulada). Lo que se mide es lo que se toca y se lee encima.
import { afterEach, vi } from 'vitest'
import { page } from '@vitest/browser/context'

import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { mapaCon } from '../cerca.fixture.js'
import { mountTu } from './screen.jsx'
import { clearForcedTheme, forceTheme, overlap, paintedRect, settle, textContrastReport } from './geometry.js'

// El permiso ya dado y el teléfono en la Puerta del Sol.
beforeEach(() => {
  vi.spyOn(navigator.permissions, 'query').mockResolvedValue({ state: 'granted' })
  vi.spyOn(navigator.geolocation, 'getCurrentPosition').mockImplementation((ok) =>
    ok({ coords: { latitude: 40.4168, longitude: -3.7038, accuracy: 30 }, timestamp: Date.now() }),
  )
})

// Después de montar: la app de prueba pone su propio `fetch`.
const enElMapa = (tiendas) => {
  window.fetch = mapaCon(tiendas.map(({ name: nombre, lat, lon }) => ({ nombre, lat, lon })), window.fetch)
}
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
    await mountTu()
    enElMapa(CERCA)
    await userEvent.click(screen.getByRole('button', { name: /^Dónde compras/ }))
    await waitFor(() => expect(document.querySelectorAll('.mapa-tienda')).toHaveLength(CERCA.length), { timeout: 8000 })
    // La cámara llega volando a su sitio, y ahí se decide qué nombres caben.
    await waitFor(() => expect(document.querySelectorAll('.mapa-tienda.es-punto')).toHaveLength(1), { timeout: 8000 })
    await new Promise((r) => setTimeout(r, 1500))
    await settle()

    const hoja = screen.getByRole('dialog', { name: 'Dónde compras' })
    const mapa = paintedRect(hoja.querySelector('.mapa'))
    expect(mapa.height).toBe(300)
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

const foto = async (nombre) => {
  if (import.meta.env.VITE_FOTOS) await page.screenshot({ path: `${import.meta.env.VITE_FOTOS}/${nombre}.png` })
}
const abre = async (tiendas) => {
  await mountTu()
  enElMapa(tiendas)
  await userEvent.click(screen.getByRole('button', { name: /^Dónde compras/ }))
  await waitFor(() => expect(document.querySelectorAll('.mapa-tienda')).toHaveLength(tiendas.length), { timeout: 8000 })
  await new Promise((r) => setTimeout(r, 1500))
  await settle()
  return screen.getByRole('dialog', { name: 'Dónde compras' })
}
const pin = (nombre) => [...document.querySelectorAll('.mapa-tienda')].find((t) => t.textContent === nombre)
const dentro = (el, caja) => {
  const a = el.getBoundingClientRect()
  const b = caja.getBoundingClientRect()
  return a.left >= b.left && a.right <= b.right && a.top >= b.top && a.bottom <= b.bottom
}

// Doce filas: no caben a la vez, y la última tienda queda fuera del mapa.
const MUCHAS = [
  ...CERCA,
  ...['Aldi', 'Consum', 'Eroski', 'Alcampo', 'Ahorramás', 'BM'].map((n, i) =>
    tienda(n, 950 + i * 10, 40.4168 + Math.sin(i) * 0.004, -3.7038 + Math.cos(i) * 0.005),
  ),
  tienda('Covirán', 1200, 40.4276, -3.7038),
  tienda('Carrefour', 1400, 40.4168, -3.6873),
]

describe('El mapa y la lista van a la par', () => {
  it('marcar una fila que está fuera del mapa lo lleva hasta su tienda', async () => {
    const hoja = await abre(MUCHAS)
    const plano = hoja.querySelector('.mapa')
    expect(dentro(pin('Carrefour'), plano)).toBe(false)
    await userEvent.click(screen.getByRole('button', { name: /^Carrefour/ }))
    await waitFor(() => expect(dentro(pin('Carrefour'), plano)).toBe(true), { timeout: 3000 })
    expect(pin('Carrefour')).toHaveClass('es-puesta')
    // Moverse solo no es moverlo tú: no se ofrece buscar otra vez.
    await new Promise((r) => setTimeout(r, 700))
    expect(screen.queryByRole('button', { name: 'Buscar en esta zona' })).not.toBeInTheDocument()
    await foto('mapa-va')
  })

  it('marcar en el mapa baja la lista hasta su fila, con el mapa a la vista', async () => {
    const hoja = await abre(MUCHAS)
    const plano = hoja.querySelector('.mapa')
    const fila = screen.getByRole('button', { name: /^Covirán/ })
    expect(fila.getBoundingClientRect().bottom).toBeGreaterThan(window.innerHeight)
    pin('Covirán').querySelector('.mapa-nombre').click()
    await waitFor(() => expect(fila.getBoundingClientRect().bottom).toBeLessThanOrEqual(window.innerHeight), { timeout: 3000 })
    await settle()
    expect(plano.getBoundingClientRect().top).toBeGreaterThanOrEqual(hoja.getBoundingClientRect().top)
    expect(plano.getBoundingClientRect().height).toBe(300)
    // Y de vuelta arriba: la fila no se queda debajo del mapa.
    pin('Lidl').querySelector('.mapa-nombre').click()
    const lidl = screen.getByRole('button', { name: /^Lidl/ })
    await waitFor(
      () => expect(lidl.getBoundingClientRect().top).toBeGreaterThanOrEqual(plano.getBoundingClientRect().bottom - 1),
      { timeout: 3000 },
    )
  })

  it('en una pantalla baja el mapa no se queda con todo el sitio', async () => {
    await page.viewport(430, 420)
    const hoja = await abre(MUCHAS)
    hoja.scrollTop = hoja.scrollHeight
    await settle()
    const otra = screen.getByRole('textbox', { name: 'Otra tienda' })
    const r = otra.getBoundingClientRect()
    expect(document.elementFromPoint(r.left + 20, r.top + r.height / 2)).toBe(otra)
    expect(hoja.querySelector('.mapa').getBoundingClientRect().bottom).toBeLessThanOrEqual(r.top)
  })
})
