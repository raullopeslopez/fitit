// Recetas (#530) en un navegador: que el botón cabe junto a la casilla, que la
// lista deja la barra de pestañas a mano, que la receta abierta lo tapa todo y
// que lo escrito se lee en claro y en oscuro.
import { afterEach } from 'vitest'
import { page } from '@vitest/browser/context'

import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { mountComida } from './screen.jsx'
import { clearForcedTheme, forceTheme, paintedRect, settle, textContrastReport } from './geometry.js'

afterEach(async () => {
  await page.viewport(430, 932)
  clearForcedTheme()
  localStorage.removeItem('fitit_recetas')
})

const ing = (id, short_name, grams, estimated = false) => ({ id, food_id: id, food_name: short_name, short_name, grams, estimated })
const receta = (id, name, kcal, ingredients, extra = {}) => ({
  id, name, servings: 2, kind: 'casa', slots: [], ingredients, pending: [],
  per_serving: { kcal, protein: 1, fat: 1, carbs: 1, fiber: 1 }, notes: null, source_url: null,
  last_used_at: `2026-08-${String(30 - id).padStart(2, '0')}T20:00:00Z`, ...extra,
})
const RECETAS = [
  receta(1, 'Pizza casera', 529, [ing(1, 'Masa de pizza fresca', 250), ing(2, 'Mozzarella', 100), ing(3, 'Tomate triturado', 80), ing(4, 'Aceite de oliva', 10, true)], {
    notes: '1. Calienta el horno a 250 °C con la bandeja dentro, media hora como poco.\n2. Estira la masa y reparte el tomate.\n3. Hornea 8 minutos y añade la mozzarella.\n4. Otros 4 minutos, y el aceite al sacarla.',
    source_url: 'https://www.youtube.com/watch?v=abcdefghijk',
    cooking: [{ how: 'Horno o air fryer', heat: '250 °C', time: '12 min' }, { how: 'Sartén', heat: 'fuego medio', time: '≈ 5 min' }],
  }),
  receta(2, 'Wok de ternera con brócoli, anacardos y salsa de soja', null, [ing(5, 'Ternera', 300)], { pending: [{ name: 'Yuzu kosho', grams: 10, estimated: true }] }),
  ...Array.from({ length: 12 }, (_, i) => receta(i + 3, `Receta número ${i + 3}`, 400 + i, [ing(20 + i, 'Arroz', 100)])),
]

const encima = (el) => {
  const r = paintedRect(el)
  const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2)
  return el === hit || el.contains(hit)
}
const foto = async (nombre) => {
  if (import.meta.env.VITE_FOTOS) await page.screenshot({ path: `${import.meta.env.VITE_FOTOS}/${nombre}.png` })
}

describe.each(['light', 'dark'])('Recetas, %s', (tema) => {
  it('se encuentra, se abre y se apunta sin que nada tape nada', async () => {
    forceTheme(tema)
    await mountComida({ routes: [[/\/dishes$/, RECETAS]] })
    const texto = document.querySelector('.comida-casilla-texto')
    expect(texto.scrollWidth).toBeLessThanOrEqual(texto.clientWidth)
    await foto(`${tema}-1-comida`)
    // En Comida salen sin conexión, junto a la casilla apagada (con ella, en Tú).
    const red = vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)
    window.dispatchEvent(new Event('offline'))
    const boton = await screen.findByRole('button', { name: 'Recetas' })
    await settle()
    expect(encima(boton)).toBe(true)
    await userEvent.click(boton)
    red.mockRestore()
    window.dispatchEvent(new Event('online'))
    const lista = await screen.findByRole('region', { name: 'Recetas' })
    await settle()
    for (const el of within(lista).getAllByRole('button').slice(0, 5)) expect(encima(el)).toBe(true)
    expect(encima(within(lista).getByRole('searchbox'))).toBe(true)
    expect(encima(document.querySelector('.bottom-nav .tab'))).toBe(true)
    // La última no se queda detrás del buscador.
    const rueda = lista.querySelector('.recetas-rueda')
    rueda.scrollTop = rueda.scrollHeight
    await settle()
    expect(encima(within(lista).getAllByRole('button').at(-1))).toBe(true)
    rueda.scrollTop = 0
    await settle()
    await foto(`${tema}-2-lista`)
    expect(textContrastReport(lista).filter((r) => r.ratio < r.floor)).toEqual([])

    await userEvent.click(within(lista).getByRole('button', { name: /^Wok/ }))
    await settle()
    await foto(`${tema}-3-sin-reconocer`)
    await userEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Recetas' }))
    await userEvent.click(within(lista).getByRole('button', { name: /^Pizza casera/ }))
    const abierta = await screen.findByRole('dialog', { name: 'Pizza casera' })
    await settle()
    const apuntar = within(abierta).getByRole('button', { name: /^Apuntar 1 ración en / })
    expect(encima(apuntar)).toBe(true)
    const nav = paintedRect(document.querySelector('.bottom-nav'))
    expect(abierta.contains(document.elementFromPoint(nav.left + 40, nav.top + 20))).toBe(true)
    expect(textContrastReport(abierta).filter((r) => r.ratio < r.floor)).toEqual([])
    await foto(`${tema}-4-receta`)

    // Cocinando: el paso tocado, en tinta; los demás, apagados y legibles. Nada cambia de sitio.
    const pasos = within(within(abierta).getByRole('list', { name: 'Pasos' })).getAllByRole('button')
    const altos = pasos.map((b) => paintedRect(b).height)
    for (const b of pasos) expect(paintedRect(b).height).toBeGreaterThanOrEqual(48)
    await userEvent.click(pasos[0])
    await userEvent.click(pasos[1])
    await settle()
    pasos[1].scrollIntoView({ block: 'center' })
    expect(pasos.map((b) => paintedRect(b).height)).toEqual(altos)
    expect(getComputedStyle(pasos[1]).color).not.toBe(getComputedStyle(pasos[0]).color)
    expect(textContrastReport(abierta).filter((r) => r.ratio < r.floor)).toEqual([])
    await foto(`${tema}-5-cocinando`)
  })
})

// Favoritos (#561). El botón va en la línea de las kcal: 44 de dedo sin que la
// línea crezca ni pise los pasos de las raciones.
describe.each(['light', 'dark'])('Favoritos, %s', (tema) => {
  const centro = (r) => (r.top + r.bottom) / 2

  it('en la receta, a la derecha de las kcal y sin sumar alto', async () => {
    forceTheme(tema)
    await mountComida({ routes: [[/\/dishes$/, RECETAS]] })
    await userEvent.click(document.querySelector('.comida-casilla-texto'))
    await userEvent.click(await screen.findByRole('button', { name: 'Recetas' }))
    await userEvent.click(await screen.findByRole('button', { name: /^Pizza casera/ }))
    const abierta = await screen.findByRole('dialog', { name: 'Pizza casera' })
    await settle()
    const boton = within(abierta).getByRole('button', { name: 'Favorito' })
    const linea = abierta.querySelector('.receta-linea')
    const caja = boton.getBoundingClientRect()
    const kcal = abierta.querySelector('.receta-kcal').getBoundingClientRect()
    const raciones = abierta.querySelector('.receta-raciones').getBoundingClientRect()
    expect(caja.height).toBeGreaterThanOrEqual(44)
    expect(centro(caja)).toBeCloseTo(centro(kcal), 0)
    expect(caja.right).toBeCloseTo(raciones.right, 0)
    expect(linea.offsetHeight).toBe(Math.round(kcal.height))
    for (const b of within(abierta).getAllByRole('button', { name: /^Una ración/ })) {
      expect(b.getBoundingClientRect().bottom).toBeLessThanOrEqual(caja.top)
    }
    // Todo el botón contesta al dedo, también sus bordes.
    for (const y of [caja.top + 1, centro(caja), caja.bottom - 1]) {
      expect(boton.contains(document.elementFromPoint(caja.left + caja.width / 2, y))).toBe(true)
    }
    await userEvent.click(boton)
    await settle()
    expect(boton).toHaveAttribute('aria-pressed', 'true')
    expect(textContrastReport(abierta).filter((r) => r.ratio < r.floor)).toEqual([])

    // Si no se guarda, el aviso cabe en la línea y nada se mueve de sitio.
    const debajo = () => abierta.querySelector('.receta-cocina').getBoundingClientRect().top
    const antes = debajo()
    window.fetch = () => Promise.reject(new TypeError('Failed to fetch'))
    await userEvent.click(boton)
    const aviso = await within(abierta).findByRole('alert')
    await settle()
    expect(debajo()).toBe(antes)
    expect(aviso.getBoundingClientRect().left).toBeGreaterThan(abierta.querySelector('.receta-kcal').getBoundingClientRect().right)
    expect(textContrastReport(abierta).filter((r) => r.ratio < r.floor)).toEqual([])
  })

  it('en la lista, la estrella no se separa del nombre por largo que sea', async () => {
    forceTheme(tema)
    await mountComida({ routes: [[/\/dishes$/, RECETAS.map((r) => ({ ...r, favorite: true }))]] })
    await userEvent.click(document.querySelector('.comida-casilla-texto'))
    await userEvent.click(await screen.findByRole('button', { name: 'Recetas' }))
    const lista = await screen.findByRole('region', { name: 'Recetas' })
    await settle()
    const wok = within(lista).getByRole('button', { name: /^Wok/ }).querySelector('.recetas-nombre')
    // En todos los anchos en que el nombre parte por un sitio distinto.
    for (let ancho = 300; ancho > 120; ancho -= 3) {
      wok.style.width = `${ancho}px`
      const palabra = document.createRange()
      palabra.setStart(wok.querySelector('.con-estrella').firstChild, 0)
      palabra.setEnd(wok.querySelector('.con-estrella').firstChild, 4)
      const estrella = wok.querySelector('.estrella').getBoundingClientRect()
      expect(Math.abs(centro(estrella) - centro(palabra.getBoundingClientRect())), `a ${ancho}`).toBeLessThan(6)
    }
    expect(textContrastReport(lista).filter((r) => r.ratio < r.floor)).toEqual([])
  })
})

it('en un móvil estrecho y en otro día, la casilla se lee entera', async () => {
  await page.viewport(360, 780)
  await mountComida({ routes: [[/\/dishes$/, RECETAS]] })
  document.querySelector('.comida-titulo button').click()
  await vi.waitFor(() => expect(document.querySelector('.comida-dia')).not.toBeNull())
  await userEvent.click(document.querySelector('.comida-dia:not(.is-actual)'))
  await vi.waitFor(() => expect(document.querySelector('.comida-casilla-texto').textContent).toMatch(/ para /))
  await settle()
  const texto = document.querySelector('.comida-casilla-texto')
  // El día de nombre más largo, caiga cuando caiga la prueba.
  texto.textContent = 'Añadir algo más para el miércoles 24'
  expect(texto.scrollWidth).toBeLessThanOrEqual(texto.clientWidth)
  expect(texto.scrollHeight).toBeLessThanOrEqual(56)
  await foto('estrecho')
})
