import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { Desglose, Marcador, MarcadorTira } from './Marcador.jsx'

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

describe('el marcador', () => {
  it('pone en grande lo que queda de kcal, con el objetivo al lado', () => {
    render(<Marcador day={dia()} />)
    expect(document.querySelector('.marcador-cifra')).toHaveTextContent('1967')
    expect(screen.getByText('kcal quedan')).toBeInTheDocument()
    expect(screen.getByText('de 2569')).toBeInTheDocument()
  })

  it('cada macro dice lo comido, el objetivo y lo que falta', () => {
    render(<Marcador day={dia()} />)
    expect(columna('Proteína')).toHaveTextContent('117 / 202 g')
    expect(columna('Proteína')).toHaveTextContent('faltan 85')
    expect(columna('Hidratos')).toHaveTextContent('2 / 280 g')
    expect(columna('Hidratos')).toHaveTextContent('faltan 278')
    expect(columna('Grasa')).toHaveTextContent('14 / 71 g')
    expect(columna('Grasa')).toHaveTextContent('faltan 57')
  })

  it('la barra de proteína va en el acento y las otras en tinta', () => {
    render(<Marcador day={dia()} />)
    const proteina = columna('Proteína').querySelector('.marcador-barra')
    expect(proteina).toHaveClass('is-protein')
    // 117 de 202 es un 58 %.
    expect(proteina.firstChild).toHaveStyle({ width: '58%' })
    expect(columna('Grasa').querySelector('.marcador-barra')).not.toHaveClass('is-protein')
  })

  it('pasado de kcal, dice lo que sobra y no una resta negativa', () => {
    render(<Marcador day={dia({ remaining_kcal: -200 })} />)
    expect(document.querySelector('.marcador-cifra')).toHaveTextContent('200')
    expect(screen.getByText('kcal de más')).toBeInTheDocument()
    expect(screen.queryByText('kcal quedan')).not.toBeInTheDocument()
  })

  it('pasado de grasa, lo dice con la cifra y sin juicio', () => {
    render(<Marcador day={dia({ remaining_fat: -9 })} />)
    expect(columna('Grasa')).toHaveTextContent('9 de más')
    expect(columna('Grasa').querySelector('.marcador-barra').className).not.toContain('danger')
  })

  it('la proteína cerrada lo dice, y su barra pasa a --pr entera', () => {
    render(<Marcador day={dia({ totals: { kcal: 2000, protein: 210, fat: 60, carbs: 200 }, remaining_protein: -8 })} />)
    expect(columna('Proteína')).toHaveTextContent('Cerrada')
    expect(columna('Proteína')).not.toHaveTextContent('faltan')
    expect(columna('Proteína').querySelector('.marcador-barra')).toHaveClass('is-closed')
  })

  it('sin nada comido, lo comido es una raya y lo que falta el objetivo entero', () => {
    render(
      <Marcador
        day={dia({
          totals: { kcal: null, protein: null, fat: null, carbs: null, fiber: null },
          remaining_kcal: 2569,
          remaining_protein: 202,
        })}
      />,
    )
    expect(document.querySelector('.marcador-cifra')).toHaveTextContent('2569')
    expect(columna('Proteína')).toHaveTextContent('— / 202 g')
    expect(columna('Proteína')).toHaveTextContent('faltan 202')
    // Un 0 % dibujaría un punto: sin nada comido no hay tramo lleno.
    expect(columna('Proteína').querySelector('.marcador-barra').firstChild).toHaveStyle({ width: '0%' })
  })

  it('sin objetivo, la cifra grande es lo comido y no hay barras ni «faltan»', () => {
    render(
      <Marcador
        day={dia({
          target_kcal: null,
          target_protein: null,
          target_fat: null,
          target_carbs: null,
          remaining_kcal: null,
          remaining_protein: null,
          remaining_fat: null,
          remaining_carbs: null,
        })}
      />,
    )
    expect(document.querySelector('.marcador-cifra')).toHaveTextContent('602')
    expect(screen.getByText('kcal llevas')).toBeInTheDocument()
    expect(columna('Proteína')).toHaveTextContent('117 g')
    expect(document.querySelectorAll('.marcador-barra')).toHaveLength(0)
    expect(screen.queryByText(/faltan/)).not.toBeInTheDocument()
  })

  it('tocarlo abre el desglose', async () => {
    const onDesglose = vi.fn()
    render(<Marcador day={dia()} onDesglose={onDesglose} />)
    await userEvent.click(screen.getByRole('button', { name: /kcal quedan/ }))
    expect(onDesglose).toHaveBeenCalled()
  })
})

describe('la tira del marcador', () => {
  it('dice en una línea lo que queda de kcal y de cada macro', () => {
    render(<MarcadorTira day={dia()} />)
    const tira = screen.getByRole('button', { name: /Quedan/ })
    expect(tira).toHaveTextContent('Quedan 1967 kcal')
    expect(tira).toHaveTextContent('P 85')
    expect(tira).toHaveTextContent('H 278')
    expect(tira).toHaveTextContent('G 57')
  })

  it('sin objetivo dice lo que llevas', () => {
    render(<MarcadorTira day={dia({ target_kcal: null, remaining_kcal: null, target_protein: null, remaining_protein: null, target_fat: null, remaining_fat: null, target_carbs: null, remaining_carbs: null })} />)
    const tira = screen.getByRole('button', { name: /Llevas/ })
    expect(tira).toHaveTextContent('Llevas 602 kcal')
    expect(tira).toHaveTextContent('P 117')
  })

  it('tocarla abre el desglose', async () => {
    const onDesglose = vi.fn()
    render(<MarcadorTira day={dia()} onDesglose={onDesglose} />)
    await userEvent.click(screen.getByRole('button', { name: /Quedan/ }))
    expect(onDesglose).toHaveBeenCalled()
  })
})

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
