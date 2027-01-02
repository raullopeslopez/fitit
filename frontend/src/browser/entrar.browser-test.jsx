// La pantalla de entrar, medida ya pintada: el logo con sus colores, que nada se
// pise en un móvil pequeño, que se lea en los dos temas y que al entrar la app
// crezca desde el botón (DESIGN.md → Marca → Entrar).
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { page } from '@vitest/browser/context'
import { afterEach, beforeEach } from 'vitest'

import EntradaCapa from '../EntradaCapa.jsx'
import Login from '../Login.jsx'
import { clearForcedTheme, contrastFloor, forceTheme, parseColor, settle, textContrastReport } from './geometry.js'

const COLORES = [['light', [33, 29, 25], [255, 141, 40]], ['dark', [248, 240, 232], [255, 146, 48]]]
const uno = (q) => document.querySelector(q)
const caja = (q) => uno(q).getBoundingClientRect()
const relleno = (q) => parseColor(getComputedStyle(uno(q)).fill).slice(0, 3).map(Math.round)
const espera = (ms) => new Promise((r) => setTimeout(r, ms))
const logo = () => caja('[data-palabra]')
const puntos = () => [...document.querySelectorAll('[data-punto]')].map((p) => p.getBoundingClientRect())

let fetchDeVerdad
beforeEach(() => {
  fetchDeVerdad = window.fetch
})
afterEach(async () => {
  window.fetch = fetchDeVerdad
  clearForcedTheme()
  await page.viewport(430, 932)
})

describe('entrar', () => {
  it('el logo, grande y centrado: letras en tinta y los dos puntos en naranja', async () => {
    render(<Login onAuthenticated={() => {}} />)
    await espera(500)
    for (const [tema, letras, punto] of COLORES) {
      forceTheme(tema)
      expect(relleno('.entrar-punto'), tema).toEqual(punto)
      expect(relleno('.entrar-letras'), tema).toEqual(letras)
    }
    const { left, right } = logo()
    expect(left + right).toBeCloseTo(window.innerWidth, -1)
  })

  it.each([[430, 932], [360, 640], [320, 568]])('a %d×%d el logo no pisa el formulario y todo se puede tocar', async (ancho, alto) => {
    await page.viewport(ancho, alto)
    render(<Login onAuthenticated={() => {}} caducada />)
    await espera(500)
    expect(caja('.entrar-dice').top).toBeGreaterThan(logo().bottom)
    expect(caja('.entrar-form').top).toBeGreaterThan(logo().bottom)
    expect(uno('.entrar').scrollWidth).toBeLessThanOrEqual(ancho)
    for (const nombre of ['Entrar', 'Ver la contraseña', 'Crear cuenta']) {
      expect(screen.getByRole('button', { name: nombre }).getBoundingClientRect().height, nombre).toBeGreaterThanOrEqual(48)
    }
  })

  it.each(['light', 'dark'])('%s: se lee, también el error', async (tema) => {
    forceTheme(tema)
    window.fetch = async () => new Response('{}', { status: 401 })
    render(<Login onAuthenticated={() => {}} caducada />)
    await userEvent.type(screen.getByLabelText('Usuario'), 'raul')
    await userEvent.type(screen.getByLabelText('Contraseña'), 'mal')
    await userEvent.click(screen.getByRole('button', { name: 'Entrar' }))
    await screen.findByRole('alert')
    await settle()
    for (const { ratio, el, text } of textContrastReport(uno('.entrar'))) {
      expect(ratio, text).toBeGreaterThanOrEqual(contrastFloor(el))
    }
  })

  it('mientras contesta, los puntos botan; si dice que no, vuelven a su sitio', async () => {
    let contesta
    window.fetch = () => new Promise((r) => (contesta = r))
    render(<Login onAuthenticated={() => {}} />)
    await espera(500)
    await userEvent.type(screen.getByLabelText('Usuario'), 'raul')
    await userEvent.type(screen.getByLabelText('Contraseña'), 'mal')
    await userEvent.click(screen.getByRole('button', { name: 'Entrar' }))
    const arriba = () => Math.min(...puntos().map((p) => p.top))
    await waitFor(() => expect(arriba()).toBeLessThan(logo().bottom - 90), { timeout: 3000 })
    expect(arriba()).toBeGreaterThan(0)
    contesta(new Response('{}', { status: 401 }))
    await screen.findByRole('alert')
    await espera(600)
    // Uno en cada i, sea cual sea el que vuelva a cada una.
    const sitios = (lista) => lista.map((p) => p.left).sort((a, b) => a - b)
    expect(new Set(puntos().map((p) => Math.round(p.top))).size).toBe(1)
    expect(sitios(puntos())[1] - sitios(puntos())[0]).toBeCloseTo((182 / 48) * puntos()[0].width, 0)
  })

  it('al entrar, el naranja crece desde el botón y se quita solo', async () => {
    const [onTapada, onFin] = [vi.fn(), vi.fn()]
    render(<EntradaCapa desde={new DOMRect(24, 800, 382, 60)} onTapada={onTapada} onFin={onFin} />)
    expect(getComputedStyle(uno('.entrada-capa')).clipPath).toMatch(/^inset\(/)
    expect(getComputedStyle(uno('.entrada-capa')).pointerEvents).toBe('none')
    await waitFor(() => expect(onTapada).toHaveBeenCalled(), { timeout: 1000 })
    await waitFor(() => expect(onFin).toHaveBeenCalled(), { timeout: 1000 })
  })
})
