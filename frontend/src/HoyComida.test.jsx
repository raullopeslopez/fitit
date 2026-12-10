import { render, screen } from '@testing-library/react'

import { Ahora } from './HoyComida.jsx'

const ENTRADA = {
  id: 1,
  log_date: '2026-10-24',
  slot: 'desayuno',
  dish_id: 7,
  dish_name: 'Batido de proteína de suero',
  grams: [500],
  kcal: 200,
  status: null,
  log_entry_id: null,
}

// Un solo mandarina por pantalla (DESIGN.md). Los días que la banda de entreno
// abre Hoy, su «Entrenar» es la acción; «Comido» pasa a Hueso, como «Lo comí»
// cuando el mandarina estaba en «Añadir comida».
describe('«Comido» en lo que toca ahora', () => {
  it('en mandarina cuando nada más lo pide', () => {
    render(<Ahora entrada={ENTRADA} hechas={[]} platos={[]} onChanged={() => {}} />)
    expect(screen.getByRole('button', { name: 'Comido' })).not.toHaveClass('is-segundo')
  })

  it('en Hueso cuando el entreno va arriba', () => {
    render(<Ahora entrada={ENTRADA} hechas={[]} platos={[]} onChanged={() => {}} segundo />)
    expect(screen.getByRole('button', { name: 'Comido' })).toHaveClass('is-segundo')
  })
})

// Un hueco de cocina (fase 3b de la consulta) no tiene plato que dar por
// comido: se rellena desde Semana o el chat, o se dice qué se comió.
describe('un hueco de cocina en lo que toca ahora', () => {
  const HUECO = { ...ENTRADA, slot: 'cena', dish_id: null, dish_name: '', grams: [], items: [], kcal: 580, cooking: true }

  it('se nombra así y no ofrece «Comido», sólo «Otra cosa»', () => {
    render(<Ahora entrada={HUECO} hechas={[]} platos={[]} onChanged={() => {}} />)
    expect(screen.getByRole('heading', { name: 'Hueco de cocina' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Comido' })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Otra cosa' })).toBeInTheDocument()
  })
})
