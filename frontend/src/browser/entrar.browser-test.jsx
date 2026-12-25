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

const [COBALTO, LIMON, TOMATE, LOZA] = [[29, 58, 158], [243, 218, 78], [255, 127, 97], [244, 246, 251]]
const uno = (q) => document.querySelector(q)
const caja = (q) => uno(q).getBoundingClientRect()
const relleno = (q) => parseColor(getComputedStyle(uno(q)).fill).slice(0, 3).map(Math.round)
const espera = (ms) => new Promise((r) => setTimeout(r, ms))
const logo = () => ({ arriba: Math.min(caja('[data-base]').top, caja('[data-disco]').top), abajo: Math.max(caja('[data-base]').bottom, caja('[data-disco]').bottom), izquierda: caja('[data-disco]').left, derecha: caja('[data-base]').right })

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
  it('el logo, grande y centrado: cada mitad del disco con su color', async () => {
    render(<Login onAuthenticated={() => {}} />)
    await espera(500)
    for (const [tema, letras] of [['light', COBALTO], ['dark', LOZA]]) {
      forceTheme(tema)
      expect(relleno('.entrar-pesa'), tema).toEqual(TOMATE)
      expect(relleno('.entrar-plato'), tema).toEqual(LIMON)
      expect(relleno('.entrar-letras'), tema).toEqual(letras)
    }
    const { izquierda, derecha } = logo()
    expect(izquierda + derecha).toBeCloseTo(window.innerWidth, -1)
  })

  it.each([[430, 932], [360, 640], [320, 568]])('a %d×%d el logo no pisa el formulario y todo se puede tocar', async (ancho, alto) => {
    await page.viewport(ancho, alto)
    render(<Login onAuthenticated={() => {}} caducada />)
    await espera(500)
    expect(caja('.entrar-dice').top).toBeGreaterThan(logo().abajo)
    expect(caja('.entrar-form').top).toBeGreaterThan(logo().abajo)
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

  it('mientras contesta, el disco rueda; si dice que no, vuelve a su sitio', async () => {
    let contesta
    window.fetch = () => new Promise((r) => (contesta = r))
    render(<Login onAuthenticated={() => {}} />)
    await espera(500)
    const antes = caja('[data-disco]')
    await userEvent.type(screen.getByLabelText('Usuario'), 'raul')
    await userEvent.type(screen.getByLabelText('Contraseña'), 'mal')
    await userEvent.click(screen.getByRole('button', { name: 'Entrar' }))
    await waitFor(() => expect(caja('[data-disco]').left).toBeGreaterThan(antes.left + 60), { timeout: 3000 })
    contesta(new Response('{}', { status: 401 }))
    await screen.findByRole('alert')
    await espera(600)
    const ahora = caja('[data-disco]')
    expect(ahora.left).toBeCloseTo(antes.left, 0)
    expect(ahora.top).toBeCloseTo(antes.top, 0)
  })

  it('al entrar, el cobalto crece desde el botón y se quita solo', async () => {
    const [onTapada, onFin] = [vi.fn(), vi.fn()]
    render(<EntradaCapa desde={new DOMRect(24, 800, 382, 60)} onTapada={onTapada} onFin={onFin} />)
    expect(getComputedStyle(uno('.entrada-capa')).clipPath).toMatch(/^inset\(/)
    expect(getComputedStyle(uno('.entrada-capa')).pointerEvents).toBe('none')
    await waitFor(() => expect(onTapada).toHaveBeenCalled(), { timeout: 1000 })
    await waitFor(() => expect(onFin).toHaveBeenCalled(), { timeout: 1000 })
  })
})
