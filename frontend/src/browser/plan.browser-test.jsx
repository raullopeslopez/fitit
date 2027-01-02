// Semana y compra (Comida → «Semana y compra»), medida donde se pinta. Viene de
// Marcador y el rediseño no la tocó, salvo la letra (DESIGN.md → «El sistema»):
// sin tarjetas — la semana se elige en una píldora con la opción en tinta, y la
// tira y los días van sin caja. Todo eso es color y geometría: jsdom no lo ve.
import { page } from '@vitest/browser/context'
import { afterEach } from 'vitest'

import { mountPlan } from './screen.jsx'
import { foodDayIso } from '../food.js'
import { lunesDe } from '../Plan.jsx'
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
// Con VITE_FOTOS=<carpeta>, deja una foto de cada estado para mirarlo.
const foto = async (nombre) => {
  if (import.meta.env.VITE_FOTOS) await page.screenshot({ path: `${import.meta.env.VITE_FOTOS}/${nombre}.png` })
}

// Una semana con un plato hoy y la cena como el sitio donde se cae.
const conPlan = () => {
  const hoy = foodDayIso()
  return [
    [/\/plans\/\d{4}-\d{2}-\d{2}\/adherence$/, { weakest_slot: 'cena', days: 0, decided: 0, pending: 0 }],
    [
      /\/plans\/\d{4}-\d{2}-\d{2}$/,
      {
        id: 1,
        week_start: lunesDe(hoy),
        entries: [
          {
            id: 50,
            log_date: hoy,
            slot: 'cena',
            dish_id: 70,
            dish_name: 'Salmón al horno',
            items: [],
            kcal: 600,
            protein: 40,
            carbs: 30,
            fat: 25,
            carbs_shift: null,
            status: null,
            log_entry_id: null,
          },
        ],
      },
    ],
  ]
}

// El día entero, con los nombres largos de verdad.
const diaEntero = () => {
  const [adherencia, [url, plan]] = conPlan()
  const de = (id, slot, dish_name, kcal) => ({ ...plan.entries[0], id, slot, dish_name, kcal, items: [{ food_name: 'Pollo', grams: 150 }] })
  const entries = [
    de(51, 'desayuno', 'Batido de proteína de suero', 167),
    de(52, 'comida', 'Ensalada mixta + pollo a la plancha con arroz', 985),
    de(53, 'snack', 'Tostadas con huevo, jamón y skyr', 504),
    de(54, 'cena', 'Wrap de pollo', 914),
  ]
  const lunes = plan.week_start
  return [
    [/shopping/, { aisles: [{ name: 'Carne', items: [{ food_id: 1 }, { food_id: 2 }] }] }],
    adherencia,
    [new RegExp(`/plans/${lunes}$`), { ...plan, entries }],
    [url, null],
  ]
}

describe('Semana y compra', () => {
  it('«Plan semanal» va centrado en la línea de «‹ Comida»', async () => {
    await mountPlan({ routes: conPlan() })
    const titulo = document.querySelector('.plan-title')
    expect(getComputedStyle(titulo).fontFamily).toContain('Host Grotesk')
    const t = titulo.getBoundingClientRect()
    const v = document.querySelector('.rep-volver').getBoundingClientRect()
    expect(Math.abs((t.top + t.bottom) / 2 - (v.top + v.bottom) / 2)).toBeLessThan(4)
  })

  it('el selector es una píldora, y la semana elegida va en tinta', async () => {
    await mountPlan({ routes: conPlan() })
    for (const theme of ['light', 'dark']) {
      forceTheme(theme)
      await settle()
      await new Promise((r) => setTimeout(r, 250))
      const seg = document.querySelector('.seg')
      expect(rgb(bg(seg)), theme).toEqual(rgb(token('--surface')))
      const marca = parseColor(getComputedStyle(seg, '::before').backgroundColor)
      expect(rgb(marca), theme).toEqual(rgb(token('--text')))
      const on = seg.querySelector('[aria-pressed="true"]')
      expect(on.getBoundingClientRect().height).toBeGreaterThanOrEqual(44)
      expect(rgb(parseColor(getComputedStyle(on).color)), theme).toEqual(rgb(token('--bg')))
    }
  })

  // Aprobado en vídeo (2027-01-02): una semana cada vez. Lo de la otra no asoma
  // por los lados, ni alarga la página, ni se puede tocar.
  it('elegir la otra semana cambia todo lo de debajo', async () => {
    await mountPlan({ routes: diaEntero() })
    await vi.waitFor(() => expect(document.querySelector('.plan-compra-enviar')).not.toBeNull())
    const [esta, viene] = document.querySelectorAll('.semana-panel')
    const dentro = (el) => {
      const r = el.getBoundingClientRect()
      return r.left >= 0 && r.right <= window.innerWidth
    }
    expect([dentro(esta), dentro(viene)]).toEqual([true, false])
    await foto('plan-esta')
    // Entreno no pinta nada en el plan de comida.
    expect(document.querySelector('.semanas').textContent).not.toContain('Pecho')
    document.querySelectorAll('.seg-btn')[1].click()
    await vi.waitFor(() => expect(getComputedStyle(esta).visibility).toBe('hidden'))
    await settle()
    expect([dentro(esta), dentro(viene)]).toEqual([false, true])
    await foto('plan-sin-plan')
    forceTheme('dark')
    await settle()
    await foto('plan-sin-plan-noche')
    expect(esta.hasAttribute('inert')).toBe(true)
    expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(window.innerWidth)
    const caja = document.querySelector('.semanas').getBoundingClientRect()
    expect(caja.bottom).toBeCloseTo(viene.getBoundingClientRect().bottom, 0)
  })

  it('los siete días caben arriba y se tocan, y el elegido va en tinta', async () => {
    await mountPlan({ routes: conPlan() })
    const dias = [...document.querySelectorAll('.semana-panel.is-esta .plan-dia')]
    expect(dias).toHaveLength(7)
    for (const dia of dias) {
      const box = dia.getBoundingClientRect()
      expect(box.height).toBeGreaterThanOrEqual(44)
      expect(box.width).toBeGreaterThanOrEqual(44)
      expect(box.right).toBeLessThanOrEqual(window.innerWidth)
    }
    for (const theme of ['light', 'dark']) {
      forceTheme(theme)
      await settle()
      await new Promise((r) => setTimeout(r, 250))
      expect(rgb(bg(document.querySelector('.plan-dia[aria-pressed="true"] .plan-dia-num'))), theme).toEqual(rgb(token('--text')))
    }
    expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(window.innerWidth)
  })

  // Aprobado en vídeo (2027-01-01): la línea crece pasándose un poco, y lo de
  // debajo la sigue en vez de saltar.
  it('«Cambiar» abre la línea con rebote y acaba en su alto', async () => {
    await mountPlan({ routes: conPlan() })
    const linea = document.querySelector('.plan-comida')
    const boton = linea.querySelector('.plan-comida-cambiar')
    expect(boton.getBoundingClientRect().height).toBeGreaterThanOrEqual(44)
    const cerrada = linea.offsetHeight
    boton.click()
    await vi.waitFor(() => expect(linea.getAnimations().some((a) => a.effect.getKeyframes()[0].height)).toBe(true))
    const mueve = linea.getAnimations().find((a) => a.effect.getKeyframes()[0].height)
    let pico = 0
    for (let t = 0; t < 725; t += 25) {
      mueve.pause()
      mueve.currentTime = t
      pico = Math.max(pico, linea.getBoundingClientRect().height)
    }
    mueve.finish()
    await settle()
    const abierta = linea.getBoundingClientRect().height
    expect(abierta).toBeGreaterThan(cerrada)
    expect(pico).toBeGreaterThan(abierta)
    expect(linea.style.overflow).toBe('')
  })
})

// #563, aprobado en maqueta (`plan-semana`, «dentro» y «ajustado»): lo que lleva la
// comida se cambia ahí mismo, y las kcal del día lo dicen.
describe('Cambiar lo que lleva una comida', () => {
  const COSAS = [
    { food_id: 1, food_name: 'Salmón, crudo', short_name: 'Salmón', grams: 180, kcal_100g: 208 },
    { food_id: 2, food_name: 'Judía verde', grams: 200, kcal_100g: 31 },
    { food_id: 3, food_name: 'Patata', grams: 150, kcal_100g: 80 },
    { food_id: 4, food_name: 'Aceite de oliva virgen extra de Mercadona', short_name: 'Aceite de oliva virgen extra', grams: 10, kcal_100g: 899 },
  ]
  const MIOS = ['Pavo', 'Arroz basmati', 'Calabacín', 'Queso fresco batido 0 %', 'Tomate'].map((name, i) => ({
    food_id: 20 + i, name, grams: 100, kcal: 100, favorite: i === 0,
  }))
  async function abrir() {
    const rutas = diaEntero()
    const plan = rutas[2][1]
    Object.assign(plan.entries[1], { dish_name: 'Salmón con judía verde', kcal: 646, items: COSAS })
    await mountPlan({
      routes: [[/\/items$/, {}], [/\/foods\/(mine|frequent)|food-log\/frequent/, MIOS], [/\/targets\/profile/, { objetivo_kcal: 2250 }], ...rutas],
    })
    await vi.waitFor(() => expect(document.querySelector('.plan-compra-enviar')).not.toBeNull())
    const linea = document.querySelectorAll('.plan-comida')[1]
    linea.querySelector('.plan-comida-abre').click()
    await vi.waitFor(() => expect(linea.querySelector('.ingredientes')).not.toBeNull())
    return linea
  }
  const quieta = async (el) => {
    await vi.waitFor(() => expect(el.getAnimations({ subtree: true }).length).toBe(0), { timeout: 3000 })
    await settle()
  }
  const dentroDe = (linea) => {
    const caja = linea.getBoundingClientRect()
    for (const el of linea.querySelectorAll('button, input, .giro')) {
      const r = el.getBoundingClientRect()
      if (!r.width) continue
      expect(r.right, el.textContent).toBeLessThanOrEqual(caja.right)
      expect(r.left, el.textContent).toBeGreaterThanOrEqual(caja.left)
    }
    expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(window.innerWidth)
  }

  // Lista y buscador, enteros y por encima de la barra de pestañas.
  const aLaVista = (linea) =>
    vi.waitFor(() => {
      const r = linea.querySelector('.elegir').getBoundingClientRect()
      expect(r.bottom).toBeLessThanOrEqual(document.querySelector('.bottom-nav').getBoundingClientRect().top)
      expect(r.top).toBeGreaterThanOrEqual(0)
    })

  it('abierta: cada línea se toca con 44 px y cabe, con el nombre más largo', async () => {
    const linea = await abrir()
    await foto('cantidades-0-a-medias')
    await quieta(linea)
    for (const b of linea.querySelectorAll('.ingredientes button, .ingredientes-mas button')) {
      expect(b.getBoundingClientRect().height, b.textContent).toBeGreaterThanOrEqual(44)
    }
    dentroDe(linea)
    await foto('cantidades-1-abierta')
    forceTheme('dark')
    await settle()
    await new Promise((r) => setTimeout(r, 250))
    await foto('cantidades-1-abierta-noche')
  })

  it('girar la patata: la cifra queda en negrita y el día dice lo que se pasa', async () => {
    const linea = await abrir()
    await quieta(linea)
    const fila = linea.querySelectorAll('.ingredientes > li')[2]
    fila.querySelector('.ingrediente-cuanto').click()
    await vi.waitFor(() => expect(fila.querySelector('.giro')).not.toBeNull())
    await quieta(linea)
    dentroDe(linea)
    await foto('cantidades-2-rueda')
    for (let i = 0; i < 10; i += 1) {
      fila.querySelector('.giro').dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowDown', bubbles: true }))
    }
    await settle()
    await foto('cantidades-3-girada')
    linea.querySelectorAll('.ingrediente-cuanto')[0].click()
    await vi.waitFor(() => expect(fila.querySelector('.es-cambiado')).not.toBeNull())
    expect(fila.querySelector('.es-cambiado').textContent).toBe('250 g')
    expect(getComputedStyle(fila.querySelector('.es-cambiado')).fontWeight).toBe('700')
    expect(document.querySelector('.plan-del-dia-kcal').textContent).toMatch(/por encima/)
  })

  it('elegir otro ingrediente, añadir y cerrar: nada se sale ni se queda a medias', async () => {
    const linea = await abrir()
    await quieta(linea)
    const cerrada = document.querySelector('.plan-comida').offsetHeight
    linea.querySelectorAll('.ingrediente-nombre')[2].click()
    await vi.waitFor(() => expect(linea.querySelector('.elegir-lista')).not.toBeNull())
    await foto('cantidades-4-elegir-a-medias')
    await quieta(linea)
    dentroDe(linea)
    await aLaVista(linea)
    await foto('cantidades-4-elegir')
    linea.querySelectorAll('.elegir-lista button')[1].click()
    await vi.waitFor(() => expect(linea.querySelector('.elegir-lista')).toBeNull())
    await quieta(linea)
    await foto('cantidades-5-cambiado')
    linea.querySelector('.ingredientes-mas button').click()
    await vi.waitFor(() => expect(linea.querySelector('.elegir-lista')).not.toBeNull())
    await quieta(linea)
    dentroDe(linea)
    await aLaVista(linea)
    await foto('cantidades-6-anadir')
    linea.querySelectorAll('.elegir-lista button')[2].click()
    await vi.waitFor(() => expect(linea.querySelectorAll('.ingredientes > li').length).toBe(5))
    await quieta(linea)
    // Cerrar encoge desde lo que medía de verdad, no desde lo que medía al abrirse.
    const abierta = linea.offsetHeight
    linea.querySelector('.plan-comida-abre').click()
    await vi.waitFor(() => expect(linea.querySelector('.ingredientes')).toBeNull())
    const mueve = linea.getAnimations().find((a) => a.effect.getKeyframes()[0].height)
    expect(Number.parseFloat(mueve.effect.getKeyframes()[0].height)).toBeCloseTo(abierta, -1)
    // Encoger no rebota: pasarse cortaría «Comida · 646 kcal» a mitad de camino.
    const final = Number.parseFloat(mueve.effect.getKeyframes().at(-1).height)
    for (let t = 0; t < 725; t += 25) {
      mueve.pause()
      mueve.currentTime = t
      expect(linea.getBoundingClientRect().height, `${t} ms`).toBeGreaterThanOrEqual(final - 1)
    }
    mueve.finish()
    await quieta(linea)
    expect(linea.offsetHeight).toBeLessThan(cerrada + 40)
    expect(linea.style.overflow).toBe('')
    await foto('cantidades-7-cerrada')
  })
})
