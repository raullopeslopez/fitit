// «¿Dónde sueles comprar?» (#566) en un navegador: que quepa también en un móvil
// pequeño y con la letra grande, que lo que se pulsa esté siempre a la vista y que
// tape la app de verdad.
import { afterEach, vi } from 'vitest'
import { page } from '@vitest/browser/context'

import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { mapaCon } from '../cerca.fixture.js'
import { mountApp } from './screen.jsx'
import { clearForcedTheme, forceTheme, settle, textContrastReport } from './geometry.js'

const CERCA = [
  { name: 'Lidl', metres: 350, lat: 40.4185, lon: -3.7068 },
  { name: 'Mercado de abastos', metres: 700, lat: 40.4215, lon: -3.699 },
  { name: 'Mercadona', metres: 600, lat: 40.4125, lon: -3.7085 },
  { name: 'Dia', metres: 900, lat: 40.4165, lon: -3.694 },
  { name: 'Aldi', metres: 1200, lat: 40.409, lon: -3.701 },
]
const enElMapa = (tiendas) => {
  window.fetch = mapaCon(tiendas.map(({ name: nombre, lat, lon }) => ({ nombre, lat, lon })), window.fetch)
}
const routes = [
  [/\/targets$/, { shops: [], shops_from_diary: false, ask_shops: true }],
]

beforeEach(() => {
  vi.spyOn(navigator.geolocation, 'getCurrentPosition').mockImplementation((ok) =>
    ok({ coords: { latitude: 40.4168, longitude: -3.7038, accuracy: 30 }, timestamp: Date.now() }),
  )
})
afterEach(async () => {
  vi.restoreAllMocks()
  clearForcedTheme()
  document.documentElement.style.fontSize = ''
  await page.viewport(430, 932)
})

const foto = async (nombre) => {
  if (import.meta.env.VITE_FOTOS) await page.screenshot({ path: `${import.meta.env.VITE_FOTOS}/${nombre}.png` })
}
const quieto = async () => {
  await Promise.all(document.getAnimations().map((a) => a.finished.catch(() => {})))
  await settle()
}

// A la vista, tocable y con nada encima.
function sePulsa(boton) {
  const r = boton.getBoundingClientRect()
  expect(r.height, boton.textContent).toBeGreaterThanOrEqual(44)
  expect(r.top).toBeGreaterThanOrEqual(0)
  expect(r.bottom).toBeLessThanOrEqual(window.innerHeight)
  const encima = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2)
  expect(boton.contains(encima), boton.textContent).toBe(true)
}

describe.each([
  ['light', 430, 932, ''],
  ['dark', 430, 932, ''],
  ['light', 360, 640, '130%'],
])('La pregunta al empezar, %s a %i×%i %s', (tema, ancho, alto, letra) => {
  it('se lee, cabe y lo que se pulsa está siempre al pie', async () => {
    await page.viewport(ancho, alto)
    document.documentElement.style.fontSize = letra
    forceTheme(tema)
    await mountApp({ routes })
    enElMapa(CERCA)
    const hoja = await screen.findByRole('dialog', { name: '¿Dónde sueles comprar?' }, { timeout: 5000 })
    // Ni un instante con Comida asomando por debajo de las letras.
    expect(hoja.getAnimations()).toEqual([])
    expect(getComputedStyle(hoja).opacity).toBe('1')
    await waitFor(() => expect(document.querySelector('.arranque')).toBeNull(), { timeout: 5000 })
    await quieto()
    await foto(`${tema}-${ancho}-1`)
    const legible = () => expect(textContrastReport(hoja).filter((r) => r.ratio < r.floor)).toEqual([])
    const pie = (nombre) => {
      sePulsa(screen.getByRole('button', { name: nombre }))
      sePulsa(screen.getByRole('button', { name: 'Ahora no' }))
      expect(hoja.scrollWidth).toBeLessThanOrEqual(hoja.clientWidth)
    }
    legible()
    pie('Buscar sitios cerca')

    await userEvent.click(screen.getByRole('button', { name: 'Buscar sitios cerca' }))
    await waitFor(() => expect(document.querySelectorAll('.mapa-tienda')).toHaveLength(CERCA.length), { timeout: 8000 })
    await userEvent.click(screen.getByRole('button', { name: /^Mercadona/ }))
    await quieto()
    await foto(`${tema}-${ancho}-2`)
    legible()
    pie('Seguir')
    // El mapa va de lado a lado.
    const mapa = hoja.querySelector('.mapa').getBoundingClientRect()
    expect(mapa.left).toBe(0)
    expect(mapa.right).toBeGreaterThanOrEqual(hoja.querySelector('.tu-pregunta-cuerpo').clientWidth)
    // Y el campo de escribir otra se alcanza bajando.
    screen.getByRole('textbox', { name: 'Otra tienda' }).scrollIntoView({ block: 'end' })
    await foto(`${tema}-${ancho}-3`)
    sePulsa(screen.getByRole('textbox', { name: 'Otra tienda' }))
  })
})
