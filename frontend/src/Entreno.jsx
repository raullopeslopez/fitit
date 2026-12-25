import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'

import Aviso, { botonDe } from './Aviso.jsx'
import CabeceraColor from './CabeceraColor.jsx'
import Menu from './Menu.jsx'
import { cifraDe, cuantos, detalleDe, fechaDe, haceCuanto, historial, nombreEntreno } from './daysHistory.js'
import { foodDayIso } from './food.js'
import { sigueEnCurso } from './format.js'
import { Micro } from './iconosEntreno.jsx'
import { animar } from './muelles.js'
import { anotarLista, olvidarPaso, volver } from './pasoEntreno.js'
import { tap } from './platform/haptics.js'
import { isKnownOffline } from './platform/network.js'
import { canRecord } from './platform/recorder.js'
import { EntrenosSkeleton, useWaitFlag } from './Skeleton.jsx'
import { useEntrenos } from './useEntrenos.js'
import { useMovimientoLista } from './useMovimientoLista.js'

// La pestaña Entreno (DESIGN.md → «Entreno», #526): cuánto hace de cada cosa,
// tus entrenos y, abajo, apuntar. Lo que se toca mientras entrenas está en
// Entrenando.jsx.

// Lo que hay que mantener pulsada una fila para que salga su menú.
const PULSACION_MS = 450
const NO_ABRE = 'No se ha podido abrir. Inténtalo otra vez'

const haceDias = (hoy, n) => {
  const [y, m, d] = hoy.split('-').map(Number)
  return new Date(Date.UTC(y, m - 1, d - n)).toISOString().slice(0, 10)
}
const enCaja = (el) => {
  const { top, bottom, left, right } = el.getBoundingClientRect()
  return { top, bottom, left, right }
}

export default function Entreno({ onAbrir, onApuntar, onRepetir, onIr }) {
  const e = useEntrenos()
  const { entrenos, estado, aviso, setAviso } = e
  const hoy = foodDayIso()
  const h = useMemo(() => (entrenos ? historial(entrenos, hoy) : null), [entrenos, hoy])
  const deHoy = entrenos?.find((w) => w.date === hoy) ?? null
  const [abiertos, setAbiertos] = useState(() => new Set())
  // { tipo: 'dia' | 'fila', ancla, w }
  const [menu, setMenu] = useState(null)
  const [ocupado, setOcupado] = useState(false)
  const raiz = useRef(null)
  const cabecera = useRef(null)
  const lista = useRef(null)
  const pie = useRef(null)
  const fecha = useRef(null)
  const vivo = useRef(true)

  useMovimientoLista(lista, cabecera)
  useLayoutEffect(() => {
    volver(raiz.current, pie.current)
  }, [])
  useEffect(() => {
    vivo.current = true
    return () => {
      vivo.current = false
    }
  }, [])

  const esperando = useWaitFlag(!entrenos && estado === 'cargando')

  // Todo lo que abre Entrenando pasa por aquí: se anota de dónde sale, y si no
  // se puede abrir, se dice.
  async function abrir(que, fila = null) {
    if (ocupado) return
    setOcupado(true)
    setMenu(null)
    try {
      await e.confirmar()
      anotarLista(fila)
      await que()
    } catch {
      olvidarPaso()
      setAviso({ texto: isKnownOffline() ? 'Sin conexión no se puede empezar un entreno' : NO_ABRE })
    } finally {
      if (vivo.current) setOcupado(false)
    }
  }
  const apuntar = (extra) => abrir(() => (deHoy ? onAbrir(deHoy.id, deHoy, extra) : onApuntar(hoy, extra)))
  const apuntarDe = (dia) => {
    const suyo = entrenos?.find((w) => w.date === dia)
    return abrir(() => (suyo ? onAbrir(suyo.id, suyo) : onApuntar(dia)))
  }

  function elegirFecha() {
    setMenu(null)
    try {
      fecha.current.showPicker()
    } catch {
      // Sin selector propio, el campo se abre con el foco.
      fecha.current.focus()
      fecha.current.click()
    }
  }

  const plegar = (key) =>
    setAbiertos((antes) => {
      const ahora = new Set(antes)
      if (!ahora.delete(key)) ahora.add(key)
      return ahora
    })

  const fila = (w) => (
    <Fila
      key={w.id}
      w={w}
      hoy={hoy}
      onAbrir={(el) => abrir(() => onAbrir(w.id, w), el)}
      onMenu={(el) => {
        tap()
        setMenu({ tipo: 'fila', w, ancla: enCaja(el) })
      }}
    />
  )
  const pliegue = (key, nombre, n, dentro) => {
    const abierto = abiertos.has(key)
    return [
      <li key={key} data-fila={key}>
        <button type="button" className="entreno-mes" aria-expanded={abierto} onClick={() => plegar(key)}>
          <span>{nombre}</span>
          <small>{cuantos(n)}</small>
          <Chevron />
        </button>
      </li>,
      ...(abierto ? dentro() : []),
    ]
  }
  const mesPlegado = (m, nombre = m.nombre) => pliegue(m.key, nombre, m.entrenos.length, () => m.entrenos.map(fila))

  const sinRed = isKnownOffline()
  const vacio = entrenos?.length === 0 && estado !== 'cargando'
  const boton = !deHoy ? 'Apuntar entreno' : sigueEnCurso(deHoy) ? 'Seguir' : 'Añadir algo más'
  const otroDia = (
    <button
      type="button"
      className="entreno-enlace"
      aria-haspopup="menu"
      onClick={(ev) => setMenu({ tipo: 'dia', ancla: enCaja(ev.currentTarget) })}
    >
      Apuntar otro día
    </button>
  )

  return (
    <>
      <section ref={raiz} className="rep entreno">
        <CabeceraColor tono="tomate" className="entreno-cab">
          <div ref={cabecera} className="entreno-titulo">
            <h1>Entreno</h1>
            <button type="button" className="entreno-enlace" onClick={() => onIr('ejercicio')}>
              Ejercicios
            </button>
          </div>
          <Cuanto dias={haceCuanto(entrenos ?? [], hoy)} onAbrir={() => onIr('musculos')} />
        </CabeceraColor>

        <div ref={lista} className="entreno-lista">
          {entrenos && estado === 'sinred' && <p className="entreno-estado">Sin conexión</p>}
          {entrenos && estado === 'fallo' && (
            <p className="entreno-estado">
              No se ha podido actualizar
              <button type="button" className="entreno-enlace" onClick={e.pedir}>
                Reintentar
              </button>
            </p>
          )}
          {!entrenos && estado !== 'cargando' && (
            <div className="entreno-vacio">
              <p>{estado === 'sinred' ? 'Sin conexión' : 'No se han podido cargar tus entrenos'}</p>
              <button type="button" className="entreno-enlace" onClick={e.pedir}>
                Reintentar
              </button>
            </div>
          )}
          {esperando && !entrenos && <EntrenosSkeleton />}
          {vacio && (
            <div className="entreno-vacio">
              <p>Di lo que has hecho y queda apuntado.</p>
              <p className="es-ejemplo">«Dominadas cuatro de ocho, remo cuatro de diez con cuarenta y cinco»</p>
              {otroDia}
            </div>
          )}
          {h?.abiertos.map((m, i) => (
            <section key={m.key} aria-labelledby={`mes-${m.key}`}>
              <div className="entreno-rotulo">
                <h2 id={`mes-${m.key}`}>
                  {m.nombre} · {cuantos(m.entrenos.length)}
                </h2>
                {i === 0 && otroDia}
              </div>
              <ul className="entreno-grupo">{m.entrenos.map(fila)}</ul>
            </section>
          ))}
          {h && h.meses.length + h.anos.length > 0 && (
            <section aria-labelledby="entreno-antes">
              <div className="entreno-rotulo">
                <h2 id="entreno-antes">Antes</h2>
              </div>
              <ul className="entreno-grupo">
                {h.meses.map((m) => mesPlegado(m))}
                {h.anos.map((a) => pliegue(a.key, a.nombre, a.n, () => a.meses.map((m) => mesPlegado(m, m.conAno))))}
              </ul>
            </section>
          )}
        </div>
      </section>

      <div ref={pie} className="entreno-pie">
        <div className="entreno-pie-dentro">
          {aviso && <Aviso key={aviso.texto} texto={aviso.texto} boton={botonDe(aviso)} onBoton={aviso.deshacer} />}
          <div className="entreno-botones">
            <button
              type="button"
              className={`entreno-apuntar${boton === 'Añadir algo más' ? ' es-gris' : ''}`}
              aria-disabled={ocupado}
              onClick={() => apuntar()}
            >
              {boton}
            </button>
            <button
              type="button"
              className="entreno-micro"
              aria-label={sinRed ? 'Dictar necesita conexión' : 'Dictar entreno'}
              disabled={sinRed || !canRecord()}
              onClick={() => apuntar({ dictar: true })}
            >
              <Micro />
            </button>
          </div>
        </div>
        <input
          ref={fecha}
          type="date"
          className="entreno-elegir"
          aria-label="Fecha del entreno"
          tabIndex={-1}
          max={hoy}
          onChange={(ev) => ev.target.value && ev.target.value <= hoy && apuntarDe(ev.target.value)}
        />
      </div>

      {menu?.tipo === 'dia' && (
        <Menu
          label="Apuntar otro día"
          ancla={menu.ancla}
          lado="derecha"
          onCerrar={() => setMenu(null)}
          opciones={[
            { texto: 'Ayer', hacer: () => apuntarDe(haceDias(hoy, 1)) },
            { texto: 'Anteayer', hacer: () => apuntarDe(haceDias(hoy, 2)) },
            { texto: 'Elegir fecha…', hacer: elegirFecha },
          ]}
        />
      )}
      {menu?.tipo === 'fila' && (
        <Menu
          label={nombreEntreno(menu.w)}
          ancla={menu.ancla}
          onCerrar={() => setMenu(null)}
          opciones={[
            ...(menu.w.sets.length && menu.w.date !== hoy
              ? [{ texto: 'Repetir hoy', hacer: () => abrir(() => onRepetir(menu.w)) }]
              : []),
            {
              texto: 'Borrar',
              peligro: true,
              hacer: () => {
                setMenu(null)
                e.borrar(menu.w)
              },
            },
          ]}
        >
          <div
            className="entreno-alzada"
            aria-hidden="true"
            style={{ top: menu.ancla.top, left: menu.ancla.left, width: menu.ancla.right - menu.ancla.left }}
          >
            <Datos w={menu.w} hoy={hoy} />
          </div>
        </Menu>
      )}
    </>
  )
}

// ── Cuánto hace ────────────────────────────────────────────────────────────
// Lo que había la última vez que se pintó: si al volver ha cambiado, la cifra
// nueva entra desde abajo.
let vistos = {}
function Cuanto({ dias, onAbrir }) {
  const cifra = (n) => (n == null ? '—' : n === 0 ? 'hoy' : n === 1 ? 'ayer' : `${n} días`)
  const cifras = useRef({})
  const clave = dias.map((d) => d.dias).join()
  useLayoutEffect(() => {
    for (const { familia, dias: n } of dias) {
      if (vistos[familia] != null && n != null && vistos[familia] !== n) {
        animar(cifras.current[familia], [{ opacity: 0, transform: 'translateY(100%)' }, { opacity: 1, transform: 'none' }], { espera: 140 })
      }
    }
    vistos = Object.fromEntries(dias.map((d) => [d.familia, d.dias]))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [clave])
  return (
    <button type="button" className="entreno-cuanto" onClick={onAbrir}>
      <span className="visually-hidden">Por músculo. </span>
      {dias.map(({ familia, dias: n }) => (
        <span key={familia}>
          {n > 1 ? `${familia}, hace` : familia}{' '}
          <b>
            <i ref={(el) => (cifras.current[familia] = el)}>{cifra(n)}</i>
          </b>{' '}
        </span>
      ))}
    </button>
  )
}

// ── Una fila ───────────────────────────────────────────────────────────────
function Datos({ w, hoy }) {
  const [dow, num] = fechaDe(w.date, hoy)
  const detalle = detalleDe(w)
  return (
    <>
      <span className="entreno-fecha">
        {dow} <b>{num}</b>
      </span>
      <span className="entreno-que">
        <span className="entreno-nombre">{nombreEntreno(w)}</span>
        {(w.record || detalle) && (
          <span className="entreno-detalle">
            {w.record && <b>Récord</b>}
            {w.record && detalle && ' · '}
            {detalle}
          </span>
        )}
      </span>
      <span className="entreno-cifra">{cifraDe(w)}</span>
    </>
  )
}

// Tocarla la abre; mantenerla pulsada saca su menú. Android manda además su
// propio «menú contextual» al mantener: es el mismo gesto, y sale una vez.
function Fila({ w, hoy, onAbrir, onMenu }) {
  const reloj = useRef(null)
  const salio = useRef(false)
  const soltar = () => clearTimeout(reloj.current)
  useEffect(() => soltar, [])
  const sacar = (el) => {
    soltar()
    if (salio.current) return
    salio.current = true
    onMenu(el)
  }
  return (
    <li data-fila={`w${w.id}`}>
      <button
        type="button"
        className="entreno-fila"
        onPointerDown={(ev) => {
          const el = ev.currentTarget
          salio.current = false
          soltar()
          if (ev.button === 0) reloj.current = setTimeout(() => sacar(el), PULSACION_MS)
        }}
        onPointerUp={soltar}
        onPointerLeave={soltar}
        onPointerCancel={soltar}
        onContextMenu={(ev) => {
          ev.preventDefault()
          sacar(ev.currentTarget)
        }}
        onKeyDown={() => {
          salio.current = false
        }}
        onClick={(ev) => {
          // El click con el que se suelta una pulsación larga no abre nada.
          if (salio.current && ev.detail !== 0) {
            salio.current = false
            return
          }
          salio.current = false
          onAbrir(ev.currentTarget)
        }}
      >
        <Datos w={w} hoy={hoy} />
      </button>
    </li>
  )
}

const Chevron = () => (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M9.5 6l6 6-6 6" />
  </svg>
)
