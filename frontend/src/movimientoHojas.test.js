import { instalarMovimientoHojas } from './movimientoHojas.js'

// Las pantallas que se abren encima (`.food-screen`) salen como las hojas: React
// las quita del árbol en cuanto se cierran, así que una copia muda ocupa su
// sitio, baja 24 px fundiéndose y se va. «Abrir un día» tiene su propia vuelta.
describe('salida de las pantallas encima', () => {
  let quitar
  let animaciones

  beforeEach(() => {
    animaciones = []
    Element.prototype.animate = function (keyframes, opciones) {
      animaciones.push({ el: this, keyframes, opciones })
      return { finished: new Promise(() => {}) }
    }
    quitar = instalarMovimientoHojas()
  })

  afterEach(() => {
    quitar()
    delete Element.prototype.animate
    document.body.innerHTML = ''
  })

  const montar = (clases) => {
    const pantalla = document.createElement('div')
    pantalla.className = clases
    pantalla.setAttribute('role', 'dialog')
    document.body.appendChild(pantalla)
    return pantalla
  }

  it('deja una copia muda que baja y se funde', async () => {
    montar('food-screen').remove()
    await Promise.resolve()

    const copia = document.querySelector('.food-screen.is-saliendo')
    expect(copia).not.toBeNull()
    expect(copia).toHaveAttribute('aria-hidden', 'true')
    const salida = animaciones.find((a) => a.el === copia)
    expect(salida.keyframes.at(-1)).toMatchObject({ opacity: 0, transform: 'translateY(24px)' })
    expect(salida.opciones.duration).toBe(200)
  })
})

// En la rueda (#537), bajar el dedo por el arco es girarla: no se lleva la hoja.
describe('arrastrar una hoja', () => {
  let quitar
  beforeEach(() => {
    document.body.innerHTML = '<div class="sheet-scrim"><div class="sheet"><h2>Altura</h2><div class="rueda"></div></div></div>'
    quitar = instalarMovimientoHojas()
  })
  afterEach(() => {
    quitar()
    document.body.innerHTML = ''
  })

  const bajar = (el) => {
    const toque = (tipo, y) => {
      const e = new Event(tipo, { bubbles: true, cancelable: true })
      e.touches = [{ clientX: 100, clientY: y }]
      el.dispatchEvent(e)
    }
    toque('touchstart', 100)
    toque('touchmove', 160)
    return document.querySelector('.sheet').style.transform
  }

  it('desde el título la hoja sigue al dedo; desde la rueda, no', () => {
    expect(bajar(document.querySelector('.rueda'))).toBe('')
    expect(bajar(document.querySelector('h2'))).toBe('translateY(60px)')
  })
})
