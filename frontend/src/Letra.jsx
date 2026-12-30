import { PUNTO } from './marca.js'

// Una letra de «fitit» en curvas, en su propio grupo: las animaciones las
// aplastan por separado. Se pintan con la y hacia arriba.
export default function Letra({ letra, ...props }) {
  return (
    <g {...props}>
      <path d={letra.d} />
      {letra.punto != null && <circle cx={letra.punto} cy={PUNTO.y} r={PUNTO.r} />}
    </g>
  )
}
