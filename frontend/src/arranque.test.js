// La cuenta del arranque (DESIGN.md → Marca → Arranque), sin pintar nada.
import { describe, expect, it } from 'vitest'

import { escena, espera, QUIETO } from './arranque.js'
import { BASE, LETRAS, PUNTO, PUNTOS } from './marca.js'

const RADIO = 2000
const tiempos = (desde, hasta, paso = 1 / 120) => Array.from({ length: Math.ceil((hasta - desde) / paso) }, (_, i) => desde + i * paso)
const lejos = (a, b) => Math.hypot(a.x - b.x, a.y - b.y)

describe('los dos puntos pasándose el turno', () => {
  it('se tocan, pero nunca se pisan', () => {
    const cerca = Math.min(...tiempos(0, 9).map((t) => lejos(...espera(t).puntos)))
    expect(cerca).toBeGreaterThanOrEqual(2 * PUNTO.r - 0.5)
    expect(cerca).toBeLessThan(2 * PUNTO.r + 3)
  })

  it('no se hunden en las letras: cuando ceden, es lo justo', () => {
    for (const t of tiempos(0, 9)) {
      const { puntos, cede } = espera(t)
      for (const p of puntos) {
        const n = LETRAS.findIndex((l) => l.pisa === p.x)
        if (n < 0) continue
        expect(p.y + PUNTO.r, `t ${t.toFixed(2)}`).toBeLessThanOrEqual(BASE - LETRAS[n].alto * (1 - cede[n]) + 0.5)
      }
    }
  })

  it('no hay saltos, tampoco al empezar otra vuelta', () => {
    let antes = espera(0).puntos
    for (const t of tiempos(0, 9)) {
      const ahora = espera(t).puntos
      // Al dar la vuelta cambian los papeles, no los sitios.
      const salto = Math.min(Math.max(lejos(ahora[0], antes[0]), lejos(ahora[1], antes[1])), Math.max(lejos(ahora[0], antes[1]), lejos(ahora[1], antes[0])))
      expect(salto, `t ${t.toFixed(2)}`).toBeLessThan(16)
      antes = ahora
    }
  })
})

describe('la escena', () => {
  it('empieza con la F sola y quieta en el centro', () => {
    for (const t of [0, 0.4, QUIETO - 0.01]) {
      const { letras, puntos } = escena(t, Infinity, RADIO)
      expect(letras[0]).toMatchObject({ ancho: 1, alto: 1 })
      expect(letras[0].dx).toBeGreaterThan(100)
      expect(letras.slice(1).every((l) => l.alto === 0)).toBe(true)
      expect(puntos.every((p) => p.r === 0)).toBe(true)
    }
  })

  it('a los dos segundos está el nombre entero, con un punto en cada i', () => {
    const { letras, puntos } = escena(2.3, Infinity, RADIO)
    for (const l of letras) expect(l.alto).toBeCloseTo(1, 2)
    expect(letras[0].dx).toBe(0)
    puntos.forEach((p, j) => expect([p.x, Math.round(p.y)]).toEqual([PUNTOS[j], PUNTO.y]))
  })

  // La app puede llegar en cualquier momento: también antes de que haya puntos.
  it.each([0.85, 1.2, 1.5, 2, 2.9, 3.35, 3.8, 4.3, 5.1])('lista en el segundo %s: un punto sube sin saltos y la app se abre entera', (listo) => {
    let antes = escena(listo, listo, RADIO).puntos
    for (const t of tiempos(listo, listo + 1.2)) {
      const e = escena(t, listo, RADIO)
      e.puntos.forEach((p, j) => p.r && antes[j].r && expect(lejos(p, antes[j]), `t ${t.toFixed(2)}`).toBeLessThan(24))
      if (e.agujero && e.agujero.r < 60) expect(e.puntos.some((p) => lejos(p, e.agujero) < 1 && p.r > e.agujero.r)).toBe(true)
      antes = e.puntos
    }
    const fin = escena(listo + 1.2, listo, RADIO)
    expect(fin.fin).toBe(true)
    expect(fin.agujero.r).toBeCloseTo(RADIO, 0)
  })
})
