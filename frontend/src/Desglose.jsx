import Sheet from './ui/Sheet.jsx'
import { formatMacro, slotLabel } from './food.js'

// «Tu día en cifras»: la hoja que abre tocar la cifra de Comida. Fue el
// desglose del marcador de Hoy (lienzo «Hoy: las macros, a la vista»,
// 2026-12-11); el marcador se fue con el diseño de antes y la hoja se queda.
//
// Todo lo que se resta llega restado del servidor (`remaining_*`, `restante`
// en `nutrition.py`). Aquí sólo se imprime: lo que sobra va con un «+», nunca
// como una resta negativa.

const target = (day, key) => day[`target_${key}`] ?? null
const remaining = (day, key) => day[`remaining_${key}`] ?? null

// Las cifras con signo de la fila «Faltan»: lo que sobra va con un +.
function falta(r) {
  if (r == null) return '—'
  return r < 0 ? `+${formatMacro(-r)}` : formatMacro(r)
}

const COLS = ['kcal', 'protein', 'carbs', 'fat']
// En el orden en que se comen, que no es el de `MEAL_SLOTS`.
const HUECOS = ['desayuno', 'comida', 'snack', 'cena']

// El desglose: «total o partes, no los dos». El total está a la vista en la
// cifra de Comida; las partes, por comida, al tocarla.
//
// Los subtotales llegan del servidor (`by_slot`): una comida con algo sin
// medir suma una raya, y esa regla vive en `sumar_nutrientes`.
// `children` es lo que se abre desde aquí: la nota de lo sin medir y la energía.
export function Desglose({ day, hoy = false, onClose, children = null }) {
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
        {children}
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
