// El arranque, medido en el alto de un móvil: que la tarjeta y el error no se
// metan debajo del logo, que se lean sobre naranja y que la capa se abra sola.
import { act, render, screen, waitFor } from '@testing-library/react'

import ColdStart from '../ColdStart.jsx'
import { FICHA_AFTER_MS } from '../coldstart.js'
import { contrastFloor, textContrastReport } from './geometry.js'

const nada = { onRetry: () => {}, onLocal: () => {}, onFin: () => {} }
const espera = (ms) => act(() => new Promise((r) => setTimeout(r, ms)))
const caja = (q) => document.querySelector(q).getBoundingClientRect()
const seLee = () => {
  for (const { ratio, el, text } of textContrastReport(document.querySelector('.cold'))) {
    expect(ratio, text).toBeGreaterThanOrEqual(contrastFloor(el))
  }
}

describe('el arranque', () => {
  it('tapa la pantalla entera con la F quieta en el centro', async () => {
    render(<ColdStart phase="probing" attempt={0} {...nada} />)
    await espera(100)
    const capa = caja('.arranque')
    expect([capa.top, capa.left, capa.width, capa.height]).toEqual([0, 0, window.innerWidth, window.innerHeight])
    // Igual que la de Android (splash_fitit.xml): 120 de alto, y 8 unidades a la
    // derecha del centro, que es donde queda centrado su peso.
    const f = caja('[data-letra]')
    expect(f.height).toBeCloseTo(120, 0)
    expect(f.left + f.width / 2).toBeCloseTo(window.innerWidth / 2 + 8 * 0.6, 0)
    expect(f.top + f.height / 2).toBeCloseTo(window.innerHeight / 2, 0)
  })

  it('si la espera sigue, el logo sube y la tarjeta queda entera debajo', async () => {
    render(<ColdStart phase="waiting" attempt={0} {...nada} />)
    await waitFor(() => expect(document.querySelector('.cold-card')).not.toBeNull(), { timeout: FICHA_AFTER_MS + 1500 })
    await espera(900)
    // Las letras y los puntos, en el fotograma que toque: nunca sobre la tarjeta.
    const abajo = Math.max(...[...document.querySelectorAll('[data-letra], [data-punto]')].map((g) => g.getBoundingClientRect().bottom))
    expect(caja('.cold-card').top).toBeGreaterThan(abajo)
    // Y los puntos, al botar, no se salen por arriba.
    let techo = Infinity
    for (let i = 0; i < 60; i++) {
      await espera(50)
      techo = Math.min(techo, ...[...document.querySelectorAll('[data-punto]')].map((p) => p.getBoundingClientRect().top))
    }
    expect(techo).toBeGreaterThan(0)
    expect(caja('.cold-dots').bottom).toBeLessThan(window.innerHeight)
    expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(window.innerWidth)
    seLee()
  }, 10000)

  it('el error se lee, y sus dos salidas caben y se pueden pulsar', async () => {
    render(<ColdStart phase="failed" attempt={1} {...nada} />)
    await espera(700)
    expect(caja('.cold-fail-title').top).toBeGreaterThan(caja('[data-letra]').bottom)
    for (const nombre of ['Volver a intentarlo', 'Empezar a registrar ya']) {
      const r = screen.getByRole('button', { name: nombre }).getBoundingClientRect()
      expect(r.height, nombre).toBeGreaterThanOrEqual(44)
      expect(document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2).textContent, nombre).toBe(nombre)
    }
    seLee()
  })

  it('cuando la app llega pronto, se funde y se quita; mientras, no estorba', async () => {
    const onFin = vi.fn()
    const { rerender } = render(<ColdStart phase="probing" attempt={0} {...nada} onFin={onFin} />)
    await espera(150)
    rerender(<ColdStart phase="ready" attempt={0} {...nada} onFin={onFin} />)
    expect(getComputedStyle(document.querySelector('.arranque')).pointerEvents).toBe('none')
    await waitFor(() => expect(onFin).toHaveBeenCalled(), { timeout: 600 })
  })

  it('cuando ha habido espera, se abre desde uno de los puntos', async () => {
    const onFin = vi.fn()
    const { rerender } = render(<ColdStart phase="waiting" attempt={0} {...nada} onFin={onFin} />)
    await espera(1300)
    rerender(<ColdStart phase="ready" attempt={0} {...nada} onFin={onFin} />)
    await waitFor(() => expect(document.querySelector('.arranque').style.clipPath).toMatch(/evenodd/), { timeout: 900 })
    await waitFor(() => expect(onFin).toHaveBeenCalled(), { timeout: 1500 })
  })
})
