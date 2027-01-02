// Tú (#537) en un navegador: que quepa, que nada se parta ni se corte, que todo
// se lea en los dos temas y que la rueda gire con el dedo como una rueda.
import { afterEach } from 'vitest'
import { page } from '@vitest/browser/context'

import { fireEvent, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { mountTu } from './screen.jsx'
import { clearForcedTheme, forceTheme, lineRects, paintedRect, settle, textContrastReport } from './geometry.js'

afterEach(async () => {
  document.documentElement.style.fontSize = ''
  clearForcedTheme()
  await page.viewport(430, 932)
})

const foto = async (nombre) => {
  if (import.meta.env.VITE_FOTOS) await page.screenshot({ path: `${import.meta.env.VITE_FOTOS}/${nombre}.png` })
}
const quieto = async () => {
  await Promise.all(document.getAnimations().map((a) => a.finished.catch(() => {})))
  await settle()
}
const sinFallosDeContraste = (raiz) => expect(textContrastReport(raiz).filter((r) => r.ratio < r.floor)).toEqual([])

function nadaSeCorta(raiz) {
  expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(document.documentElement.clientWidth)
  for (const el of raiz.querySelectorAll('.tu-num, .tu-fila-valor, .tu-opcion, .fase-linea')) {
    expect(lineRects(el).length, el.textContent).toBe(1)
  }
}

async function abrir(fila) {
  await userEvent.click(screen.getByRole('button', { name: new RegExp(`^${fila}`) }))
  await quieto()
  return screen.getByRole('slider')
}

describe.each(['light', 'dark'])('Tú, %s', (tema) => {
  it('el objetivo y tus datos se ven sin bajar, y todo se lee', async () => {
    await page.viewport(390, 844)
    forceTheme(tema)
    await mountTu()
    await quieto()
    const raiz = document.querySelector('.tu')
    await foto(`${tema}-1-tu`)
    const barra = paintedRect(document.querySelector('.barra-nueva'))
    expect(paintedRect(raiz.querySelector('.tu-grupo')).bottom).toBeLessThanOrEqual(barra.top)
    nadaSeCorta(raiz)
    sinFallosDeContraste(raiz)
    // Cada opción, tocable.
    for (const b of raiz.querySelectorAll('button')) {
      expect(b.getBoundingClientRect().height, b.textContent).toBeGreaterThanOrEqual(44)
    }
    window.scrollTo(0, 9999)
    await quieto()
    await foto(`${tema}-2-abajo`)
    expect(paintedRect(screen.getByRole('button', { name: 'Salir' })).bottom).toBeLessThanOrEqual(barra.top)
  })

  it('el menú de fase cae debajo de su línea y se lee', async () => {
    await page.viewport(390, 844)
    forceTheme(tema)
    await mountTu()
    await userEvent.click(screen.getByRole('button', { name: /^Bajar/ }))
    await quieto()
    const menu = screen.getByRole('menu')
    await foto(`${tema}-3-fase`)
    expect(menu.getBoundingClientRect().top).toBeGreaterThanOrEqual(document.querySelector('.fase-linea').getBoundingClientRect().bottom - 1)
    for (const op of menu.querySelectorAll('button')) {
      const r = op.getBoundingClientRect()
      expect(op.contains(document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2)), op.textContent).toBe(true)
    }
    sinFallosDeContraste(menu)
  })

  it('sin conexión se ve lo mismo, y lo que necesita red no se toca', async () => {
    await page.viewport(390, 844)
    forceTheme(tema)
    await mountTu()
    window.fetch = () => Promise.reject(new TypeError('Failed to fetch'))
    window.dispatchEvent(new Event('offline'))
    await screen.findByText('Sin conexión')
    await quieto()
    await foto(`${tema}-5-sin-red`)
    const raiz = document.querySelector('.tu')
    expect(document.querySelector('.tu-num').textContent).toBe('2230')
    nadaSeCorta(raiz)
    sinFallosDeContraste(raiz)
  })

  // #561: las recetas, para consultarlas. Sin «+» ni pie, y con la barra a mano.
  it('Recetas se abre entera, y la receta acaba donde acaba', async () => {
    forceTheme(tema)
    const receta = (id, name, extra) => ({
      id, name, servings: 1, kind: 'casa', slots: null, pending: [], per_serving: { kcal: 529 }, notes: '1. Cuece.\n2. Sirve.', source_url: null,
      ingredients: Array.from({ length: 14 }, (_, i) => ({ id: i, food_id: i, food_name: `Ingrediente ${i}`, grams: 100 })), ...extra,
    })
    await mountTu({ routes: [[/\/dishes$/, [receta(1, 'Lentejas'), receta(2, 'Pizza casera', { favorite: true }), receta(3, 'Ramen Shifu', { kind: 'fuera' })]]] })
    const fila = screen.getByRole('button', { name: /^Recetas/ })
    expect(fila.querySelector('.tu-fila-valor').textContent).toBe('2')
    await userEvent.click(fila)
    await quieto()
    const lista = screen.getByRole('region', { name: 'Recetas' })
    const abre = lista.querySelector('.recetas-abre')
    expect(paintedRect(abre).right).toBe(paintedRect(lista.querySelector('.recetas-lista')).right)
    // El buscador es la misma píldora que en Comida.
    const pildora = getComputedStyle(lista.querySelector('.comida-casilla-dentro')).backgroundColor
    expect(pildora).toBe(tema === 'light' ? 'rgb(237, 240, 249)' : 'rgb(32, 43, 92)')
    const pestana = document.querySelector('.bottom-nav .tab')
    const t = pestana.getBoundingClientRect()
    expect(pestana.contains(document.elementFromPoint(t.left + t.width / 2, t.top + t.height / 2))).toBe(true)
    sinFallosDeContraste(lista)
    await userEvent.click(abre)
    await quieto()
    const abierta = screen.getByRole('dialog', { name: 'Pizza casera' })
    const rueda = abierta.querySelector('.recetas-rueda')
    rueda.scrollTop = rueda.scrollHeight
    await quieto()
    expect(window.innerHeight - abierta.querySelector('.receta-pasos').getBoundingClientRect().bottom).toBeCloseTo(24, 0)
    sinFallosDeContraste(abierta)
  })

  it('el año, en su hoja', async () => {
    await page.viewport(390, 844)
    forceTheme(tema)
    await mountTu()
    await userEvent.click(screen.getByRole('button', { name: /^Año/ }))
    await quieto()
    await foto(`${tema}-7-anio`)
    sinFallosDeContraste(document.querySelector('.sheet'))
  })

  it.each([
    ['Objetivo diario', 'objetivo'],
    ['Altura', 'altura'],
    ['Meta de pasos', 'pasos'],
  ])('la rueda de %s: de borde a borde, sin que nada se pise', async (fila, nombre) => {
    await page.viewport(390, 844)
    forceTheme(tema)
    await mountTu()
    const rueda = await abrir(fila)
    await foto(`${tema}-4-${nombre}`)
    const r = rueda.getBoundingClientRect()
    expect([r.left, r.right]).toEqual([0, 390])
    // La aguja, en el centro; el botón, dentro de la pantalla y cerca del borde.
    const aguja = document.querySelector('.rueda-aguja').getBoundingClientRect()
    expect(aguja.left + aguja.width / 2).toBeCloseTo(195, 0)
    const boton = document.querySelector('.rueda-boton').getBoundingClientRect()
    expect(844 - boton.bottom).toBeCloseTo(24, 0)
    // La cifra no toca ningún número del arco.
    const num = document.createRange()
    num.selectNodeContents(document.querySelector('.rueda-num'))
    const n = num.getBoundingClientRect()
    for (const m of document.querySelectorAll('.rueda-marca')) {
      const c = m.getBoundingClientRect()
      const pisa = c.left < n.right && c.right > n.left && c.top < n.bottom - 8 && c.bottom > n.top + 8
      expect(pisa, m.textContent).toBe(false)
    }
    sinFallosDeContraste(document.querySelector('.hoja-rueda'))
  })
})

describe('Girar la rueda', () => {
  // El punto de la raya `d` pasos a la derecha de la aguja.
  const enRaya = (rueda, d) => {
    const r = rueda.getBoundingClientRect()
    const a = (d * 2.25 * Math.PI) / 180
    return { clientX: r.left + r.width / 2 + 211 * Math.sin(a), clientY: r.top + 275 - 211 * Math.cos(a), pointerId: 1 }
  }

  it('la raya va con el dedo, vibra en cada una y soltar la deja', async () => {
    const vibra = vi.spyOn(navigator, 'vibrate').mockReturnValue(true)
    await mountTu()
    const rueda = await abrir('Altura')
    fireEvent.pointerDown(rueda, enRaya(rueda, 0))
    for (const d of [-1, -2, -3, -4, -5]) fireEvent.pointerMove(rueda, enRaya(rueda, d))
    expect(rueda).toHaveAttribute('aria-valuenow', '195')
    expect(vibra).toHaveBeenCalledTimes(5)
    fireEvent.pointerMove(rueda, enRaya(rueda, 8))
    expect(rueda).toHaveAttribute('aria-valuenow', '182')
    fireEvent.pointerUp(rueda, enRaya(rueda, 8))
    fireEvent.pointerMove(rueda, enRaya(rueda, 0))
    expect(rueda).toHaveAttribute('aria-valuenow', '182')
    expect(screen.getByRole('button', { name: 'Poner 182 cm' })).toBeInTheDocument()
    vibra.mockRestore()
  })

  it('en pantallas estrechas y con la letra agrandada, sigue entera', async () => {
    await page.viewport(320, 640)
    document.documentElement.style.fontSize = '24px'
    await mountTu()
    await quieto()
    await foto('estrecha-tu')
    expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(320)
    await abrir('Meta de pasos')
    await foto('estrecha-pasos')
    const boton = screen.getByRole('button', { name: 'Poner 10.000 pasos' }).getBoundingClientRect()
    expect(boton.bottom).toBeLessThanOrEqual(640)
    expect(boton.left).toBeGreaterThanOrEqual(0)
  })
})
