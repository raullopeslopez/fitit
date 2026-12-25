import { useLayoutEffect, useRef } from 'react'

import { animar, CALMA, desplazado, quieto, VIVO } from './muelles.js'

// La lista del día en movimiento: lo que cambia de sitio va hasta él, lo que
// llega sube y aparece, lo que se va se apaga donde estaba, y la cabecera encoge
// al escribir. Compara cómo estaba todo la última vez que se pintó con cómo está
// ahora.
//
// Mide con `offsetTop`, que no ve ni el desplazamiento de la lista ni las
// animaciones en marcha; lo que falte de una animación a medias se suma aparte.
const caminoHasta = (el, raiz) => {
  let y = 0
  for (let e = el; e && e !== raiz; e = e.offsetParent) y += e.offsetTop
  return y
}

// React ya la ha quitado: se apaga una copia muda, en el sitio que ocupaba.
function despedir(raiz, { el, y, x, ancho, alto }) {
  const copia = el.cloneNode(true)
  copia.classList.add('ent-fantasma')
  copia.removeAttribute('data-fila')
  copia.setAttribute('aria-hidden', 'true')
  copia.inert = true
  Object.assign(copia.style, { top: `${y}px`, left: `${x}px`, width: `${ancho}px`, height: `${alto}px` })
  const sale = animar(copia, [{ opacity: 1, transform: 'none' }, { opacity: 0, transform: 'scale(0.96)' }], { ms: 200, sale: true })
  if (!sale) return
  raiz.appendChild(copia)
  const quitar = () => copia.remove()
  sale.finished.then(quitar, quitar)
}

export function useMovimientoLista(lista, cabecera) {
  const antes = useRef(null)
  useLayoutEffect(() => {
    const raiz = lista.current
    const cab = cabecera.current
    if (!raiz || !cab) return
    const ahora = { filas: new Map(), alto: cab.offsetHeight, grande: cab.dataset.chica !== 'true' }
    const previo = antes.current
    // Escondida mientras escribes: se queda con lo que medía antes.
    if (raiz.hidden) ahora.filas = previo?.filas ?? ahora.filas
    else {
      for (const el of raiz.querySelectorAll('[data-fila]')) {
        const { offsetLeft: x, offsetWidth: ancho, offsetHeight: alto } = el
        ahora.filas.set(el.dataset.fila, { el, y: caminoHasta(el, raiz), x, ancho, alto })
      }
    }
    antes.current = ahora
    if (!previo) return
    if (!raiz.hidden) {
      for (const [clave, fila] of previo.filas) {
        if (!ahora.filas.has(clave) && !fila.el.isConnected) despedir(raiz, fila)
      }
    }
    let nuevas = 0
    for (const [clave, { el, y }] of raiz.hidden ? [] : ahora.filas) {
      const estaba = previo.filas.get(clave)
      if (estaba) {
        const d = estaba.y - y + (estaba.el === el ? desplazado(el) : 0)
        if (Math.abs(estaba.y - y) > 1) animar(el, [{ transform: `translateY(${d}px)` }, { transform: 'none' }])
      } else if (previo.filas.size) {
        animar(el, [{ opacity: 0, transform: 'translateY(18px)' }, { opacity: 1, transform: 'none' }], {
          curva: CALMA,
          espera: Math.min(nuevas, 4) * 45,
        })
        animar(el.querySelector('.ent-record'), [{ opacity: 0, transform: 'scale(.6)' }, { opacity: 1, transform: 'none' }], {
          ms: 480,
          curva: VIVO,
          espera: 260,
        })
        nuevas += 1
      }
    }
    if (Math.abs(previo.alto - ahora.alto) > 2 && !quieto()) {
      animar(cab, [{ height: `${previo.alto}px` }, { height: `${ahora.alto}px` }], { ms: 260 })
      if (previo.grande !== ahora.grande) {
        animar(cab.querySelector('h1'), [
          { transformOrigin: '0 0', transform: `scale(${ahora.grande ? 0.5 : 2})` },
          { transformOrigin: '0 0', transform: 'none' },
        ], { ms: 260 })
      }
    }
  })
}
