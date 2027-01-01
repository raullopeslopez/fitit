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
