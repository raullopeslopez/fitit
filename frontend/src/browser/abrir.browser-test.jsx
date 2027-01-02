// Abrir lo que toca (#559), medido: que quepa, que nada se pise al crecer, que la
// rueda marque la cifra de su banda y que todo se lea y se toque, de día y de noche.
import { page } from '@vitest/browser/context'
import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { foodDayIso } from '../food.js'
import { backdropOf, clearForcedTheme, contrastRatio, forceTheme, overlap, paintedRect, parseColor, settle } from './geometry.js'
import { FOOD_DAY, mountComida } from './screen.jsx'

const item = (food_id, short_name, grams, kcal_100g, extra) => ({ food_id, food_name: short_name, short_name, grams, kcal_100g, ...extra })
const PLAN = () => ({
  week_start: '2026-08-10',
  entries: [
    {
      id: 9, log_date: foodDayIso(), slot: 'cena', dish_id: 4, dish_name: 'Contramuslo, patata y judía verde', kcal: 640, status: null, grams: [180, 200, 150, 15],
      items: [
        item(1, 'Contramuslo', 180, 180),
        item(2, 'Patata', 200, 80),
        item(3, 'Judía verde', 150, 30),
        item(4, 'Aceite de oliva virgen extra', 15, 900, { measure: '1 cucharada', piece: { grams: 15, one: 'cucharada', many: 'cucharadas' } }),
      ],
    },
  ],
})
const MIOS = ['Plátano', 'Pechuga de pollo', 'Arroz cocido', 'Mandarina', 'Aguacate', 'Atún'].map((name, i) => ({ food_id: 50 + i, name, grams: 150, kcal: 195, times: 9 - i }))
const PLATOS = [{ id: 7, name: 'Wraps de carne', servings: 1, kind: 'casa', slots: ['cena'], pending: [], ingredients: [item(8, 'Carne', 150, 200), item(9, 'Tomate', 80, 20)] }]
const DIA = { ...FOOD_DAY, entries: FOOD_DAY.entries.filter((e) => ['desayuno', 'comida'].includes(e.meal_slot)) }

const quietas = () => Promise.all(document.getAnimations().map((a) => a.finished.catch(() => {}))).then(settle)
const tarjeta = () => document.querySelector('.por-apuntar')
const nav = () => document.querySelector('nav.bottom-nav').getBoundingClientRect()
async function montar(extra = []) {
  vi.setSystemTime(new Date(`${foodDayIso()}T21:00:00`))
  await mountComida({ routes: [...extra, [/\/food-log$/, DIA], [/\/plans\/[\d-]+$/, PLAN()], [/\/foods\/mine$/, MIOS], [/\/dishes$/, PLATOS]] })
  await waitFor(() => expect(tarjeta()).not.toBeNull())
  await quietas()
}
async function abrir(extra) {
  await montar(extra)
  tarjeta().querySelector('.comida-abre').click()
  await waitFor(() => expect(tarjeta().querySelector('.ingredientes')).not.toBeNull())
  await quietas()
  // `acercar` la sigue 600 ms.
  await new Promise((r) => setTimeout(r, 700))
}
const legible = (sel) => {
  for (const el of document.querySelectorAll(sel)) {
    const ratio = contrastRatio(parseColor(getComputedStyle(el).color), backdropOf(el))
    expect(ratio, `${el.className} ${el.textContent}`).toBeGreaterThanOrEqual(4.5)
  }
}
afterEach(() => {
  vi.useRealTimers()
  clearForcedTheme()
})

it('abierta cabe entera sobre las pestañas, con «Apuntar» al alcance', async () => {
  await abrir()
  const r = tarjeta().getBoundingClientRect()
  expect(r.top).toBeGreaterThanOrEqual(0)
  expect(r.bottom).toBeLessThanOrEqual(nav().top)
  expect([r.left, 430 - r.right]).toEqual([16, 16])
  const boton = within(tarjeta()).getByRole('button', { name: 'Apuntar' }).getBoundingClientRect()
  const encima = document.elementFromPoint(boton.left + boton.width / 2, boton.top + boton.height / 2)
  expect(encima.textContent).toBe('Apuntar')
})

it('mientras crece, lo de dentro no asoma por debajo de la tarjeta', async () => {
  await montar()
  const cerrada = tarjeta().offsetHeight
  tarjeta().querySelector('.comida-abre').click()
  await vi.waitFor(() => expect(tarjeta().querySelector('.ingredientes')).not.toBeNull())
  const crece = document.getAnimations().filter((a) => a.effect.target === tarjeta())
  expect(crece).toHaveLength(1)
  crece[0].pause()
  crece[0].currentTime = 0
  expect(tarjeta().getBoundingClientRect().height).toBeCloseTo(cerrada, 0)
  for (let t = 0; t < 320; t += 40) {
    crece[0].currentTime = t
    expect(getComputedStyle(tarjeta()).overflowY, `a los ${t} ms`).toBe('clip')
  }
  crece[0].finish()
})

it('al cerrarla se recoge con lo de dentro puesto, sin golpe', async () => {
  await montar()
  const cerrada = tarjeta().offsetHeight
  tarjeta().querySelector('.comida-abre').click()
  await waitFor(() => expect(tarjeta().querySelector('.ingredientes')).not.toBeNull())
  await quietas()
  tarjeta().querySelector('.comida-abre').click()
  const [recoge] = document.getAnimations().filter((a) => a.effect.target === tarjeta())
  recoge.pause()
  recoge.currentTime = 120
  expect(tarjeta().querySelector('.ingredientes')).not.toBeNull()
  expect(getComputedStyle(tarjeta()).overflowY).toBe('clip')
  recoge.finish()
  await waitFor(() => expect(tarjeta().querySelector('.ingredientes')).toBeNull())
  await quietas()
  expect(tarjeta().offsetHeight).toBe(cerrada)
  expect(getComputedStyle(tarjeta()).overflowY).toBe('visible')
})

it('la rueda marca la cifra que queda en su banda, y al girarla cambian los gramos', async () => {
  await abrir()
  await userEvent.click(screen.getByRole('button', { name: 'Cantidad de patata: 200 g' }))
  await quietas()
  const rueda = screen.getByRole('spinbutton')
  const centrada = () => {
    const banda = rueda.querySelector('.giro-elegida').getBoundingClientRect()
    const cifra = rueda.querySelector('.is-elegida').getBoundingClientRect()
    expect((cifra.top + cifra.bottom) / 2).toBeCloseTo((banda.top + banda.bottom) / 2, 0)
  }
  expect(rueda.querySelector('.is-elegida').textContent).toBe('200')
  centrada()
  rueda.querySelector('.giro-tira').scrollTop -= 34 * 12
  await waitFor(() => expect(rueda.querySelector('.is-elegida').textContent).toBe('80'))
  await settle()
  centrada()
  expect(rueda).toHaveAttribute('aria-valuetext', '80 g')
  await userEvent.click(rueda.querySelector('.is-elegida'))
  const campo = screen.getByRole('textbox', { name: 'Cantidad de patata, en g' })
  expect(campo).toHaveFocus()
  expect(getComputedStyle(campo).boxShadow).toBe('none')
  expect(campo.selectionEnd - campo.selectionStart).toBe(2)
})

const alto = (el) => el.getBoundingClientRect().height
// En el instante del cambio la tarjeta mide lo que medía: lo que crece o encoge lo
// hace desde ahí. Con las animaciones paradas en su primer cuadro, sin contar cuadros.
async function sinGolpe(que, hacer) {
  await quietas()
  const antes = alto(tarjeta())
  hacer()
  await Promise.resolve()
  const mueven = document.getAnimations().filter((a) => tarjeta().contains(a.effect.target))
  for (const a of mueven) {
    a.pause()
    a.currentTime = 0
  }
  expect(mueven.length, que).toBeGreaterThan(0)
  expect(Math.abs(alto(tarjeta()) - antes), que).toBeLessThanOrEqual(2)
  for (const a of mueven) a.play()
  await quietas()
}

it('la lista se abre debajo de su fila, dentro de la tarjeta, y todo cabe sobre las pestañas', async () => {
  await abrir()
  const otra = screen.getByRole('button', { name: 'Cambiar contramuslo' }).closest('li')
  await userEvent.click(screen.getByRole('button', { name: 'Cambiar patata' }))
  const panel = await screen.findByRole('group', { name: 'En vez de patata' })
  await quietas()
  await new Promise((r) => setTimeout(r, 700))
  expect(within(panel).getAllByRole('listitem')).toHaveLength(4)
  expect(tarjeta().contains(panel)).toBe(true)
  const r = tarjeta().getBoundingClientRect()
  expect(r.top).toBeGreaterThanOrEqual(0)
  expect(r.bottom).toBeLessThanOrEqual(nav().top)
  const filas = [...document.querySelectorAll('.ingredientes > li')].map((li) => li.getBoundingClientRect())
  filas.slice(1).forEach((f, i) => expect(f.top).toBeGreaterThanOrEqual(filas[i].bottom - 0.5))
  expect(otra.contains(document.elementFromPoint(40, filas[0].top + 20))).toBe(true)
  for (const b of panel.querySelectorAll('button, input')) expect(alto(b), b.textContent).toBeGreaterThanOrEqual(44)
  for (const tema of ['light', 'dark']) {
    forceTheme(tema)
    await new Promise((ok) => setTimeout(ok, 300))
    const pastilla = getComputedStyle(panel.querySelector('.elegir-busca')).backgroundColor
    expect([getComputedStyle(tarjeta().closest('.toma-grupo')).backgroundColor, 'rgba(0, 0, 0, 0)']).not.toContain(pastilla)
    legible('.elegir-quitar, .elegir-nombre, .elegir-detalle')
  }
})

// #561: la estrella va con la última palabra y no llega a la cantidad, parta donde parta.
it.each([
  ['Cambiar patata', 'En vez de patata'],
  ['Cambiar plato', 'Otra cena'],
])('«%s»: la estrella de un nombre largo no se queda sola ni pisa la cantidad', async (name, titulo) => {
  const largo = 'Yogur natural desnatado edulcorado con fresas de bosque y pepitas'
  await abrir([
    [/\/foods\/mine$/, [{ ...MIOS[0], name: largo, favorite: true }, ...MIOS.slice(1)]],
    [/\/dishes$/, [{ ...PLATOS[0], name: largo, favorite: true }]],
  ])
  await userEvent.click(screen.getByRole('button', { name }))
  const panel = await screen.findByRole('group', { name: titulo })
  await quietas()
  const fila = await within(panel).findByRole('button', { name: /^Yogur natural/ })
  const nombre = fila.querySelector('.elegir-nombre')
  const medio = (r) => (r.top + r.bottom) / 2
  for (let ancho = fila.offsetWidth; ancho > 220; ancho -= 3) {
    fila.style.width = `${ancho}px`
    const palabra = document.createRange()
    palabra.selectNodeContents(nombre.querySelector('.con-estrella').firstChild)
    const estrella = nombre.querySelector('.estrella').getBoundingClientRect()
    expect(Math.abs(medio(estrella) - medio(palabra.getBoundingClientRect())), `a ${ancho}`).toBeLessThan(6)
    expect(estrella.right, `a ${ancho}`).toBeLessThanOrEqual(fila.querySelector('.elegir-detalle').getBoundingClientRect().left)
  }
})

it('abrir, elegir, quitar, añadir y cambiar de plato mueven la tarjeta sin golpes', async () => {
  await abrir()
  const boton = (name) => screen.getByRole('button', { name })
  const pasos = [
    ['abre patata', () => boton('Cambiar patata').click()],
    ['elige arroz', () => boton(/^Arroz cocido/).click()],
    ['abre judía', () => boton('Cambiar judía verde').click()],
    ['la quita', () => boton('Quitar').click()],
    ['abre añadir', () => boton('Añadir ingrediente').click()],
    ['añade', () => boton(/^Mandarina/).click()],
    ['abre platos', () => boton('Cambiar plato').click()],
    ['elige wraps', () => boton(/^Wraps/).click()],
  ]
  for (const [que, hacer] of pasos) await sinGolpe(que, hacer)
  expect(screen.getByRole('button', { name: 'Cambiar carne' })).toBeVisible()
  expect(getComputedStyle(tarjeta()).overflowY).toBe('visible')
})

it('buscando, el campo no se mueve', async () => {
  await abrir()
  await userEvent.click(screen.getByRole('button', { name: 'Cambiar patata' }))
  await quietas()
  const busca = screen.getByRole('searchbox')
  const antes = busca.offsetTop
  await userEvent.type(busca, 'man')
  expect(screen.getByRole('button', { name: /^Mandarina/ })).toBeVisible()
  expect(busca.offsetTop).toBe(antes)
})

it('de día y de noche se lee, y cada control es de dedo', async () => {
  await abrir()
  for (const tema of ['light', 'dark']) {
    forceTheme(tema)
    await new Promise((ok) => setTimeout(ok, 300))
    legible('.por-apuntar .comida-que, .por-apuntar .comida-sub, .ingrediente-nombre, .ingrediente-cuanto, .ingredientes-mas button, .por-apuntar-boton')
  }
  for (const b of tarjeta().querySelectorAll('button')) {
    const r = b.getBoundingClientRect()
    expect(Math.min(r.width, r.height), b.textContent).toBeGreaterThanOrEqual(43.5)
  }
})

it('en 360 px y con la letra al 130 %, con la rueda abierta, nada se sale ni se pisa', async () => {
  await page.viewport(360, 740)
  try {
    await abrir()
    await userEvent.click(screen.getByRole('button', { name: /^Cantidad de aceite/ }))
    const con = [...tarjeta().querySelectorAll('button, .giro-unidad, .comida-que, .comida-sub')]
    const letras = con.map((el) => parseFloat(getComputedStyle(el).fontSize))
    con.forEach((el, i) => el.style.setProperty('font-size', `${letras[i] * 1.3}px`, 'important'))
    await quietas()
    for (const el of con) expect(el.getBoundingClientRect().right, el.textContent).toBeLessThanOrEqual(360 - 16)
    for (const li of document.querySelectorAll('.ingredientes > li')) {
      const [nombre, cuanto] = li.firstElementChild.children
      expect(overlap(paintedRect(nombre) ?? new DOMRect(), paintedRect(cuanto) ?? new DOMRect()), li.textContent).toBeNull()
    }
    expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(360)
  } finally {
    await page.viewport(430, 932)
  }
})
