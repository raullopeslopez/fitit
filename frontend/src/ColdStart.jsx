import { useEffect, useId, useLayoutEffect, useMemo, useRef, useState } from 'react'

import { CENTRO_Y, escena, escenaQuieta, FUNDIDO, preparaViajes, QUIETO } from './arranque.js'
import { cardsForBoot, ESCAPE_AFTER_MS, FICHA_AFTER_MS, progressPct, ROTATE_MS } from './coldstart.js'
import { ANCHO, DISCO, LETRAS, PUNTO } from './marca.js'
import { muscleColor } from './muscles.js'
import { getRestSeconds } from './prefs.js'
import { ponTono } from './theme.js'
import { Letra } from './Wordmark.jsx'

// Fine enough for a 4px bar to move without a repaint per frame.
const TICK_MS = 250
// Lo que ocupa la palabra con el disco a los lados, en px.
const ANCHO_ESCENA = 372
// Lo que baja el logo por debajo de su centro, más aire hasta la tarjeta.
const BAJO_LOGO = 84

const quiereQuieto = () =>
  typeof window.matchMedia === 'function' && window.matchMedia('(prefers-reduced-motion: reduce)').matches
// jsdom no tiene motor de animación: ahí la pantalla se quita sin más.
const animable = () => typeof Element.prototype.animate === 'function'

// Dónde queda el logo cuando comparte pantalla con algo que leer.
const alturaLogo = () => Math.max(window.innerHeight * 0.2, 140)

// La pantalla de arranque (DESIGN.md → Marca → Arranque). Tapa la app desde el
// primer instante y se quita sola:
//   probing  el disco, quieto: casi siempre no se ve más que esto
//   waiting  el servidor tarda: el disco rueda por «fitit» y, si sigue, tu
//            última sesión y tus marcas debajo
//   failed   se acabó la paciencia: el logo quieto y las dos salidas
//   ready / local   hay app debajo: se abre desde el agujero, y `onFin`
export default function ColdStart({ phase, attempt, onRetry, onLocal, onFin }) {
  const [elapsed, setElapsed] = useState(0)
  const raiz = useRef(null)
  const lista = phase === 'ready' || phase === 'local'
  const fallo = phase === 'failed'

  // A retry starts the wait over: the bar goes back to the left and the cards
  // start again from the session, not halfway through the volume.
  useEffect(() => {
    if (phase !== 'waiting') return undefined
    setElapsed(0)
    const id = setInterval(() => setElapsed((ms) => ms + TICK_MS), TICK_MS)
    return () => clearInterval(id)
  }, [phase, attempt])

  const cards = useMemo(() => cardsForBoot({ restSeconds: getRestSeconds() }), [attempt])
  const conFicha = elapsed >= FICHA_AFTER_MS

  // index.html deja la página en cobalto para que no haya un fogonazo antes de
  // esta capa. Ya está puesta: el fondo vuelve a ser el de la app.
  useLayoutEffect(() => {
    document.documentElement.style.background = ''
  }, [])

  // La hora y la batería, legibles sobre cobalto también con el tema claro.
  useEffect(() => ponTono('cobalto'), [])

  // El bucle lee el estado de aquí: así no se reinicia con cada render.
  const estado = useRef({})
  estado.current = { lista, fallo, conFicha: conFicha || fallo, onFin }
  useAnimacion(raiz, estado, attempt)

  useEffect(() => {
    if (lista && !animable()) estado.current.onFin?.()
  }, [lista])

  const texto = fallo ? (
    <Fallo onRetry={onRetry} onLocal={onLocal} />
  ) : conFicha ? (
    <Ficha cards={cards} elapsed={elapsed} onLocal={onLocal} />
  ) : null

  return (
    <div
      ref={raiz}
      className={`arranque sobre-cobalto${lista ? ' is-saliendo' : ''}`}
      // Not a live region: the cards turn every 4.5 s and a screen reader that
      // announced each one would talk over the user for a minute.
      aria-busy={lista || fallo ? undefined : 'true'}
      aria-hidden={lista ? 'true' : undefined}
    >
      <Escena />
      {texto && (
        <div className="cold" style={{ top: alturaLogo() + BAJO_LOGO }}>
          {texto}
        </div>
      )}
    </div>
  )
}

function Escena() {
  const id = useId()
  const letras = (parte) => LETRAS.map((letra) => <Letra key={letra.x} letra={letra} data-letra={parte} opacity="0" />)
  return (
    <svg className="arranque-escena" role="img" aria-label="fitit">
      <defs>
        {/* La luz del disco: limón hasta donde va, y se deshace en 380 unidades. */}
        <linearGradient id={`${id}g`}>
          <stop offset="0" stopColor="#fff" />
          <stop offset=".9367" stopColor="#fff" />
          <stop offset=".95" stopColor="#fff" stopOpacity=".85" />
          <stop offset=".9683" stopColor="#fff" stopOpacity=".5" />
          <stop offset=".9866" stopColor="#fff" stopOpacity=".15" />
          <stop offset="1" stopColor="#fff" stopOpacity="0" />
        </linearGradient>
        <mask id={`${id}m`} maskUnits="userSpaceOnUse" x="-2000" y="-500" width="6000" height="2000">
          <rect data-luz x="-9000" y="-500" width="6000" height="2000" fill={`url(#${id}g)`} />
        </mask>
      </defs>
      <g data-palabra>
        <g fill="var(--loza)">{letras('loza')}</g>
        <g fill="var(--limon)" mask={`url(#${id}m)`}>
          {letras('limon')}
        </g>
      </g>
      {/* Detrás del disco, para que no se vean las letras por el plato. */}
      <circle data-tapa r=".98" fill="var(--cobalto)" />
      <path data-disco d={DISCO} fill="var(--limon)" fillRule="evenodd" transform="scale(.46)" />
    </svg>
  )
}

function useAnimacion(raiz, estado, attempt) {
  useLayoutEffect(() => {
    const capa = raiz.current
    if (!capa || !animable()) return undefined
    const uno = (q) => capa.querySelector(q)
    const [svg, palabra, luz, tapa, disco] = ['svg', '[data-palabra]', '[data-luz]', '[data-tapa]', '[data-disco]'].map(uno)
    const letras = [...capa.querySelectorAll('[data-letra]')]
    const quieta = quiereQuieto()
    // Los viajes se simulan con el disco aún quieto, y no si la app ya está.
    const prepara = quieta ? 0 : setTimeout(() => !estado.current.lista && preparaViajes(), 300)

    const pinta = (e, { ancho, alto, dy }) => {
      const cy = alto / 2 + dy * (1 - e.recogido)
      svg.style.transform = `translateY(${cy - alto / 2}px)`
      palabra.setAttribute('transform', `translate(${(-ANCHO / 2) * e.k} ${CENTRO_Y * e.k}) scale(${e.k} ${-e.k})`)
      luz.setAttribute('x', e.luz + 190 - 6000)
      const sitio = `translate(${e.disco.x} ${e.disco.y})`
      disco.setAttribute('transform', `${sitio} rotate(${e.disco.giro}) scale(${e.disco.r / 100})`)
      tapa.setAttribute('transform', `${sitio} scale(${e.disco.r})`)
      tapa.setAttribute('opacity', e.agujero > 0 ? 0 : 1)
      letras.forEach((g, i) => {
        const n = i % LETRAS.length
        const { y, alto: h, opacidad } = e.letras[n]
        g.setAttribute('transform', `translate(${LETRAS[n].x} ${y}) scale(1 ${h})`)
        g.setAttribute('opacity', opacidad)
        // El punto de la i baja con su letra, pero sigue redondo.
        g.querySelector('circle')?.setAttribute('transform', `translate(0 ${PUNTO.y}) scale(1 ${1 / h}) translate(0 ${-PUNTO.y})`)
      })
      // La capa se abre: todo menos el círculo por el que ya se ve la app.
      const a = e.agujero
      capa.style.clipPath =
        a > 0
          ? `path(evenodd, "M0 0H${ancho}V${alto}H0Z M${ancho / 2 - a} ${cy}a${a} ${a} 0 1 0 ${2 * a} 0a${a} ${a} 0 1 0 ${-2 * a} 0Z")`
          : ''
    }

    const t0 = performance.now()
    let listo = Infinity
    let ficha = Infinity
    let id = 0
    let parado = false
    const cuadro = (ahora) => {
      const { lista, fallo, conFicha, onFin } = estado.current
      // Un segundo intento sigue por donde rueda, sin volver a esperar quieto.
      const t = (ahora - t0) / 1000 + (attempt > 0 ? QUIETO : 0)
      if (lista && listo === Infinity) listo = Math.max(0, t)
      if (conFicha && ficha === Infinity) ficha = t
      // Al entrar sin conexión desde el error, el logo sigue quieto mientras se va.
      parado = quieta || fallo || (parado && lista)
      const [ancho, alto] = [capa.clientWidth, capa.clientHeight]
      const escala = Math.min(1, ancho / ANCHO_ESCENA)
      const sube = ficha === Infinity ? 0 : parado ? 1 : (1 - Math.cos(Math.PI * Math.min(1, (t - ficha) / 0.6))) / 2
      const medidas = { ancho, alto, dy: (alturaLogo() - alto / 2) * sube }

      // Si no dio tiempo a moverse, o no hay que moverse, un fundido corto.
      const funde = parado || listo < QUIETO
      pinta(parado ? escenaQuieta(escala) : escena(t, funde ? Infinity : listo, { alto, escala }), medidas)
      if (lista && funde) capa.style.opacity = Math.max(0, 1 - (t - listo) / FUNDIDO)
      const fin = lista && (funde ? t - listo >= FUNDIDO : escena(t, listo, { alto, escala }).fin)
      if (fin) onFin?.()
      else id = requestAnimationFrame(cuadro)
    }
    cuadro(performance.now())
    return () => {
      clearTimeout(prepara)
      cancelAnimationFrame(id)
    }
  }, [raiz, estado, attempt])
}

function Fallo({ onRetry, onLocal }) {
  return (
    <>
      <h2 className="cold-fail-title">No hemos podido cargar tu sesión</h2>
      {/* Not `.alert`: red is the app's destructive colour, and a sentence
          whose whole job is to calm you down should not be painted in it. */}
      <p className="cold-note" role="alert">
        Tu historial y tus marcas están intactos: nada de lo que has registrado se pierde.
      </p>
      <div className="cold-actions">
        <button type="button" className="primary btn-full" onClick={onRetry}>
          Volver a intentarlo
        </button>
        <button type="button" className="secondary btn-full" onClick={onLocal}>
          Empezar a registrar ya
        </button>
      </div>
      <p className="hint">
        No pierdas el entreno por esto: apunta las series en el móvil y se suben solas cuando
        vuelva la conexión.
      </p>
    </>
  )
}

function Ficha({ cards, elapsed, onLocal }) {
  const card = cards[Math.floor((elapsed - FICHA_AFTER_MS) / ROTATE_MS) % cards.length]
  const width = `${progressPct(elapsed).toFixed(1)}%`
  return (
    <>
      <section className="card cold-card">
        <span className="cold-kicker">{card.kicker}</span>

        {/* Keyed on the card so React remounts it and the entry animation runs
            again — the fade is what makes a turn read as a turn. */}
        <div className="cold-slide" key={card.id}>
          <h2 className="cold-title">
            {card.muscle ? (
              <span
                className="dot cold-dot"
                style={{ '--chip': muscleColor(card.muscle) }}
                aria-hidden="true"
              />
            ) : null}
            {card.title}
          </h2>
          <p className="cold-text">{card.body}</p>
        </div>

        {card.stat ? (
          <p className={`cold-stat tone-${card.tone}`}>
            <span className="cold-stat-value">{card.stat}</span>
            <span className="cold-stat-label">{card.statLabel}</span>
          </p>
        ) : (
          <p className="cold-stat" />
        )}

        <div className="cold-bar" aria-hidden="true">
          <div className="cold-bar-fill" style={{ width }} />
          <div className="cold-bar-sweep" />
        </div>
      </section>

      <div className="cold-dots" aria-hidden="true">
        {cards.map((c) => (
          <span key={c.id} className={`cold-tick${c.id === card.id ? ' is-on' : ''}`} />
        ))}
      </div>

      {elapsed >= ESCAPE_AFTER_MS ? (
        <div className="cold-escape">
          <p className="hint">Aún preparando tu sesión. Puedes empezar sin esperar.</p>
          <button type="button" className="secondary btn-full" onClick={onLocal}>
            Empezar a registrar ya
          </button>
        </div>
      ) : null}
    </>
  )
}
