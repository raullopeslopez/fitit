// Las secciones de Progreso, medidas donde se pintan. Desde E4.6 no son una
// pantalla con índice: cada una es un detalle con su vuelta —«Ejercicio» y «Por
// músculo» desde Entreno, «Cuerpo» desde Resumen (DESIGN.md → «El sistema»)—.
// Se mide que nada se salga por el lado, que el peso siga siendo banda, que las
// secciones de abajo entren al asomar y que los músculos de Evolución se pinten
// como el lienzo los dibuja: contorno de su color sin elegir, relleno pastel con
// tinta negra elegido, en los dos temas.
import { afterEach, onTestFinished } from 'vitest'

import { page } from '@vitest/browser/context'

import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { instalarEntradaSecciones } from '../movimientoSecciones.js'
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
const bg = (el) => parseColor(getComputedStyle(el).backgroundColor)
const ink = (el) => parseColor(getComputedStyle(el).color)
// Los cambios de tema de un botón tardan 150 ms en pintarse.
const tema = async (theme) => {
  forceTheme(theme)
  await settle()
  await new Promise((r) => setTimeout(r, 250))
}

// Entreno → «Ejercicios»: el detalle «Ejercicio» con el
// buscador y los músculos de Evolución.
async function mountEjercicio(user) {
  await mountApp()
  await user.click(await screen.findByRole('button', { name: /^Entreno$/ }, { timeout: 5000 }))
  await user.click(await screen.findByRole('button', { name: 'Ejercicios' }, { timeout: 5000 }))
  await vi.waitFor(() => expect(document.getElementById('prog-ejercicio')).not.toBeNull(), { timeout: 5000 })
  await settle()
}

// Resumen → Cuerpo, con el peso pintado.
async function mountCuerpo(user) {
  await mountApp()
  await user.click(await screen.findByRole('button', { name: /^Resumen$/ }, { timeout: 5000 }))
  await user.click(await screen.findByRole('button', { name: /98,9 kg/ }, { timeout: 5000 }))
  await vi.waitFor(() => expect(document.querySelector('.weight-card')).not.toBeNull(), { timeout: 5000 })
  await settle()
}

describe('las secciones de Progreso', () => {
  // Lo que empieza fuera de la pantalla espera escondido y entra al asomar. Se
  // mide en Tú, alargada aquí: desde #537 cabe casi entera en un móvil.
  it('una sección de abajo entra al asomar', async () => {
    const user = userEvent.setup()
    // main.jsx lo instala para toda la app; aquí, para este caso.
    const quitar = instalarEntradaSecciones()
    const alargada = document.createElement('style')
    alargada.textContent = '.tu-cifra { margin-bottom: 600px !important }'
    document.head.append(alargada)
    onTestFinished(() => {
      quitar()
      alargada.remove()
    })
    window.scrollTo(0, 0)
    await mountApp()
    await user.click(await screen.findByRole('button', { name: /^Tú$/ }, { timeout: 5000 }))
    await vi.waitFor(() => expect(document.querySelectorAll('[data-seccion]').length).toBeGreaterThan(1), {
      timeout: 5000,
    })
    await settle()
    const secciones = [...document.querySelectorAll('[data-seccion]')]
    const abajo = secciones[secciones.length - 1]
    expect(abajo.getBoundingClientRect().top).toBeGreaterThan(window.innerHeight)
    await vi.waitFor(() => expect(abajo.dataset.entrada).toBe('espera'))
    expect(getComputedStyle(abajo).opacity).toBe('0')
    abajo.scrollIntoView({ block: 'center' })
    await vi.waitFor(() => expect(abajo.dataset.entrada).toBe('entra'))
    await new Promise((r) => setTimeout(r, 450))
    expect(getComputedStyle(abajo).opacity).toBe('1')
  })

  it('«Ejercicio» es titular de pantalla en Host Grotesk', async () => {
    await mountEjercicio(userEvent.setup())
    const titulo = document.querySelector('.prog-title')
    expect(titulo.textContent).toBe('Ejercicio')
    const familia = getComputedStyle(titulo).fontFamily
    expect(familia).toContain('Host Grotesk')
  })

  it('ningún detalle se sale por el lado', async () => {
    const user = userEvent.setup()
    await mountEjercicio(user)
    expect(document.documentElement.scrollWidth, 'Ejercicio').toBeLessThanOrEqual(window.innerWidth)
    await user.click(screen.getByRole('button', { name: 'Volver a Entreno' }))
    await user.click(await screen.findByRole('button', { name: /^Por músculo/ }, { timeout: 5000 }))
    await settle()
    expect(document.documentElement.scrollWidth, 'Por músculo').toBeLessThanOrEqual(window.innerWidth)
  })

  it('en Cuerpo, el peso es una banda a sangre: de canto a canto y sin esquinas', async () => {
    await mountCuerpo(userEvent.setup())
    const banda = document.querySelector('.weight-card')
    const r = banda.getBoundingClientRect()
    expect(r.left).toBe(0)
    expect(r.right).toBe(window.innerWidth)
    expect(getComputedStyle(banda).borderTopLeftRadius).toBe('0px')
    expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(window.innerWidth)
  })

  it('un músculo es contorno de su color, y elegido, pastel con tinta', async () => {
    const user = userEvent.setup()
    await mountEjercicio(user)
    const hombro = await screen.findByRole('button', { name: 'Hombro' }, { timeout: 5000 })
    for (const theme of ['light', 'dark']) {
      await tema(theme)
      const estilo = getComputedStyle(hombro)
      expect(bg(hombro)[3], theme).toBe(0)
      expect(parseFloat(estilo.borderTopWidth), theme).toBeGreaterThanOrEqual(1)
      expect(rgb(parseColor(estilo.borderTopColor)), theme).toEqual(rgb(token('--m-hombro')))
    }
    await user.click(hombro)
    for (const theme of ['light', 'dark']) {
      await tema(theme)
      // El pastel del lienzo en los dos temas: es relleno, y encima va la tinta.
      expect(rgb(bg(hombro)), theme).toEqual([255, 212, 92])
      expect(rgb(ink(hombro)), theme).toEqual([16, 26, 63])
    }
  })
})
