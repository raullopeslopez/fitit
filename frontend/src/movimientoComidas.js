import { useLayoutEffect, useRef } from 'react'

import { animar } from './muelles.js'

// El día al abrir y cerrar una comida (#524): el icono de cada alimento baja de
// la línea de su comida hasta su fila, y vuelve; las comidas de debajo se apartan
// y la tarjeta crece con ellas. Compara lo pintado la última vez con lo de ahora.
//
// Mide con `offsetTop`, que no ve las animaciones en marcha (useMovimientoLista.js).
function sitio(el, raiz) {
  let x = 0
  let y = 0
  for (let e = el; e && e !== raiz; e = e.offsetParent) {
    x += e.offsetLeft
    y += e.offsetTop
  }
  return { x, y }
}

export function useMovimientoComidas(lista) {
  const antes = useRef(null)
  useLayoutEffect(() => {
    const raiz = lista.current
    const previo = antes.current
    if (!raiz) {
      antes.current = null
      return
    }
    const ahora = { dia: raiz.dataset.dia, alto: raiz.offsetHeight, comidas: new Map(), iconos: new Map() }
    for (const el of raiz.querySelectorAll('[data-comida]')) {
      ahora.comidas.set(el.dataset.comida, { el, ...sitio(el, raiz) })
      // Dentro de su comida: la comida ya se mueve entera.
      for (const icono of el.querySelectorAll('[data-icono]')) {
        ahora.iconos.set(icono.dataset.icono, { el: icono, ...sitio(icono, el) })
      }
    }
    antes.current = ahora
    // Otro día no es el mismo movido: no hay nada que explicar.
    if (!previo || previo.dia !== ahora.dia) return
    if (Math.abs(previo.alto - ahora.alto) > 1) {
      animar(raiz, [{ height: `${previo.alto}px` }, { height: `${ahora.alto}px` }])
    }
    for (const [clave, { el, y }] of ahora.comidas) {
      const estaba = previo.comidas.get(clave)
      if (!estaba) {
        animar(el, [{ opacity: 0, transform: 'translateY(18px)' }, { opacity: 1, transform: 'none' }])
      } else if (Math.abs(estaba.y - y) > 1) {
        animar(el, [{ transform: `translateY(${estaba.y - y}px)` }, { transform: 'none' }])
      }
    }
    for (const [clave, { el, x, y }] of ahora.iconos) {
      const estaba = previo.iconos.get(clave)
      if (!estaba || estaba.el === el) continue
      animar(el, [
        { transform: `translate(${estaba.x - x}px, ${estaba.y - y}px)` },
        { transform: 'none' },
      ], { ms: 360 })
    }
  })
}
