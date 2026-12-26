import { useEffect, useRef, useState } from 'react'

import { tap } from './platform/haptics.js'
import { miles } from './steps.js'
import { Sheet } from './ui'

// La rueda (#537): el arco de arriba de una rueda grande, de borde a borde. Se
// gira con el pulgar, la aguja marca el valor y vibra en cada raya. Es la única
// forma de poner una cifra girando en toda la app.
const GRADOS = 2.25 // entre raya y raya: 160 por vuelta
const RADIO = 260
const ANCHO = 480 // lo más ancha que es una hoja; de lo que sobra se ve menos arco
const ALTO = 174
const CENTRO_Y = 275
const A_LA_VISTA = 34 // rayas a cada lado de la aguja; más allá ya no se ven

const rad = (grados) => (grados * Math.PI) / 180
const angulo = (centro, p) => (Math.atan2(Math.max(1, centro.y - p.y), p.x - centro.x) * 180) / Math.PI

// Cuántas rayas avanza el valor al llevar el dedo de un punto a otro alrededor
// del centro: a la izquierda sube, a la derecha baja, como una rueda de verdad.
export const girar = (centro, desde, hasta) => (angulo(centro, hasta) - angulo(centro, desde)) / GRADOS

const decimalesDe = (paso) => (Number.isInteger(paso) ? 0 : 1)

// «190», «97,8», «10.000».
export function cifra(valor, paso) {
  return valor >= 1000 ? miles(valor) : valor.toFixed(decimalesDe(paso)).replace('.', ',')
}

/**
 * La rueda en sí. `n` es el valor contado en pasos (190 cm de 1 en 1 es 190;
 * 10.000 pasos de 500 en 500, 20): así no hay restos de coma flotante y los
 * números caen siempre en la raya larga.
 */
export default function Rueda({ nombre, unidad, min, max, paso, medio = 5, marca = String, n, onN }) {
  const caja = useRef(null)
  const gesto = useRef(null)
  const primera = Math.round(min / paso)
  const ultima = Math.round(max / paso)
  const valor = Number((n * paso).toFixed(1))

  useEffect(() => caja.current?.focus({ preventScroll: true }), [])

  function ir(a) {
    const nuevo = Math.min(ultima, Math.max(primera, Math.round(a)))
    if (nuevo === n) return
    tap()
    onN(nuevo)
  }

  function centro() {
    const r = caja.current.getBoundingClientRect()
    return { x: r.left + r.width / 2, y: r.top + CENTRO_Y }
  }

  function tecla(e) {
    const a = {
      ArrowLeft: n - 1, ArrowDown: n - 1, ArrowRight: n + 1, ArrowUp: n + 1,
      PageDown: n - 10, PageUp: n + 10, Home: primera, End: ultima,
    }[e.key]
    if (a === undefined) return
    e.preventDefault()
    ir(a)
  }

  const rayas = []
  for (let k = Math.max(primera, n - A_LA_VISTA); k <= Math.min(ultima, n + A_LA_VISTA); k += 1) rayas.push(k)

  return (
    <div
      ref={caja}
      className={`rueda${max >= 10000 ? ' es-larga' : ''}`}
      role="slider"
      tabIndex={0}
      aria-label={nombre}
      aria-valuemin={min}
      aria-valuemax={max}
      aria-valuenow={valor}
      aria-valuetext={`${cifra(valor, paso)} ${unidad}`}
      onKeyDown={tecla}
      onPointerDown={(e) => {
        gesto.current = { desde: { x: e.clientX, y: e.clientY }, n }
        e.currentTarget.setPointerCapture?.(e.pointerId)
      }}
      onPointerMove={(e) => {
        const g = gesto.current
        if (g) ir(g.n + girar(centro(), g.desde, { x: e.clientX, y: e.clientY }))
      }}
      onPointerUp={() => {
        gesto.current = null
      }}
      onPointerCancel={() => {
        gesto.current = null
      }}
    >
      <svg aria-hidden="true" className="rueda-dibujo" width={ANCHO} height={ALTO} viewBox={`0 0 ${ANCHO} ${ALTO}`}>
        <g transform={`translate(${ANCHO / 2} ${CENTRO_Y})`}>
          <circle className="rueda-disco" r={RADIO} />
          <g transform={`rotate(${-n * GRADOS})`}>
            {rayas.map((k) => {
              const largo = k % 10 === 0 ? 26 : k % medio === 0 ? 18 : 11
              return (
                <line
                  key={k}
                  className={`rueda-raya${largo === 26 ? ' es-larga' : ''}`}
                  y1={7 - RADIO}
                  y2={7 - RADIO + largo}
                  transform={`rotate(${k * GRADOS})`}
                />
              )
            })}
          </g>
          {/* Los números no giran con la rueda: se leen siempre derechos. */}
          {rayas
            .filter((k) => k % 10 === 0)
            .map((k) => {
              const a = rad((k - n) * GRADOS)
              return (
                <text key={k} className="rueda-marca" x={Math.sin(a) * 211} y={-Math.cos(a) * 211} dy="5">
                  {marca(Math.round(k * paso))}
                </text>
              )
            })}
        </g>
      </svg>
      <span className="rueda-aguja" aria-hidden="true" />
      <p className="rueda-valor" aria-hidden="true">
        <span className="rueda-num">{cifra(valor, paso)}</span>
        <span className="rueda-unidad">{unidad}</span>
      </p>
    </div>
  )
}

/**
 * La hoja con la rueda y su único botón, que dice lo que va a poner. Cerrarla
 * sin tocarlo no cambia nada. Empieza en `valor`, a su raya más cercana.
 */
export function HojaRueda({ titulo, nota, valor, accion = 'Poner', onPoner, onClose, ...rueda }) {
  const { min, max, paso, unidad } = rueda
  const [n, setN] = useState(() => Math.round(Math.min(max, Math.max(min, valor)) / paso))
  const puesto = Number((n * paso).toFixed(1))

  return (
    <Sheet open clase="hoja-rueda" title={titulo} onClose={onClose}>
      {nota && <p className="rueda-nota">{nota}</p>}
      <Rueda {...rueda} nombre={titulo} n={n} onN={setN} />
      <div className="rueda-pie">
        <button type="button" className="primary rueda-boton" onClick={() => onPoner(puesto)}>
          {`${accion} ${cifra(puesto, paso)} ${unidad}`}
        </button>
      </div>
    </Sheet>
  )
}
