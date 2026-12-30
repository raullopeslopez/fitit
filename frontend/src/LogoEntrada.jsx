import { useEffect, useId, useLayoutEffect, useRef } from 'react'

import { altoLetra, CENTRO_Y, PARADO, preparaViajes, rodando as discoRodando } from './arranque.js'
import Letra from './Letra.jsx'
import { ANCHO, BORDE_PLATO, LETRAS, PESA, PLATO, PUNTO, RADIO } from './marca.js'

// El logo de la pantalla de entrar (DESIGN.md → Marca → Entrar): grande al abrir,
// arriba cuando hay que escribir y, mientras contesta el servidor, con el disco
// rodando por encima de las letras y pintándolas a su paso. La cuenta del disco
// es la del arranque; aquí se decide dónde va el logo y se pinta.

const DURA_SITIO = 340
const DURA_VUELTA = 380
// Px por unidad de letra: rodando, que el disco quepa a los dos lados, y arriba.
const K_RODANDO = 0.118
const K_ARRIBA = 0.1
// Parado, el logo se centra con su disco; rodando, por las letras.
const DESCENTRE = (RADIO - PARADO.x) / 2
const ANCHO_LOGO = ANCHO + 2 * DESCENTRE

const limita = (v) => Math.max(0, Math.min(1, v))
const suave = (t) => (1 - Math.cos(Math.PI * limita(t))) / 2
const mezcla = (a, b, t) => a + (b - a) * t
const entre = (a, b, t) => Object.fromEntries(Object.keys(b).map((c) => [c, mezcla(a[c], b[c], t)]))
const quiereQuieto = () =>
  typeof window.matchMedia === 'function' && window.matchMedia('(prefers-reduced-motion: reduce)').matches
// jsdom no maqueta: allí el logo está, pero no se coloca.
const animable = () => typeof Element.prototype.animate === 'function'

// Dónde va el logo ahora mismo, en px de la pantalla: su centro y su escala.
function mide(hueco, arriba, rueda) {
  const pantalla = hueco.closest('.entrar')
  const [ancho, alto] = [pantalla.clientWidth, pantalla.clientHeight]
  const [techo, fondo] = [hueco.offsetTop, hueco.offsetTop + hueco.offsetHeight]
  const cabe = Math.min(ancho - 48, 400) / ANCHO_LOGO
  let k = arriba ? K_ARRIBA : Math.min(cabe, (fondo - techo) / 900)
  if (rueda) k = Math.min(k, K_RODANDO, (ancho / 372) * K_RODANDO)
  const y = arriba ? (techo + fondo) / 2 : Math.min(alto * 0.377, fondo - CENTRO_Y * k - 16)
  return { x: ancho / 2 + (rueda ? 0 : DESCENTRE * k), y, k }
}

export default function LogoEntrada({ arriba = false, rodando = false }) {
  const id = useId()
  const hueco = useRef(null)
  const motor = useRef(null)

  // Los viajes del disco se simulan antes de que hagan falta, con todo quieto.
  useEffect(() => {
    const cuando = setTimeout(() => !quiereQuieto() && preparaViajes(), 300)
    return () => clearTimeout(cuando)
  }, [])

  useLayoutEffect(() => {
    const h1 = hueco.current
    if (!h1 || !animable()) return undefined
    const uno = (q) => h1.querySelector(q)
    const letras = [...h1.querySelectorAll('[data-letra]')]
    const [palabra, disco, tapa, luz, sombra, base, rastro] = ['palabra', 'disco', 'tapa', 'luz', 'sombra', 'base', 'rastro'].map((q) => uno(`[data-${q}]`))
    const quieto = quiereQuieto()

    const sitioEn = (m, t) => entre(m.de, m.a, quieto ? 1 : suave((t - m.tSitio) / DURA_SITIO))
    const discoEn = (m, t) => {
      if (quieto) return PARADO
      if (m.rueda) return discoRodando((t - m.tDisco) / 1000)
      // De vuelta a su sitio desde donde le pilló, por el lado corto.
      const giro = ((m.disco.giro % 360) + 360) % 360
      return entre({ ...m.disco, giro }, { ...PARADO, giro: giro < 180 ? 0 : 360 }, suave((t - m.tDisco) / DURA_VUELTA))
    }

    const ahora = performance.now()
    const sitio = mide(h1, arriba, rodando)
    const antes = motor.current
    const m = antes
      ? { de: sitioEn(antes, ahora), a: sitio, tSitio: ahora, disco: discoEn(antes, ahora), tDisco: antes.rueda === rodando ? antes.tDisco : ahora, rueda: rodando }
      : { de: sitio, a: sitio, tSitio: -1e6, disco: PARADO, tDisco: rodando ? ahora : -1e6, rueda: rodando }
    motor.current = m

    const pinta = (t) => {
      const { x, y, k } = sitioEn(m, t)
      const d = discoEn(m, t)
      const r = RADIO * k
      const aqui = `translate(${x + (d.x - ANCHO / 2) * k} ${y + (CENTRO_Y - d.y) * k})`
      const seVe = m.rueda && !quieto
      palabra.setAttribute('transform', `translate(${x - (ANCHO / 2) * k} ${y + CENTRO_Y * k}) scale(${k} ${-k})`)
      disco.setAttribute('transform', `${aqui} rotate(${d.giro}) scale(${r / 100})`)
      tapa.setAttribute('transform', `${aqui} scale(${r})`)
      luz.setAttribute('x', (m.rueda ? d.x : m.disco.x) - 5810)
      sombra.setAttribute('x', d.x - 5810)
      // La máscara, sólo mientras rueda: quieto, el nombre va nítido.
      if (seVe) base.setAttribute('mask', `url(#${id}s)`)
      else base.removeAttribute('mask')
      rastro.setAttribute('opacity', m.rueda ? 1 : 1 - suave((t - m.tDisco) / DURA_VUELTA))
      letras.forEach((g, i) => {
        const n = i % LETRAS.length
        const alto = seVe ? altoLetra(n, d) : 1
        g.setAttribute('transform', `translate(${LETRAS[n].x} 0) scale(1 ${alto})`)
        // El punto de la i baja con su letra, pero sigue redondo.
        g.querySelector('circle')?.setAttribute('transform', `translate(0 ${PUNTO.y}) scale(1 ${1 / alto}) translate(0 ${-PUNTO.y})`)
      })
      return seVe || (!quieto && (t - m.tSitio < DURA_SITIO || t - m.tDisco < DURA_VUELTA))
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
      const otro = mide(h1, arriba, rodando)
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
  }, [arriba, rodando, id])

  const letras = LETRAS.map((letra) => <Letra key={letra.x} letra={letra} data-letra="" />)
  const paradas = (color) =>
    [
      [0, 1],
      [0.9367, 1],
      [0.9683, 0.5],
      [1, 0],
    ].map(([donde, cuanto]) => <stop key={donde} offset={donde} stopColor={color} stopOpacity={cuanto} />)
  const zona = { maskUnits: 'userSpaceOnUse', x: -2000, y: -500, width: 6000, height: 2000 }
  const franja = { x: -9000, y: -500, width: 6000, height: 2000 }

  return (
    <h1 ref={hueco} className="entrar-logo" aria-label="fitit">
      <svg className="entrar-escena" aria-hidden="true" focusable="false">
        <defs>
          <linearGradient id={`${id}b`}>{paradas('#fff')}</linearGradient>
          <linearGradient id={`${id}n`}>{paradas('#000')}</linearGradient>
          {/* Lo que el disco ya ha pisado: ahí se ve el rastro y no la letra. */}
          <mask id={`${id}l`} {...zona}>
            <rect data-luz="" {...franja} fill={`url(#${id}b)`} />
          </mask>
          <mask id={`${id}s`} {...zona}>
            <rect x="-2000" y="-500" width="6000" height="2000" fill="#fff" />
            <rect data-sombra="" {...franja} fill={`url(#${id}n)`} />
          </mask>
        </defs>
        <g data-palabra="">
          <g data-base="" className="entrar-letras">
            {letras}
          </g>
          <g data-rastro="" className="entrar-rastro" mask={`url(#${id}l)`} opacity="0">
            {letras}
          </g>
        </g>
        {/* Detrás del disco, para que no se vean las letras por las asas. */}
        <circle data-tapa="" className="entrar-tapa" r=".98" />
        <g data-disco="">
          <path className="entrar-pesa" d={PESA} fillRule="evenodd" />
          <path className="entrar-plato" d={PLATO} />
          <path className="entrar-borde" d={BORDE_PLATO} />
        </g>
      </svg>
    </h1>
  )
}
