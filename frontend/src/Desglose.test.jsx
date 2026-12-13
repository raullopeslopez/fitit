import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { Desglose } from './Desglose.jsx'

// El marcador de Hoy (lienzo «Hoy: las macros, a la vista», 2026-12-11): lo
// que queda de kcal en grande y las tres macros con su barra, siempre arriba,
// con plan o sin él. Los `remaining_*` llegan restados del servidor
// (`restante`, en `nutrition.py`); aquí sólo se imprimen.
function dia(overrides = {}) {
  return {
    date: '2026-12-11',
    entries: [],
    totals: { kcal: 602, protein: 117, fat: 14, carbs: 2, fiber: null },
    unknown: { kcal: 0, protein: 0, fat: 0, carbs: 0, fiber: 1 },
    by_slot: [],
    target_kcal: 2569,
    target_protein: 202,
    target_fat: 71,
    target_carbs: 280,
    remaining_kcal: 1967,
    remaining_protein: 85,
    remaining_fat: 57,
    remaining_carbs: 278,
    ...overrides,
  }
}

const columna = (label) => screen.getByText(label).closest('.marcador-macro')

describe('el desglose', () => {
  const porComida = [
    { slot: 'desayuno', totals: { kcal: 265, protein: 60, fat: 2, carbs: 2 } },
    { slot: 'comida', totals: { kcal: 336, protein: 57, fat: 12, carbs: 0 } },
    { slot: 'snack', totals: { kcal: null, protein: null, fat: null, carbs: null } },
    { slot: 'cena', totals: { kcal: null, protein: null, fat: null, carbs: null } },
  ]
  const conEntradas = [
    { id: 1, meal_slot: 'desayuno' },
    { id: 2, meal_slot: 'comida' },
  ]
  const fila = (nombre) => screen.getByRole('rowheader', { name: nombre }).closest('tr')

  it('es una hoja «Tu día en cifras» con una fila por comida apuntada', () => {
    render(<Desglose day={dia({ by_slot: porComida, entries: conEntradas })} hoy onClose={() => {}} />)
    const hoja = screen.getByRole('dialog', { name: 'Tu día en cifras' })
    expect(within(hoja).getByRole('columnheader', { name: 'kcal' })).toBeInTheDocument()
    expect(fila('Desayuno')).toHaveTextContent('2656022')
    expect(fila('Comida')).toHaveTextContent('33657012')
    expect(within(hoja).queryByRole('rowheader', { name: 'Cena' })).not.toBeInTheDocument()
  })

  it('cierra con lo comido, el objetivo y lo que falta', () => {
    render(<Desglose day={dia({ by_slot: porComida, entries: conEntradas })} hoy onClose={() => {}} />)
    expect(fila('Comido')).toHaveTextContent('6021172' + '14')
    expect(fila('Objetivo')).toHaveTextContent('256920228071')
    expect(fila('Faltan')).toHaveTextContent('19678527857')
  })

  it('lo que se pasa del objetivo va con un +, no con una resta negativa', () => {
    render(<Desglose day={dia({ by_slot: porComida, entries: conEntradas, remaining_fat: -9 })} hoy onClose={() => {}} />)
    expect(fila('Faltan')).toHaveTextContent('+9')
  })

  it('dice qué comidas faltan por apuntar', () => {
    render(<Desglose day={dia({ by_slot: porComida, entries: conEntradas })} hoy onClose={() => {}} />)
    expect(screen.getByText('Snack y cena, aún sin apuntar.')).toBeInTheDocument()
  })

  it('una comida apuntada sin cifra medida suma una raya, no un cero', () => {
    const sinMedir = porComida.map((g) => (g.slot === 'comida' ? { ...g, totals: { ...g.totals, kcal: null } } : g))
    render(<Desglose day={dia({ by_slot: sinMedir, entries: conEntradas })} hoy onClose={() => {}} />)
    expect(fila('Comida').querySelectorAll('td')[0]).toHaveTextContent('—')
  })

  it('sin objetivo no hay filas de objetivo ni de lo que falta', () => {
    render(
      <Desglose
        day={dia({ by_slot: porComida, entries: conEntradas, target_kcal: null, target_protein: null, target_fat: null, target_carbs: null })}
        hoy
        onClose={() => {}}
      />,
    )
    expect(screen.queryByRole('rowheader', { name: 'Objetivo' })).not.toBeInTheDocument()
    expect(screen.queryByRole('rowheader', { name: 'Faltan' })).not.toBeInTheDocument()
  })
})
