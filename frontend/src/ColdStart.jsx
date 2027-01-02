import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'

import { ESCALA, escena, escenaQuieta, FUNDIDO, QUIETO } from './arranque.js'
import { cardsForBoot, ESCAPE_AFTER_MS, FICHA_AFTER_MS, progressPct, ROTATE_MS } from './coldstart.js'
import Letra from './Letra.jsx'
import { ANCHO, LETRAS, PUNTOS } from './marca.js'
import { muscleColor } from './muscles.js'
import { pintaLetras, pintaPuntos } from './pintaLogo.js'
import { getRestSeconds } from './prefs.js'
import { ponTono } from './theme.js'

// Fine enough for a 4px bar to move without a repaint per frame.
const TICK_MS = 250
// Lo que ocupa el nombre con un poco de aire a los lados, en px.
const ANCHO_ESCENA = ANCHO * ESCALA + 32
// Con algo que leer debajo, el nombre se encoge para que los puntos no se salgan
// por arriba al botar.
const ENCOGE = 0.8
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
//   probing  la F del icono, quieta: casi siempre no se ve más que esto
//   waiting  el servidor tarda: sale el nombre, sus dos puntos se pasan el
//            turno y, si sigue, tu última sesión y tus marcas debajo
//   failed   se acabó la paciencia: el nombre quieto y las dos salidas
//   ready / local   hay app debajo: se abre desde un punto, y `onFin`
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

  // index.html deja la página en naranja para que no haya un fogonazo antes de
  // esta capa. Ya está puesta: el fondo vuelve a ser el de la app.
  useLayoutEffect(() => {
    document.documentElement.style.background = ''
  }, [])

  // La hora y la batería, legibles sobre naranja también con el tema oscuro.
  useEffect(() => ponTono('naranja'), [])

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
      className={`arranque sobre-naranja${lista ? ' is-saliendo' : ''}`}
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
  return (
    <svg className="arranque-escena" role="img" aria-label="fitit">
      <g data-palabra fill="var(--tinta)">
        {LETRAS.map((letra) => (
          <Letra key={letra.x} letra={letra} data-letra="" />
        ))}
        {PUNTOS.map((x) => (
          <circle key={x} data-punto="" r="0" />
        ))}
      </g>
    </svg>
  )
}

function useAnimacion(raiz, estado, attempt) {
  useLayoutEffect(() => {
    const capa = raiz.current
    if (!capa || !animable()) return undefined
    const [svg, palabra] = ['svg', '[data-palabra]'].map((q) => capa.querySelector(q))
    const [letras, puntos] = ['[data-letra]', '[data-punto]'].map((q) => [...capa.querySelectorAll(q)])
    const quieta = quiereQuieto()

    const pinta = (e, { ancho, alto, k, dy }) => {
      const cy = alto / 2 + dy * (1 - e.recogido)
      svg.style.transform = `translateY(${cy - alto / 2}px)`
      palabra.setAttribute('transform', `scale(${k}) translate(${-ANCHO / 2} 0)`)
      pintaLetras(letras, e.letras)
      pintaPuntos(puntos, e.puntos)
      // La capa se abre: todo menos el círculo por el que ya se ve la app.
      const a = e.agujero && e.agujero.r * k
      capa.style.clipPath = a
        ? `path(evenodd, "M0 0H${ancho}V${alto}H0Z M${ancho / 2 - a} ${cy + e.agujero.y * k}a${a} ${a} 0 1 0 ${2 * a} 0a${a} ${a} 0 1 0 ${-2 * a} 0Z")`
        : ''
    }

    const t0 = performance.now()
    let listo = Infinity
    let ficha = Infinity
    let id = 0
    let parado = false
    const cuadro = (ahora) => {
      const { lista, fallo, conFicha, onFin } = estado.current
      // Un segundo intento sigue por donde iba, sin volver a esperar quieto.
      const t = (ahora - t0) / 1000 + (attempt > 0 ? QUIETO : 0)
      if (lista && listo === Infinity) listo = Math.max(0, t)
      if (conFicha && ficha === Infinity) ficha = t
      // Al entrar sin conexión desde el error, el logo sigue quieto mientras se va.
      parado = quieta || fallo || (parado && lista)
      const [ancho, alto] = [capa.clientWidth, capa.clientHeight]
      const sube = ficha === Infinity ? 0 : parado ? 1 : (1 - Math.cos(Math.PI * Math.min(1, (t - ficha) / 0.6))) / 2
      const k = ESCALA * Math.min(1, ancho / ANCHO_ESCENA) * (1 - (1 - ENCOGE) * sube)
      const medidas = { ancho, alto, k, dy: (alturaLogo() - alto / 2) * sube }
      const radio = (Math.hypot(ancho, alto) * 1.1) / k

      // Si no dio tiempo a moverse, o no hay que moverse, un fundido corto.
      const funde = parado || listo < QUIETO
      const e = parado ? escenaQuieta() : escena(t, funde ? Infinity : listo, radio)
      pinta(e, medidas)
      if (lista && funde) capa.style.opacity = Math.max(0, 1 - (t - listo) / FUNDIDO)
      if (lista && (funde ? t - listo >= FUNDIDO : e.fin)) onFin?.()
      else id = requestAnimationFrame(cuadro)
    }
    cuadro(performance.now())
    return () => cancelAnimationFrame(id)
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
