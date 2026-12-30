import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import HojaToma from './HojaToma.jsx'
import { HojaPlato, agrupar, racionesTexto } from './PlatoDiario.jsx'

// Un plato, una fila que abre su hoja (#503). Las tomas de un plato apuntado
// comparten `group_id`; lo de Tus platos de antes se agrupa por `dish_id`.

function toma(id, overrides = {}) {
  return {
    id,
    logged_at: '2026-12-19T13:20:00Z',
    meal_slot: 'comida',
    food_id: id * 10,
    food_name: `Alimento ${id}`,
    grams: 100,
    kcal: 100,
    measure: null,
    measure_count: null,
    quantity_source: null,
    quantity_estimated: null,
    entry_source: 'dish',
    dish_id: null,
    group_id: null,
    group_name: null,
    group_servings: null,
    ...overrides,
  }
}

const lentejas = (id, extra = {}) =>
  toma(id, { dish_id: 7, group_id: 'g1', group_name: 'lentejas con chorizo', group_servings: 1, ...extra })

test('las tomas de un plato se juntan en una fila, en el sitio de la primera', () => {
  const filas = agrupar([toma(1), lentejas(2), toma(3), lentejas(4)])
  expect(filas.map((f) => f.tipo)).toEqual(['toma', 'plato', 'toma'])
  expect(filas[1].entries.map((e) => e.id)).toEqual([2, 4])
  expect(filas[1].nombre).toBe('Lentejas con chorizo')
})

test('lo de Tus platos de antes se agrupa por plato y hora, sin raciones', () => {
  const antes = (id) => toma(id, { dish_id: 7, group_name: 'Lentejas del lunes' })
  const [plato] = agrupar([antes(1), antes(2)])
  expect(plato.tipo).toBe('plato')
  expect(plato.raciones).toBeNull()
  expect(plato.groupId).toBeNull()
})

test('las raciones se dicen en medios', () => {
  expect(racionesTexto(1).texto).toBe('1 ración')
  expect(racionesTexto(0.5).texto).toBe('½ ración')
  expect(racionesTexto(1.5).texto).toBe('1½ raciones')
  expect(racionesTexto(2).texto).toBe('2 raciones')
  expect(racionesTexto(null).texto).toBe('—')
})

function abrirPlato(entries, props = {}) {
  const onClose = vi.fn()
  const onIngrediente = vi.fn()
  const [plato] = agrupar(entries)
  render(<HojaPlato plato={plato} onClose={onClose} onIngrediente={onIngrediente} {...props} />)
  return { onClose, onIngrediente }
}

test('media ración más y cerrar: guarda las raciones nuevas', async () => {
  const { onClose } = abrirPlato([lentejas(1, { kcal: 400 }), lentejas(2, { kcal: 209 })])
  const hoja = screen.getByRole('dialog', { name: 'Editar Lentejas con chorizo' })
  expect(within(hoja).getByTestId('plato-kcal')).toHaveTextContent('609 kcal')
  await userEvent.click(screen.getByRole('button', { name: 'Media ración más' }))
  expect(within(hoja).getByTestId('plato-cifra')).toHaveTextContent('1½ raciones')
  expect(within(hoja).getByTestId('plato-kcal')).toHaveTextContent('914 kcal')
  await userEvent.click(screen.getByRole('button', { name: 'Cerrar' }))
  expect(onClose).toHaveBeenCalledWith({ raciones: 1.5, nombre: null })
})

test('cerrar sin tocar nada no cambia nada', async () => {
  const { onClose } = abrirPlato([lentejas(1)])
  await userEvent.click(screen.getByRole('button', { name: 'Cerrar' }))
  expect(onClose).toHaveBeenCalledWith({ raciones: null, nombre: null })
})

test('no baja de media ración', async () => {
  abrirPlato([lentejas(1, { group_servings: 0.5 })])
  expect(screen.getByRole('button', { name: 'Media ración menos' })).toBeDisabled()
})

test('un ingrediente sin kcal deja el plato en «—», no en una suma parcial', () => {
  abrirPlato([lentejas(1, { kcal: 400 }), lentejas(2, { kcal: null })])
  expect(screen.getByTestId('plato-kcal')).toHaveTextContent('— kcal')
})

test('lo de Tus platos de antes no trae − / + de raciones', () => {
  abrirPlato([toma(1, { dish_id: 7, group_name: 'Lentejas' })])
  expect(screen.queryByRole('button', { name: 'Media ración más' })).toBeNull()
})

test('los ingredientes salen con su medida y tocarlos entra en ellos', async () => {
  const { onIngrediente } = abrirPlato([
    lentejas(1, { food_name: 'Chorizo', grams: 30, quantity_estimated: true }),
    lentejas(2),
  ])
  expect(screen.getByText('Ingredientes')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: /Chorizo/ }))
  expect(onIngrediente).toHaveBeenCalledWith(1)
  expect(screen.getByRole('button', { name: /Chorizo/ })).toHaveTextContent('≈ 30 g')
})

test('dentro de un ingrediente, «‹ Lentejas con chorizo» vuelve y guarda lo cambiado', async () => {
  const onVolver = vi.fn()
  render(
    <HojaToma
      entry={lentejas(1, { food_name: 'Chorizo', grams: 30 })}
      volver={{ texto: 'Lentejas con chorizo', onVolver }}
      onClose={() => {}}
      onDelete={() => {}}
    />,
  )
  await userEvent.click(screen.getByRole('button', { name: 'Diez gramos más' }))
  await userEvent.click(screen.getByRole('button', { name: '‹ Lentejas con chorizo' }))
  expect(onVolver).toHaveBeenCalledWith(expect.objectContaining({ cambio: { grams: 40 } }))
})
