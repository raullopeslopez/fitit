import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'

import ConEstrella from './ConEstrella.jsx'
import Favorito, { favoritosPrimero } from './Favorito.jsx'
import { formatAmount, formatMacro } from './food.js'
import { fold } from './format.js'
import { animar } from './muelles.js'
import { holdScreenAwake } from './platform/wakelock.js'
import { racionesTexto } from './PlatoDiario.jsx'
import { useAtras } from './useAtras.js'

// Recetas (#530): encontrar una tuya, cocinar con ella y apuntarla.
//
// Se abre desde Comida, con el botón de junto a la casilla, y desde Tú, sólo para
// consultar. Una sola lista, sin etiquetas por comida: tus favoritos arriba (#561),
// luego lo que más repites y lo último que guardaste o apuntaste. Las recetas nacen
// en el chat («guárdala»): aquí se leen.
//
// Toques: abrir una receta, 2; apuntarla desde la lista, 2; con ella abierta, 1.

const MAX_RACIONES = 12

const nombreDe = (i) => i.short_name ?? i.food_name
const queLleva = (receta) =>
  [...new Set([...receta.ingredients.map(nombreDe), ...(receta.pending ?? []).map((p) => p.name)])].join(', ')
const cantidad = (i, factor) => {
  const g = i.grams * factor
  return `${i.estimated ? '≈ ' : ''}${formatAmount(g < 10 ? g : Math.round(g))}`
}

// «1. Calienta…» o «- Calienta…»: el número lo pone la pantalla.
const pasosDe = (notes) =>
  (notes ?? '')
    .split('\n')
    .map((p) => p.trim().replace(/^(\d{1,2}[.)]|[-•*])\s+/, ''))
    .filter(Boolean)

function enlaceDe(url) {
  try {
    const { protocol, hostname } = new URL(url)
    if (!/^https?:$/.test(protocol)) return null
    const sitio = hostname.replace(/^(www|m)\./, '')
    return { url, sitio, texto: /^(youtube\.com|youtu\.be)$/.test(sitio) ? 'Ver el vídeo' : 'Ver la receta original' }
  } catch {
    return null
  }
}

const enLista = (nombres) => nombres.join(', ').replace(/, ([^,]*)$/, ' y $1')

function Volver({ a, onClick }) {
  return (
    <button type="button" className="recetas-volver" onClick={onClick}>
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M14.5 5.5 8 12l6.5 6.5" />
      </svg>
      {a}
    </button>
  )
}

/**
 * `recetas` es `null` hasta que se sabe cuáles hay (ni guardadas ni leídas).
 * `estado`: null · 'cargando' · 'fallo'. `dia` es a dónde se vuelve: un día de
 * Comida o «Tú», que no pasa `onApuntar` y sólo consulta.
 */
export default function Recetas({ recetas, estado, dia, comida, sinRed, ocupado, onReintentar, onApuntar, onFavorito, onCerrar }) {
  const [q, setQ] = useState('')
  const [abierta, setAbierta] = useState(null)
  useAtras(true, onCerrar)

  const orden = useMemo(
    () =>
      favoritosPrimero(
        (recetas ?? [])
          .filter((r) => r.kind !== 'fuera')
          .sort((a, b) => (b.last_used_at ?? '').localeCompare(a.last_used_at ?? '') || a.name.localeCompare(b.name, 'es')),
      ),
    [recetas],
  )
  const busca = fold(q.trim())
  const vistas = busca ? orden.filter((r) => fold(`${r.name} ${queLleva(r)}`).includes(busca)) : orden
  const receta = abierta != null ? orden.find((r) => r.id === abierta) : null

  return (
    <>
      <section className="recetas" aria-label="Recetas">
        <div className="recetas-rueda">
          <Volver a={dia} onClick={onCerrar} />
          <h2 className="recetas-titulo">Recetas</h2>
          {sinRed && orden.length > 0 && <p className="recetas-estado">Sin conexión</p>}
          {vistas.length > 0 && (
            <ul className="recetas-lista">
              {vistas.map((r) => (
                <li key={r.id}>
                  <button type="button" className="recetas-abre" onClick={() => setAbierta(r.id)}>
                    <span className="recetas-nombre">
                      <ConEstrella texto={r.name} si={r.favorite} />
                    </span>
                    <span className="recetas-que">
                      <span className="recetas-kcal">{formatMacro(r.per_serving?.kcal)} kcal</span> · {queLleva(r)}
                    </span>
                  </button>
                  {onApuntar && (
                    <button
                      type="button"
                      className="recetas-mas"
                      aria-label={`Apuntar ${r.name}`}
                      disabled={sinRed || ocupado}
                      onClick={() => onApuntar(r)}
                    >
                      <span aria-hidden="true">+</span>
                    </button>
                  )}
                </li>
              ))}
            </ul>
          )}
          {busca && vistas.length === 0 && <p className="recetas-vacio">Ninguna receta con «{q.trim()}».</p>}
          {!busca && orden.length === 0 && (
            <SinRecetas sabidas={recetas != null} estado={estado} sinRed={sinRed} onReintentar={onReintentar} />
          )}
        </div>
        {orden.length > 0 && (
          <div className="comida-casilla">
            <div className="comida-casilla-dentro">
              <input
                type="search"
                className="recetas-busca"
                aria-label="Busca una receta"
                placeholder="Busca una receta"
                enterKeyHint="search"
                autoComplete="off"
                value={q}
                onChange={(e) => setQ(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && e.target.blur()}
              />
            </div>
          </div>
        )}
      </section>
      {receta && (
        <Receta
          key={receta.id}
          receta={receta}
          donde={comida}
          sinRed={sinRed}
          ocupado={ocupado}
          onApuntar={onApuntar && (() => onApuntar(receta))}
          onFavorito={onFavorito}
          onCerrar={() => setAbierta(null)}
        />
      )}
    </>
  )
}

function SinRecetas({ sabidas, estado, sinRed, onReintentar }) {
  if (sabidas) {
    return (
      <div className="recetas-vacio">
        <p className="recetas-vacio-titulo">Aún no tienes recetas.</p>
        <p>Piénsala en el chat y, cuando te guste, dile «guárdala».</p>
      </div>
    )
  }
  if (estado === 'cargando') return <p className="recetas-vacio" role="status">Cargando…</p>
  return (
    <div className="recetas-vacio" role="alert">
      <p>{sinRed ? 'Sin conexión. Tus recetas se guardan aquí la primera vez que cargan.' : 'No se han podido cargar tus recetas.'}</p>
      {!sinRed && (
        <button type="button" className="recetas-reintentar" onClick={onReintentar}>
          Reintentar
        </button>
      )}
    </div>
  )
}

// Cocinar sin perder el paso: el que tocas se queda en tinta y los demás se apagan.
// Tocarlo otra vez quita la marca. La luz viaja del paso de antes al nuevo.
function Pasos({ pasos }) {
  const [aqui, setAqui] = useState(null)
  const luz = useRef(null)
  const antes = useRef(null)
  useLayoutEffect(() => {
    if (aqui == null) {
      antes.current = null
      return
    }
    const fila = luz.current.parentElement
    const ahora = { top: fila.offsetTop, alto: fila.offsetHeight }
    const de = antes.current
    animar(
      luz.current,
      de
        ? [
            { transform: `translateY(${de.top - ahora.top}px)`, height: `${de.alto}px` },
            { transform: 'none', height: `${ahora.alto}px` },
          ]
        : [{ opacity: 0 }, { opacity: 1 }],
    )
    antes.current = ahora
  }, [aqui])
  return (
    <ol className={`receta-grupo receta-pasos${aqui == null ? '' : ' es-cocinando'}`} aria-labelledby="receta-pasos">
      {pasos.map((p, i) => (
        <li key={i}>
          {aqui === i && <span className="receta-luz" ref={luz} aria-hidden="true" />}
          <button type="button" className="receta-paso" aria-pressed={aqui === i} onClick={() => setAqui(aqui === i ? null : i)}>
            <span>{p}</span>
          </button>
        </li>
      ))}
    </ol>
  )
}

/**
 * `volver`: a dónde lleva el botón de arriba. `onFavorito(id, favorito)` avisa
 * cuando ya está guardado. Sin `onApuntar`, es sólo para leerla.
 */
export function Receta({ receta, volver = 'Recetas', donde, sinRed, ocupado, onApuntar, onFavorito, onCerrar }) {
  const [raciones, setRaciones] = useState(receta.servings)
  const titulo = useRef(null)
  useAtras(true, onCerrar)
  // Lo que se lee primero es la receta, no el botón que la abrió.
  useEffect(() => titulo.current?.focus({ preventScroll: true }), [])
  // Con las manos en la masa, la pantalla no puede apagarse.
  useEffect(() => holdScreenAwake(), [])
  const factor = raciones / receta.servings
  const { cifra, unidad } = racionesTexto(raciones)
  const pasos = pasosDe(receta.notes)
  const enlace = enlaceDe(receta.source_url)
  const pendientes = receta.pending ?? []

  return (
    <section className="receta" role="dialog" aria-modal="true" aria-labelledby="receta-titulo">
      <div className="recetas-rueda">
        <Volver a={volver} onClick={onCerrar} />
        <h2 className="receta-titulo" id="receta-titulo" ref={titulo} tabIndex={-1}>
          {receta.name}
        </h2>
        <div className="receta-raciones">
          <button
            type="button"
            aria-label="Una ración menos"
            disabled={raciones <= 1}
            onClick={() => setRaciones((n) => Math.max(1, Math.ceil(n) - 1))}
          >
            −
          </button>
          <p aria-live="polite">
            <span className="receta-cifra">{cifra}</span> {unidad}
          </p>
          <button
            type="button"
            aria-label="Una ración más"
            disabled={raciones >= MAX_RACIONES}
            onClick={() => setRaciones((n) => Math.min(MAX_RACIONES, Math.floor(n) + 1))}
          >
            +
          </button>
        </div>
        <div className="receta-linea">
          <p className="receta-kcal">{formatMacro(receta.per_serving?.kcal)} kcal por ración</p>
          <Favorito que="plato" id={receta.id} favorito={receta.favorite} onCambio={(si) => onFavorito?.(receta.id, si)} />
        </div>
        {receta.cooking?.length > 0 && (
          <ul className="receta-cocina" aria-label="Cómo se cocina">
            {receta.cooking.map((c, i) => {
              const detalle = [c.heat, c.time].filter(Boolean).join(' · ')
              return (
                <li key={i}>
                  <b>{c.how}</b>
                  {detalle && ` ${detalle}`}
                </li>
              )
            })}
          </ul>
        )}

        <h3 className="receta-cabecera" id="receta-ingredientes">Ingredientes</h3>
        <ul className="receta-grupo" aria-labelledby="receta-ingredientes">
          {receta.ingredients.map((i) => (
            <li key={i.id}>
              <span>{nombreDe(i)}</span>
              <span className="receta-cantidad">{cantidad(i, factor)}</span>
            </li>
          ))}
          {pendientes.map((p) => (
            <li key={`p-${p.name}`}>
              <span>{p.name}</span>
              <span className="receta-cantidad">{cantidad(p, factor)}</span>
            </li>
          ))}
        </ul>
        {pendientes.length > 0 && (
          <p className="receta-nota">
            {`Fitit no conoce ${enLista(pendientes.map((p) => p.name))} y no puede sumar las kcal. Pídele al chat que lo arregle.`}
          </p>
        )}

        {pasos.length > 0 && (
          <>
            <h3 className="receta-cabecera" id="receta-pasos">Pasos</h3>
            <Pasos pasos={pasos} />
          </>
        )}

        {enlace && (
          <a className="receta-enlace" href={enlace.url} target="_blank" rel="noreferrer">
            <span>{enlace.texto}</span>
            <span className="receta-sitio">{enlace.sitio}</span>
          </a>
        )}
      </div>
      {onApuntar && (
        <div className="receta-pie">
          <button type="button" className="receta-apuntar" disabled={sinRed || ocupado} onClick={onApuntar}>
            {sinRed ? 'Apuntar necesita conexión' : `Apuntar 1 ración en ${donde}`}
          </button>
        </div>
      )}
    </section>
  )
}
