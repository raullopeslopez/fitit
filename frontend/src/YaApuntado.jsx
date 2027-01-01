import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { flushSync } from 'react-dom'

import {
  SIN_CAMBIOS, cambiosDe, cantidadDe, deAqui, kcalDe, nombreDe, platosDe, ponCantidad, ponHueso, ponRaciones, quedan, quitar,
} from './apuntadoAjustado.js'
import { ComidaCerrada, ConFlecha, DeshacerFila, Momento, queDice } from './ComidaNueva.jsx'
import { formatMacro } from './food.js'
import { DosPuntas } from './Ingredientes.jsx'
import { animar, useCrece } from './muelles.js'
import { queLleva } from './PlatoDiario.jsx'
import RuedaVertical from './RuedaVertical.jsx'
import { usePulsacion } from './usePulsacion.js'

// Una comida ya apuntada (#562). Cerrada, una línea con sus kcal; abierta, la misma
// tarjeta que lo que toca (PorApuntar.jsx): la cifra cambia cuánto, el nombre la
// mueve o la quita, y al pie, la comida entera. No hay «Guardar»: cerrar guarda, y
// la línea dice unos segundos qué se deshace.

const COMIDAS = [['desayuno', 'Desayuno'], ['comida', 'Comida'], ['snack', 'Snack'], ['cena', 'Cena']]
const A_LA = { desayuno: 'al desayuno', comida: 'a la comida', snack: 'al snack', cena: 'a la cena' }
const minuscula = (s) => s.charAt(0).toLowerCase() + s.slice(1)
const movida = (de) => (de === 'comida' || de === 'cena' ? 'Movida' : 'Movido')
const nada = () => {}

// La cifra con sus dos puntas; tocada, la rueda en su sitio.
function Cuanto({ cantidad, nombre, etiqueta, girando, onGirar, onValor, onFin, className = '' }) {
  const [paso, setPaso] = useState(cantidad.paso)
  if (girando) {
    return <RuedaVertical nombre={nombre} valor={cantidad.valor} paso={paso} unidad={cantidad.unidad} onValor={onValor} onFin={onFin} />
  }
  return (
    <button
      type="button"
      className={`ingrediente-cuanto ${className}`}
      aria-label={etiqueta}
      onClick={() => {
        setPaso(cantidad.paso)
        onGirar()
      }}
    >
      {cantidad.texto}
      <DosPuntas />
    </button>
  )
}

function ElegirComida({ actual, onElegir }) {
  const caja = useRef(null)
  useLayoutEffect(() => {
    animar(caja.current, [{ opacity: 0 }, { opacity: 1 }], { ms: 200 })
    const actual = caja.current.querySelector('[aria-pressed="true"]') ?? caja.current.firstChild
    actual.focus({ preventScroll: true })
  }, [])
  return (
    <div ref={caja} role="group" aria-label="Mover a" className="mover-a">
      {COMIDAS.map(([key, label]) => (
        <button key={key} type="button" aria-pressed={key === actual} onClick={() => onElegir(key)}>
          {label}
        </button>
      ))}
    </div>
  )
}

function Toma({ entry, cantidad, girando, abierta, provisional, revision, hueso, onGirar, onFin, onValor, onAbrir, onMover, onQuitar, onHueso }) {
  const li = useRef(null)
  const [moviendo, setMoviendo] = useState(false)
  useEffect(() => {
    if (!abierta) setMoviendo(false)
  }, [abierta])
  useCrece(li, `${girando} ${abierta}`)
  const nombre = minuscula(nombreDe(entry))

  // Cierra su hueco antes de irse.
  const yendose = useRef(false)
  function irse() {
    if (yendose.current) return
    yendose.current = true
    const el = li.current
    const a = animar(el, [{ height: `${el.offsetHeight}px`, opacity: 1 }, { height: '0px', opacity: 0 }], { ms: 240, sale: true })
    if (!a) return onQuitar()
    el.style.overflow = 'clip'
    const fin = () => flushSync(onQuitar)
    a.finished.then(fin, fin)
  }

  return (
    <li ref={li}>
      <div className="ingrediente-fila">
        <button type="button" className="ingrediente-nombre" aria-label={`Cambiar ${nombre}`} aria-expanded={abierta} onClick={onAbrir}>
          {nombreDe(entry)}
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M9 5l7 7-7 7" />
          </svg>
          {provisional && <span className="apuntado-nota">Cifras sin revisar</span>}
        </button>
        <Cuanto
          cantidad={cantidad}
          nombre={`Cantidad de ${nombre}`}
          etiqueta={`Cantidad de ${nombre}: ${cantidad.texto}`}
          girando={girando}
          onGirar={onGirar}
          onValor={onValor}
          onFin={onFin}
        />
      </div>
      {abierta && (
        <div className="apuntado-toma">
          {revision}
          {entry.edible_grams != null && (
            <label className="apuntado-hueso">
              Hueso que ha sobrado
              <span>
                <input aria-label="Hueso que ha sobrado" inputMode="decimal" autoComplete="off" defaultValue={hueso ?? ''} onChange={(e) => onHueso(Number(e.target.value.replace(',', '.')) || 0)} /> g
              </span>
            </label>
          )}
          {moviendo ? (
            <ElegirComida actual={entry.meal_slot} onElegir={(a) => (a === entry.meal_slot ? setMoviendo(false) : onMover(a))} />
          ) : (
            <div className="ingredientes-mas">
              <button type="button" onClick={() => setMoviendo(true)}>
                Mover
              </button>
              <button type="button" onClick={irse}>
                Quitar
              </button>
            </div>
          )}
        </div>
      )}
    </li>
  )
}

/**
 * `filas` es lo que se ve (agrupar) y `todas`, la comida entera: filtrando lo
 * incompleto no son lo mismo. `reciente`, lo que se acaba de hacer con ella:
 * `{ texto, dice, deshaciendo, ms, onDeshacer, onFin }`; con `dice`, la línea lo dice.
 * `onGuardar(cambios)` recibe lo de `cambiosDe`. Borrada, ya no tiene filas.
 */
export default function YaApuntado({
  slot, nombre, kcal: total, filas, todas, provisionales, reciente, forzada, repetir, revisar, onAbrir, onMenu, onGuardar, onBorrar,
}) {
  const caja = useRef(null)
  const cabeza = useRef(null)
  const pie = useRef(null)
  const [suya, setSuya] = useState(false)
  const [cambios, setCambios] = useState(SIN_CAMBIOS)
  const [girando, setGirando] = useState(null)
  const [tocada, setTocada] = useState(null)
  const [moviendo, setMoviendo] = useState(false)
  const abierta = (suya || forzada) && todas.length > 0
  const medir = useCrece(caja, abierta)
  useCrece(cabeza, girando === 'plato')
  useCrece(pie, moviendo)

  // La línea pasa a ser el título, y al revés: no salta de sitio ni de tamaño.
  const antes = useRef(abierta)
  useLayoutEffect(() => {
    if (antes.current === abierta) return
    antes.current = abierta
    const d = abierta ? -12 : 12
    animar(caja.current.querySelector('.comida-linea'), [{ transform: `translate(${d}px, ${d / 2}px)` }, { transform: 'none' }])
    animar(caja.current.querySelector('.comida-que'), [{ transform: `scale(${abierta ? 0.85 : 1.176})` }, { transform: 'none' }])
    for (const el of caja.current.querySelectorAll('.comida-sub, .por-apuntar-plato, .comida-kcal')) animar(el, [{ opacity: 0 }, { opacity: 1 }], { ms: 200 })
  }, [abierta])

  const altoCerrada = useRef(null)
  function abrir() {
    altoCerrada.current = caja.current.offsetHeight
    medir()
    reciente?.onFin()
    onAbrir?.()
    setSuya(true)
  }

  function recoger() {
    setSuya(false)
    setCambios(SIN_CAMBIOS)
    setGirando(null)
    setTocada(null)
    setMoviendo(false)
  }

  // Se recoge con lo de dentro puesto, y entonces pasa lo que tenga que pasar.
  const cerrando = useRef(false)
  function cerrar(luego = nada) {
    if (cerrando.current) return
    const el = caja.current
    const a = forzada ? null : animar(el, [{ height: `${el.offsetHeight}px` }, { height: `${altoCerrada.current ?? 52}px` }], { ms: 240, sale: true })
    if (!a) {
      recoger()
      luego()
      return
    }
    cerrando.current = true
    el.style.overflow = 'clip'
    const fin = () => {
      flushSync(recoger)
      cerrando.current = false
      el.style.overflow = ''
      a.cancel()
      luego()
    }
    a.finished.then(fin, fin)
  }

  const guardar = (mueve = null) => {
    const hecho = cambiosDe(todas, cambios, mueve)
    if (hecho.textos.length) onGuardar(hecho)
  }

  // Irse —a otro día, a otra pestaña o de la app— también guarda.
  const alIrse = useRef(nada)
  alIrse.current = guardar
  useEffect(() => {
    const irse = () => {
      if (document.visibilityState !== 'hidden' || cerrando.current) return
      const pendiente = alIrse.current
      alIrse.current = nada
      pendiente()
      recoger()
    }
    document.addEventListener('visibilitychange', irse)
    return () => {
      document.removeEventListener('visibilitychange', irse)
      if (!cerrando.current) alIrse.current()
    }
  }, [])

  function moverComida(a) {
    if (a === slot) return setMoviendo(false)
    const entries = todas.flatMap((f) => f.entries ?? [f.entry]).filter((e) => !cambios.quitadas.includes(e.id))
    cerrar(() => guardar({ entries, de: slot, a, texto: `${movida(slot)} ${A_LA[a]}`, entera: true }))
  }
  function moverToma(entry, fila, a) {
    if (quedan(todas, quitar(cambios, entry)).length === 0) return moverComida(a)
    // Solo en su plato, el plato es él: no hay otro al que volver.
    const conOtras = fila.entries?.some((e) => e.id !== entry.id && !cambios.quitadas.includes(e.id))
    cerrar(() => guardar({ entries: [entry], de: slot, a, texto: deAqui(entry, a), groupId: conOtras ? fila.groupId : null }))
  }
  function quitarToma(entry) {
    const otros = quitar(cambios, entry)
    setTocada(null)
    // Sin nada dentro, es borrar la comida.
    if (!quedan(todas, otros).length) cerrar(onBorrar)
    else setCambios(otros)
  }

  const pulsacion = usePulsacion(abrir, onMenu)
  const { sinMedir, nombres } = queLleva(todas)
  const intactas = cambios === SIN_CAMBIOS
  const kcal = intactas ? total : kcalDe(todas, cambios)
  const cifra = `${formatMacro(kcal == null ? null : Math.round(kcal))} kcal`
  const visibles = quedan(filas, cambios)
  const unPlato = todas.length === 1 && todas[0].entries ? todas[0] : null
  const dice = reciente?.dice ? reciente.texto : null

  const girar = (que) => {
    setGirando(que)
    setTocada(null)
  }
  const dejar = (que) => setGirando((g) => (g === que ? null : g))
  const cuantoPlato = (plato, clave, etiqueta, className) =>
    plato.raciones != null && (
      <Cuanto
        cantidad={platosDe(plato, cambios)}
        nombre={`Platos de ${minuscula(plato.nombre)}`}
        etiqueta={etiqueta(platosDe(plato, cambios).texto)}
        className={className}
        girando={girando === clave}
        onGirar={() => girar(clave)}
        onValor={(v) => setCambios((c) => ponRaciones(c, plato, v))}
        onFin={() => dejar(clave)}
      />
    )
  const toma = (entry, fila) => (
    <Toma
      key={entry.id}
      entry={entry}
      cantidad={cantidadDe(entry, fila, cambios)}
      provisional={provisionales.has(entry.food_id)}
      revision={provisionales.has(entry.food_id) ? revisar(entry) : null}
      hueso={cambios.huesos[entry.id]}
      girando={girando === entry.id}
      onGirar={() => girar(entry.id)}
      onFin={() => dejar(entry.id)}
      onValor={(v) => setCambios((c) => ponCantidad(c, entry, v))}
      abierta={tocada === entry.id}
      onAbrir={() => {
        setGirando(null)
        setTocada(tocada === entry.id ? null : entry.id)
      }}
      onMover={(a) => moverToma(entry, fila, a)}
      onQuitar={() => quitarToma(entry)}
      onHueso={(g) => setCambios((c) => ponHueso(c, entry, g))}
    />
  )

  if (dice && !todas.length) {
    return (
      <div ref={caja} className="comida-fila es-reciente dice">
        <div className="comida-abre">
          <Dicho slot={slot} texto={dice} />
        </div>
        <DeshacerFila {...reciente} />
      </div>
    )
  }

  const clases = abierta ? 'por-apuntar is-abierta' : `comida-fila${reciente ? ' es-reciente' : ''}${dice ? ' dice' : ''}`
  return (
    <div ref={caja} className={`ya-apuntada ${clases}`}>
      <div ref={cabeza} className={abierta ? 'comida-prevista' : undefined}>
        <h2 className="comida-nombre-linea">
          <button
            type="button"
            className="comida-abre"
            aria-expanded={abierta}
            aria-label={abierta ? `${nombre}, ${cifra}` : `${nombre}, ${dice ?? `${cifra}: ${queDice(sinMedir, nombres)}`}`}
            {...(abierta ? { onClick: () => cerrar(() => guardar()) } : pulsacion)}
          >
            {abierta ? (
              <span className="comida-linea">
                <Momento slot={slot} />
                <span className="comida-texto">
                  <span className={unPlato ? 'comida-que' : 'comida-que comida-nombre'}>
                    <ConFlecha texto={unPlato ? unPlato.nombre : nombre} />
                  </span>
                  <span className="comida-sub">
                    {unPlato && (
                      <>
                        <span className="comida-nombre">{nombre}</span> ·{' '}
                      </>
                    )}
                    {cifra}
                  </span>
                </span>
              </span>
            ) : dice ? (
              <Dicho slot={slot} texto={dice} />
            ) : (
              <ComidaCerrada slot={slot} nombre={nombre} kcal={total} sinMedir={sinMedir} nombres={nombres} />
            )}
          </button>
        </h2>
        {abierta && unPlato && cuantoPlato(unPlato, 'plato', (t) => `${t}: cambiar cuánto`, 'por-apuntar-plato')}
      </div>
      {abierta && (
        <div className="por-apuntar-dentro">
          <ul className="ingredientes" aria-label="Lo que lleva">
            {visibles.map((fila) =>
              !fila.entries ? (
                toma(fila.entry, fila)
              ) : unPlato ? (
                fila.entries.map((e) => toma(e, fila))
              ) : (
                <li key={fila.key} className="apuntado-plato">
                  <div className="ingrediente-fila">
                    <span className="apuntado-plato-nombre">{fila.nombre}</span>
                    {cuantoPlato(fila, fila.key, (t) => `${fila.nombre}, ${t}: cambiar cuánto`)}
                  </div>
                  <ul className="ingredientes">{fila.entries.map((e) => toma(e, fila))}</ul>
                </li>
              ),
            )}
          </ul>
          <div ref={pie} className="apuntado-pie">
            {moviendo ? (
              <ElegirComida actual={slot} onElegir={moverComida} />
            ) : (
              <div className="ingredientes-mas">
                <button
                  type="button"
                  onClick={() => {
                    setGirando(null)
                    setTocada(null)
                    setMoviendo(true)
                  }}
                >
                  Mover
                </button>
                {repetir && (
                  <button type="button" onClick={() => cerrar(() => { guardar(); repetir() })}>
                    Repetir hoy
                  </button>
                )}
                <button type="button" className="es-peligro" onClick={() => cerrar(onBorrar)}>
                  {slot == null ? 'Borrar lo sin asignar' : `Borrar ${nombre.toLowerCase()}`}
                </button>
              </div>
            )}
          </div>
        </div>
      )}
      {!abierta && reciente && <DeshacerFila {...reciente} />}
    </div>
  )
}

function Dicho({ slot, texto }) {
  return (
    <span className="comida-linea">
      <Momento slot={slot} />
      <span className="comida-texto">
        <span className="comida-que">{texto}</span>
      </span>
    </span>
  )
}
