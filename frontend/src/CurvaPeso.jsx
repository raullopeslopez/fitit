import { useId } from 'react'

import { formatKg, hoyIso } from './fases.js'
import { formatIsoDayMonth } from './format.js'

// Tu peso en el tiempo (#532): un círculo por pesada y, encima, tu media. La
// línea se corta donde no hay media, que es tras un hueco sin pesarte: unir los
// dos lados sería dibujar un peso que nadie midió.
//
// Con el dedo encima (`dia`, `gestos`: ver `useDedo.js`), una raya en ese día y lo
// que vino después, apagado. La cifra la dice quien la enseña, arriba.

const ANCHO = 358
const ALTO = 122
const SUELO = 98
const MARGEN = 8
// El hueco del que se dice algo, el mismo que rompe la media (`app/weight.py`).
const HUECO_DIAS = 30
// Lo que ocupa «sin pesadas», con aire.
const ANCHO_HUECO = 100
// Por debajo de esto, unos gramos parecerían una montaña.
const KG_MINIMO = 2

const MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic']
const dias = (iso) => {
  const [y, m, d] = iso.split('-').map(Number)
  return Date.UTC(y, m - 1, d) / 86400000
}

// Los primeros de mes que caen dentro, como mucho seis.
function meses(x0, x1) {
  const fechas = []
  const d = new Date(x0 * 86400000)
  d.setUTCDate(1)
  while (d.getTime() / 86400000 <= x1) {
    if (d.getTime() / 86400000 >= x0) fechas.push([d.getTime() / 86400000, MESES[d.getUTCMonth()]])
    d.setUTCMonth(d.getUTCMonth() + 1)
  }
  const cada = Math.ceil(fechas.length / 6)
  return fechas.filter((_, i) => i % cada === 0)
}

export function CurvaPeso({ pesadas, hoy = hoyIso(), dia = null, gestos }) {
  const id = useId()
  if (pesadas.length < 2) return null
  const xs = pesadas.map((p) => dias(p.measured_on))
  const x0 = xs[0]
  const x1 = Math.max(dias(hoy), xs.at(-1))
  const kgs = pesadas.flatMap((p) => [p.kg, p.average_kg ?? p.kg])
  const medio = (Math.max(...kgs) + Math.min(...kgs)) / 2
  const alto = Math.max(Math.max(...kgs) - Math.min(...kgs), KG_MINIMO)
  const X = (d) => MARGEN + ((d - x0) / (x1 - x0 || 1)) * (ANCHO - 2 * MARGEN)
  const Y = (kg) => MARGEN + ((medio + alto / 2 - kg) / alto) * (SUELO - 3 * MARGEN)

  const tramos = [[]]
  pesadas.forEach((p, i) => {
    if (p.average_kg == null) tramos.push([])
    else tramos.at(-1).push([X(xs[i]), Y(p.average_kg)])
  })
  const lineas = tramos.filter((t) => t.length > 0)
  const huecos = xs
    .slice(1)
    .map((x, i) => ({ desde: X(xs[i]), hasta: X(x), dias: x - xs[i], y: (Y(pesadas[i].kg) + Y(pesadas[i + 1].kg)) / 2 }))
    .filter((h) => h.dias > HUECO_DIAS && h.hasta - h.desde > ANCHO_HUECO)
  const conMedia = pesadas.filter((p) => p.average_kg != null)
  const ultima = pesadas.at(-1).average_kg == null ? null : lineas.at(-1).at(-1)
  const rotulos = meses(x0, x1)
  const leyenda = conMedia.length
    ? `Tu media de peso: ${formatKg(conMedia[0].average_kg)} el ${formatIsoDayMonth(conMedia[0].measured_on)}, ${formatKg(conMedia.at(-1).average_kg)} el ${formatIsoDayMonth(conMedia.at(-1).measured_on)}`
    : `Tus ${pesadas.length} pesadas`

  const leida = dia == null ? null : pesadas[dia]
  const xDia = leida && X(xs[dia])
  const media = lineas.map((t) => (
    // Un punto solo también se pinta: el extremo redondo de una línea de largo cero.
    <path key={t[0][0]} className="curva-media" d={`M${t.map((p) => p.map((n) => n.toFixed(1)).join(' ')).join('L')}${t.length === 1 ? 'h0' : ''}`} />
  ))

  return (
    <svg {...gestos?.(xs.map(X), ANCHO)} className="curva" role="img" aria-label={leyenda} viewBox={`0 0 ${ANCHO} ${ALTO}`}>
      <line className="curva-suelo" x1="0" x2={ANCHO} y1={SUELO} y2={SUELO} />
      {rotulos.map(([d, mes]) => (
        <text key={d} className="curva-rotulo" x={Math.min(X(d), ANCHO - 26)} y={ALTO - 6}>
          {mes}
        </text>
      ))}
      {rotulos.length === 0 && (
        <text className="curva-rotulo" x="0" y={ALTO - 6}>
          {formatIsoDayMonth(pesadas[0].measured_on)}
        </text>
      )}
      {pesadas.map((p, i) => (
        <circle key={p.measured_on} className={`curva-pesada${leida && i > dia ? ' es-luego' : ''}`} cx={X(xs[i])} cy={Y(p.kg)} r="3.5" />
      ))}
      {leida ? (
        <>
          <clipPath id={id}>
            <rect x="-4" y="-4" width={xDia + 4} height={ALTO} />
          </clipPath>
          <line className="curva-dedo" x1={xDia} x2={xDia} y1="0" y2={SUELO} />
          <g className="es-luego">{media}</g>
          <g clipPath={`url(#${id})`}>{media}</g>
          <circle className="curva-ahora" cx={xDia} cy={Y(leida.average_kg ?? leida.kg)} r="7" />
        </>
      ) : (
        media
      )}
      {!leida && ultima && <circle className="curva-ahora" cx={ultima[0]} cy={ultima[1]} r="5.5" />}
      {huecos.map((h) => (
        <text key={h.desde} className="curva-rotulo" x={(h.desde + h.hasta) / 2} y={Math.min(h.y + 22, SUELO - 8)} textAnchor="middle">
          sin pesadas
        </text>
      ))}
    </svg>
  )
}
