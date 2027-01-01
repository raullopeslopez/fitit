// Lo ya apuntado en su tarjeta (#562), medido: que quepa, que nada se pise al
// abrir ni al cerrar, que la línea diga qué se deshace y que todo se lea y se toque.
import { page } from '@vitest/browser/context'
import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { backdropOf, clearForcedTheme, contrastRatio, forceTheme, overlap, parseColor, settle } from './geometry.js'
import { FOOD_DAY, mountComida } from './screen.jsx'

const hoy = FOOD_DAY.date
const toma = (id, food_name, grams, kcal, extra) => ({
  id, food_name, grams, kcal, food_id: 900 + id, log_date: hoy, logged_at: `${hoy}T12:20:00Z`, meal_slot: 'comida',
  protein: 1, fat: 1, carbs: 1, fiber: 1, entry_source: 'dish', ...extra,
})
const PLATO = { dish_id: 3, group_id: 'g1', group_name: 'contramuslo, patata y judía verde', group_servings: 1 }
const ENTRADAS = [
  toma(41, 'Contramuslo', 180, 324, PLATO),
  toma(42, 'Patata', 200, 160, PLATO),
  toma(43, 'Judía verde', 150, 45, PLATO),
  toma(44, 'Aceite de oliva virgen extra', 13.65, 111, { ...PLATO, measure: 'cda', measure_count: 1 }),
]
const SUELTO = toma(45, 'Yogur griego natural', 125, 120, { quantity_estimated: true })
const con = (entries) => {
  const todas = [...FOOD_DAY.entries.filter((e) => e.meal_slot !== 'comida'), ...entries]
  return { ...FOOD_DAY, entries: todas, by_slot: FOOD_DAY.by_slot.map((s) => (s.slot === 'comida' ? { ...s, totals: { ...s.totals, kcal: 640 } } : s)) }
}

const quietas = () => Promise.all(document.getAnimations().map((a) => a.finished.catch(() => {}))).then(settle)
const seccion = () => document.querySelector('.toma-grupo[data-comida="comida"]')
const tarjeta = () => seccion().querySelector('.ya-apuntada')
const cabecera = () => tarjeta().querySelector('.comida-abre')
const caja = (el) => el.getBoundingClientRect()
async function montar(entries = ENTRADAS) {
  // Antes de las 04:00 el día alimentario es el de ayer, y no el de los datos.
  vi.setSystemTime(new Date(`${hoy}T21:00:00`))
  await mountComida({ routes: [[/\/food-log\/\d+$/, {}], [/\/food-log\/(meals|move|restore)$/, []], [/\/food-log$/, con(entries)]] })
  await quietas()
}
async function abrir(entries) {
  await montar(entries)
  cabecera().click()
  await waitFor(() => expect(tarjeta().querySelector('.ingredientes')).not.toBeNull())
  await quietas()
  // `acercar` la sigue 600 ms.
  await new Promise((r) => setTimeout(r, 650))
}
// Ningún texto pintado encima de otro, ni cortado, dentro de `raiz`.
function sinPisarse(raiz, cuando) {
  const textos = [...raiz.querySelectorAll('*')].filter(
    (el) => !el.closest('.visually-hidden, .giro') && [...el.childNodes].some((n) => n.nodeType === 3 && n.data.trim()),
  )
  const cajas = textos.map((el) => {
    const r = document.createRange()
    r.selectNodeContents(el)
    return [el, [...r.getClientRects()].filter((c) => c.width > 1)]
  })
  for (const [i, [a, ra]] of cajas.entries())
    for (const [b, rb] of cajas.slice(i + 1)) {
      if (a.contains(b) || b.contains(a)) continue
      for (const x of ra) for (const y of rb) {
        const o = overlap(x, y)
        expect(o && o.height > 6 && o.width > 2, `${cuando}: «${a.textContent}» sobre «${b.textContent}»`).toBeFalsy()
      }
    }
}
afterEach(() => {
  vi.useRealTimers()
  clearForcedTheme()
})

it('abierta cabe entera sobre las pestañas, a 16 del borde, y cada control se toca', async () => {
  await abrir()
  const r = caja(tarjeta())
  expect(r.top).toBeGreaterThanOrEqual(0)
  expect(r.bottom).toBeLessThanOrEqual(caja(document.querySelector('nav.bottom-nav')).top)
  expect([r.left, 430 - r.right]).toEqual([16, 16])
  sinPisarse(tarjeta(), 'abierta')
  for (const b of tarjeta().querySelectorAll('button')) {
    const c = caja(b)
    expect(Math.min(c.width, c.height), b.textContent).toBeGreaterThanOrEqual(43.5)
    expect(b.contains(document.elementFromPoint(c.left + c.width / 2, c.top + c.height / 2)), b.textContent).toBe(true)
  }
})

it('ni al abrir ni al cerrar lo de dentro asoma ni pisa a la de debajo', async () => {
  await montar()
  const cerrada = tarjeta().offsetHeight
  const debajo = seccion().nextElementSibling
  for (const paso of ['abre', 'cierra']) {
    cabecera().click()
    await vi.waitFor(() => expect(document.getAnimations().some((a) => a.effect.target === tarjeta())).toBe(true))
    const mueven = document.getAnimations().filter((a) => a.effect.target.closest?.('.comidas'))
    for (const a of mueven) a.pause()
    for (let t = 0; t < 240; t += 40) {
      for (const a of mueven) a.currentTime = t
      expect(getComputedStyle(tarjeta()).overflowY, `${paso}, a los ${t} ms`).toBe('clip')
      if (debajo) expect(caja(tarjeta()).bottom, `${paso}, a los ${t} ms`).toBeLessThanOrEqual(caja(debajo).top + 1)
      sinPisarse(tarjeta(), `${paso}, a los ${t} ms`)
    }
    for (const a of mueven) a.finish()
    await quietas()
  }
  await waitFor(() => expect(tarjeta().querySelector('.ingredientes')).toBeNull())
  expect(tarjeta().offsetHeight).toBe(cerrada)
})

it('la rueda de un ingrediente y la del plato caben en su línea', async () => {
  await abrir()
  for (const nombre of ['Cantidad de patata: 200 g', '1 plato: cambiar cuánto']) {
    await userEvent.click(screen.getByRole('button', { name: nombre }))
    await quietas()
    const rueda = caja(screen.getByRole('spinbutton'))
    expect(rueda.right).toBeLessThanOrEqual(caja(tarjeta()).right - 8)
    for (const el of tarjeta().querySelectorAll('.comida-que, .ingrediente-nombre')) expect(overlap(caja(el), rueda), el.textContent).toBeNull()
  }
})

it('guardado, la línea dice qué se deshace sin tocar «Deshacer», y mide lo mismo', async () => {
  await montar()
  const cerrada = tarjeta().offsetHeight
  cabecera().click()
  await userEvent.click(await screen.findByRole('button', { name: 'Cantidad de patata: 200 g' }))
  await quietas()
  screen.getByRole('spinbutton').querySelector('.giro-tira').scrollTop -= 34 * 12
  await waitFor(() => expect(screen.getByRole('spinbutton')).toHaveAttribute('aria-valuetext', '80 g'))
  cabecera().click()
  const boton = await screen.findByRole('button', { name: 'Deshacer' })
  await quietas()
  const dice = tarjeta().querySelector('.comida-que')
  expect(dice.textContent).toBe('Patata: 200 → 80 g')
  expect(getComputedStyle(dice).fontWeight).toBe('600')
  expect(tarjeta().offsetHeight).toBe(cerrada)
  sinPisarse(tarjeta(), 'guardado')
  expect(caja(boton).height).toBeGreaterThanOrEqual(44)
  expect(document.querySelector('.aviso-deshacer')).toBeNull()
})

it('en 360 px, con un plato y algo suelto, «Mover» abierto cabe y no se pisa nada', async () => {
  await page.viewport(360, 740)
  try {
    await abrir([...ENTRADAS, SUELTO])
    await userEvent.click(screen.getByRole('button', { name: 'Cambiar patata' }))
    await userEvent.click(screen.getAllByRole('button', { name: 'Mover' }).at(-1))
    await quietas()
    sinPisarse(tarjeta(), 'mover')
    const r = caja(tarjeta())
    for (const b of screen.getByRole('group', { name: 'Mover a' }).children) {
      expect(b.scrollWidth, b.textContent).toBeLessThanOrEqual(b.clientWidth)
      expect(caja(b).right).toBeLessThanOrEqual(r.right)
    }
  } finally {
    await page.viewport(430, 932)
  }
})

for (const tema of ['light', 'dark'])
  it(`todo se lee, ${tema === 'light' ? 'de día' : 'de noche'}`, async () => {
    forceTheme(tema)
    await abrir([...ENTRADAS, SUELTO])
    const legible = () => {
      for (const el of tarjeta().querySelectorAll('.comida-que, .comida-sub, .ingrediente-nombre, .ingrediente-cuanto, .apuntado-plato-nombre, .ingredientes-mas button, .mover-a button'))
        expect(contrastRatio(parseColor(getComputedStyle(el).color), backdropOf(el)), el.textContent).toBeGreaterThanOrEqual(4.5)
    }
    legible()
    await userEvent.click(screen.getByRole('button', { name: 'Mover' }))
    await quietas()
    legible()
  })
