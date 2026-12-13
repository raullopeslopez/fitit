// La barra de pestañas, medida donde se pinta (DESIGN.md → «El sistema»): una
// píldora que flota despegada del borde, todas las pestañas con su nombre y la
// activa con el tinte del acento.
import { afterEach } from 'vitest'

import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { mountApp } from './screen.jsx'
import { clearForcedTheme, forceTheme, parseColor, settle } from './geometry.js'

afterEach(() => clearForcedTheme())

const token = (name) => {
  const probe = document.createElement('span')
  probe.style.color = getComputedStyle(document.documentElement).getPropertyValue(name)
  document.body.appendChild(probe)
  const value = parseColor(getComputedStyle(probe).color)
  probe.remove()
  return value
}
const rgb = ([r, g, b]) => [r, g, b].map((n) => Math.round(n))

async function mountNav() {
  await mountApp()
  await vi.waitFor(() => expect(document.querySelector('.bottom-nav .tab')).not.toBeNull(), {
    timeout: 5000,
  })
  await settle()
}

describe('Barra flotante', () => {
  it('flota: 26 px sobre el borde, 16 a cada lado, en píldora', async () => {
    await mountNav()
    const nav = document.querySelector('.bottom-nav').getBoundingClientRect()
    expect(window.innerHeight - nav.bottom).toBe(26)
    expect(nav.left).toBe(16)
    expect(window.innerWidth - nav.right).toBe(16)
    expect(nav.height).toBe(64)
    expect(getComputedStyle(document.querySelector('.bottom-nav')).borderTopLeftRadius).toBe('32px')
  })

  it('Resumen, Entreno, Comida y Tú; todas con su nombre, la activa con el tinte del acento', async () => {
    await mountNav()
    const tabs = [...document.querySelectorAll('.bottom-nav .tab')]
    expect(tabs.map((t) => t.textContent.trim())).toEqual(['Resumen', 'Entreno', 'Comida', 'Tú'])
    for (const theme of ['light', 'dark']) {
      forceTheme(theme)
      await settle()
      await new Promise((r) => setTimeout(r, 250))
      const activa = document.querySelector(".tab[aria-current='page']")
      // El acento al 12 % detrás; el nombre, en `--accent-ink`.
      const fondo = parseColor(getComputedStyle(activa).backgroundColor)
      expect(rgb(fondo).slice(0, 3), theme).toEqual(rgb(token('--accent')))
      expect(fondo[3], theme).toBeCloseTo(0.12, 2)
      expect(rgb(parseColor(getComputedStyle(activa).color)), theme).toEqual(rgb(token('--accent-ink')))
      for (const t of tabs) {
        expect(t.querySelector('.tab-label').getBoundingClientRect().width, theme).toBeGreaterThan(10)
      }
    }
  })

  it('cambiar de pestaña mueve el tinte', async () => {
    await mountNav()
    const user = userEvent.setup()
    await user.click(screen.getByRole('button', { name: 'Tú' }))
    await settle()
    expect(screen.getByRole('button', { name: 'Tú' })).toHaveAttribute('aria-current', 'page')
    expect(screen.getByRole('button', { name: 'Comida' })).not.toHaveAttribute('aria-current')
  })
})
