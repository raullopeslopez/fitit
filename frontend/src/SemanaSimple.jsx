import { useEffect, useState } from 'react'

import { generatePlan, getShoppingList, getTargetProfile, sendShoppingToTaski } from './api.js'
import EsperaIA from './EsperaIA.jsx'
import { conMiles } from './food.js'
import { CLAVE_LO_TENGO, leerIds } from './ListaCompra.jsx'
import { DIAS, diasDe, motivo } from './Plan.jsx'
import DiaDelPlan, { TiraDias } from './PlanDia.jsx'

// Una semana del plan: los días arriba, las comidas del elegido debajo y la
// compra. Sin plan, se genera de un toque, con el botón en el mismo sitio.

// Hoy viene elegido si es de esta semana; si no, el lunes.
function SemanaComida({ plan, weekStart, hoy, objetivo, platos, onChanged }) {
  const dias = diasDe(weekStart)
  const [elegido, setElegido] = useState(dias.includes(hoy) ? hoy : dias[0])
  return (
    <>
      <TiraDias plan={plan} weekStart={weekStart} elegido={elegido} onElegir={setElegido} />
      <DiaDelPlan
        key={elegido}
        plan={plan}
        iso={elegido}
        nombre={DIAS[dias.indexOf(elegido)]}
        hoy={hoy}
        objetivo={objetivo ?? null}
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

const cosas = (n) => `${n} ${n === 1 ? 'cosa' : 'cosas'}`

// La compra: un toque la manda a Taski, sin lo que ya marcaste que tienes en
// casa. La lista queda al lado, para repasarla antes.
function Compra({ weekStart, plan, onLista, onEnviada }) {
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
 * Una semana entera, sea la que sea: con plan, sus días y su compra; sin plan,
 * el objetivo con que se hará y «Generar la semana».
 */
export default function Semana({ weekStart, plan, hoy, platos, onChanged, onLista, pauta = null }) {
  // `undefined` = no se sabe; `null` = no tiene objetivo.
  const [objetivo, setObjetivo] = useState(undefined)
  const [generando, setGenerando] = useState(false)
  const [error, setError] = useState(null)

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

  async function generar() {
    setGenerando(true)
    setError(null)
    try {
      await generatePlan(weekStart, null)
      await onChanged()
    } catch (err) {
      setError(motivo(err))
    } finally {
      setGenerando(false)
    }
  }

  if (plan) {
    return (
      <>
        <SemanaComida
          plan={plan}
          weekStart={weekStart}
          hoy={hoy}
          objetivo={objetivo}
          platos={platos}
          onChanged={onChanged}
        />
        <Compra weekStart={weekStart} plan={plan} onLista={onLista} onEnviada={onChanged} />
        {pauta}
      </>
    )
  }

  return (
    <>
      <div className="semana-vacia">
        <h2 className="plan-del-dia-nombre">Aún no hay plan</h2>
        {objetivo != null && <p className="semana-vacia-sub">{conMiles(objetivo)} kcal al día</p>}
        {objetivo === null && (
          <p className="semana-vacia-sub">Todavía no tienes objetivo de kcal: la semana no se ajustará a ninguno.</p>
        )}
        {generando && <EsperaIA pasos={PASOS_GENERAR(objetivo)} filas={0} retraso={0} />}
        {error && <p className="alert">{error}</p>}
      </div>
      <button type="button" className="semana-generar" disabled={generando} onClick={generar}>
        {generando ? 'Generando…' : 'Generar la semana'}
      </button>
      {!generando && pauta}
    </>
  )
}
