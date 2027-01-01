// Un plato que se cambia antes de apuntarlo (#559): sólo lo de hoy, nunca la receta.
import {
  anadir,
  cambiar,
  cantidadDe,
  conMitad,
  desdeFila,
  desdePlato,
  gramosDe,
  kcalDe,
  nombreDe,
  paraApuntar,
  ponCantidad,
  quitar,
} from './platoAjustado.js'

const FILA = {
  id: 9,
  dish_id: 4,
  dish_name: 'Contramuslo, patata y judía verde',
  kcal: 640,
  items: [
    { food_id: 1, food_name: 'Pollo, contramuslo, crudo', short_name: 'Contramuslo', grams: 180, kcal_100g: 180 },
    { food_id: 2, food_name: 'Patata, cruda', short_name: 'Patata', grams: 200, kcal_100g: 80 },
    { food_id: 3, food_name: 'Judía verde, cruda', short_name: 'Judía verde', grams: 150, kcal_100g: 30 },
    { food_id: 4, food_name: 'Aceite de oliva', short_name: 'Aceite de oliva', grams: 13, kcal_100g: 900 },
  ],
}
const ARROZ = { food_id: 50, name: 'Arroz cocido', short_name: 'Arroz cocido', grams: 150, kcal: 195 }
const uid = (a, nombre) => a.items.find((i) => i.nombre === nombre).uid
const base = () => desdeFila(FILA)

it('sin cambiar nada son las kcal del plan y no hay nada que mandar', () => {
  expect(kcalDe(base())).toBe(640)
  expect(nombreDe(base())).toBe('Contramuslo, patata y judía verde')
  expect(paraApuntar(base())).toBeNull()
})

it('medio plato baja todo a la mitad, y volver a uno lo deja como estaba', () => {
  const medio = conMitad(base())
  expect(medio.items.map((i) => gramosDe(medio, i))).toEqual([90, 100, 75, 6.5])
  expect(kcalDe(medio)).toBeCloseTo(323, 0)
  expect(paraApuntar(medio)).toMatchObject({ status: 'done', servings: 0.5, name: 'Contramuslo, patata y judía verde' })
  expect(paraApuntar(conMitad(medio))).toBeNull()
})

it('otra cantidad cambia las kcal, también con medio plato', () => {
  const a = ponCantidad(base(), uid(base(), 'Patata'), 80)
  expect(kcalDe(a)).toBeCloseTo(646 - 96, 0)
  const medio = conMitad(base())
  const b = ponCantidad(medio, uid(medio, 'Patata'), 80)
  expect(gramosDe(b, b.items[1])).toBe(80)
  expect(paraApuntar(b).items[1]).toEqual({ food_id: 2, grams: 80, with_bone: false })
})

it('otro ingrediente pone el nombre y las kcal al día', () => {
  const a = cambiar(base(), uid(base(), 'Patata'), ARROZ)
  expect(nombreDe(a)).toBe('Contramuslo, arroz y judía verde')
  expect(a.items[1]).toMatchObject({ food_id: 50, nombre: 'Arroz cocido' })
  expect(kcalDe(a)).toBeCloseTo(646 - 160 + 195, 0)
  expect(paraApuntar(a)).toMatchObject({ status: 'done', dish_id: null, servings: 1 })
})

it('algo sin medir deja las kcal en «—», nunca en 0', () => {
  const a = cambiar(base(), uid(base(), 'Patata'), { ...ARROZ, kcal: null })
  expect(kcalDe(a)).toBeNull()
})

it('sin ningún ingrediente no hay kcal', () => {
  expect(kcalDe(base().items.reduce((a, i) => quitar(a, i.uid), base()))).toBeNull()
})

it.each([
  ['Contramuslo, patata y judía verde', 'Patata', 'Contramuslo y judía verde'],
  ['Patata con contramuslo', 'Patata', 'Contramuslo'],
  ['Lentejas de la abuela', 'Patata', 'Lentejas de la abuela'],
])('quitar de «%s» %s: «%s»', (dish_name, quien, queda) => {
  const a = desdeFila({ ...FILA, dish_name })
  expect(nombreDe(quitar(a, uid(a, quien)))).toBe(queda)
})

it.each([
  ['Contramuslo, patata y judía verde', 'Contramuslo, patata, judía verde y arroz'],
  ['Croquetas de patata y atún', 'Croquetas de patata y atún con arroz'],
  ['Contramuslo con patata', 'Contramuslo con patata y arroz'],
])('añadir a «%s»: «%s»', (dish_name, queda) => {
  expect(nombreDe(anadir(desdeFila({ ...FILA, dish_name }), ARROZ))).toBe(queda)
})

it('cambiar lo que va dentro de un nombre cambia esa palabra', () => {
  const a = desdeFila({ ...FILA, dish_name: 'Tortilla de patatas' })
  expect(nombreDe(cambiar(a, uid(a, 'Patata'), { ...ARROZ, short_name: 'Calabacín' }))).toBe('Tortilla de calabacín')
})

it('otro plato entra con una ración suya y dice que se cambió', () => {
  const a = desdePlato({
    id: 7,
    name: 'Wraps de carne',
    servings: 2,
    ingredients: [{ food_id: 8, food_name: 'Carne', grams: 300, kcal_100g: 200 }],
  })
  expect(kcalDe(a)).toBe(300)
  expect(paraApuntar(a)).toEqual({
    status: 'swapped',
    dish_id: 7,
    name: 'Wraps de carne',
    servings: 1,
    items: [{ food_id: 8, grams: 150, with_bone: false }],
  })
})

it('lo que va por piezas se dice y se cambia en piezas', () => {
  const huevo = { food_id: 5, food_name: 'Huevo', grams: 110, kcal_100g: 140, measure: '2 huevos', piece: { grams: 55, one: 'huevo', many: 'huevos' } }
  const a = desdeFila({ ...FILA, items: [huevo] })
  expect(cantidadDe(a, a.items[0])).toMatchObject({ texto: '2 huevos', valor: 2, paso: 0.5, gramos: 55 })
  const medio = conMitad(a)
  expect(cantidadDe(medio, medio.items[0]).texto).toBe('1 huevo')
  // Tres cuartos de huevo no se redondean a uno: van en gramos.
  const raro = conMitad(ponCantidad(a, a.items[0].uid, 82.5))
  expect(cantidadDe(raro, raro.items[0])).toMatchObject({ texto: '41,3 g', paso: 10, gramos: 1 })
})

it('una medida casera se queda en su medida, y el hueso va con lo pesado', () => {
  const a = anadir(base(), { food_id: 6, name: 'Aceite', grams: 30, kcal: 270, measure: 'cda', measure_count: 2, with_bone: true })
  const aceite = a.items.at(-1)
  expect(cantidadDe(a, aceite)).toMatchObject({ texto: '2 cdas', valor: 2 })
  expect(paraApuntar(a).items.at(-1)).toEqual({ food_id: 6, grams: 30, with_bone: true })
})
