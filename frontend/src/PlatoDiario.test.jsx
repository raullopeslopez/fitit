import { agrupar, racionesTexto } from './PlatoDiario.jsx'

// Un plato, una cosa (#503). Las tomas de un plato apuntado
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
