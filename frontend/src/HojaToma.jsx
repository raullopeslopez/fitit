import { useEffect, useRef, useState } from 'react'

import { MEASURES, TALLAS, formatAmount, gramosDeOtraMedida, measureLabel } from './food.js'

// La hoja de editar una toma (E4.3, #475; docs/rediseno.md §5). Elegido en el canvas «Sistema de diseño Fitit» el
// 2026-12-12: − / + en círculos neutros (5C), tallas en segmentado a todo el
// ancho (6A), la ⓘ se abre debajo, en la hoja (7A), y «Deshacer» en un aviso
// oscuro sobre la barra (8A).
//
// Cambiar la cantidad cuesta tres toques —tocar la toma, «+», cerrar—, sin
// teclado. No hay «Guardar»: cerrar guarda (CLAUDE.md, los mínimos toques), y
// lo que cambió sale abajo con «Deshacer». Ni selector de unidad ni «Día y
// hora»: la toma se cuenta en su medida, y el día lo cambia el chat.

// En el orden en que se comen, y como lo enseña la hoja (§5).
const COMIDAS = [
  { key: 'desayuno', label: 'Desayuno' },
  { key: 'comida', label: 'Comida' },
  { key: 'snack', label: 'Snack' },
  { key: 'cena', label: 'Cena' },
]
const NOMBRE_COMIDA = Object.fromEntries(COMIDAS.map((c) => [c.key, c.label]))

const TALLA_KEYS = ['small', 'normal', 'large']
// Una medida estándar es rasa o colmada; una tuya, más pequeña o más grande que
// la de siempre (sólo para hoy). Las piezas del producto no tienen tallas.
const TALLAS_ESTANDAR = ['Rasa', 'Normal', 'Colmada']
const TALLAS_TUYAS = ['Más pequeño', 'Como siempre', 'Más grande']
const MASCULINAS = new Set(['vaso'])

function tallasDe(entry) {
  if (!entry.measure) return null
  if (entry.quantity_source === 'standard') return TALLAS_ESTANDAR
  if (entry.quantity_source === 'usual' || entry.quantity_source === 'portion') return TALLAS_TUYAS
  return null
}

// «1 cda colmada», «2 vasos más grande»: la talla dicha, si no es la normal.
function etiquetaMedida(entry, count, size) {
  const base = measureLabel(entry.measure, count)
  if (!size || size === 'normal') return base
  const tallas = tallasDe(entry)
  if (tallas === TALLAS_ESTANDAR) {
    const fem = !MASCULINAS.has(entry.measure)
    return `${base} ${size === 'small' ? (fem ? 'rasa' : 'raso') : fem ? 'colmada' : 'colmado'}`
  }
  return `${base} ${size === 'small' ? 'más pequeño' : 'más grande'}`
}

// Los gramos que saldrán con lo que hay puesto en la hoja.
function gramosDeLaHoja(entry, s) {
  if (s.typed != null) return s.typed
  if (entry.measure && entry.measure_count) {
    return gramosDeOtraMedida(entry.grams, entry.measure_count, s.count, entry.measure_size, s.size)
  }
  return s.grams
}

// Lo que hay que mandar al cerrar, lo que lo deshace y la frase del aviso; o
// `null` si nada cambió. Exportada para los tests.
export function cambioDeLaToma(entry, s) {
  const cambio = {}
  const deshacer = {}
  let antes = null
  let despues = null
  const sizeAntes = entry.measure_size ?? 'normal'
  if (s.typed != null && s.typed !== entry.grams) {
    // Escribir gramos es pesar: la toma deja de ser «2 cdas».
    cambio.grams = s.typed
    deshacer.grams = entry.grams
    antes = entry.measure ? etiquetaMedida(entry, entry.measure_count, sizeAntes) : formatAmount(entry.grams)
    despues = formatAmount(s.typed)
  } else if (s.typed == null && entry.measure && entry.measure_count) {
    if (s.count !== entry.measure_count || (s.size ?? 'normal') !== sizeAntes) {
      cambio.measure_count = s.count
      cambio.measure_size = s.size ?? 'normal'
      deshacer.measure_count = entry.measure_count
      deshacer.measure_size = sizeAntes
      antes = etiquetaMedida(entry, entry.measure_count, sizeAntes)
      despues = etiquetaMedida(entry, s.count, s.size)
    }
  } else if (s.typed == null && s.grams !== entry.grams) {
    cambio.grams = s.grams
    deshacer.grams = entry.grams
    antes = formatAmount(entry.grams)
    despues = formatAmount(s.grams)
  }
  if (s.slot !== (entry.meal_slot ?? null)) {
    cambio.meal_slot = s.slot
    deshacer.meal_slot = entry.meal_slot ?? null
    if (antes == null) {
      antes = NOMBRE_COMIDA[entry.meal_slot] ?? 'Sin comida'
      despues = NOMBRE_COMIDA[s.slot] ?? 'Sin comida'
    }
  }
  if (!Object.keys(cambio).length) return null
  return { cambio, deshacer, texto: `${entry.food_name}: ${antes} → ${despues}` }
}

// De dónde sale lo que pesa una medida: la frase de la ⓘ.
function origenDeLaMedida(entry) {
  if (entry.quantity_source === 'standard' && MEASURES[entry.measure]) {
    return `Medida de cocina: ${MEASURES[entry.measure]} ml.`
  }
  if (entry.quantity_source === 'package') return 'Lo dice el paquete.'
  if (entry.quantity_source === 'usual') {
    return entry.quantity_estimated
      ? 'Tu medida. La estimó un chat y aún no la has confirmado.'
      : 'Tu medida, la que guardaste.'
  }
  if (entry.quantity_source === 'portion') return 'La ración del alimento.'
  if (entry.quantity_estimated) return 'Es una estimación.'
  return 'No consta de dónde sale.'
}

function hora(iso) {
  return new Date(iso).toLocaleTimeString('es-ES', { hour: '2-digit', minute: '2-digit' })
}

function numero(n) {
  return n.toLocaleString('es-ES', { maximumFractionDigits: 1 })
}

// `volver`: la toma es un ingrediente de un plato y se entró desde su hoja
// (#503). Arriba sale «‹ Lentejas con chorizo», que vuelve al plato guardando
// lo cambiado, igual que cerrar: es la misma hoja, sin una encima de otra.
export default function HojaToma({ entry, revision = null, conHueso = false, volver = null, onClose, onDelete }) {
  const conMedida = Boolean(entry.measure && entry.measure_count)
  const [count, setCount] = useState(entry.measure_count ?? 1)
  const [size, setSize] = useState(entry.measure_size ?? 'normal')
  const [grams, setGrams] = useState(entry.grams)
  const [slot, setSlot] = useState(entry.meal_slot ?? null)
  // Tocar la cifra deja escribir gramos el día que se pesa.
  const [escribiendo, setEscribiendo] = useState(false)
  const [texto, setTexto] = useState('')
  const [info, setInfo] = useState(false)
  const [hueso, setHueso] = useState('')
  const campo = useRef(null)

  useEffect(() => {
    if (escribiendo) campo.current?.focus()
  }, [escribiendo])

  const escrito = escribiendo ? Number(texto.replace(',', '.')) : null
  const typed = escrito != null && Number.isFinite(escrito) && escrito > 0 ? escrito : null
  const estado = { count, size, grams, typed, slot }
  const g = gramosDeLaHoja(entry, estado)
  // Las kcal congeladas, reescaladas por los gramos: lo que guardará el
  // servidor (`escalar_nutrientes`). `null` no es 0: sin kcal medidas, «—».
  const kcal = entry.kcal == null || !entry.grams ? null : (entry.kcal * g) / entry.grams
  const tallas = tallasDe(entry)
  // «≈» sólo si la medida aún es estándar y el error pesa en calorías: una
  // talla de diferencia (¼ de la medida) mueve 20 kcal o más.
  const aprox = typed == null && entry.quantity_source === 'standard' && kcal != null && kcal * 0.25 >= 20
  const ml = entry.volume_ml != null && entry.grams ? (entry.volume_ml * g) / entry.grams : null

  function salir(fn) {
    const cambio = cambioDeLaToma(entry, estado)
    const huesoG = hueso.trim() ? Number(hueso.replace(',', '.')) : null
    if (huesoG != null && huesoG > 0 && huesoG < g) fn(cambio, huesoG)
    else fn(cambio)
  }
  const cerrar = () => salir(onClose)

  const mas = conMedida ? () => setCount((c) => (c < 1 ? 1 : c + 1)) : () => setGrams((v) => Math.round((v + 10) * 100) / 100)
  const menos = conMedida
    ? () => setCount((c) => (c > 1 ? c - 1 : 0.5))
    : () => setGrams((v) => Math.round((v - 10) * 100) / 100)
  const sinMenos = conMedida ? count <= 0.5 : grams - 10 <= 0
  const [cifra, unidad] = conMedida
    ? (() => {
        const label = measureLabel(entry.measure, count)
        const i = label.indexOf(' ')
        return [label.slice(0, i), label.slice(i + 1)]
      })()
    : [numero(g), 'g']
  const porMedida = conMedida ? entry.grams / (entry.measure_count * TALLAS[entry.measure_size || 'normal']) : null

  return (
    <div className="hoja-toma-scrim" onClick={cerrar}>
      <section
        className="hoja-toma"
        role="dialog"
        aria-modal="true"
        aria-label={`Editar ${entry.food_name}`}
        onClick={(e) => e.stopPropagation()}
      >
        <span className="hoja-toma-asa" aria-hidden="true" />
        {volver && (
          <button type="button" className="hoja-toma-volver" onClick={() => salir(volver.onVolver)}>
            ‹ {volver.texto}
          </button>
        )}
        <header className="hoja-toma-cabecera">
          <span className="hoja-toma-icono" aria-hidden="true">
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
              <path d="M7 3v8a2 2 0 0 0 4 0V3M9 11v10M16 3c-2 2-2 6 0 8v10" />
            </svg>
          </span>
          <div className="hoja-toma-titulo">
            <h2>{entry.food_name}</h2>
            <p>
              {NOMBRE_COMIDA[slot] ?? 'Sin comida'} · {hora(entry.logged_at)}
            </p>
          </div>
          <button type="button" className="hoja-toma-cerrar" aria-label="Cerrar" onClick={cerrar}>
            <span aria-hidden="true">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round">
                <path d="M7 7l10 10M17 7L7 17" />
              </svg>
            </span>
          </button>
        </header>

        {revision}

        <div className="hoja-toma-cantidad">
          <button
            type="button"
            className="hoja-toma-paso"
            aria-label={conMedida ? 'Una menos' : 'Diez gramos menos'}
            onClick={menos}
            disabled={escribiendo || sinMenos}
          >
            <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" aria-hidden="true">
              <path d="M5 12h14" />
            </svg>
          </button>
          <div className="hoja-toma-centro">
            {escribiendo ? (
              <span className="hoja-toma-escribir">
                <input
                  ref={campo}
                  aria-label="Gramos"
                  inputMode="decimal"
                  value={texto}
                  onChange={(e) => setTexto(e.target.value)}
                  onKeyDown={(e) => e.key === 'Enter' && cerrar()}
                />
                <span className="hoja-toma-unidad">g</span>
              </span>
            ) : (
              <button
                type="button"
                className="hoja-toma-cifra"
                aria-label="Escribir los gramos"
                data-testid="toma-cifra"
                onClick={() => {
                  setTexto(String(numero(g)))
                  setEscribiendo(true)
                }}
              >
                <span className="hoja-toma-numero">{cifra}</span> <span className="hoja-toma-unidad">{unidad}</span>
              </button>
            )}
            <span className="hoja-toma-sub">
              <span data-testid="toma-sub">
                {aprox ? '≈ ' : ''}
                {conMedida || typed != null ? (
                  <>
                    <span className="num">{numero(ml ?? g)}</span> {ml != null ? 'ml' : 'g'} ·{' '}
                  </>
                ) : null}
                <span className="num">{kcal == null ? '—' : Math.round(kcal)}</span> kcal
              </span>
              {conMedida && (
                <button
                  type="button"
                  className={`hoja-toma-info${info ? ' is-abierta' : ''}`}
                  aria-label="De dónde sale la medida"
                  aria-expanded={info}
                  onClick={() => setInfo((v) => !v)}
                >
                  <span aria-hidden="true">
                    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
                      <circle cx="12" cy="12" r="9" />
                      <path d="M12 11v5M12 7.5v.5" />
                    </svg>
                  </span>
                </button>
              )}
            </span>
          </div>
          <button
            type="button"
            className="hoja-toma-paso"
            aria-label={conMedida ? 'Una más' : 'Diez gramos más'}
            onClick={mas}
            disabled={escribiendo}
          >
            <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" aria-hidden="true">
              <path d="M12 5v14M5 12h14" />
            </svg>
          </button>
        </div>

        {info && conMedida && (
          <div className="hoja-toma-origen">
            <p className="hoja-toma-origen-peso">
              {measureLabel(entry.measure, 1)}: <span className="num">{numero(porMedida)}</span> g
            </p>
            <p>{origenDeLaMedida(entry)}</p>
          </div>
        )}

        {tallas && !escribiendo && (
          <div role="group" aria-label="Talla" className="hoja-toma-seg hoja-toma-tallas">
            {TALLA_KEYS.map((k, i) => (
              <button key={k} type="button" aria-pressed={size === k} onClick={() => setSize(k)}>
                {tallas[i]}
              </button>
            ))}
          </div>
        )}

        {conHueso && (
          <div className="hoja-toma-hueso">
            <label htmlFor={`hueso-${entry.id}`}>Hueso que ha sobrado</label>
            <input
              id={`hueso-${entry.id}`}
              inputMode="decimal"
              placeholder="g"
              value={hueso}
              onChange={(e) => setHueso(e.target.value)}
            />
          </div>
        )}

        <p className="hoja-toma-grupo">Comida</p>
        <div role="group" aria-label="Comida" className="hoja-toma-seg">
          {COMIDAS.map((c) => (
            <button key={c.key} type="button" aria-pressed={slot === c.key} onClick={() => setSlot(c.key)}>
              {c.label}
            </button>
          ))}
        </div>

        <button type="button" className="hoja-toma-borrar" onClick={onDelete}>
          Borrar toma
        </button>
      </section>
    </div>
  )
}

// «Aceite de oliva: 1 cda → 2 cdas» · Deshacer, encima de la casilla: el mismo
// sitio para todo lo que se deshace (8A, #528). Se va solo.
export function AvisoDeshacer({ texto, onDeshacer = null, onFin, ms = 5000 }) {
  // Lo que cambió se lee entero, y el nombre cede. Sin cambio, va todo seguido.
  const i = texto.includes('→') ? texto.lastIndexOf(': ') : -1
  const fin = useRef(onFin)
  fin.current = onFin
  useEffect(() => {
    const t = setTimeout(() => fin.current(), ms)
    return () => clearTimeout(t)
  }, [texto, ms])
  return (
    <div className="aviso-deshacer" role="status">
      <span className="aviso-deshacer-texto">
        {i > 0 ? (
          <>
            <span className="aviso-deshacer-nombre">{texto.slice(0, i)}</span>
            <span className="aviso-deshacer-cambio">{texto.slice(i)}</span>
          </>
        ) : (
          <span>{texto}</span>
        )}
      </span>
      {onDeshacer && (
        <button type="button" onClick={onDeshacer}>
          Deshacer
        </button>
      )}
    </div>
  )
}
