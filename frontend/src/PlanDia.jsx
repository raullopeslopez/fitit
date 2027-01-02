import { useLayoutEffect, useRef, useState } from 'react'

import { replanEntry } from './api.js'
import { ConFlecha, Momento } from './ComidaNueva.jsx'
import ConEstrella from './ConEstrella.jsx'
import { conMiles, formatAmount } from './food.js'
import { fold } from './format.js'
import { animar, quieto, REBOTE } from './muelles.js'
import { CambiarPlato, candidatos, DIAS, delDia, diasDe, kcalDeFila, nombreCorto, NOMBRE, nombrePlato } from './Plan.jsx'

// El Plan semanal (DESIGN.md → «Plan semanal»): los días arriba y debajo las
// comidas del elegido. Cambiar un plato son dos toques y pasa en su sitio.

// En el orden en que se comen.
const ORDEN = ['desayuno', 'comida', 'snack', 'cena']
const ESTADO = { done: 'Comido', skipped: 'Saltado', swapped: 'Cambiado', out: 'Fuera', unknown: 'No se sabe' }
// Cuántos platos salen sin buscar.
const A_LA_VISTA = 4
// Menos que esto es redondeo, no una diferencia que contar.
const HOLGURA = 0.02

export function TiraDias({ plan, weekStart, elegido, onElegir }) {
  return (
    <div className="plan-tira" role="group" aria-label="Días de la semana">
      {diasDe(weekStart).map((iso, i) => {
        const num = Number(iso.slice(8, 10))
        const filas = delDia(plan, iso)
        const dichas = filas.filter((f) => f.status).length
        const cuenta = filas.length ? `${dichas} de ${filas.length} comidas` : 'sin comidas planificadas'
        return (
          <button
            key={iso}
            type="button"
            className="plan-dia"
            aria-label={`${DIAS[i]} ${num}, ${cuenta}`}
            aria-pressed={iso === elegido}
            onClick={() => onElegir(iso)}
          >
            <span className="plan-dia-letra">{'LMXJVSD'[i]}</span>
            <span className="plan-dia-num">{num}</span>
          </button>
        )
      })}
    </div>
  )
}

// Lo que suma el día contra el objetivo. Con algo sin medir no hay suma que
// comparar: «—», y no una parcial que pasaría por buena.
export function resumenDelDia(filas, objetivo) {
  const suma = filas.some((f) => f.kcal == null) ? null : Math.round(filas.reduce((n, f) => n + f.kcal, 0))
  if (objetivo == null) return { texto: `${conMiles(suma)} kcal`, aviso: null }
  const diferencia = suma == null ? 0 : suma - objetivo
  return {
    texto: `${conMiles(suma)} de ${conMiles(objetivo)} kcal`,
    aviso:
      Math.abs(diferencia) > objetivo * HOLGURA
        ? `${conMiles(Math.abs(diferencia))} por ${diferencia > 0 ? 'encima' : 'debajo'}`
        : null,
  }
}

function OtrosPlatos({ entrada, platos, busy, onElegir, onMas }) {
  const [busca, setBusca] = useState('')
  const otros = candidatos(platos, entrada.slot, entrada.dish_id).filter((p) => p.kind !== 'fuera')
  const salen = busca.trim() ? otros.filter((p) => fold(p.name).includes(fold(busca.trim()))) : otros
  return (
    <div className="plan-otros-platos">
      {salen.length > 0 ? (
        <ul aria-label="Tus otros platos">
          {salen.slice(0, A_LA_VISTA).map((p) => (
            <li key={p.id}>
              <button type="button" disabled={busy} onClick={(e) => onElegir(p, e.currentTarget)}>
                <ConEstrella texto={p.name} si={p.favorite} />
              </button>
            </li>
          ))}
        </ul>
      ) : (
        <p className="plan-sin-platos">
          {otros.length ? 'Ningún plato tuyo se llama así.' : 'No tienes otro plato para esta comida.'}
        </p>
      )}
      {otros.length > A_LA_VISTA && (
        <input
          type="search"
          className="plan-busca"
          aria-label="Busca en tus platos"
          placeholder="Busca en tus platos"
          value={busca}
          onChange={(e) => setBusca(e.target.value)}
        />
      )}
      <button type="button" className="plan-mas" disabled={busy} onClick={onMas}>
        Algo nuevo o comer fuera
      </button>
    </div>
  )
}

function Comida({ entrada, abierta, cambiable, platos, busy, error, onAbrir, onElegir, onMas }) {
  const li = useRef(null)
  const alto = useRef(null)
  const nombre = nombrePlato(entrada)
  const items = entrada.items ?? []
  const dentro = abierta === 'dentro'
  const cambiando = abierta === 'platos'

  // Crece y encoge con un rebote, y lo de debajo la sigue.
  useLayoutEffect(() => {
    const el = li.current
    const antes = alto.current
    alto.current = el.offsetHeight
    if (antes == null || Math.abs(antes - alto.current) < 2) return
    // Antes de encogerla para animar: así se acerca hasta donde va a acabar.
    if (abierta) el.scrollIntoView?.({ block: 'nearest', behavior: quieto() ? 'auto' : 'smooth' })
    el.style.overflow = 'clip'
    const a = animar(el, [{ height: `${antes}px` }, { height: `${alto.current}px` }], { ms: 725, curva: REBOTE })
    const soltar = () => (el.style.overflow = '')
    if (a) a.finished.then(soltar, soltar)
    else soltar()
  }, [abierta])

  const titulo = (
    <>
      <Momento slot={entrada.slot} />
      <span className="plan-comida-texto">
        <span className="plan-comida-nombre">
          {items.length > 0 ? <ConFlecha texto={nombre} /> : nombre}
        </span>
        <span className="plan-comida-sub">
          {[NOMBRE[entrada.slot], kcalDeFila(entrada) ?? '— kcal', ESTADO[entrada.status]].filter(Boolean).join(' · ')}
        </span>
      </span>
    </>
  )
  return (
    <li ref={li} className={`plan-comida${abierta ? ' is-abierta' : ''}`}>
      <div className="plan-comida-fila">
        {items.length > 0 ? (
          <button
            type="button"
            className="plan-comida-abre"
            aria-expanded={dentro}
            onClick={() => onAbrir(dentro ? null : 'dentro')}
          >
            {titulo}
          </button>
        ) : (
          <div className="plan-comida-abre">{titulo}</div>
        )}
        {cambiable && (
          <button
            type="button"
            className="plan-comida-cambiar"
            aria-label={`${cambiando ? 'Cerrar' : 'Cambiar'} ${nombre}`}
            aria-expanded={cambiando}
            onClick={() => onAbrir(cambiando ? null : 'platos')}
          >
            {cambiando ? 'Cerrar' : 'Cambiar'}
          </button>
        )}
      </div>
      {dentro && (
        <ul className="plan-dentro" aria-label="Ingredientes">
          {items.map((item, i) => (
            <li key={i}>
              <span>{nombreCorto(item.food_name)}</span>
              <span className="plan-dentro-g">{item.measure ?? formatAmount(item.grams)}</span>
            </li>
          ))}
        </ul>
      )}
      {cambiando && (
        <OtrosPlatos entrada={entrada} platos={platos} busy={busy} onElegir={onElegir} onMas={onMas} />
      )}
      {error && <p className="alert">{error}</p>}
    </li>
  )
}

export default function DiaDelPlan({ plan, iso, nombre, hoy, objetivo, platos, onChanged }) {
  // { id, que: 'dentro' | 'platos' }: una abierta a la vez.
  const [abierta, setAbierta] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [hoja, setHoja] = useState(null)
  const lista = useRef(null)
  const viaje = useRef(null)
  const filas = delDia(plan, iso).sort((a, b) => ORDEN.indexOf(a.slot) - ORDEN.indexOf(b.slot))
  const cambiable = (e) => Array.isArray(platos) && !e.status && e.log_date >= hoy
  const { texto, aviso } = resumenDelDia(filas, objetivo)

  // El nombre elegido sube desde la lista hasta su sitio.
  useLayoutEffect(() => {
    const desde = viaje.current
    if (!desde || abierta) return
    viaje.current = null
    const el = lista.current?.children[desde.fila]?.querySelector('.plan-comida-nombre')
    if (!el) return
    const y = desde.y - el.getBoundingClientRect().top
    animar(el, [{ transform: `translateY(${y}px)` }, { transform: 'none' }], { ms: 725, curva: REBOTE })
  }, [abierta])

  async function elegir(entrada, plato, boton) {
    setBusy(true)
    setError(null)
    try {
      await replanEntry(entrada.id, plato.id, hoy)
      await onChanged()
      viaje.current = { fila: filas.indexOf(entrada), y: boton.getBoundingClientRect().top }
      setAbierta(null)
    } catch (err) {
      const porque = err?.detail?.motivo
      setError(porque ? `No se ha podido cambiar: ${porque}.` : 'No se ha podido cambiar.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="plan-del-dia" aria-label={nombre}>
      <h3 className="plan-del-dia-nombre">{iso === hoy ? 'Hoy' : nombre}</h3>
      {filas.length === 0 ? (
        <p className="hint">Sin comidas planificadas.</p>
      ) : (
        <>
          <p className="plan-del-dia-kcal">
            {texto}
            {aviso && <strong> {aviso}</strong>}
          </p>
          <ul ref={lista} className="plan-comidas">
            {filas.map((entrada) => (
              <Comida
                key={entrada.id}
                entrada={entrada}
                abierta={abierta?.id === entrada.id ? abierta.que : null}
                cambiable={cambiable(entrada)}
                platos={platos}
                busy={busy}
                error={abierta?.id === entrada.id ? error : null}
                onAbrir={(que) => {
                  setError(null)
                  setAbierta(que && { id: entrada.id, que })
                }}
                onElegir={(plato, boton) => elegir(entrada, plato, boton)}
                onMas={() => setHoja(entrada)}
              />
            ))}
          </ul>
        </>
      )}
      {hoja && (
        <CambiarPlato
          entrada={hoja}
          dia={nombre}
          platos={platos}
          hoy={hoy}
          ideas={Boolean(plan?.dish_ideas)}
          onPlatosChanged={() => {}}
          onClose={() => setHoja(null)}
          onCambiado={async () => {
            setHoja(null)
            setAbierta(null)
            await onChanged()
          }}
        />
      )}
    </section>
  )
}
