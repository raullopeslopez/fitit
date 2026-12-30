import { animar, quieto } from './muelles.js'

// El paso entre la lista de Entreno y Entrenando, en los dos sentidos: el botón
// de abajo es la casilla, la cabecera es la misma y el nombre de la fila es el
// título. La pantalla que se va anota dónde estaba cada cosa, y la que llega
// parte de ahí. Quien llega sin nada anotado (el widget, un arranque) entra sin más.

let anotado = null
// Dónde se quedó la lista, para volver a ese sitio.
let desplazada = 0

const caja = (el) => {
  const r = el?.getBoundingClientRect()
  return r?.width ? { x: r.left, y: r.top, alto: r.height } : null
}

export function anotarLista(fila) {
  const nombre = fila?.querySelector('.entreno-nombre')
  desplazada = window.scrollY
  anotado = {
    de: 'lista',
    cabecera: caja(document.querySelector('.entreno-cab')),
    boton: caja(document.querySelector('.entreno-apuntar')),
    copia: document.querySelector('.entreno-apuntar')?.cloneNode(true),
    nombre: caja(nombre),
    texto: nombre?.textContent,
  }
}

export function anotarEntrenando(id, nuevo) {
  const raiz = document.querySelector('.ent')
  anotado = {
    de: 'entrenando',
    id,
    nuevo,
    cabecera: caja(raiz?.querySelector('.ent-cabecera')),
    boton: caja(raiz?.querySelector('.ent-casilla')),
    nombre: caja(raiz?.querySelector('.ent-titulo h1')),
    texto: raiz?.querySelector('.ent-titulo h1')?.textContent,
  }
}

export const olvidarPaso = () => {
  anotado = null
}

function recoger(de) {
  const suyo = anotado?.de === de ? anotado : null
  anotado = null
  return suyo
}

// El nombre viaja en una copia: la cabecera recorta lo que se le sale.
function volar(texto, desde, hasta, el) {
  if (!desde || !hasta || quieto() || typeof el?.animate !== 'function') return false
  const copia = document.createElement('div')
  copia.className = 'entreno-vuela'
  copia.setAttribute('aria-hidden', 'true')
  copia.textContent = texto
  const grande = Math.max(desde.px, hasta.px)
  Object.assign(copia.style, { fontSize: `${grande}px` })
  document.body.appendChild(copia)
  const en = (p) => ({ transform: `translate(${p.x}px, ${p.y}px) scale(${p.px / grande})`, color: p.color })
  const va = animar(copia, [en(desde), en(hasta)], { sale: true })
  el.style.opacity = '0'
  const quitar = () => {
    copia.remove()
    el.style.opacity = ''
  }
  va.finished.then(quitar, quitar)
  return true
}

const letra = (el) => {
  const c = getComputedStyle(el)
  return { px: parseFloat(c.fontSize), color: c.color }
}

function crece(el, antes) {
  if (!el || !antes || quieto()) return
  const ahora = el.getBoundingClientRect().height
  if (Math.abs(ahora - antes.alto) > 2) animar(el, [{ height: `${antes.alto}px` }, { height: `${ahora}px` }])
}

// Llega Entrenando.
export function entrar(raiz) {
  const de = recoger('lista')
  if (!de || !raiz) return
  raiz.style.animation = 'none'
  const h1 = raiz.querySelector('.ent-titulo h1')
  const casilla = raiz.querySelector('.ent-casilla')
  const tinta = letra(h1)
  const sitio = caja(h1)
  crece(raiz.querySelector('.ent-cabecera'), de.cabecera)
  const vuela =
    de.texto === h1.textContent &&
    volar(de.texto, de.nombre && { ...de.nombre, px: 17, color: getComputedStyle(raiz).color }, sitio && { ...sitio, ...tinta }, h1)
  if (!vuela) animar(h1, [{ opacity: 0 }, { opacity: 1 }], { ms: 240 })
  animar(raiz.querySelector('.ent-titulo p'), [{ opacity: 0 }, { opacity: 1 }], { ms: 240, espera: 80 })
  animar(raiz.querySelector('.ent-lista'), [{ opacity: 0, transform: 'translateY(28px)' }, { opacity: 1, transform: 'none' }])
  const hasta = caja(casilla)
  if (!de.boton || !hasta) return
  const baja = hasta.y - de.boton.y
  animar(casilla, [{ transform: `translateY(${-baja}px)` }, { transform: 'none' }])
  if (quieto() || typeof casilla.animate !== 'function') return
  // El botón se apaga encima mientras baja con ella.
  const { copia } = de
  copia.setAttribute('aria-hidden', 'true')
  copia.inert = true
  copia.classList.add('entreno-fantasma')
  Object.assign(copia.style, { left: `${de.boton.x}px`, top: `${de.boton.y}px`, height: `${de.boton.alto}px` })
  document.body.appendChild(copia)
  const quitar = () => copia.remove()
  animar(copia, [{ opacity: 1, transform: 'none' }, { opacity: 0, transform: `translateY(${baja}px)` }], { ms: 240, sale: true }).finished.then(quitar, quitar)
}

// Vuelve la lista. Devuelve si venía de Entrenando.
export function volver(raiz, pie) {
  const de = recoger('entrenando')
  if (!de || !raiz) return false
  raiz.style.animation = 'none'
  if (pie) pie.style.animation = 'none'
  window.scrollTo(0, desplazada)
  const fila = raiz.querySelector(`[data-fila="w${de.id}"]`)
  const nombre = fila?.querySelector('.entreno-nombre')
  const sitio = caja(nombre)
  const aLaVista = sitio && sitio.y > 0 && sitio.y < window.innerHeight
  crece(raiz.querySelector('.entreno-cab'), de.cabecera)
  animar(raiz.querySelector('.entreno-lista'), [{ opacity: 0 }, { opacity: 1 }], { ms: 200 })
  if (de.nuevo && fila) {
    animar(fila, [{ opacity: 0, transform: 'translateY(-18px)' }, { opacity: 1, transform: 'none' }], { espera: 140 })
  } else if (aLaVista && de.nombre && de.texto === nombre.textContent) {
    volar(de.texto, { ...de.nombre, px: 34, color: getComputedStyle(raiz.querySelector('.entreno-cab')).color }, { ...sitio, ...letra(nombre) }, nombre)
  }
  const boton = pie?.querySelector('.entreno-botones')
  const hasta = caja(boton)
  if (de.boton && hasta) animar(boton, [{ transform: `translateY(${de.boton.y - hasta.y}px)` }, { transform: 'none' }])
  return true
}
