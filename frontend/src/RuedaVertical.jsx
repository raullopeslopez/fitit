import { useLayoutEffect, useRef, useState } from 'react'

import { tap } from './platform/haptics.js'
import { cifraDe } from './platoAjustado.js'

// La rueda vertical (#559): la cifra de una línea crece en su sitio y sus vecinas
// pasan por encima y por debajo. Es el desplazamiento del propio móvil, con su
// inercia; vibra en cada cifra. Tocar la elegida la deja teclear.
const ALTO = 34
// En la ficha de un alimento, donde la cifra es lo que se viene a decir.
const ALTO_GRANDE = 48
const CABEN = 5000

// Hasta aquí, los gramos van de 1 en 1: en el aceite o el queso, 10 son muchos.
const FINO = 50

// De paso en paso, con la cifra de ahora en su sitio aunque no caiga en un paso:
// 125 g se queda entre 120 y 130, no se redondea.
function escalera(valor, paso) {
  const tope = Math.max(valor + paso * 20, paso * 100)
  const lista = []
  const enGramos = paso > 1
  for (let v = enGramos ? 1 : paso; v <= tope; v += enGramos && v < FINO ? 1 : paso) lista.push(v)
  if (!lista.includes(valor)) lista.push(valor)
  return lista.sort((a, b) => a - b)
}

const leer = (texto) => {
  const n = Number(texto.trim().replace(',', '.'))
  return Number.isFinite(n) && n > 0 && n <= CABEN ? n : null
}

/**
 * `valor` en la unidad en que se dice (gramos, huevos) y `unidad`, su palabra.
 * `onValor` con cada cifra; `onFin`, al acabar de teclear. `grande`, la de la ficha,
 * donde la unidad también se toca.
 */
export default function RuedaVertical({ nombre, valor, paso, unidad, grande = false, onValor, onFin }) {
  const alto = grande ? ALTO_GRANDE : ALTO
  const clase = grande ? `giro es-grande${unidad === 'g' ? '' : ' es-palabra'}` : 'giro'
  const tira = useRef(null)
  const caja = useRef(null)
  const [lista] = useState(() => escalera(valor, paso))
  const [tecleando, setTecleando] = useState(false)
  const puesto = useRef(lista.indexOf(valor))
  const actual = Math.max(0, lista.indexOf(valor))

  // El tamaño y la tinta de cada cifra, por lo lejos que está del centro.
  function curvar() {
    const el = tira.current
    const centro = el.scrollTop / alto
    const desde = Math.max(0, Math.floor(centro) - 4)
    for (let i = desde; i < Math.min(lista.length, desde + 10); i += 1) {
      const lejos = Math.abs(i - centro)
      const n = el.children[i]
      n.style.transform = grande
        ? `translateY(${(centro - i) * lejos * 4}px) scale(${Math.max(0.42, 1 - (lejos < 1 ? 0.35 * lejos : 0.12 + 0.23 * lejos))})`
        : `translateY(${(centro - i) * lejos * 2.5}px) scale(${Math.max(0.6, 1 - 0.14 * lejos)})`
      n.style.opacity = lejos <= 1 ? 1 : Math.max(0, 1 - (lejos - 1) * 0.6)
    }
  }

  useLayoutEffect(() => {
    if (tecleando) return
    tira.current.scrollTop = puesto.current * alto
    curvar()
    // En la ficha no se ha tocado la cifra: el foco es del panel.
    if (!grande) caja.current.focus({ preventScroll: true })
  }, [tecleando])

  function ir(i) {
    const n = Math.min(lista.length - 1, Math.max(0, i))
    if (n === puesto.current) return
    puesto.current = n
    tap()
    onValor(lista[n])
  }

  function saltar(i) {
    ir(i)
    tira.current.scrollTop = puesto.current * alto
  }

  if (tecleando) {
    return (
      <span className={`${clase} es-campo`}>
        <input
          className="giro-campo"
          inputMode="decimal"
          autoComplete="off"
          aria-label={`${nombre}, en ${unidad}`}
          defaultValue={cifraDe(valor, 1)}
          autoFocus
          onFocus={(e) => e.target.select()}
          onChange={(e) => {
            // A medias o vacío no es una cantidad: se queda la última que lo era.
            const n = leer(e.target.value)
            if (n != null) onValor(n)
          }}
          onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()}
          onBlur={onFin}
        />
        <span className="giro-unidad">{unidad}</span>
      </span>
    )
  }

  return (
    <span
      ref={caja}
      className={clase}
      role="spinbutton"
      tabIndex={0}
      aria-label={nombre}
      aria-valuemin={lista[0]}
      aria-valuemax={lista.at(-1)}
      aria-valuenow={valor}
      aria-valuetext={`${cifraDe(valor, paso)} ${unidad}`}
      onKeyDown={(e) => {
        // Como se ven: la de arriba es la menor.
        const a = { ArrowUp: -1, ArrowDown: 1, PageUp: -10, PageDown: 10 }[e.key]
        if (e.key === 'Enter') setTecleando(true)
        else if (a) saltar(puesto.current + a)
        else return
        e.preventDefault()
      }}
    >
      <span className="giro-elegida" aria-hidden="true" />
      <span
        ref={tira}
        className="giro-tira"
        onScroll={() => {
          curvar()
          ir(Math.round(tira.current.scrollTop / alto))
        }}
      >
        {lista.map((v, i) => (
          <span
            key={v}
            className={`giro-cifra${i === actual ? ' is-elegida' : ''}`}
            onClick={() =>
              i === puesto.current ? setTecleando(true) : tira.current.scrollTo?.({ top: i * alto, behavior: 'smooth' })
            }
          >
            {cifraDe(v, paso)}
          </span>
        ))}
      </span>
      <span className="giro-cursor" aria-hidden="true" />
      <span className="giro-unidad" aria-hidden="true">
        {unidad}
      </span>
      {grande && (
        <svg className="giro-abre" viewBox="0 0 11 7" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M1 1l4.5 4.5L10 1" />
        </svg>
      )}
    </span>
  )
}
