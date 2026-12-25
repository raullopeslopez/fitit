import { ANCHO, DISCO, LETRAS, PUNTO, RADIO } from './marca.js'

// Las letras de «fitit» en curvas, cada una en su grupo: la animación de
// arranque las aplasta por separado. Se pintan con la y hacia arriba.
export function Letra({ letra, ...props }) {
  return (
    <g {...props}>
      <path d={letra.d} />
      {letra.punto != null && <circle cx={letra.punto} cy={PUNTO.y} r={PUNTO.r} />}
    </g>
  )
}

// El logo: el disco delante y «fitit» detrás (DESIGN.md → Marca). Los colores
// los pone la hoja según el fondo: todo cobalto de día; de noche y sobre
// cobalto, el disco en limón y las letras en loza.
const AIRE = 150
const ALTO = 716

export default function Wordmark() {
  return (
    <h1 className="wordmark" aria-label="fitit">
      <svg viewBox={`0 ${-ALTO} ${2 * RADIO + AIRE + ANCHO} ${ALTO}`} aria-hidden="true" focusable="false">
        <path
          className="wordmark-disco"
          d={DISCO}
          fill="currentColor"
          fillRule="evenodd"
          transform={`translate(${RADIO} ${-RADIO}) scale(${RADIO / 100})`}
        />
        <g fill="currentColor" transform={`translate(${2 * RADIO + AIRE} 0) scale(1 -1)`}>
          {LETRAS.map((letra) => (
            <Letra key={letra.x} letra={letra} transform={`translate(${letra.x} 0)`} />
          ))}
        </g>
      </svg>
    </h1>
  )
}
