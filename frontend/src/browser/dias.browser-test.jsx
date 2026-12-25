// Entreno, medida donde se pinta (DESIGN.md → «Entreno», #526): lo que cabe sin
// deslizar, que lo fijo de abajo no tape nada, y que se lea de día y de noche.
import { afterEach } from 'vitest'
import { page } from '@vitest/browser/context'

import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { mountApp } from './screen.jsx'
import { clearForcedTheme, backdropOf, contrastRatio, forceTheme, parseColor, settle } from './geometry.js'

afterEach(async () => {
  clearForcedTheme()
  document.documentElement.style.fontSize = ''
  localStorage.removeItem('fitit_entrenos')
  await page.viewport(430, 932)
})

const HOY = new Date()
const hace = (n) => {
  const d = new Date(HOY.getFullYear(), HOY.getMonth(), HOY.getDate() - n)
  return [d.getFullYear(), d.getMonth() + 1, d.getDate()].map((x) => String(x).padStart(2, '0')).join('-')
}
const NOMBRES = ['Remo con barra a una mano', 'Jalón al pecho', 'Curl predicador', 'Dominadas lastradas']
const DIAS = Array.from({ length: 24 }, (_, i) => ({
  id: i + 1,
  date: hace(2 + i * 3),
  workouts: [
    {
      id: 100 + i,
      name: i % 3 ? null : 'Pull',
      blocks: [],
      sets: NOMBRES.flatMap((exercise_name, k) =>
        [0, 1, 2, 3].map((j) => ({
          id: 1000 * i + 10 * k + j + 1,
          exercise_name,
          muscle_group: k > 1 ? 'Bíceps' : 'Espalda',
          kind: 'strength',
          weight: 80 - i + k,
          reps: 10,
        })),
      ),
    },
  ],
}))

async function abre() {
  await mountApp({ routes: [[/\/days$/, DIAS]] })
  const user = userEvent.setup()
  await user.click(await screen.findByRole('button', { name: /^Entreno$/ }, { timeout: 5000 }))
  await vi.waitFor(() => expect(document.querySelector('.entreno-fila')).not.toBeNull(), { timeout: 5000 })
  await settle()
  return user
}
const caja = (el) => el.getBoundingClientRect()

describe('Entreno', () => {
  it('a 390×844 se ven cinco entrenos o más sin deslizar', async () => {
    await page.viewport(390, 844)
    await abre()
    const techo = caja(document.querySelector('.entreno-apuntar')).top
    const enteras = [...document.querySelectorAll('.entreno-fila')].filter((f) => caja(f).bottom <= techo)
    expect(enteras.length).toBeGreaterThanOrEqual(5)
  })

  it('lo de abajo queda sobre la barra y no tapa la última fila', async () => {
    await abre()
    const boton = document.querySelector('.entreno-apuntar')
    const micro = document.querySelector('.entreno-micro')
    expect(caja(boton).bottom).toBeLessThanOrEqual(caja(document.querySelector('.bottom-nav')).top)
    expect(caja(boton).height).toBeGreaterThanOrEqual(48)
    expect(caja(micro).width).toBeGreaterThanOrEqual(48)
    window.scrollTo(0, document.body.scrollHeight)
    await settle()
    const filas = [...document.querySelectorAll('.entreno-grupo button')]
    expect(caja(filas.at(-1)).bottom).toBeLessThanOrEqual(caja(boton).top)
  })

  it('todo lo que se toca mide 48 o más, y nada se sale por el lado', async () => {
    await abre()
    for (const b of document.querySelectorAll('.entreno button, .entreno-pie button')) {
      expect(caja(b).height, b.textContent).toBeGreaterThanOrEqual(48)
    }
    expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(window.innerWidth)
  })

  it('se lee de día y de noche', async () => {
    await abre()
    for (const tema of ['light', 'dark']) {
      forceTheme(tema)
      await settle()
      for (const sel of [
        '.entreno-titulo .entreno-enlace',
        '.entreno-cuanto > span:last-child',
        '.entreno-rotulo h2',
        '.entreno-rotulo .entreno-enlace',
        '.entreno-fecha',
        '.entreno-nombre',
        '.entreno-detalle',
        '.entreno-detalle b',
        '.entreno-cifra',
        '.entreno-mes small',
      ]) {
        const el = document.querySelector(sel)
        expect(contrastRatio(parseColor(getComputedStyle(el).color), backdropOf(el)), `${tema} ${sel}`).toBeGreaterThanOrEqual(4.5)
      }
    }
  })

  it('el menú de una fila cabe en la pantalla, también en la última', async () => {
    const user = await abre()
    window.scrollTo(0, document.body.scrollHeight)
    await settle()
    const fila = [...document.querySelectorAll('.entreno-fila')].at(-1)
    fila.dispatchEvent(new MouseEvent('contextmenu', { bubbles: true, cancelable: true }))
    const menu = await screen.findByRole('menu')
    await settle()
    expect(caja(menu).bottom).toBeLessThanOrEqual(window.innerHeight)
    expect(caja(menu).top).toBeGreaterThanOrEqual(0)
    await user.keyboard('{Escape}')
  })
})
