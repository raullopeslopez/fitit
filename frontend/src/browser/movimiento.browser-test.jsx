// El movimiento del lienzo «Movimiento», medido donde se pinta: la hoja entra
// en 320 ms y frena, un botón se hunde en 120 ms, y abrir una pantalla es un
// fundido de 8 px — nada más se mueve sin que lo toques.
import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { abreAnadir, buscaEnTodos } from '../pruebaComida.js'
import { mountApp, mountComida, mountEntreno } from './screen.jsx'
import { instalarMovimientoHojas } from '../movimientoHojas.js'
import { settle } from './geometry.js'

const espera = (ms) => new Promise((r) => setTimeout(r, ms))

// Un arrastre con el dedo sobre `el`, de `y0` a `y1`, en pasos de 20 px.
async function arrastrar(el, y0, y1) {
  const toque = (y) => new Touch({ identifier: 1, target: el, clientX: 200, clientY: y })
  const lanzar = (tipo, y, lista) =>
    el.dispatchEvent(new TouchEvent(tipo, { bubbles: true, cancelable: true, touches: lista, changedTouches: [toque(y)] }))
  lanzar('touchstart', y0, [toque(y0)])
  for (let y = y0 + 20; y <= y1; y += 20) lanzar('touchmove', y, [toque(y)])
  lanzar('touchend', y1, [])
  await espera(16)
}


describe('Movimiento', () => {
  it('la hoja entra en 320 ms', async () => {
    await mountEntreno()
    const user = userEvent.setup()
    await user.click(screen.getByRole('button', { name: 'Fecha y duración' }))
    await settle()
    const hoja = document.querySelector('.sheet-scrim > .sheet')
    const estilo = getComputedStyle(hoja)
    expect(estilo.animationName).toBe('mov-hoja')
    expect(estilo.animationDuration).toBe('0.32s')
  })

  describe('las pantallas que se abren encima', () => {
    let quitar
    beforeEach(() => {
      quitar = instalarMovimientoHojas()
    })
    afterEach(() => quitar())

    it('suben al abrir y bajan al cerrar', async () => {
      await mountComida()
      const user = userEvent.setup()
      await buscaEnTodos('piquillos')
      await user.click(await screen.findByRole('button', { name: 'Crear «piquillos»' }))
      const pantalla = document.querySelector('.food-screen')
      expect(getComputedStyle(pantalla).animationName).toBe('mov-pantalla-sube')
      expect(getComputedStyle(pantalla).animationDuration).toBe('0.32s')
      await settle()
      expect(getComputedStyle(pantalla).transform).toBe('none')

      await user.click(screen.getByRole('button', { name: 'Cancelar' }))
      const copia = document.querySelector('.food-screen.is-saliendo')
      expect(copia).not.toBeNull()
      expect(getComputedStyle(copia).pointerEvents).toBe('none')
      // La copia no repite la entrada, y se va al acabar.
      expect(getComputedStyle(copia).animationName).toBe('none')
      await new Promise((r) => setTimeout(r, 400))
      expect(document.querySelector('.food-screen')).toBeNull()
    })
  })

  describe('el panel de añadir', () => {
    let quitar
    beforeEach(() => {
      quitar = instalarMovimientoHojas()
    })
    afterEach(() => quitar())

    it('crece desde la casilla y al cerrar se recoge en ella', async () => {
      await mountComida()
      const panel = await abreAnadir()
      const [crece] = panel.getAnimations()
      expect(crece.effect.getTiming().duration).toBe(380)
      expect(crece.effect.getKeyframes()[0].clipPath).toMatch(/^inset\(/)
      await settle()
      document.querySelector('.anadir-velo').click()
      await vi.waitFor(() => expect(document.querySelector('.anadir-velo.is-saliendo')).not.toBeNull())
      const copia = document.querySelector('.anadir-velo.is-saliendo')
      expect(copia.inert).toBe(true)
      expect(getComputedStyle(copia).pointerEvents).toBe('none')
      await new Promise((r) => setTimeout(r, 400))
      expect(document.querySelector('.anadir-velo')).toBeNull()
    })
  })

  describe('las hojas al salir y arrastradas', () => {
    let quitar
    beforeEach(() => {
      quitar = instalarMovimientoHojas()
    })
    afterEach(() => quitar())

    async function abrirHoja() {
      await mountEntreno()
      await userEvent.setup().click(screen.getByRole('button', { name: 'Fecha y duración' }))
      await settle()
      return document.querySelector('.sheet-scrim > .sheet')
    }

    it('soltada a menos de un tercio vuelve arriba', async () => {
      const hoja = await abrirHoja()
      const top = hoja.getBoundingClientRect().top
      await arrastrar(hoja, top + 20, top + 20 + hoja.offsetHeight / 4)
      expect(screen.getByRole('dialog', { name: 'Este entreno' })).toBeInTheDocument()
      await espera(260)
      expect(hoja.getBoundingClientRect().top).toBeCloseTo(top, 0)
    })

    it('más allá del tercio se cierra, y sale en 200 ms desde donde la dejaste', async () => {
      const hoja = await abrirHoja()
      const top = hoja.getBoundingClientRect().top
      await arrastrar(hoja, top + 20, top + 20 + hoja.offsetHeight / 2)
      expect(screen.queryByRole('dialog', { name: 'Este entreno' })).toBeNull()
      const copia = document.querySelector('.sheet-scrim.is-saliendo')
      expect(copia).not.toBeNull()
      expect(copia.querySelector('.sheet').getBoundingClientRect().top).toBeGreaterThan(top + hoja.offsetHeight / 3)
      await espera(260)
      expect(document.querySelector('.sheet-scrim.is-saliendo')).toBeNull()
    })

    it('cerrada tocando fuera también sale, en vez de desaparecer', async () => {
      await abrirHoja()
      document.querySelector('.sheet-scrim').click()
      await espera(16)
      const copia = document.querySelector('.sheet-scrim.is-saliendo')
      expect(copia).not.toBeNull()
      expect(copia.getAttribute('aria-hidden')).toBe('true')
      await espera(260)
      expect(document.querySelector('.sheet-scrim.is-saliendo')).toBeNull()
    })
  })

  it('mantener pulsado + repite cada 120 ms, y el click de soltar no suma otro', async () => {
    await mountEntreno()
    await userEvent.click(document.querySelector('.ent-linea'))
    await userEvent.click(screen.getByRole('button', { name: 'Añadir serie' }))
    const reps = screen.getByLabelText('reps')
    const antes = Number(reps.value)
    const mas = screen.getByRole('button', { name: 'Más reps' })
    mas.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true }))
    await espera(400 + 120 * 2 + 60)
    mas.dispatchEvent(new PointerEvent('pointerup', { bubbles: true }))
    mas.click()
    await espera(16)
    expect(Number(reps.value)).toBe(antes + 3)
  })

  it('salir de Entreno: la pantalla se encoge y la barra vuelve a subir', async () => {
    await mountEntreno()
    await userEvent.setup().click(screen.getByRole('button', { name: 'Volver' }))
    expect(document.querySelector('.container.is-saliendo-entreno')).not.toBeNull()
    const pantalla = document.querySelector('.app-main > *')
    expect(getComputedStyle(pantalla).animationName).toBe('mov-entreno-sale')
    await espera(360)
    expect(document.querySelector('.container.is-workout')).toBeNull()
    expect(getComputedStyle(document.querySelector('.bottom-nav')).animationName).toBe('mov-nav-sube')
  })
})
