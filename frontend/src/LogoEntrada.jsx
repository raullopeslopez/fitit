import { useLayoutEffect, useRef } from 'react'

import { ESCALA, espera, forma, REPOSO } from './arranque.js'
import Letra from './Letra.jsx'
import { ANCHO, LETRAS, PUNTOS } from './marca.js'
import { pintaLetras, pintaPuntos } from './pintaLogo.js'

// El logo de la pantalla de entrar (DESIGN.md → Marca → Entrar): grande al abrir,
// arriba cuando hay que escribir y, mientras contesta el servidor, con los dos
// puntos pasándose el turno. La cuenta de los puntos es la del arranque; aquí se
// decide dónde va el logo y se pinta.

const DURA_SITIO = 340
const DURA_VUELTA = 380
// Px por unidad de letra, arriba.
const K_ARRIBA = 0.3
// Lo que suben los puntos por encima del centro al botar, con su aire.
const TECHO = 330

const limita = (v) => Math.max(0, Math.min(1, v))
const suave = (t) => (1 - Math.cos(Math.PI * limita(t))) / 2
const mezcla = (a, b, t) => a + (b - a) * t
const entre = (a, b, t) => Object.fromEntries(Object.keys(b).map((c) => [c, mezcla(a[c], b[c], t)]))
const quiereQuieto = () =>
  typeof window.matchMedia === 'function' && window.matchMedia('(prefers-reduced-motion: reduce)').matches
// jsdom no maqueta: allí el logo está, pero no se coloca.
const animable = () => typeof Element.prototype.animate === 'function'

// Dónde va el logo ahora mismo, en px de la pantalla: su centro y su escala.
function mide(hueco, arriba) {
  const pantalla = hueco.closest('.entrar')
  const [ancho, alto] = [pantalla.clientWidth, pantalla.clientHeight]
  const [techo, fondo] = [hueco.offsetTop, hueco.offsetTop + hueco.offsetHeight]
  const k = arriba ? K_ARRIBA : Math.min(ESCALA, (ancho - 48) / ANCHO, fondo / (TECHO + 120))
  const y = arriba ? (techo + fondo) / 2 : Math.min(alto * 0.377, fondo - 100 * k - 16)
  return { x: ancho / 2, y, k }
}

export default function LogoEntrada({ arriba = false, rodando = false }) {
  const hueco = useRef(null)
  const motor = useRef(null)

  useLayoutEffect(() => {
    const h1 = hueco.current
    if (!h1 || !animable()) return undefined
    const palabra = h1.querySelector('[data-palabra]')
    const [letras, puntos] = ['[data-letra]', '[data-punto]'].map((q) => [...h1.querySelectorAll(q)])
    const quieto = quiereQuieto()

    const sitioEn = (m, t) => entre(m.de, m.a, quieto ? 1 : suave((t - m.tSitio) / DURA_SITIO))
    const puntosEn = (m, t) => {
      if (quieto) return REPOSO
      if (m.rueda) return espera((t - m.tPuntos) / 1000)
      // De vuelta, cada uno a una i: el de más a la izquierda, a la primera.
      const v = suave((t - m.tPuntos) / DURA_VUELTA)
      const casa = m.antes.puntos[0].x <= m.antes.puntos[1].x ? [0, 1] : [1, 0]
      return {
        puntos: m.antes.puntos.map((p, j) => entre(p, REPOSO.puntos[casa[j]], v)),
        cede: m.antes.cede.map((c) => c * (1 - v)),
      }
    }

    const ahora = performance.now()
    const sitio = mide(h1, arriba)
    const ya = motor.current
    const m = ya
      ? { de: sitioEn(ya, ahora), a: sitio, tSitio: ahora, antes: puntosEn(ya, ahora), tPuntos: ya.rueda === rodando ? ya.tPuntos : ahora, rueda: rodando }
      : { de: sitio, a: sitio, tSitio: -1e6, antes: REPOSO, tPuntos: rodando ? ahora : -1e6, rueda: rodando }
    motor.current = m

    const pinta = (t) => {
      const { x, y, k } = sitioEn(m, t)
      const e = puntosEn(m, t)
      palabra.setAttribute('transform', `translate(${x} ${y}) scale(${k}) translate(${-ANCHO / 2} 0)`)
      pintaLetras(letras, e.cede.map(forma))
      pintaPuntos(puntos, e.puntos)
      return !quieto && (m.rueda || t - m.tSitio < DURA_SITIO || t - m.tPuntos < DURA_VUELTA)
    }

    let turno = 0
    const cuadro = () => {
      // Un cuadro de más al acabar, para dejarlo exactamente en su sitio.
      const sigue = pinta(performance.now())
      turno = sigue ? requestAnimationFrame(cuadro) : 0
      if (!sigue) pinta(Infinity)
    }
    cuadro()

    // Girar el móvil o cambiar la letra del sistema mueve el hueco, no el logo.
    const mira = new ResizeObserver(() => {
      const otro = mide(h1, arriba)
      if (Object.keys(otro).every((c) => Math.abs(otro[c] - m.a[c]) < 0.01)) return
      m.de = otro
      m.a = otro
      if (!turno) cuadro()
    })
    mira.observe(h1)
    mira.observe(h1.closest('.entrar'))
    return () => {
      cancelAnimationFrame(turno)
      mira.disconnect()
    }
  }, [arriba, rodando])

  return (
    <h1 ref={hueco} className="entrar-logo" aria-label="fitit">
      <svg className="entrar-escena" aria-hidden="true" focusable="false">
        <g data-palabra="">
          <g className="entrar-letras">
            {LETRAS.map((letra) => (
              <Letra key={letra.x} letra={letra} data-letra="" />
            ))}
          </g>
          {PUNTOS.map((x) => (
            <circle key={x} data-punto="" className="entrar-punto" r="0" />
          ))}
        </g>
      </svg>
    </h1>
  )
}
