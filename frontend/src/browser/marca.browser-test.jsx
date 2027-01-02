// La marca, medida ya pintada (DESIGN.md → Marca): el naranja, sólo en la acción
// principal; el resto, en neutros, y todo se lee.
import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach } from 'vitest'

import { clearForcedTheme, contrastFloor, contrastRatio, forceTheme, parseColor, settle, textContrastReport } from './geometry.js'
import { mountApp, mountComida, mountEntreno } from './screen.jsx'

const NARANJA = { light: [255, 141, 40], dark: [255, 146, 48] }
const GRIS = { light: [238, 234, 229], dark: [70, 53, 42] }
const TINTA = [33, 29, 25]
const rgb = (c) => c.slice(0, 3).map(Math.round)
const pinta = (el, prop = 'backgroundColor') => rgb(parseColor(getComputedStyle(el)[prop]))
const uno = (q) => document.querySelector(q)
const enTema = async (tema) => {
  forceTheme(tema)
  await new Promise((r) => setTimeout(r, 250))
  await settle()
}
const seLee = (raiz, tema) => {
  const lineas = textContrastReport(raiz)
  expect(lineas.length).toBeGreaterThan(0)
  for (const { ratio, el, text } of lineas) expect(ratio, `${tema} · ${text}`).toBeGreaterThanOrEqual(contrastFloor(el))
}

afterEach(() => clearForcedTheme())

describe('la marca, pintada', () => {
  it('Comida abre sobre el fondo, y se lee', async () => {
    await mountComida()
    for (const tema of ['light', 'dark']) {
      await enTema(tema)
      seLee(uno('.comida-cabecera'), tema)
    }
  })

  it('Entreno abre sobre el fondo, y lo único naranja es «Apuntar entreno»', async () => {
    await mountApp()
    await userEvent.click(await screen.findByRole('button', { name: 'Entreno' }, { timeout: 5000 }))
    const boton = await screen.findByRole('button', { name: /Apuntar entreno|Seguir/ }, { timeout: 5000 })
    for (const tema of ['light', 'dark']) {
      await enTema(tema)
      expect(parseColor(getComputedStyle(uno('.entreno-cab')).backgroundColor)[3] ?? 1, tema).toBe(0)
      expect(pinta(boton), tema).toEqual(NARANJA[tema])
      expect(pinta(boton, 'color'), tema).toEqual(TINTA)
      expect(contrastRatio(parseColor(getComputedStyle(boton).color), parseColor(getComputedStyle(boton).backgroundColor)), tema).toBeGreaterThanOrEqual(4.5)
      const naranjas = [...document.querySelectorAll('body *')].filter((el) => el.getClientRects().length && String(pinta(el)) === String(NARANJA[tema]))
      expect(naranjas, tema).toEqual([boton])
      seLee(uno('.entreno-cab'), tema)
    }
  })

  it('entrenando, la cabecera va en gris y se lee', async () => {
    await mountEntreno()
    for (const tema of ['light', 'dark']) {
      await enTema(tema)
      expect(pinta(uno('.ent-cabecera')), tema).toEqual(GRIS[tema])
      seLee(uno('.ent-titulo h1'), tema)
    }
  })
})
