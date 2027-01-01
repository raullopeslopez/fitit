import { useLayoutEffect, useRef } from 'react'

// El movimiento de Entrenando (DESIGN.md → «Entrenando» → Movimiento): muelles,
// no curvas. El que llega y se queda, el que llega con un poco de vida, para lo
// que celebra, y el que rebota, para lo que se despliega en el Plan semanal.
//
// Cada animación parte de donde la cosa **está**, no de donde estaba: se puede
// interrumpir. Con «reducir movimiento» nada se desplaza; lo que aparece o se va
// se funde. Sin motor de animaciones (jsdom), no hace nada.

function muelle(rebote) {
  const amortigua = 1 - rebote
  const w = 2 * Math.PI
  const puntos = []
  for (let i = 0; i <= 28; i += 1) {
    const t = (i / 28) * (rebote ? 1.5 : 1.15)
    let x
    if (amortigua >= 1) x = 1 - (1 + w * t) * Math.exp(-w * t)
    else {
      const d = w * Math.sqrt(1 - amortigua ** 2)
      x = 1 - Math.exp(-amortigua * w * t) * (Math.cos(d * t) + ((amortigua * w) / d) * Math.sin(d * t))
    }
    puntos.push(i === 28 ? 1 : Number(x.toFixed(4)))
  }
  return `linear(${puntos.join(', ')})`
}

export const CALMA = muelle(0)
export const VIVO = muelle(0.2)
// Lo que se despliega en el Plan semanal: se pasa un 7 % y vuelve. Aprobado en vídeo el 2027-01-01.
export const REBOTE = muelle(0.35)

export const quieto = () =>
  typeof window.matchMedia === 'function' && window.matchMedia('(prefers-reduced-motion: reduce)').matches

export function animar(el, cuadros, { ms = 320, curva = CALMA, espera = 0, sale = false } = {}) {
  if (typeof el?.animate !== 'function') return null
  let opciones = { duration: ms, easing: curva, delay: espera, fill: sale ? 'forwards' : 'backwards' }
  let pasos = cuadros
  if (quieto()) {
    if (!sale && cuadros[0].opacity === undefined) return null
    pasos = sale ? [{ opacity: 1 }, { opacity: 0 }] : [{ opacity: 0 }, { opacity: 1 }]
    opciones = { ...opciones, duration: 140, easing: 'linear', delay: 0 }
  }
  try {
    return el.animate(pasos, opciones)
  } catch {
    // Un WebView que no conoce `linear()`.
    return el.animate(pasos, { ...opciones, easing: 'ease-out' })
  }
}

// Lo que un elemento está desplazado ahora mismo por una animación en marcha.
export function desplazado(el) {
  const t = getComputedStyle(el).transform
  return t && t !== 'none' && typeof DOMMatrix === 'function' ? new DOMMatrix(t).m42 : 0
}

// Lo que se abre en su sitio crece hasta su alto nuevo, destapando lo de dentro, y
// lo de debajo lo sigue porque es su propio alto el que cambia: nada se pisa.
// Devuelve cómo medirlo justo antes, si ha podido crecer por su cuenta. Si cambia
// otra vez a medio camino, sigue desde donde va.
export function useCrece(ref, estado, opciones) {
  const alto = useRef(null)
  const visto = useRef(estado)
  const marcha = useRef(null)
  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    const cambia = visto.current !== estado
    // Creciendo, su alto no es el suyo: ya se medirá al llegar.
    if (!cambia && marcha.current) return
    let antes = alto.current
    if (marcha.current) {
      antes = el.offsetHeight
      marcha.current.cancel()
      marcha.current = null
    }
    visto.current = estado
    alto.current = el.offsetHeight
    if (!cambia || antes == null || Math.abs(antes - alto.current) < 2) return
    const a = animar(el, [{ height: `${antes}px` }, { height: `${alto.current}px` }], opciones)
    if (!a) return
    marcha.current = a
    el.style.overflow = 'clip'
    const soltar = () => {
      if (marcha.current !== a && marcha.current) return
      marcha.current = null
      el.style.overflow = ''
      alto.current = el.offsetHeight
    }
    a.finished.then(soltar, soltar)
  })
  return () => (alto.current = ref.current?.offsetHeight ?? null)
}
