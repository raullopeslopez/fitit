import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { flushSync } from 'react-dom'

import { myFoods } from './api.js'
import { medidaDe } from './ComidaNueva.jsx'
import ElegirEnSuSitio from './ElegirEnSuSitio.jsx'
import { animar, useCrece } from './muelles.js'
import { anadir, cambiar, cantidadDe, esCambiado, ponCantidad, quitar } from './platoAjustado.js'
import RuedaVertical from './RuedaVertical.jsx'

// Lo que lleva una comida, para cambiarlo (#559): la cifra cambia cuánto, el
// nombre cambia qué. No sabe de dónde sale ni qué se hace con ello: recibe un
// `ajuste` (platoAjustado.js) y devuelve otro. Lo usan Comida y el Plan semanal (#563),
// que marca lo cambiado (`marcar`) y no deja la comida sin nada (`alMenosUno`).
//
// `eligiendo` lo lleva quien lo usa, porque mientras se elige no hay otra decisión
// en pantalla: el `uid` de un ingrediente, NUEVO, o `null`. Elegir es aquí mismo,
// debajo de la fila tocada.
export const NUEVO = 'nuevo'

export const A_LA = { desayuno: 'al desayuno', comida: 'a la comida', cena: 'a la cena', snack: 'al snack' }
const minuscula = (s) => s.charAt(0).toLowerCase() + s.slice(1)

export function DosPuntas() {
  return (
    <svg className="dos-puntas" viewBox="0 0 10 16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M1 5l4-4 4 4M1 11l4 4 4-4" />
    </svg>
  )
}

// El elegido sube de la lista a su sitio: `sale.current` es de dónde.
export function useElegido(boton, foodId) {
  const sale = useRef(null)
  useLayoutEffect(() => {
    if (!sale.current) return
    const r = boton.current.getBoundingClientRect()
    const dx = sale.current.left - r.left
    const dy = sale.current.top + sale.current.height / 2 - (r.top + r.height / 2)
    sale.current = null
    animar(boton.current, [{ transform: `translate(${dx}px, ${dy}px)` }, { transform: 'none' }], { ms: 380 })
  }, [foodId])
  return sale
}

// Entre qué se elige: tus alimentos, menos los que ya lleva. Llegan al abrir la
// comida, para que la lista esté cuando se toque un nombre.
export function useMisAlimentos(yaLleva, activo = true) {
  const [mios, setMios] = useState(null)
  const [fallo, setFallo] = useState(false)
  const vivo = useRef(true)
  async function cargar() {
    setFallo(false)
    try {
      const llegan = (await myFoods()) ?? []
      if (vivo.current) setMios(llegan)
    } catch {
      if (vivo.current) setFallo(true)
    }
  }
  useEffect(() => {
    if (!activo) return
    vivo.current = true
    cargar()
    return () => {
      vivo.current = false
    }
  }, [activo])
  const lleva = new Set(yaLleva)
  return {
    busca: 'Busca en tus alimentos',
    vacio: 'Ningún alimento tuyo se llama así.',
    sinNada: 'Todavía no tienes otros alimentos.',
    opciones:
      mios &&
      mios
        .filter((f) => !lleva.has(f.food_id))
        .map((f) => ({ id: f.food_id, nombre: f.short_name ?? f.name, detalle: medidaDe(f), favorito: f.favorite, dato: f })),
    fallo,
    onReintentar: cargar,
  }
}

function Linea({ ajuste, item, marcar, girando, llega, eligiendo, elegir, onGirar, onFin, onCantidad, onCambiar, onQuitar }) {
  const li = useRef(null)
  const boton = useRef(null)
  useCrece(li, girando ? 'gira' : eligiendo ? `elige ${elegir.opciones == null}` : '')

  // El que se acaba de añadir abre su hueco; el que se quita, lo cierra antes de irse.
  useLayoutEffect(() => {
    if (!llega) return
    animar(li.current, [{ height: '0px', opacity: 0 }, { height: `${li.current.offsetHeight}px`, opacity: 1 }])
  }, [])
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

  // Cerrada la lista, el foco vuelve al nombre.
  const elegia = useRef(eligiendo)
  useLayoutEffect(() => {
    if (elegia.current && !eligiendo && document.activeElement === document.body) boton.current.focus({ preventScroll: true })
    elegia.current = eligiendo
  }, [eligiendo])

  const sale = useElegido(boton, item.food_id)
  const ahora = cantidadDe(ajuste, item)
  // La unidad con la que se abrió: girando no pasa de huevos a gramos.
  const [unidad, setUnidad] = useState(null)
  const u = girando && unidad ? unidad : ahora
  const nombre = minuscula(item.nombre)
  return (
    <li ref={li} className={girando ? 'is-girando' : undefined}>
      <div className="ingrediente-fila">
        <button ref={boton} type="button" className="ingrediente-nombre" aria-label={`Cambiar ${nombre}`} aria-expanded={eligiendo} onClick={onCambiar}>
          {item.nombre}
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M9 5l7 7-7 7" />
          </svg>
        </button>
        {eligiendo ? (
          onQuitar && (
            <button type="button" className="elegir-quitar" onClick={irse}>
              Quitar
            </button>
          )
        ) : girando ? (
          <RuedaVertical
            nombre={`Cantidad de ${nombre}`}
            valor={(ahora.valor * ahora.gramos) / u.gramos}
            paso={u.paso}
            unidad={ahora.gramos === u.gramos ? ahora.unidad : u.unidad}
            onValor={(v) => onCantidad(v * u.gramos)}
            onFin={onFin}
          />
        ) : (
          <button
            type="button"
            className={`ingrediente-cuanto${marcar && esCambiado(ajuste, item) ? ' es-cambiado' : ''}`}
            aria-label={`Cantidad de ${nombre}: ${ahora.texto}`}
            onClick={() => {
              setUnidad(ahora)
              onGirar()
            }}
          >
            {ahora.texto}
            <DosPuntas />
          </button>
        )}
      </div>
      {eligiendo && (
        <ElegirEnSuSitio
          {...elegir}
          titulo={`En vez de ${nombre}`}
          onElegir={(f, el) => {
            sale.current = el.getBoundingClientRect()
            elegir.onElegir(f)
          }}
        />
      )}
    </li>
  )
}

export default function Ingredientes({ ajuste, slot, onAjuste, eligiendo, onEligiendo, pie = null, children = null, marcar = false, alMenosUno = false }) {
  const [girando, setGirando] = useState(null)
  const [recien, setRecien] = useState(null)
  const abajo = useRef(null)
  const mas = useRef(null)
  // Medio plato, u otro: la cifra que se giraba ya no es ésa.
  useEffect(() => setGirando(null), [ajuste.parte, ajuste.dishId])

  // Cancelado «Añadir», su botón vuelve, y el foco con él.
  const antes = useRef(eligiendo)
  useLayoutEffect(() => {
    if (antes.current === NUEVO && eligiendo == null && document.activeElement === document.body) mas.current?.focus({ preventScroll: true })
    antes.current = eligiendo
  }, [eligiendo])

  const mios = useMisAlimentos(ajuste.items.map((i) => i.food_id))
  const enFila = ajuste.items.some((i) => i.uid === eligiendo)
  useCrece(abajo, enFila ? 'nada' : eligiendo === NUEVO ? `nuevo ${mios.opciones == null}` : 'todo')
  const elegir = { ...mios, onCerrar: () => onEligiendo(null) }
  const acaba = (otro) => {
    onAjuste(otro)
    onEligiendo(null)
  }

  return (
    <>
      {ajuste.items.length > 0 && (
        <ul className="ingredientes" aria-label="Ingredientes">
          {ajuste.items.map((i) => (
            <Linea
              key={i.uid}
              ajuste={ajuste}
              item={i}
              marcar={marcar}
              girando={girando === i.uid}
              onGirar={() => {
                setGirando(i.uid)
                onEligiendo(null)
              }}
              onFin={() => setGirando((g) => (g === i.uid ? null : g))}
              onCantidad={(g) => onAjuste(ponCantidad(ajuste, i.uid, g))}
              llega={recien === i.uid}
              eligiendo={eligiendo === i.uid}
              elegir={{ ...elegir, onElegir: (f) => acaba(cambiar(ajuste, i.uid, f)) }}
              onCambiar={() => {
                setGirando(null)
                onEligiendo(eligiendo === i.uid ? null : i.uid)
              }}
              onQuitar={alMenosUno && ajuste.items.length === 1 ? null : () => acaba(quitar(ajuste, i.uid))}
            />
          ))}
        </ul>
      )}
      <div ref={abajo}>
        {eligiendo === NUEVO && (
          <ElegirEnSuSitio
            {...elegir}
            titulo={`Añadir ${A_LA[slot] ?? 'a la comida'}`}
            aLaVista
            onElegir={(f) => {
              const otro = anadir(ajuste, f)
              setRecien(otro.items.at(-1).uid)
              acaba(otro)
            }}
          />
        )}
        {!enFila && eligiendo !== NUEVO && (
          <>
            <div className="ingredientes-mas">
              <button
                ref={mas}
                type="button"
                onClick={() => {
                  setGirando(null)
                  onEligiendo(NUEVO)
                }}
              >
                Añadir ingrediente
              </button>
              {children}
            </div>
            {pie}
          </>
        )}
      </div>
    </>
  )
}
