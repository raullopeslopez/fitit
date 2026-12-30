// Resumen (#532) en un navegador: que cómo voy se vea entero sin bajar, que nada
// se parta ni se corte con la letra agrandada y que todo se lea en los dos temas.
import { afterEach } from 'vitest'
import { page } from '@vitest/browser/context'

import { fireEvent, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { diaLargo } from '../fases.js'
import { FASE, mountApp, SUMMARY } from './screen.jsx'
import { clearForcedTheme, forceTheme, lineRects, paintedRect, settle, textContrastReport } from './geometry.js'

afterEach(async () => {
  document.documentElement.style.fontSize = ''
  clearForcedTheme()
  await page.viewport(430, 932)
})

const foto = async (nombre) => {
  if (import.meta.env.VITE_FOTOS) await page.screenshot({ path: `${import.meta.env.VITE_FOTOS}/${nombre}.png` })
}

async function abrir(resumen = SUMMARY) {
  await mountApp({ routes: [[/\/summary$/, resumen]] })
  await userEvent.click(await screen.findByRole('button', { name: 'Resumen' }, { timeout: 5000 }))
  await screen.findByRole('list', { name: /^(Últimas|Desde)/ }, { timeout: 5000 })
  await settle()
  return document.querySelector('.res')
}

function nadaSeCorta(raiz) {
  expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(document.documentElement.clientWidth)
  for (const el of raiz.querySelectorAll('.puerta-cifra, .puerta-nombre, .res-valor .puerta-detalle, .res-cifra')) {
    expect(lineRects(el).length, el.textContent).toBe(1)
  }
  // La cifra, contra qué y de dónde sale: una debajo de otra.
  const [cifra, linea, pie] = ['.res-cifra', '.res-linea', '.res-pie'].map((c) => paintedRect(raiz.querySelector(c)))
  expect(linea.top).toBeGreaterThanOrEqual(cifra.bottom - 1)
  expect(pie.top).toBeGreaterThanOrEqual(linea.bottom - 1)
  // Lo escrito en el dibujo, dentro de él.
  const caja = paintedRect(raiz.querySelector('.res-peso'))
  for (const t of raiz.querySelectorAll('.curva text')) {
    const r = t.getBoundingClientRect()
    expect(r.left, t.textContent).toBeGreaterThanOrEqual(caja.left - 1)
    expect(r.right, t.textContent).toBeLessThanOrEqual(caja.right + 1)
  }
}

describe.each(['light', 'dark'])('Resumen, %s', (tema) => {
  it('entero sin bajar en 390 × 844, y todo se lee', async () => {
    await page.viewport(390, 844)
    forceTheme(tema)
    const raiz = await abrir()
    await foto(`${tema}-1-resumen`)
    const barra = paintedRect(document.querySelector('.barra-nueva'))
    expect(paintedRect(raiz.querySelector('.res-semanas')).bottom).toBeLessThanOrEqual(barra.top)
    nadaSeCorta(raiz)
    expect(textContrastReport(raiz).filter((r) => r.ratio < r.floor)).toEqual([])
  })

  it('el primer día de una fase', async () => {
    await page.viewport(390, 844)
    forceTheme(tema)
    const hoy = SUMMARY.weight.last.measured_on
    const raiz = await abrir({
      phase: { ...FASE, kind: 'gain', started_on: new Date().toLocaleDateString('sv'), days: 1 },
      weight: { ...SUMMARY.weight, change_kg: null, since: hoy, weigh_ins: [SUMMARY.weight.last] },
      period: { ...SUMMARY.period, days: 0, kcal_per_day: null, full_days: 0, sessions: null, previous_sessions: null, steps_per_day: null, previous_steps_per_day: null, weeks: [] },
      previous: [{ ...FASE, ended_on: hoy }],
    })
    await foto(`${tema}-2-primer-dia`)
    nadaSeCorta(raiz)
  })
})

it('en 360 px y con la letra al 130 % nada se corta', async () => {
  await page.viewport(360, 780)
  const raiz = await abrir()
  await foto('light-3-360')
  nadaSeCorta(raiz)
  // Lo que hace Android con «tamaño de letra»: agranda cada texto.
  for (const el of raiz.querySelectorAll('h1, h2, p, span')) {
    if ([...el.childNodes].some((n) => n.nodeType === 3 && n.data.trim())) el.dataset.antes = getComputedStyle(el).fontSize
  }
  for (const el of raiz.querySelectorAll('[data-antes]')) el.style.fontSize = `${parseFloat(el.dataset.antes) * 1.3}px`
  await settle()
  await foto('light-4-130')
  nadaSeCorta(raiz)
})

// El dedo por la curva: la cifra de arriba es la de ese día.
describe('el dedo por la curva del peso', () => {
  const lee = (raiz) => ['.res-cifra', '.res-linea', '.res-pie'].map((c) => raiz.querySelector(c).textContent)
  const en = (raiz, i) => {
    const r = raiz.querySelectorAll('.curva-pesada')[i].getBoundingClientRect()
    return { clientX: r.left + r.width / 2, clientY: r.top, pointerId: 1, button: 0 }
  }

  it.each(['light', 'dark'])('dice la media de ese día sin mover nada, y al soltar vuelve (%s)', async (tema) => {
    await page.viewport(390, 844)
    forceTheme(tema)
    const raiz = await abrir()
    const curva = raiz.querySelector('.curva')
    const antes = lee(raiz)
    const sitio = paintedRect(curva).top
    const dia = SUMMARY.weight.weigh_ins
    fireEvent.pointerDown(curva, en(raiz, 6))
    expect(lee(raiz)).toEqual(antes)
    fireEvent.pointerMove(curva, en(raiz, 3))
    expect(lee(raiz)[0]).toBe('100,3 kg')
    expect(lee(raiz)[1]).toBe(`Tu media el ${diaLargo(dia[3].measured_on)}`)
    expect(lee(raiz)[2]).toBe('Ese día pesaste 99,8')
    expect(paintedRect(curva).top).toBe(sitio)
    await foto(`${tema}-4-dedo`)
    // Sin media aquel día, no se inventa.
    fireEvent.pointerMove(curva, en(raiz, 4))
    expect(lee(raiz)).toEqual(['— kg', `Sin media el ${diaLargo(dia[4].measured_on)}`, 'Ese día pesaste 99,9'])
    expect(paintedRect(curva).top).toBe(sitio)
    fireEvent.pointerUp(curva, en(raiz, 4))
    expect(lee(raiz)).toEqual(antes)
    // El click que cierra el arrastre no abre Cuerpo…
    fireEvent.click(curva)
    expect(document.querySelector('.res')).not.toBeNull()
    // …y un toque de verdad, sí.
    await new Promise((r) => setTimeout(r, 350))
    fireEvent.pointerDown(curva, en(raiz, 3))
    fireEvent.pointerUp(curva, en(raiz, 3))
    fireEvent.click(curva)
    await vi.waitFor(() => expect(document.querySelector('.res')).toBeNull())
  })

  it('bajar la pantalla con el dedo en la curva no la lee', async () => {
    const raiz = await abrir()
    const curva = raiz.querySelector('.curva')
    const antes = lee(raiz)
    const p = en(raiz, 3)
    fireEvent.pointerDown(curva, p)
    fireEvent.pointerMove(curva, { ...p, clientY: p.clientY - 40, clientX: p.clientX + 10 })
    expect(lee(raiz)).toEqual(antes)
  })
})
