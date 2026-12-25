// Las cabeceras de color y los bloques de la marca, medidos ya pintados
// (DESIGN.md → Marca): qué color lleva cada apartado y que todo se lee encima.
import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach } from 'vitest'

import { clearForcedTheme, contrastFloor, contrastRatio, forceTheme, parseColor, settle, textContrastReport } from './geometry.js'
import { mountApp, mountComida, mountEntreno } from './screen.jsx'

const [COBALTO, LIMON, TOMATE] = [[29, 58, 158], [243, 218, 78], [255, 127, 97]]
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
  it('Comida abre en cobalto, a sangre y desde arriba del todo', async () => {
    await mountComida()
    for (const tema of ['light', 'dark']) {
      await enTema(tema)
      const caja = uno('.cabecera-color').getBoundingClientRect()
      expect([caja.top, caja.left, caja.right], tema).toEqual([0, 0, window.innerWidth])
      expect(pinta(uno('.cabecera-color')), tema).toEqual(COBALTO)
      seLee(uno('.cabecera-color'), tema)
    }
    // La cabecera arriba del todo: la barra del navegador, del mismo color.
    expect(uno('.cabecera-color').contains(uno('.comida-semana'))).toBe(true)
  })

  it('Entreno abre en tomate, con «Apuntar entreno» en el color de tocar y legible', async () => {
    await mountApp()
    await userEvent.click(await screen.findByRole('button', { name: 'Entreno' }, { timeout: 5000 }))
    const boton = await screen.findByRole('button', { name: /Apuntar entreno|Seguir/ }, { timeout: 5000 })
    for (const tema of ['light', 'dark']) {
      await enTema(tema)
      expect(pinta(uno('.cabecera-color')), tema).toEqual(TOMATE)
      // Lo que se toca: cobalto de día; de noche, loza, como en toda la app.
      expect(pinta(boton), tema).toEqual(tema === 'light' ? COBALTO : [244, 246, 251])
      expect(contrastRatio(parseColor(getComputedStyle(boton).color), parseColor(getComputedStyle(boton).backgroundColor)), tema).toBeGreaterThanOrEqual(4.5)
      seLee(uno('.cabecera-color'), tema)
    }
  })

  it('en Resumen, cada puerta lleva el color de su apartado', async () => {
    await mountApp()
    await userEvent.click(await screen.findByRole('button', { name: 'Resumen' }, { timeout: 5000 }))
    await vi.waitFor(() => expect(uno('.puerta-icono-comida')).not.toBeNull(), { timeout: 5000 })
    for (const tema of ['light', 'dark']) {
      await enTema(tema)
      expect(pinta(uno('.puerta-icono-entreno')), tema).toEqual(TOMATE)
      expect(pinta(uno('.puerta-icono-comida')), tema).toEqual(LIMON)
      expect(pinta(uno('.puerta-icono-cuerpo')), tema).toEqual(COBALTO)
    }
  })

  it('entrenando, la cabecera va en tomate y se lee', async () => {
    await mountEntreno()
    for (const tema of ['light', 'dark']) {
      await enTema(tema)
      expect(pinta(uno('.ent-cabecera')), tema).toEqual(TOMATE)
      seLee(uno('.ent-titulo h1'), tema)
    }
  })
})
