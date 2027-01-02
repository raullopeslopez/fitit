import { useEffect, useRef, useState } from 'react'

import { correctFood, logFood, usualAmounts } from './api.js'
import Favorito from './Favorito.jsx'
import { edibleGrams, formatAmount, formatMacro, gramsOfMeasure, measureLabel, MEASURE_KEYS, MEASURES, momentForDay, previewNutrients } from './food.js'
import { cifraDe } from './platoAjustado.js'
import RuedaVertical from './RuedaVertical.jsx'
import { useAtras } from './useAtras.js'
import { COMIDAS } from './YaApuntado.jsx'

// La ficha de un alimento suelto (#560), dentro del panel de «Añadir algo más»: cuánto,
// con la rueda, y a qué comida. Llega con lo que sueles tomar: si es eso, un toque.

const PASO_GRAMOS = 10
const PASO_PIEZAS = 0.5
const GRAMOS = { key: 'g', gramos: 1, paso: PASO_GRAMOS, texto: 'Gramos' }

// En qué se puede decir: gramos, las raciones del alimento y las medidas de casa.
// `otra` es una medida tuya que no está entre ésas («plato»), con lo que pesa.
function unidadesDe(food, otra) {
  const medidas = MEASURE_KEYS.map((m) => ({ key: m, medida: m, gramos: MEASURES[m], paso: PASO_PIEZAS, texto: `${m} ≈ ${formatAmount(MEASURES[m])}` }))
  return [
    GRAMOS,
    ...(food.portions ?? []).map((p) => ({ key: `p${p.id}`, porcion: p, gramos: p.grams, paso: PASO_PIEZAS, texto: `${p.label} · ${formatAmount(p.grams)}` })),
    ...medidas,
    ...(otra && !MEASURE_KEYS.includes(otra.medida)
      ? [{ key: otra.medida, medida: otra.medida, gramos: otra.gramos, paso: PASO_PIEZAS, texto: `${otra.medida} ≈ ${formatAmount(otra.gramos)}` }]
      : []),
  ]
}

// Una cantidad tuya, en la unidad en que la dirías: la medida con que se apuntó, las
// raciones exactas del alimento, o sus gramos.
function comoLaDices({ grams, measure = null, measure_count: count = null }, portions) {
  if (measure) return { key: measure, valor: count ?? 1, otra: { medida: measure, gramos: grams / (count ?? 1) } }
  for (const p of portions ?? []) {
    const n = Math.round(grams / p.grams)
    if (n >= 1 && Math.abs(grams / p.grams - n) < 0.01) return { key: `p${p.id}`, valor: n }
  }
  return { key: 'g', valor: grams }
}

// Con cuál se abre: la que más repites **en la unidad de tu última entrada**. Si la
// última fue en cucharadas, en cucharadas (docs/medidas-caseras.md, pregunta 8).
function laDeSiempre(usual) {
  const ultima = usual.find((u) => u.latest)
  if (!ultima) return usual[0]
  return usual.find((u) => (u.measure ?? null) === (ultima.measure ?? null)) ?? ultima
}

function alAbrir(food, suyo) {
  if (suyo) return comoLaDices(suyo, food.portions)
  const suya = food.portions?.find((p) => p.is_default)
  return suya ? { key: `p${suya.id}`, valor: 1 } : { key: 'g', valor: 100 }
}

/**
 * `suyo`, la cantidad que repites si ya se sabe (la fila tocada); si no, se pregunta.
 * `corregir(food, { onSaved, onCancel })` pinta la corrección del alimento encima.
 */
export default function FichaAlimento({ food: inicial, nombre, suyo = null, slot: suSlot, dayIso, source = null, corregir, onFavorito, onCerrar, onDone }) {
  // La corrección puede reescribirlo sin salir de aquí: corriges las kcal y sigues.
  const [food, setFood] = useState(inicial)
  const [corrigiendo, setCorrigiendo] = useState(false)
  const [cuanto, setCuanto] = useState(() => alAbrir(inicial, suyo))
  // Otra cifra que no sale de girar: la rueda se monta de nuevo, con sus vecinas.
  const [vuelta, setVuelta] = useState(0)
  const [slot, setSlot] = useState(suSlot)
  const [ocupado, setOcupado] = useState(false)
  const [fallo, setFallo] = useState(false)
  const hasBone = food.refuse_pct != null
  const [withBone, setWithBone] = useState(suyo ? Boolean(suyo.with_bone) : hasBone)
  const tocado = useRef(false)
  useAtras(corrigiendo, () => setCorrigiendo(false))

  const poner = (nuevo) => {
    setCuanto(nuevo)
    setVuelta((v) => v + 1)
  }

  // De lo que llega sin fila (la cámara, el catálogo) se pregunta cuánto sueles tomar.
  // Lo que llega tarde no pisa lo que ya has puesto.
  useEffect(() => {
    if (suyo) return undefined
    let vivo = true
    ;(async () => {
      try {
        const usual = (await usualAmounts(food.id)) ?? []
        if (vivo && usual.length && !tocado.current) poner(comoLaDices(laDeSiempre(usual), food.portions))
      } catch {
        // Sin red no hay memoria: se queda en lo que proponga el alimento.
      }
    })()
    return () => {
      vivo = false
    }
    // Una vez por alimento: corregirlo aquí no cambia lo que comiste.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [food.id])

  const unidades = unidadesDe(food, cuanto.otra)
  const unidad = unidades.find((u) => u.key === cuanto.key) ?? GRAMOS
  const { valor } = cuanto
  const enGramos = unidad.key === 'g'
  const gramos = enGramos ? valor : MEASURES[unidad.medida] ? gramsOfMeasure(unidad.medida, valor) : Math.round(unidad.gramos * valor * 100) / 100
  // «150 g», «2 cdas», «1 rebanada», «2 × rebanada».
  const dicho = enGramos
    ? formatAmount(valor)
    : unidad.medida
      ? measureLabel(unidad.medida, valor)
      : `${cifraDe(valor, PASO_PIEZAS)}${valor === 1 ? '' : ' ×'} ${unidad.porcion.label}`
  const palabra = enGramos ? 'g' : unidad.medida ? measureLabel(unidad.medida, valor).replace(/^\S+\s/, '') : unidad.porcion.label

  const bone = {
    on: hasBone && withBone,
    edible: hasBone && withBone && food.kcal_basis === 'edible' ? edibleGrams(gramos, food.refuse_pct) : null,
    // Sin saber a qué son las kcal no hay cifra honesta: la diferencia entre
    // las dos lecturas es justo el hueso.
    blocked: hasBone && withBone && food.kcal_basis === 'unknown',
  }
  const sale = bone.blocked ? null : previewNutrients(food, bone.edible ?? gramos)

  function cambiarUnidad(key) {
    tocado.current = true
    // A gramos, los que eran; a otra, una.
    poner({ ...cuanto, key, valor: key === 'g' ? Math.max(1, Math.round(gramos)) : 1 })
  }

  async function apuntar(e) {
    e.preventDefault()
    setOcupado(true)
    setFallo(false)
    try {
      const entry = await logFood({
        foodId: food.id,
        // Gramos, porción o medida, nunca dos.
        grams: enGramos ? valor : null,
        portionId: unidad.porcion?.id ?? null,
        measure: unidad.medida ?? null,
        quantity: enGramos ? 1 : valor,
        mealSlot: slot,
        // El día que estás mirando, no el que marca el móvil.
        loggedAt: momentForDay(dayIso),
        withBone: bone.on,
      })
      await onDone(entry)
    } catch {
      setFallo(true)
      setOcupado(false)
    }
  }

  // A qué se refieren las kcal: es un dato del alimento, y la ficha sigue donde estaba.
  async function setBasis(basis) {
    setOcupado(true)
    try {
      setFood(await correctFood(food.id, { kcal_basis: basis }))
    } catch {
      setFallo(true)
    } finally {
      setOcupado(false)
    }
  }

  return (
    <>
      <form className="ficha" aria-hidden={corrigiendo || undefined} onSubmit={apuntar}>
        <header className="ficha-cabeza">
          <h2 className="ficha-nombre">{nombre ?? food.short_name ?? food.name}</h2>
          <button type="button" className="ficha-cerrar" aria-label="Cerrar" disabled={ocupado} onClick={onCerrar}>
            <svg viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true">
              <path d="M0 0l12 12M12 0L0 12" />
            </svg>
          </button>
        </header>
        <div className="ficha-dentro">
          <div className="ficha-acciones">
            {/* El catálogo compartido no es tuyo para corregirlo. */}
            {food.is_mine && (
              <button type="button" className="ficha-corregir" aria-label="Corregir este alimento" disabled={ocupado} onClick={() => setCorrigiendo(true)}>
                Corregir
              </button>
            )}
            <Favorito
              que="alimento"
              id={food.id}
              favorito={food.favorite}
              onCambio={(favorite) => {
                setFood((f) => ({ ...f, favorite }))
                onFavorito?.()
              }}
            />
          </div>
          <Procedencia source={source} />
          <div className="ficha-rueda">
            <div className={`ficha-cifra${enGramos ? '' : ' es-palabra'}`}>
              <RuedaVertical
                key={`${unidad.key} ${vuelta}`}
                grande
                nombre="Cantidad"
                valor={valor}
                paso={unidad.paso}
                unidad={palabra}
                onValor={(v) => {
                  tocado.current = true
                  setCuanto((c) => ({ ...c, valor: v }))
                }}
                onFin={() => setVuelta((v) => v + 1)}
              />
              {/* La unidad se cambia donde se lee, junto a la cifra: el selector, encima de su palabra. */}
              <select aria-label="Unidad" value={unidad.key} onChange={(e) => cambiarUnidad(e.target.value)}>
                {unidades.map((u) => (
                  <option key={u.key} value={u.key}>
                    {u.texto}
                  </option>
                ))}
              </select>
            </div>
          </div>
          {/* Sin medir es «—», no cero. */}
          <p className="ficha-sale">
            {!enGramos && `${unidad.medida ? '≈ ' : ''}${formatAmount(gramos)} · `}
            {formatMacro(sale?.kcal)} kcal · {formatMacro(sale?.protein)} g de proteína
          </p>
          {hasBone && <BoneNote food={food} amount={gramos} bone={bone} busy={ocupado} onToggle={() => setWithBone(!withBone)} onBasis={setBasis} />}
          <div role="group" aria-label="A qué comida" className="mover-a">
            {COMIDAS.map(([key, label]) => (
              <button key={key} type="button" aria-pressed={key === slot} onClick={() => setSlot(key)}>
                {label}
              </button>
            ))}
          </div>
          {fallo && (
            <p className="ficha-fallo" role="alert">
              No se ha podido guardar.
            </p>
          )}
        </div>
        <button type="submit" className="ficha-anadir" disabled={ocupado || !sale}>
          Añadir {dicho}
        </button>
      </form>
      {corrigiendo &&
        corregir(food, {
          onSaved: (otro) => {
            setFood(otro)
            setCorrigiendo(false)
          },
          onCancel: () => setCorrigiendo(false),
        })}
    </>
  )
}

// De dónde ha salido este alimento, contado **después** de resolverlo.
//
// El orden importa: un menú por adelantado —«¿escaneo o leo la etiqueta?»— te
// hace elegir una tecnología antes de saber cuál funciona. Contarlo después es
// una explicación, no una pregunta, y es lo que deja que el peldaño barato pase
// desapercibido cuando acierta.
//
// Sólo aparece cuando la cámara ha hecho algo. Si has elegido el alimento en la
// lista no hay nada que contar: ya sabes de dónde salió, lo has tocado tú.
function Procedencia({ source }) {
  if (source === 'catalogo') {
    return (
      <p className="hint food-source">
        Leído del código de barras. Ya lo tenías en tus alimentos.
      </p>
    )
  }
  if (source !== 'codigo') return null
  return (
    <>
      <p className="hint food-source">Leído del código de barras. No ha hecho falta la tabla.</p>
      <p className="hint food-source">Se guarda en tus alimentos, con su código.</p>
    </>
  )
}

// El hueso de lo que se va a registrar: si se pesa con él, cuánto se come, y
// —cuando hace falta— a qué se refieren las kcal de la etiqueta.
//
// Tres casos, según `kcal_basis`:
//   edible   — «300 g con hueso → 210 g comestibles»: los números salen de ahí.
//   as_sold  — la etiqueta ya cuenta el hueso; se calcula con lo pesado.
//   unknown  — se pregunta, y no se deja añadir hasta tener respuesta.
// Nadie lo supone a partir del número de la etiqueta: lo dice quien dio de alta
// el alimento. La base del catálogo no se discute: CIQUAL es comestible.
function BoneNote({ food, amount, bone, busy, onToggle, onBasis }) {
  const typical = food.refuse_source === 'referencia' ? 'típico' : 'medido'
  const canAnswer = food.is_mine && food.kcal_basis === 'unknown'
  return (
    <div className="food-bone">
      <button
        type="button"
        className={`chip${bone.on ? ' is-active' : ''}`}
        aria-pressed={bone.on}
        onClick={onToggle}
        disabled={busy}
      >
        Pesado con hueso
      </button>
      {bone.on && bone.edible != null && (
        <p className="hint food-bone-note">
          {formatAmount(amount)} con hueso → {formatAmount(bone.edible)} comestibles ·{' '}
          {formatMacro(food.refuse_pct)} % de hueso, {typical}
        </p>
      )}
      {bone.on && food.kcal_basis === 'as_sold' && (
        <p className="hint food-bone-note">
          Las kcal de la etiqueta ya cuentan el hueso: se calcula con lo que pesas.
        </p>
      )}
      {bone.on && canAnswer && (
        <div className="food-bone-basis">
          <p className="hint">{BASIS_QUESTION}</p>
          <div className="food-slots">
            {BASIS_OPTIONS.map((option) => (
              <button
                type="button"
                key={option.key}
                className={`chip${food.kcal_basis === option.key ? ' is-active' : ''}`}
                aria-pressed={food.kcal_basis === option.key}
                onClick={() => onBasis(option.key)}
                disabled={busy}
              >
                {option.label}
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

// La pregunta que decide la cuenta de un alimento con hueso, y sus respuestas.
// Una etiqueta de 190 kcal por 100 g en una bandeja de muslos puede ser de la
// bandeja (1 kg = 1.900 kcal) o de la carne limpia (700 g = 1.330 kcal), y no lo
// dice. Antes se suponía comparando la cifra con una tabla; ahora se pregunta,
// en palabras de quien tiene la bandeja en la mano.
export const BASIS_QUESTION = '¿Las kcal de la etiqueta cuentan el hueso?'
export const BASIS_OPTIONS = [
  { key: 'edible', label: 'No, son solo de la carne' },
  { key: 'as_sold', label: 'Sí, son de la pieza entera' },
]
