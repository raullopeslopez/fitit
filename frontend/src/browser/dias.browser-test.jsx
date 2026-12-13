// Los entrenos de la pestaña Entreno, medidos donde se pintan (DESIGN.md →
// «Entreno», fila 14C): la fecha en columna con el número en Mono, el nombre
// como nombre de fila, un punto de 8 px por músculo en su color, y los músculos
// en la paleta del lienzo — pastel sobre oscuro, la versión honda sobre claro.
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
const hex = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16))

async function mountDias() {
  await mountApp()
  const user = userEvent.setup()
  await user.click(await screen.findByRole('button', { name: /^Entreno$/ }, { timeout: 5000 }))
  await vi.waitFor(() => expect(document.querySelector('.entreno-fila')).not.toBeNull(), {
    timeout: 5000,
  })
  await settle()
}

// El lienzo, página Paleta: [token, pastel, honda].
const MUSCULOS = [
  ['pecho', '#FF9B7A', '#D9542B'],
  ['espalda', '#8FD3FF', '#1F7FC0'],
  ['hombro', '#FFD45C', '#B58700'],
  ['biceps', '#B9A7FF', '#6B52D9'],
  ['triceps', '#F7A8D8', '#C2438C'],
  ['cuadriceps', '#C6F36B', '#4F8F12'],
  ['femoral', '#9BE7C4', '#1E8F63'],
  ['gluteo', '#FFB86B', '#C46A12'],
  ['gemelo', '#7FE0E8', '#138E99'],
  ['core', '#E8E2D0', '#7D776A'],
]

describe('la fila de entreno', () => {
  it('«Todos tus entrenos» va en la letra del sistema, no en Bricolage', async () => {
    await mountDias()
    const titulo = document.querySelector('.days-title')
    expect(titulo.textContent).toBe('Todos tus entrenos')
    const familia = getComputedStyle(titulo).fontFamily
    expect(familia).toContain('-apple-system')
    expect(familia).not.toContain('Bricolage')
  })

  it('el nombre es nombre de fila, y el día del mes va en Mono', async () => {
    await mountDias()
    const fila = document.querySelector('.entreno-fila')
    const nombre = getComputedStyle(fila.querySelector('.puerta-nombre'))
    expect(nombre.fontSize).toBe('17px')
    expect(nombre.fontWeight).toBe('600')
    const num = getComputedStyle(fila.querySelector('.entreno-fecha-num'))
    expect(num.fontFamily).toContain('Geist Mono')
    expect(num.fontSize).toBe('17px')
  })

  it('los músculos van en pastel sobre Carbón y en su versión honda sobre Tiza', async () => {
    await mountDias()
    for (const [theme, col] of [
      ['dark', 1],
      ['light', 2],
    ]) {
      forceTheme(theme)
      await settle()
      for (const m of MUSCULOS) {
        expect(rgb(token(`--m-${m[0]}`)), `${theme} ${m[0]}`).toEqual(hex(m[col]))
      }
    }
  })

  it('cada músculo lleva un punto de 8 px en su color', async () => {
    await mountDias()
    for (const theme of ['light', 'dark']) {
      forceTheme(theme)
      await settle()
      const punto = document.querySelector('.entreno-fila .entreno-punto')
      const caja = punto.getBoundingClientRect()
      expect(caja.width, theme).toBe(8)
      expect(caja.height, theme).toBe(8)
      // Uno de los colores de la paleta, no la tinta ni el gris.
      const color = rgb(parseColor(getComputedStyle(punto).backgroundColor))
      const paleta = MUSCULOS.map((m) => rgb(token(`--m-${m[0]}`)))
      expect(paleta, theme).toContainEqual(color)
    }
  })
})
