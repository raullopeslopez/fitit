import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { flushSync } from 'react-dom'

import {
  SIN_CAMBIOS, anadir, cambiar, cambiarPlato, cambiosDe, cantidadDe, deAqui, kcalDe, nombreDe, platosDe, ponCantidad, ponHueso,
  ponRaciones, quedan, quitar, quitarPlato, SUELTAS,
} from './apuntadoAjustado.js'
import { ComidaCerrada, ConFlecha, DeshacerFila, Momento, queDice } from './ComidaNueva.jsx'
import ElegirEnSuSitio from './ElegirEnSuSitio.jsx'
import { formatMacro } from './food.js'
import { A_LA, DosPuntas, NUEVO, useElegido, useMisAlimentos } from './Ingredientes.jsx'
import { animar, useCrece } from './muelles.js'
import { queLleva } from './PlatoDiario.jsx'
import { OTRO, otrosPlatos } from './PorApuntar.jsx'
import RuedaVertical from './RuedaVertical.jsx'
import { usePulsacion } from './usePulsacion.js'

// Una comida ya apuntada (#562). Cerrada, una línea con sus kcal; abierta, la misma
// tarjeta que lo que toca (PorApuntar.jsx): la cifra cambia cuánto; el nombre cambia
// qué, la mueve o la quita; y al pie, la comida entera. No hay «Guardar»: cerrar
// guarda, y la línea dice unos segundos qué se deshace.

export const COMIDAS = [['desayuno', 'Desayuno'], ['comida', 'Comida'], ['snack', 'Snack'], ['cena', 'Cena']]
const minuscula = (s) => s.charAt(0).toLowerCase() + s.slice(1)
const movida = (de) => (de === 'comida' || de === 'cena' ? 'Movida' : 'Movido')
const nada = () => {}
const PLATO = 'plato'

function Flecha() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M9 5l7 7-7 7" />
    </svg>
  )
}

// Lo que se acaba de añadir abre su hueco; lo que se quita, lo cierra antes de irse.
function useHueco(li, llega, onQuitar) {
  useLayoutEffect(() => {
    if (llega) animar(li.current, [{ height: '0px', opacity: 0 }, { height: `${li.current.offsetHeight}px`, opacity: 1 }])
  }, [])
  const yendose = useRef(false)
  return () => {
    if (yendose.current) return
    yendose.current = true
    const el = li.current
    const a = animar(el, [{ height: `${el.offsetHeight}px`, opacity: 1 }, { height: '0px', opacity: 0 }], { ms: 240, sale: true })
    if (!a) return onQuitar()
    el.style.overflow = 'clip'
    const fin = () => flushSync(onQuitar)
    a.finished.then(fin, fin)
  }
}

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

function Toma({ entry, cantidad, girando, abierta, llega, provisional, revision, hueso, elegir, onGirar, onFin, onValor, onAbrir, onMover, onQuitar, onHueso }) {
  const li = useRef(null)
  const boton = useRef(null)
  const [moviendo, setMoviendo] = useState(false)
  useEffect(() => {
    if (!abierta) setMoviendo(false)
  }, [abierta])
  useCrece(li, `${girando} ${abierta} ${moviendo} ${abierta && elegir.opciones == null}`)
  const sale = useElegido(boton, entry.food_id)
  const irse = useHueco(li, llega, onQuitar)
  const nombre = minuscula(nombreDe(entry))

  return (
    <li ref={li}>
      <div className="ingrediente-fila">
        <button ref={boton} type="button" className="ingrediente-nombre" aria-label={`Cambiar ${nombre}`} aria-expanded={abierta} onClick={onAbrir}>
          {nombreDe(entry)}
          <Flecha />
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
          {entry.edible_grams != null && !entry.nueva && (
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
            <>
              <div className="ingredientes-mas">
                <button type="button" onClick={() => setMoviendo(true)}>
                  Mover
                </button>
                <button type="button" onClick={irse}>
                  Quitar
                </button>
              </div>
              <ElegirEnSuSitio
                {...elegir}
                titulo={`En vez de ${nombre}`}
                onElegir={(f, el) => {
                  sale.current = el.getBoundingClientRect()
                  elegir.onElegir(f)
                }}
              />
            </>
          )}
        </div>
      )}
    </li>
  )
}

// Un plato entre otras cosas: su nombre lo cambia por otro o lo quita.
function Plato({ nombre, cuanto, abierta, elegir, onAbrir, onQuitar, children }) {
  const li = useRef(null)
  useCrece(li, abierta)
  const irse = useHueco(li, false, onQuitar)
  return (
    <li ref={li} className="apuntado-plato">
      <div className="ingrediente-fila">
        <button type="button" className="ingrediente-nombre apuntado-plato-nombre" aria-label={`Cambiar ${minuscula(nombre)}`} aria-expanded={abierta} onClick={onAbrir}>
          {nombre}
          <Flecha />
        </button>
        {abierta ? (
          <button type="button" className="elegir-quitar" onClick={irse}>
            Quitar
          </button>
        ) : (
          cuanto
        )}
      </div>
      {abierta ? <ElegirEnSuSitio {...elegir} titulo={`En vez de ${minuscula(nombre)}`} /> : <ul className="ingredientes">{children}</ul>}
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
  slot, nombre, kcal: total, filas, todas, provisionales, platos = [], reciente, forzada, repetir, revisar, onAbrir, onMenu, onGuardar, onBorrar,
}) {
  const caja = useRef(null)
  const cabeza = useRef(null)
  const abajo = useRef(null)
  const dentro = useRef(null)
  const [suya, setSuya] = useState(false)
  const [cambios, setCambios] = useState(SIN_CAMBIOS)
  const [girando, setGirando] = useState(null)
  // Qué se está cambiando: una toma por su id, un plato por su clave, NUEVO o PLATO.
  const [tocada, setTocada] = useState(null)
  const [recien, setRecien] = useState(null)
  const [moviendo, setMoviendo] = useState(false)
  const abierta = (suya || forzada) && todas.length > 0
  const otroPlato = tocada === PLATO
  const medir = useCrece(caja, `${abierta} ${otroPlato}`)
  useCrece(cabeza, girando === 'plato')
  const siguen = quedan(todas, cambios)
  const tomas = siguen.flatMap((f) => f.entries ?? [f.entry])
  const mios = useMisAlimentos(tomas.map((e) => e.food_id), abierta)
  useCrece(abajo, tocada === NUEVO ? `nuevo ${mios.opciones == null}` : tocada == null ? `todo ${moviendo}` : 'nada')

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

  // Los ingredientes y los platos se turnan el sitio.
  const habiaPlatos = useRef(false)
  useLayoutEffect(() => {
    if (habiaPlatos.current === otroPlato) return
    habiaPlatos.current = otroPlato
    if (!otroPlato && abierta) animar(dentro.current, [{ opacity: 0 }, { opacity: 1 }], { ms: 260 })
  }, [otroPlato, abierta])

  // Cambiado, añadido o cancelado: los botones vuelven, y el foco no se pierde.
  const antesTocada = useRef(tocada)
  useLayoutEffect(() => {
    const venia = antesTocada.current
    antesTocada.current = tocada
    if (tocada != null || (venia !== NUEVO && venia !== PLATO) || document.activeElement !== document.body) return
    abajo.current?.querySelector('button')?.focus({ preventScroll: true })
  }, [tocada])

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
    setRecien(null)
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
    cerrar(() => guardar({ entries: tomas, de: slot, a, texto: `${movida(slot)} ${A_LA[a]}`, entera: true }))
  }
  function moverToma(entry, fila, a) {
    if (quedan(todas, quitar(cambios, entry)).length === 0) return moverComida(a)
    // Solo en su plato, el plato es él: no hay otro al que volver.
    const conOtras = fila.entries?.length > 1
    cerrar(() => guardar({ entries: [entry], de: slot, a, texto: deAqui(entry, a), groupId: conOtras ? fila.groupId : null }))
  }
  const quitarToma = (entry) => sinElla(quitar(cambios, entry))
  function sinElla(otros) {
    setTocada(null)
    // Sin nada dentro, es borrar la comida.
    if (!quedan(todas, otros).length) cerrar(onBorrar)
    else setCambios(otros)
  }

  // Lo que se abre, a la vista. Sólo una cosa cada vez.
  function tocar(que) {
    medir()
    setGirando(null)
    setTocada(tocada === que ? null : que)
    if (tocada !== que) onAbrir?.()
  }
  const acaba = (otros) => {
    setCambios(otros)
    setTocada(null)
  }
  const dejarlo = () => tocar(tocada)

  const pulsacion = usePulsacion(abrir, onMenu)
  const { sinMedir, nombres } = queLleva(todas)
  const intactas = cambios === SIN_CAMBIOS
  const kcal = intactas ? total : kcalDe(todas, cambios)
  const cifra = `${formatMacro(kcal == null ? null : Math.round(kcal))} kcal`
  const visibles = quedan(filas, cambios)
  const unPlato = siguen.length === 1 && siguen[0].entries ? siguen[0] : null
  // Los de antes de los grupos no tienen dónde entrar: lo nuevo va suelto.
  const enPlato = unPlato?.groupId ? unPlato : null
  const elegirPlato = (plato) => ({
    busca: 'Busca en tus platos',
    vacio: 'Ningún plato tuyo se llama así.',
    sinNada: 'No tienes otro plato para esta comida.',
    opciones: otrosPlatos(platos, slot, plato.entries[0].dish_id),
    onElegir: (p) => {
      medir()
      acaba(cambiarPlato(cambios, plato, p))
    },
    onCerrar: dejarlo,
  })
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
      key={entry.de ?? entry.id}
      entry={entry}
      cantidad={cantidadDe(entry, fila, cambios)}
      llega={recien === entry.id}
      provisional={provisionales.has(entry.food_id)}
      revision={provisionales.has(entry.food_id) && !entry.nueva ? revisar(entry) : null}
      elegir={{ ...mios, onElegir: (f) => acaba(cambiar(cambios, entry, f)), onCerrar: dejarlo }}
      hueso={cambios.huesos[entry.id]}
      girando={girando === entry.id}
      onGirar={() => girar(entry.id)}
      onFin={() => dejar(entry.id)}
      onValor={(v) => setCambios((c) => ponCantidad(c, entry, v))}
      abierta={tocada === entry.id}
      onAbrir={() => tocar(entry.id)}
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
          {otroPlato && unPlato && <ElegirEnSuSitio {...elegirPlato(unPlato)} titulo={OTRO[slot] ?? 'Otro plato'} aLaVista />}
          <div ref={dentro} hidden={otroPlato}>
            {!otroPlato && (
              <ul className="ingredientes" aria-label="Lo que lleva">
                {visibles.map((fila) =>
                  !fila.entries ? (
                    toma(fila.entry, fila)
                  ) : unPlato ? (
                    fila.entries.map((e) => toma(e, fila))
                  ) : (
                    <Plato
                      key={fila.de ?? fila.key}
                      nombre={fila.nombre}
                      cuanto={cuantoPlato(fila, fila.key, (t) => `${fila.nombre}, ${t}: cambiar cuánto`)}
                      abierta={tocada === fila.key}
                      elegir={elegirPlato(fila)}
                      onAbrir={() => tocar(fila.key)}
                      onQuitar={() => sinElla(quitarPlato(cambios, fila))}
                    >
                      {fila.entries.map((e) => toma(e, fila))}
                    </Plato>
                  ),
                )}
              </ul>
            )}
            <div ref={abajo}>
              {tocada === NUEVO && (
                <ElegirEnSuSitio
                  {...mios}
                  titulo={`Añadir ${A_LA[slot] ?? 'a lo sin asignar'}`}
                  aLaVista
                  onElegir={(f) => {
                    const otros = anadir(cambios, enPlato, enPlato?.entries[0] ?? tomas[0], f)
                    setRecien(otros.mas[enPlato?.key ?? SUELTAS].at(-1).id)
                    acaba(otros)
                  }}
                  onCerrar={dejarlo}
                />
              )}
              {tocada == null && (
                <>
                  <div className="ingredientes-mas">
                    <button type="button" onClick={() => tocar(NUEVO)}>
                      {enPlato ? 'Añadir ingrediente' : 'Añadir alimento'}
                    </button>
                    {unPlato && (
                      <button type="button" onClick={() => tocar(PLATO)}>
                        Cambiar plato
                      </button>
                    )}
                  </div>
                  <div className="apuntado-pie">
                    {moviendo ? (
                      <ElegirComida actual={slot} onElegir={moverComida} />
                    ) : (
                      <div className="ingredientes-mas">
                        <button
                          type="button"
                          onClick={() => {
                            setGirando(null)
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
                </>
              )}
            </div>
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
