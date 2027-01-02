import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react'

import { getNearbyShops } from './api.js'
import { canLocate, locate } from './platform/location.js'
import { Sheet } from './ui'

// El mapa pesa más que el resto de la pantalla: se pide al abrirlo. Si no llega
// (sin red, una versión vieja en caché), la lista hace todo lo que hace falta.
const Mapa = lazy(() => import('./Mapa.jsx').catch(() => ({ default: () => null })))

// Sin saber dónde estás, el mapa empieza por el país entero y lo acercas tú.
const PAIS = { lat: 40.2, lon: -3.7, zoom: 4.6 }
// Con más margen que esto (la ubicación «aproximada» de Android), la distancia
// sería inventada: no se dice.
const MARGEN_MAXIMO = 500

// Las cadenas que salen de partida, por comodidad: cualquier otra se escribe y
// vale igual (docs/super-cercanos.md).
const CADENAS = ['Mercadona', 'Carrefour', 'Lidl', 'Dia', 'Aldi', 'Alcampo', 'Eroski', 'Consum']
const MAXIMO = 8
// Lo que miden los nombres que aún no han llegado.
const HUECOS = [32, 82, 142, 28, 36]

const lista = new Intl.ListFormat('es', { type: 'conjunction' })
/** «Mercadona, Lidl y Dia». */
export const enFrase = (nombres) => lista.format(nombres)

/** Lo que cabe en la fila de Ajustes: «Mercadona y Lidl», «Mercadona y 2 más». */
export const enCorto = (nombres) =>
  nombres.length > 2 ? `${nombres[0]} y ${nombres.length - 1} más` : enFrase(nombres)

/** «350 m», «1,2 km»: lo justo para comparar, sin fingir más precisión. */
export const distancia = (metros) =>
  metros < 975
    ? `${Math.max(50, Math.round(metros / 50) * 50)} m`
    : `${(metros / 1000).toLocaleString('es', { maximumFractionDigits: 1 })} km`

const igual = (a, b) => a.localeCompare(b, 'es', { sensitivity: 'base' }) === 0

/**
 * Elegir tiendas: lo marcado, lo escrito y la búsqueda cerca. Lo comparten la
 * hoja de Tú y la pregunta del principio (`PreguntaTiendas.jsx`).
 *
 * «Buscar sitios cerca» cambia la lista de partida por lo que tienes alrededor, en
 * el mapa y debajo. `buscaSola`: si ya diste el permiso, busca al abrir.
 */
export function useTiendas(tiendas, { delDiario = false, buscaSola = false } = {}) {
  const [elegidas, setElegidas] = useState(tiendas)
  const [otra, setOtra] = useState('')
  // Las tuyas que no son de la lista de partida, y las que vas escribiendo: no
  // se van de su sitio al desmarcarlas.
  const [propias, setPropias] = useState(tiendas)
  const campo = useRef(null)
  const llena = elegidas.length >= MAXIMO

  // null, 'ubicando' (aún sin mapa), 'buscando', 'lista', 'denegado' o 'fallo'.
  const [busca, setBusca] = useState(null)
  const [cerca, setCerca] = useState([])
  const [lugar, setLugar] = useState(null)
  const [sinMapa, setSinMapa] = useState(false)
  // Sólo vale la última búsqueda, y ninguna después de cerrar.
  const turno = useRef(0)

  const buscarEn = useCallback(async (mio, sitio) => {
    setLugar(sitio)
    setCerca([])
    setBusca('buscando')
    try {
      const { shops } = await getNearbyShops(sitio.centro.lat, sitio.centro.lon)
      if (turno.current !== mio) return
      setCerca(shops)
      setBusca('lista')
    } catch {
      if (turno.current === mio) setBusca('fallo')
    }
  }, [])

  const buscar = useCallback(async () => {
    const mio = ++turno.current
    setBusca('ubicando')
    try {
      const donde = await locate()
      if (turno.current !== mio) return
      if (!donde) {
        setLugar({ centro: PAIS, tu: null })
        setBusca('denegado')
        return
      }
      await buscarEn(mio, { centro: donde, tu: donde, medida: donde.metros <= MARGEN_MAXIMO })
    } catch {
      if (turno.current === mio) setBusca('fallo')
    }
  }, [buscarEn])

  const buscarZona = (centro) => buscarEn(++turno.current, { centro, tu: lugar.tu, medida: false })

  useEffect(() => {
    turno.current = 0
    if (buscaSola) {
      canLocate().then((si) => {
        if (si && turno.current === 0) buscar()
      })
    }
    return () => {
      turno.current = -1
    }
  }, [buscar, buscaSola])

  const ocupada = busca === 'ubicando' || busca === 'buscando'
  const deBase = cerca.length ? cerca.map((t) => t.name) : CADENAS
  const puesta = useCallback((nombre) => elegidas.some((t) => igual(t, nombre)), [elegidas])

  function alternar(nombre) {
    setElegidas((antes) => {
      if (antes.some((t) => igual(t, nombre))) return antes.filter((t) => !igual(t, nombre))
      return antes.length < MAXIMO ? [...antes, nombre] : antes
    })
    setPropias((antes) => (antes.some((t) => igual(t, nombre)) ? antes : [...antes, nombre]))
  }

  // Lo escrito, con lo que ya había: la que ya está en la lista se marca, no se repite.
  function conOtra() {
    const nombre = otra.trim().replace(/\s+/g, ' ')
    if (!nombre || llena) return { elegidas, nombre: null }
    const conocida = [...propias, ...deBase, ...CADENAS].find((t) => igual(t, nombre))
    const final = conocida ?? nombre
    return {
      elegidas: puesta(final) ? elegidas : [...elegidas, final],
      nombre: final,
    }
  }

  function anadir(event) {
    event.preventDefault()
    const { elegidas: nuevas, nombre } = conOtra()
    setElegidas(nuevas)
    if (nombre) setPropias((antes) => (antes.some((t) => igual(t, nombre)) ? antes : [...antes, nombre]))
    if (!llena) setOtra('')
    campo.current?.focus()
  }

  function nota() {
    if (ocupada) return 'Buscando sitios cerca…'
    if (busca === 'fallo') return 'No se ha podido buscar cerca. Puedes elegir de la lista.'
    if (busca === 'denegado') return 'Sin tu ubicación, acerca el mapa a tu zona o elige de la lista.'
    if (busca === 'lista' && !cerca.length) return 'No he encontrado sitios cerca. Elige de la lista o escribe el tuyo.'
    if (delDiario && elegidas === tiendas) return 'Lo sé por lo que apuntas. Cámbialo si no es así.'
    return 'Elige uno o varios. El primero es el principal.'
  }

  // Las tuyas que no salen en la lista van delante, para no perderlas de vista.
  const filas = [
    ...propias.filter((p) => !deBase.some((t) => igual(t, p))).map((name) => ({ name })),
    ...(cerca.length ? cerca : CADENAS.map((name) => ({ name }))),
  ]

  return {
    ...{ elegidas, puesta, alternar, llena, filas, nota: nota() },
    ...{ otra, setOtra, anadir, campo },
    ...{ busca, ocupada, buscar, buscarZona, cerca, lugar, sinMapa, setSinMapa },
    // Lo marcado más lo escrito y sin añadir: lo que se guarda.
    todas: () => conOtra().elegidas,
    reintentar: () => (lugar ? buscarEn(++turno.current, lugar) : buscar()),
  }
}

/** El mapa, la lista y «Otra tienda». `reserva`: mientras busca, en vez de las
 * cadenas de partida, el sitio de las que van a salir. */
export function EligeTiendas({ de, reserva = false }) {
  const { elegidas, puesta, alternar, llena, filas, otra, setOtra, anadir, campo } = de
  const { busca, ocupada, buscarZona, cerca, lugar, sinMapa, setSinMapa, reintentar } = de
  const esperando = reserva && ocupada
  const lista = useRef(null)
  const [foco, setFoco] = useState(null)

  // Lo que se marca en un sitio se ve en el otro: la fila lleva el mapa a su
  // tienda, y la tienda baja la lista a su fila.
  function marcarFila(nombre) {
    setFoco(puesta(nombre) ? null : { nombre })
    alternar(nombre)
  }
  function marcarMapa(nombre) {
    alternar(nombre)
    const fila = [...lista.current.children].find((li) => li.dataset.tienda === nombre)
    const quieto = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    fila?.scrollIntoView?.({ block: 'nearest', behavior: quieto ? 'auto' : 'smooth' })
  }
  return (
    <>
      {lugar && !sinMapa && (
        <div className="mapa-sitio">
          <Suspense fallback={<div className="mapa" />}>
            <Mapa
              centro={lugar.centro}
              tu={lugar.tu}
              tiendas={cerca}
              puesta={puesta}
              foco={foco}
              onAlternar={marcarMapa}
              onZona={buscarZona}
              onFallo={() => setSinMapa(true)}
            />
          </Suspense>
        </div>
      )}
      {busca === 'fallo' && (lugar || reserva) && (
        <button type="button" className="tu-enlace es-accion" onClick={reintentar}>
          Reintentar
        </button>
      )}
      <ul ref={lista} className="tu-tiendas-lista" aria-busy={ocupada}>
        {esperando &&
          HUECOS.map((ancho) => (
            <li key={ancho} className="tu-tiendas-hueco" aria-hidden="true">
              <i />
              <i style={{ width: ancho }} />
              <i />
            </li>
          ))}
        {(esperando ? [] : filas).map(({ name: nombre, metres }) => {
          const marcada = puesta(nombre)
          return (
            <li key={nombre} data-tienda={nombre}>
              <button
                type="button"
                className="tu-tiendas-fila"
                aria-pressed={marcada}
                disabled={llena && !marcada}
                onClick={() => marcarFila(nombre)}
              >
                <span className="tu-tiendas-marca" aria-hidden="true">
                  {marcada && (
                    <svg width="12" height="10" viewBox="0 0 12 10">
                      <path d="M1 5l3.5 3.5L11 1" />
                    </svg>
                  )}
                </span>
                <span className="tu-tiendas-nombre">{nombre}</span>
                {elegidas.length > 0 && igual(elegidas[0], nombre) && <span className="tu-tiendas-principal">Principal</span>}
                {metres != null && lugar.medida && <span className="tu-tiendas-lejos">{distancia(metres)}</span>}
              </button>
            </li>
          )
        })}
      </ul>
      <form className="tu-tiendas-otra" onSubmit={anadir}>
        <input
          ref={campo}
          aria-label="Otra tienda"
          placeholder="Otra tienda"
          autoComplete="off"
          enterKeyHint="done"
          maxLength={60}
          disabled={llena}
          value={otra}
          onChange={(e) => setOtra(e.target.value)}
        />
        {otra.trim() && (
          <button type="submit" className="tu-enlace es-accion">
            Añadir
          </button>
        )}
      </form>
    </>
  )
}

/**
 * Dónde compras (#549): uno o varios, el primero es el principal. Sin
 * «Guardar»: salir es guardar, como en el año. Lo escrito y sin añadir también
 * cuenta.
 *
 * `delDiario`: vienen marcadas porque lo dice lo que apuntas, y se dice. Salir
 * sin tocar nada no lo convierte en algo que hayas dicho tú.
 */
export default function HojaTiendas({ tiendas, delDiario = false, onPoner, onClose }) {
  const de = useTiendas(tiendas, { delDiario, buscaSola: true })

  function salir() {
    const nuevas = de.todas()
    const iguales = nuevas.length === tiendas.length && nuevas.every((t, i) => t === tiendas[i])
    return iguales ? onClose() : onPoner(nuevas)
  }

  return (
    <Sheet open title="Dónde compras" clase="hoja-tiendas" onClose={salir}>
      <p className="tu-tiendas-nota" role="status">
        {de.nota}
      </p>
      {!de.lugar && (
        <button type="button" className="tu-tiendas-buscar" disabled={de.ocupada} onClick={de.buscar}>
          Buscar sitios cerca
        </button>
      )}
      <EligeTiendas de={de} reserva />
    </Sheet>
  )
}
