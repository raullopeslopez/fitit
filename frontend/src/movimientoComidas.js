import { useEffect, useLayoutEffect, useRef } from 'react'

import { animar, quieto } from './muelles.js'

// El día en movimiento (#524, #528): al abrir una comida la tarjeta crece,
// descubre sus alimentos y aparta a las de debajo; una comida
// nueva entra desde abajo. Compara lo pintado la última vez con lo de ahora.
//
// Mide con `offsetTop`, que no ve las animaciones en marcha (useMovimientoLista.js).
function altura(el, raiz) {
  let y = 0
  for (let e = el; e && e !== raiz; e = e.offsetParent) y += e.offsetTop
  return y
}

function medir(raiz) {
  const ahora = { dia: raiz.dataset.dia, alto: raiz.offsetHeight, comidas: new Map() }
  for (const el of raiz.querySelectorAll('[data-comida]')) {
    const dentro = el.querySelector('.comida-nombre-linea + .comida-dentro')
    ahora.comidas.set(el.dataset.comida, { el, y: altura(el, raiz), alto: el.offsetHeight, dentro })
  }
  return ahora
}

export function useMovimientoComidas(lista) {
  const antes = useRef(null)
  // Lo que se abre y se gira por su cuenta (PorApuntar.jsx) cambia el alto sin
  // pasar por aquí: se vuelve a medir, para no mover luego lo que no se ha movido.
  useEffect(() => {
    const raiz = lista.current
    if (!raiz || typeof ResizeObserver !== 'function') return undefined
    const ojo = new ResizeObserver(() => {
      if (antes.current && lista.current) antes.current = medir(lista.current)
    })
    ojo.observe(raiz)
    return () => ojo.disconnect()
  })
  useLayoutEffect(() => {
    const raiz = lista.current
    const previo = antes.current
    if (!raiz) {
      antes.current = null
      return
    }
    const ahora = medir(raiz)
    antes.current = ahora
    // Otro día no es el mismo movido: no hay nada que explicar.
    if (!previo || previo.dia !== ahora.dia) return
    if (Math.abs(previo.alto - ahora.alto) > 1) {
      animar(raiz, [{ height: `${previo.alto}px` }, { height: `${ahora.alto}px` }])
    }
    for (const [clave, { el, y, alto, dentro }] of ahora.comidas) {
      const estaba = previo.comidas.get(clave)
      if (!estaba) {
        animar(el, [{ opacity: 0, transform: 'translateY(18px)' }, { opacity: 1, transform: 'none' }])
      } else if (Math.abs(estaba.y - y) > 1) {
        animar(el, [{ transform: `translateY(${estaba.y - y}px)` }, { transform: 'none' }])
      }
      if (estaba && dentro && !estaba.dentro) {
        // Con la misma curva que aparta a las de debajo: su borde va pegado a la
        // siguiente, y lo de dentro no la pisa.
        const falta = Math.max(0, alto - estaba.alto)
        animar(el, [{ clipPath: `inset(0 0 ${falta}px 0 round 20px)` }, { clipPath: 'inset(0 0 0 0 round 20px)' }])
      }
    }
  })
}

// Deja un elemento a la vista, entre el borde de arriba y la casilla. Va detrás
// de la tarjeta mientras crece, cuadro a cuadro: hasta que no ha crecido, no hay
// a dónde bajar. Tocar la pantalla lo suelta.
export function acercar(el, raiz) {
  if (typeof el?.animate !== 'function') return
  const hasta = performance.now() + (quieto() ? 0 : 600)
  let suelto = false
  const soltar = () => (suelto = true)
  window.addEventListener('pointerdown', soltar, { once: true })
  window.addEventListener('wheel', soltar, { once: true, passive: true })
  const paso = () => {
    if (suelto || !el.isConnected) return
    // Abierta la que toca no hay casilla: llega hasta la barra de pestañas.
    const casilla = document.querySelector('.comida-casilla-dentro')
    const pie = casilla && getComputedStyle(casilla).visibility !== 'hidden' ? casilla : document.querySelector('.bottom-nav')
    const techo = pie?.getBoundingClientRect().top ?? window.innerHeight
    const r = el.getBoundingClientRect()
    const abajo = Math.min(r.bottom, raiz?.getBoundingClientRect().bottom ?? r.bottom) - techo + 12
    // Una comida más alta que la pantalla enseña su principio.
    const falta = r.top < 12 ? r.top - 12 : Math.max(0, Math.min(abajo, r.top - 12))
    const acaba = performance.now() >= hasta
    if (Math.abs(falta) >= 1) window.scrollBy(0, acaba ? falta : Math.sign(falta) * Math.ceil(Math.abs(falta) * 0.22))
    if (!acaba) requestAnimationFrame(paso)
    else soltar()
  }
  requestAnimationFrame(paso)
}
