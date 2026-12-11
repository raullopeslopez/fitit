import Rueda from './Rueda.jsx'
import Sheet from './ui/Sheet.jsx'
import { formatMacro, macroBar, slotLabel } from './food.js'

// El marcador de Hoy (lienzo «Hoy: las macros, a la vista», 2026-12-11).
//
// Sustituye al pliegue «Macros del día» y a la regla de «con plan, sin
// cifras»: saber cuánto te falta costaba un toque sin plan y no se podía con
// él. Ahora está arriba siempre, y al bajar se queda pegado como tira.
//
// Todo lo que se resta llega restado del servidor (`remaining_*`, `restante`
// en `nutrition.py`). Aquí sólo se imprime y se decide cómo decirlo: lo que
// sobra se dice «de más», nunca como una resta negativa.
//
// **El color codifica progreso, no categoría** (el contrato de siempre): la
// proteína en el acento, kcal, hidratos y grasa en tinta; `--pr` sólo cuando la
// proteína se cierra. Pasarse de algo no lleva color ni icono: se dice con la
// cifra.

const COLUMNAS = [
  { key: 'protein', label: 'Proteína', short: 'P' },
  { key: 'carbs', label: 'Hidratos', short: 'H' },
  { key: 'fat', label: 'Grasa', short: 'G' },
]

const target = (day, key) => day[`target_${key}`] ?? null
const remaining = (day, key) => day[`remaining_${key}`] ?? null

// La cifra grande y su sello. Con objetivo, lo que queda; sin él, lo comido:
// un «quedan» sin meta no significa nada.
function heroe(day) {
  if (day.target_kcal == null) {
    return { valor: day.totals?.kcal ?? null, sello: 'kcal llevas', verbo: 'Llevas' }
  }
  const r = day.remaining_kcal ?? null
  if (r != null && r < 0) return { valor: -r, sello: 'kcal de más', verbo: 'De más' }
  return { valor: r, sello: 'kcal quedan', verbo: 'Quedan' }
}

// El pie de una columna: lo que falta, lo que sobra o, la proteína, cerrada.
function pie(day, key) {
  if (target(day, key) == null) return null
  const r = remaining(day, key)
  if (key === 'protein' && r != null && r <= 0) return { cerrada: true }
  if (r != null && r < 0) return { demas: -r }
  return { faltan: r }
}

export function Marcador({ day, onDesglose }) {
  const totals = day.totals ?? {}
  const h = heroe(day)
  const kcalBar = macroBar(totals.kcal, day.target_kcal)
  return (
    <button type="button" className="marcador" aria-haspopup="dialog" onClick={onDesglose} data-seccion>
      <span className="marcador-top">
        <span className="marcador-cifra">
          <Rueda valor={h.valor}>{formatMacro(h.valor)}</Rueda>
        </span>
        <span className="marcador-de">
          <span className="marcador-sello">{h.sello}</span>
          {day.target_kcal != null && (
            <span className="marcador-objetivo">de {formatMacro(day.target_kcal)}</span>
          )}
        </span>
      </span>
      {kcalBar && <Barra bar={kcalBar} />}
      <span className="marcador-macros">
        {COLUMNAS.map(({ key, label }) => (
          <Columna key={key} day={day} macro={key} label={label} />
        ))}
      </span>
    </button>
  )
}

function Columna({ day, macro, label }) {
  const eaten = day.totals?.[macro] ?? null
  const meta = target(day, macro)
  const bar = macroBar(eaten, meta)
  const p = pie(day, macro)
  return (
    <span className="marcador-macro">
      <span className="marcador-label">{label}</span>
      <span className="marcador-valor">
        <span className="marcador-comido">{formatMacro(eaten)}</span>
        <span className="marcador-meta">{meta != null ? ` / ${formatMacro(meta)} g` : ' g'}</span>
      </span>
      {bar && <Barra bar={bar} protein={macro === 'protein'} />}
      {p && (
        <span className="marcador-pie">
          {p.cerrada ? (
            'Cerrada'
          ) : p.demas != null ? (
            <>
              <span className="marcador-pie-cifra">{formatMacro(p.demas)}</span> de más
            </>
          ) : (
            <>
              faltan <span className="marcador-pie-cifra">{formatMacro(p.faltan)}</span>
            </>
          )}
        </span>
      )}
    </span>
  )
}

// Cerrada la proteína, la barra entera pasa a `--pr`: sólo la proteína se
// «cierra»; las demás, llenas, siguen en tinta.
function Barra({ bar, protein = false }) {
  const cerrada = protein && bar.closed
  return (
    <span
      className={`marcador-barra${protein ? ' is-protein' : ''}${cerrada ? ' is-closed' : ''}`}
      aria-hidden="true"
    >
      <span style={{ width: `${cerrada ? 100 : bar.done}%` }} />
    </span>
  )
}

// La tira: el marcador encogido a una línea, pegada arriba mientras el
// marcador está fuera de la pantalla. La frase se lee entera —«Quedan 1967
// kcal · P 85 · H 278 · G 57»—, así que el verbo de las kcal manda sobre las
// macros: con objetivo, lo que falta de cada una; sin él, lo que llevas.
export function MarcadorTira({ day, onDesglose }) {
  const h = heroe(day)
  const protein = macroBar(day.totals?.protein, day.target_protein)
  return (
    <button type="button" className="marcador-tira" aria-haspopup="dialog" onClick={onDesglose}>
      <span className="marcador-tira-linea">
        <span className="marcador-tira-kcal">
          <span className="marcador-tira-verbo">{h.verbo}</span>{' '}
          <span className="marcador-tira-cifra">{formatMacro(h.valor)}</span>{' '}
          <span className="marcador-sello">kcal</span>
        </span>
        <span className="marcador-tira-macros">
          {COLUMNAS.map(({ key, short }) => (
            <span key={key} className="marcador-tira-macro">
              {short} <span className="marcador-tira-num">{tiraCifra(day, key)}</span>
            </span>
          ))}
        </span>
      </span>
      {protein && (
        <span className={`marcador-tira-barra${protein.closed ? ' is-closed' : ''}`} aria-hidden="true">
          <span style={{ width: `${protein.done}%` }} />
        </span>
      )}
    </button>
  )
}

function tiraCifra(day, key) {
  const p = pie(day, key)
  if (!p) return formatMacro(day.totals?.[key] ?? null)
  if (p.cerrada) return '✓'
  if (p.demas != null) return `+${formatMacro(p.demas)}`
  return formatMacro(p.faltan)
}

// Las cifras con signo de la fila «Faltan»: lo que sobra va con un +.
function falta(r) {
  if (r == null) return '—'
  return r < 0 ? `+${formatMacro(-r)}` : formatMacro(r)
}

const COLS = ['kcal', 'protein', 'carbs', 'fat']
// En el orden en que se comen, que no es el de `MEAL_SLOTS`.
const HUECOS = ['desayuno', 'comida', 'snack', 'cena']

// El desglose: «total o partes, no los dos» (DESIGN.md → Marcador). El total
// está a la vista en el marcador; las partes, por comida, al tocarlo.
//
// Los subtotales llegan del servidor (`by_slot`): una comida con algo sin
// medir suma una raya, y esa regla vive en `sumar_nutrientes`.
export function Desglose({ day, hoy = false, onClose }) {
  const apuntadas = new Set((day.entries ?? []).map((e) => e.meal_slot ?? null))
  const filas = (day.by_slot ?? []).filter((g) => apuntadas.has(g.slot ?? null))
  const conObjetivo = COLS.some((k) => target(day, k) != null)
  const pendientes = HUECOS.filter((s) => !apuntadas.has(s)).map(slotLabel)
  return (
    <Sheet open title="Tu día en cifras" onClose={onClose}>
      <div className="sheet-body desglose">
        <table className="desglose-tabla">
          <thead>
            <tr>
              <th scope="col">
                <span className="visually-hidden">Comida</span>
              </th>
              <th scope="col">kcal</th>
              <th scope="col" className="is-protein">P</th>
              <th scope="col">H</th>
              <th scope="col">G</th>
            </tr>
          </thead>
          <tbody>
            {filas.map((g) => (
              <tr key={g.slot ?? 'sin-asignar'}>
                <th scope="row">{slotLabel(g.slot)}</th>
                {COLS.map((k) => (
                  <td key={k}>{formatMacro(g.totals?.[k] ?? null)}</td>
                ))}
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr>
              <th scope="row">Comido</th>
              {COLS.map((k) => (
                <td key={k}>{formatMacro(day.totals?.[k] ?? null)}</td>
              ))}
            </tr>
            {conObjetivo && (
              <>
                <tr>
                  <th scope="row">Objetivo</th>
                  {COLS.map((k) => (
                    <td key={k}>{formatMacro(target(day, k))}</td>
                  ))}
                </tr>
                <tr className="is-faltan">
                  <th scope="row">Faltan</th>
                  {COLS.map((k) => (
                    <td key={k}>{target(day, k) == null ? '—' : falta(remaining(day, k))}</td>
                  ))}
                </tr>
              </>
            )}
          </tfoot>
        </table>
        <p className="desglose-unidad">Proteína, hidratos y grasa en gramos.</p>
        {pendientes.length > 0 && (
          <p className="desglose-pendientes">
            {enumera(pendientes)}, {hoy ? 'aún sin apuntar' : 'sin apuntar'}.
          </p>
        )}
      </div>
    </Sheet>
  )
}

// «Snack y cena», «Comida, snack y cena»: la primera con mayúscula.
function enumera(nombres) {
  const bajas = nombres.map((n, i) => (i === 0 ? n : n.toLowerCase()))
  if (bajas.length === 1) return bajas[0]
  return `${bajas.slice(0, -1).join(', ')} y ${bajas.at(-1)}`
}
