import { useEffect, useRef, useState } from 'react'

import { myFoods } from './api.js'
import { medidaDe } from './ComidaNueva.jsx'
import ElegirEnSuSitio from './ElegirEnSuSitio.jsx'
import { useCrece } from './muelles.js'
import { anadir, cambiar, cantidadDe, ponCantidad, quitar } from './platoAjustado.js'
import RuedaVertical from './RuedaVertical.jsx'

// Lo que lleva una comida, para cambiarlo (#559): la cifra cambia cuánto, el
// nombre cambia qué. No sabe de dónde sale ni qué se hace con ello: recibe un
// `ajuste` (platoAjustado.js) y devuelve otro. Hoy lo usa Comida.

const A_LA = { desayuno: 'al desayuno', comida: 'a la comida', cena: 'a la cena', snack: 'al snack' }
const minuscula = (s) => s.charAt(0).toLowerCase() + s.slice(1)

export function DosPuntas() {
  return (
    <svg className="dos-puntas" viewBox="0 0 10 16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M1 5l4-4 4 4M1 11l4 4 4-4" />
    </svg>
  )
}

function Linea({ ajuste, item, girando, onGirar, onFin, onCantidad, onCambiar }) {
  const li = useRef(null)
  useCrece(li, girando)
  const ahora = cantidadDe(ajuste, item)
  // La unidad con la que se abrió: girando no pasa de huevos a gramos.
  const [unidad, setUnidad] = useState(null)
  const u = girando && unidad ? unidad : ahora
  const nombre = minuscula(item.nombre)
  return (
    <li ref={li} className={girando ? 'is-girando' : undefined}>
      <button type="button" className="ingrediente-nombre" aria-label={`Cambiar ${nombre}`} onClick={(e) => onCambiar(e.currentTarget)}>
        {item.nombre}
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M9 5l7 7-7 7" />
        </svg>
      </button>
      {girando ? (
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
          className="ingrediente-cuanto"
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
    </li>
  )
}

export default function Ingredientes({ ajuste, slot, onAjuste, children = null }) {
  const [girando, setGirando] = useState(null)
  // Qué se está eligiendo: `{ item, desde }`; sin `item`, uno nuevo.
  const [eligiendo, setEligiendo] = useState(null)
  const [mios, setMios] = useState(null)
  const [fallo, setFallo] = useState(false)
  const vivo = useRef(true)
  // Medio plato, u otro: la cifra que se giraba ya no es ésa.
  useEffect(() => setGirando(null), [ajuste.parte, ajuste.dishId])

  async function cargar() {
    setFallo(false)
    try {
      const llegan = (await myFoods()) ?? []
      if (vivo.current) setMios(llegan)
    } catch {
      if (vivo.current) setFallo(true)
    }
  }
  // Al abrir la comida, para que la lista esté cuando se toque un nombre.
  useEffect(() => {
    vivo.current = true
    cargar()
    return () => {
      vivo.current = false
    }
  }, [])

  const yaLleva = new Set(ajuste.items.map((i) => i.food_id))
  const opciones =
    mios &&
    mios
      .filter((f) => !yaLleva.has(f.food_id))
      .map((f) => ({ id: f.food_id, nombre: f.short_name ?? f.name, detalle: medidaDe(f), dato: f }))
  const { item, desde } = eligiendo ?? {}

  return (
    <>
      {ajuste.items.length > 0 && (
        <ul className="ingredientes" aria-label="Ingredientes">
          {ajuste.items.map((i) => (
            <Linea
              key={i.uid}
              ajuste={ajuste}
              item={i}
              girando={girando === i.uid}
              onGirar={() => setGirando(i.uid)}
              onFin={() => setGirando((g) => (g === i.uid ? null : g))}
              onCantidad={(g) => onAjuste(ponCantidad(ajuste, i.uid, g))}
              onCambiar={(boton) => {
                setGirando(null)
                setEligiendo({ item: i, desde: boton })
              }}
            />
          ))}
        </ul>
      )}
      <div className="ingredientes-mas">
        <button
          type="button"
          onClick={(e) => {
            setGirando(null)
            setEligiendo({ desde: e.currentTarget })
          }}
        >
          Añadir ingrediente
        </button>
        {children}
      </div>
      {eligiendo && (
        <ElegirEnSuSitio
          titulo={item ? `En vez de ${minuscula(item.nombre)}` : `Añadir ${A_LA[slot] ?? 'a la comida'}`}
          busca="Busca en tus alimentos"
          vacio="Ningún alimento tuyo se llama así."
          sinNada="Todavía no tienes otros alimentos."
          opciones={opciones}
          fallo={fallo}
          desde={desde}
          onReintentar={cargar}
          onElegir={(f) => onAjuste(item ? cambiar(ajuste, item.uid, f) : anadir(ajuste, f))}
          onQuitar={item ? () => onAjuste(quitar(ajuste, item.uid)) : null}
          onCerrar={() => setEligiendo(null)}
        />
      )}
    </>
  )
}
