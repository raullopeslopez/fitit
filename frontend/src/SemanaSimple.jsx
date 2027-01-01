import { useEffect, useState } from 'react'

import { generatePlan, getShoppingList, getTargetProfile, sendShoppingToTaski } from './api.js'
import EsperaIA from './EsperaIA.jsx'
import { conMiles } from './food.js'
import { CLAVE_LO_TENGO, leerIds } from './ListaCompra.jsx'
import { DIAS, diasDe, motivo } from './Plan.jsx'
import DiaDelPlan, { TiraDias } from './PlanDia.jsx'
import { enFrase } from './Tiendas.jsx'

// Una semana del plan: los días arriba, las comidas del elegido debajo y la
// compra. La que viene se genera de un toque, con su espera.

// La semana pensándose: siete días por cuatro comidas, a punto de llenarse.
function Pensando({ weekStart }) {
  return (
    <div className="semana-rejilla" aria-hidden="true">
      {diasDe(weekStart).map((iso, i) => (
        <div key={iso} className="semana-rejilla-fila">
          <span className="semana-rejilla-dia">
            <span className="semana-rejilla-dow">{DIAS[i].slice(0, 3)}</span>
            <span className="semana-rejilla-num">{Number(iso.slice(8, 10))}</span>
          </span>
          {[0, 1, 2, 3].map((j) => (
            <span key={j} className="semana-casilla is-pensando" />
          ))}
        </div>
      ))}
    </div>
  )
}

// Hoy viene elegido si es de esta semana; si no, el lunes.
export function SemanaComida({ plan, weekStart, hoy, platos, onChanged }) {
  const dias = diasDe(weekStart)
  const [elegido, setElegido] = useState(dias.includes(hoy) ? hoy : dias[0])
  const [objetivo, setObjetivo] = useState(null)
  useEffect(() => {
    let vivo = true
    Promise.resolve()
      .then(() => getTargetProfile())
      .then((perfil) => vivo && setObjetivo(perfil?.objetivo_kcal ?? null))
      .catch(() => {})
    return () => {
      vivo = false
    }
  }, [])
  return (
    <>
      <TiraDias plan={plan} weekStart={weekStart} elegido={elegido} onElegir={setElegido} />
      <DiaDelPlan
        key={elegido}
        plan={plan}
        iso={elegido}
        nombre={DIAS[dias.indexOf(elegido)]}
        hoy={hoy}
        objetivo={objetivo}
        platos={platos}
        onChanged={onChanged}
      />
    </>
  )
}

// La lista de la compra de una semana: `null` mientras no se sabe (y si no
// llega, que no es «cero»).
function useLista(weekStart, plan) {
  const [lista, setLista] = useState(null)
  useEffect(() => {
    let vivo = true
    if (!plan) {
      setLista(null)
      return undefined
    }
    Promise.resolve()
      .then(() => getShoppingList(weekStart))
      .then((datos) => vivo && setLista(datos ?? null))
      .catch(() => vivo && setLista(null))
    return () => {
      vivo = false
    }
  }, [weekStart, plan])
  return lista
}

const articulos = (lista) => (lista?.aisles ?? []).flatMap((a) => a.items ?? [])

// Las tiendas de donde sale de verdad lo de esta semana, las tuyas en tu orden.
function tiendasDe(lista) {
  const usadas = new Set(articulos(lista).map((i) => i.shop).filter(Boolean))
  const mias = (lista?.shops ?? []).filter((t) => usadas.has(t))
  return [...mias, ...[...usadas].filter((t) => !mias.includes(t))]
}

const cosas = (n) => `${n} ${n === 1 ? 'cosa' : 'cosas'}`

// La compra: un toque la manda a Taski, sin lo que ya marcaste que tienes en
// casa. La lista queda al lado, para repasarla antes.
export function Compra({ weekStart, plan, onLista, onEnviada }) {
  const lista = useLista(weekStart, plan)
  // null · 'enviando' · 'fallo'
  const [envio, setEnvio] = useState(null)
  if (!lista) return null
  const todo = articulos(lista)
  const tengo = leerIds(CLAVE_LO_TENGO)
  const apartados = todo.filter((i) => tengo.has(i.food_id)).map((i) => i.food_id)
  const n = todo.length - apartados.length
  if (todo.length === 0) return null
  const mandada = Boolean(plan.shopping?.sent_at)

  async function enviar() {
    setEnvio('enviando')
    try {
      await sendShoppingToTaski(weekStart, apartados)
      await onEnviada()
      setEnvio(null)
    } catch {
      setEnvio('fallo')
    }
  }

  return (
    <section className="plan-compra" aria-label="La compra">
      {mandada ? (
        <p className="plan-compra-enviada" role="status">
          <span aria-hidden="true">✓</span> Compra en Taski
        </p>
      ) : (
        n > 0 && (
          <button type="button" className="plan-compra-enviar" disabled={envio === 'enviando'} onClick={enviar}>
            {envio === 'enviando' ? 'Enviando a Taski…' : `Enviar ${cosas(n)} a Taski`}
          </button>
        )
      )}
      {envio === 'enviando' && <p className="hint">Si Taski estaba dormido, tarda hasta un minuto.</p>}
      {envio === 'fallo' && <p className="alert">Taski no ha contestado. Prueba otra vez en un rato.</p>}
      <div className="plan-compra-mas">
        <button type="button" onClick={onLista}>
          Ver la lista
        </button>
        {mandada && n > 0 && (
          <button type="button" disabled={envio === 'enviando'} onClick={enviar}>
            Enviar otra vez
          </button>
        )}
      </div>
    </section>
  )
}

const PASOS_GENERAR = (kcal) => [
  'Eligiendo platos…',
  'Repartiendo las comidas…',
  kcal != null ? `Ajustando a ${conMiles(kcal)} kcal…` : 'Ajustando las cantidades…',
]

/**
 * La que viene: generarla de un toque, y comprar. Sin plan, qué se va a tener
 * en cuenta y un botón; generando, la espera con la cuadrícula a punto de
 * llenarse; con plan, sus días y la compra, como esta semana.
 */
// `relieve`: «Generar la semana» baja a relieve porque la pantalla ya tiene su
// mandarina (el de esta semana, cuando tampoco tiene plan).
export function QueViene({
  weekStart,
  plan,
  hoy,
  platos,
  onChanged,
  onComprar,
  generar = generatePlan,
  pauta = null,
  relieve = false,
}) {
  const [objetivo, setObjetivo] = useState(undefined)
  const [generando, setGenerando] = useState(false)
  const [error, setError] = useState(null)
  const tiendas = tiendasDe(useLista(weekStart, plan))

  useEffect(() => {
    let vivo = true
    getTargetProfile()
      .then((perfil) => vivo && setObjetivo(perfil?.objetivo_kcal ?? null))
      .catch(() => vivo && setObjetivo(undefined))
    return () => {
      vivo = false
    }
  }, [])

  async function generarSemana() {
    setGenerando(true)
    setError(null)
    try {
      await generar(weekStart, null)
      await onChanged()
    } catch (err) {
      setError(motivo(err))
    } finally {
      setGenerando(false)
    }
  }

  if (generando) {
    return (
      <div className="semana-viene">
        <EsperaIA pasos={PASOS_GENERAR(objetivo)} filas={0} retraso={0} />
        <Pensando weekStart={weekStart} />
      </div>
    )
  }

  if (!plan) {
    return (
      <div className="semana-viene">
        <h3 className="semana-viene-titulo">Aún no hay plan</h3>
        <p className="semana-viene-texto">Lo hago con tus platos, en cuatro comidas al día y con tu objetivo:</p>
        {objetivo != null && (
          <p className="semana-viene-cifra">
            <span className="semana-viene-num">{conMiles(objetivo)}</span>
            <span className="semana-viene-unidad">kcal al día</span>
          </p>
        )}
        {objetivo === null && (
          <p className="hint">Todavía no tienes objetivo de kcal: la semana no se ajustará a ninguno.</p>
        )}
        {error && <p className="alert">{error}</p>}
        <button
          type="button"
          className={`semana-viene-generar${relieve ? ' is-relieve' : ''}`}
          onClick={generarSemana}
        >
          Generar la semana
        </button>
        <p className="semana-viene-pista">Luego cambias lo que no te apetezca, plato a plato.</p>
        {pauta}
      </div>
    )
  }

  return (
    <div className="semana-viene">
      {tiendas.length > 0 && (
        <p className="semana-viene-tiendas">
          Con alimentos de <strong>{enFrase(tiendas)}</strong>
        </p>
      )}
      <div>
        <SemanaComida plan={plan} weekStart={weekStart} hoy={hoy} platos={platos} onChanged={onChanged} />
        <Compra weekStart={weekStart} plan={plan} onLista={onComprar} onEnviada={onChanged} />
      </div>
      {pauta}
    </div>
  )
}
