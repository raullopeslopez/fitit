// Un plato que se cambia antes de apuntarlo (#559): otra cantidad, otro
// ingrediente, medio plato, otro plato. Es lo de hoy; la receta no se toca.
//
// Aquí no se escribe ninguna cifra nutricional: las kcal son una previsión para
// la pantalla, con `previewNutrients` (ver la nota de food.js). Quien congela es
// el servidor, desde los gramos que salen de `paraApuntar`.
//
// Los gramos se guardan a plato entero y `parte` los escala al leerlos: pasar a
// medio plato y volver deja cada uno donde estaba.
import { formatAmount, measureLabel, previewNutrients } from './food.js'
import { fold } from './format.js'

const dos = (n) => Math.round(n * 100) / 100
const PASO_GRAMOS = 10
const PASO_PIEZAS = 0.5
// Lo que puede separarse de media pieza y seguir diciéndose en piezas.
const CASI = 0.1

let siguiente = 0
const nuevoUid = () => `n${(siguiente += 1)}`

const corto = (nombre) => nombre.split(',')[0].trim()

// Un ingrediente del plan o de una receta.
const deReceta = (i, n, grams) => ({
  uid: `i${n}`,
  food_id: i.food_id,
  nombre: i.short_name ?? corto(i.food_name),
  grams,
  kcal_100g: i.kcal_100g ?? null,
  piece: i.piece ?? null,
  with_bone: Boolean(i.with_bone),
  cambiado: Boolean(i.changed),
})

// Uno de tus alimentos, con la cantidad que repites. Sus kcal vienen ya de esa
// cantidad (y del hueso, si lo lleva).
const deAlimento = (f) => ({
  food_id: f.food_id,
  nombre: f.short_name ?? corto(f.name),
  grams: f.grams,
  kcal_100g: f.kcal == null ? null : (f.kcal / f.grams) * 100,
  piece: f.measure
    ? {
        grams: f.grams / (f.measure_count ?? 1),
        one: measureLabel(f.measure, 1).replace(/^\S+\s/, ''),
        many: measureLabel(f.measure, 2).replace(/^\S+\s/, ''),
      }
    : null,
  with_bone: Boolean(f.with_bone),
})

const nuevo = (datos) => ({ parte: 1, tocado: false, ...datos, antes: datos.items })

// La comida del plan, con los gramos que el plan congeló.
export const desdeFila = (fila) =>
  nuevo({
    dishId: null,
    nombre: fila.dish_name,
    kcal: fila.kcal ?? null,
    items: (fila.items ?? []).map((i, n) => deReceta(i, n, i.grams)),
  })

// Otro plato tuyo en su lugar: una ración.
export const desdePlato = (plato) =>
  nuevo({
    dishId: plato.id,
    nombre: plato.name,
    kcal: null,
    items: (plato.ingredients ?? []).map((i, n) => deReceta(i, n, i.grams / (plato.servings || 1))),
  })

const con = (a, items) => ({ ...a, tocado: true, items })

export const conMitad = (a) => ({ ...a, parte: a.parte === 1 ? 0.5 : 1 })
export const gramosDe = (a, item) => dos(item.grams * a.parte)

export const ponCantidad = (a, uid, grams) =>
  con(a, a.items.map((i) => (i.uid === uid ? { ...i, grams: grams / a.parte } : i)))
export const quitar = (a, uid) => con(a, a.items.filter((i) => i.uid !== uid))
// Lo que pones viene con tu cantidad, aunque el plato sea medio.
export const cambiar = (a, uid, alimento) =>
  con(a, a.items.map((i) => (i.uid === uid ? { ...deAlimento(alimento), grams: alimento.grams / a.parte, uid } : i)))
export const anadir = (a, alimento) =>
  con(a, [...a.items, { ...deAlimento(alimento), grams: alimento.grams / a.parte, uid: nuevoUid() }])

// Cómo se dice la cantidad de un ingrediente y de cuánto en cuánto se cambia:
// en piezas (½) si las tiene y cae cerca de una media; si no, en gramos (10).
// `gramos` es lo que pesa una unidad de `valor`.
export function cantidadDe(a, item) {
  const g = gramosDe(a, item)
  if (item.piece) {
    const n = g / item.piece.grams
    const medias = Math.round(n * 2) / 2
    if (medias >= PASO_PIEZAS && medias <= 8 && Math.abs(n - medias) <= CASI) {
      return {
        valor: medias,
        paso: PASO_PIEZAS,
        gramos: item.piece.grams,
        unidad: medias <= 1 ? item.piece.one : item.piece.many,
        texto: `${cifraDe(medias, PASO_PIEZAS)} ${medias <= 1 ? item.piece.one : item.piece.many}`,
      }
    }
  }
  return { valor: g, paso: PASO_GRAMOS, gramos: 1, unidad: 'g', texto: formatAmount(g) }
}

// «½», «1½» en piezas; «125», «37,5» en gramos.
export function cifraDe(valor, paso) {
  if (paso === PASO_PIEZAS && Number.isInteger(valor * 2)) {
    const entero = Math.floor(valor)
    return `${entero || ''}${valor > entero ? '½' : ''}`
  }
  return valor.toLocaleString('es-ES', { maximumFractionDigits: 1, useGrouping: false })
}

// `null` con algo sin medir, o sin nada: se imprime «—» (CLAUDE.md: NULL no es 0).
export function kcalDe(a) {
  if (!a.tocado && a.parte === 1 && a.kcal != null) return a.kcal
  if (!a.items.length) return null
  let total = 0
  for (const i of a.items) {
    const suyas = previewNutrients(i, gramosDe(a, i))?.kcal
    if (suyas == null) return null
    total += suyas
  }
  return dos(total)
}

// ── El nombre al día ────────────────────────────────────────────────────────
// «Contramuslo, patata y judía verde» con arroz por patata es «Contramuslo,
// arroz y judía verde». Lo que el nombre no nombra no lo cambia.

const singular = (s) => s.replace(/(?<=[aeiou])s$/, '').replace(/(?<=[lnrd])es$/, '')
const casa = (parte, nombre) => {
  const [p, n] = [singular(fold(parte)), singular(fold(nombre))]
  return p === n || n.startsWith(`${p} `) || p.startsWith(`${n} `)
}
const sinPunto = (nombre) => nombre.replace(/ (cocid|crud)[oa]s?$/i, '')
const minuscula = (s) => s.charAt(0).toLowerCase() + s.slice(1)
const mayuscula = (s) => s.charAt(0).toUpperCase() + s.slice(1)

const leer = (nombre) => {
  const corte = nombre.indexOf(' con ')
  const partes = (s) => (s ? s.split(/, | y | e /).filter(Boolean) : [])
  return corte < 0
    ? [partes(nombre), []]
    : [partes(nombre.slice(0, corte)), partes(nombre.slice(corte + 5))]
}
const enLista = (partes) => {
  if (partes.length < 2) return partes.join('')
  const ultima = partes.at(-1)
  return `${partes.slice(0, -1).join(', ')} ${/^h?i(?!e)/i.test(fold(ultima)) ? 'e' : 'y'} ${ultima}`
}

// La palabra dentro de una parte: «Tortilla de patatas».
function dentro(parte, viejo, puesto) {
  const palabras = parte.split(' ')
  const i = palabras.findIndex((p) => singular(fold(p)) === singular(fold(viejo)))
  return i < 0 ? null : [...palabras.slice(0, i), puesto, ...palabras.slice(i + 1)].join(' ')
}

export function nombreDe(a) {
  const quitados = a.antes.filter((i) => !a.items.some((x) => x.uid === i.uid))
  const cambiados = a.antes
    .map((i) => [i, a.items.find((x) => x.uid === i.uid)])
    .filter(([i, x]) => x && x.food_id !== i.food_id)
  const puestos = a.items.filter((x) => !a.antes.some((i) => i.uid === x.uid))
  if (!quitados.length && !cambiados.length && !puestos.length) return a.nombre

  let [cabeza, cola] = leer(a.nombre)
  // ¿El nombre es la lista de lo que lleva, o es un nombre?
  const esLista = cabeza.length > 1 && cabeza.every((p) => a.antes.some((i) => casa(p, i.nombre)))
  for (const [viejo, otro] of cambiados) {
    const puesto = minuscula(sinPunto(otro.nombre))
    const pon = (p) => (casa(p, viejo.nombre) ? puesto : (dentro(p, viejo.nombre, puesto) ?? p))
    cabeza = cabeza.map(pon)
    cola = cola.map(pon)
  }
  for (const { nombre } of quitados) {
    cabeza = cabeza.filter((p) => !casa(p, nombre))
    cola = cola.filter((p) => !casa(p, nombre))
  }
  for (const { nombre } of puestos) {
    const puesto = minuscula(sinPunto(nombre))
    if (esLista && !cola.length) cabeza.push(puesto)
    else cola.push(puesto)
  }
  const nombre = [enLista(cabeza), enLista(cola)].filter(Boolean).join(' con ')
  return mayuscula(nombre || enLista(a.items.map((i) => minuscula(i.nombre))) || a.nombre)
}

const lineas = (a) => a.items.map((i) => ({ food_id: i.food_id, grams: gramosDe(a, i), with_bone: i.with_bone }))

// ¿Es distinto de lo que puso el plan? Lo que ya venía cambiado lo dice el servidor.
export const esCambiado = (a, item) => {
  const era = a.antes.find((i) => i.uid === item.uid)
  return Boolean(item.cambiado) || era?.food_id !== item.food_id || era.grams !== item.grams
}

// Lo que se guarda en el plan (#563): la comida entera, como ha quedado.
export const paraPlan = (a) => ({ name: nombreDe(a).slice(0, 160), items: lineas(a) })

// Lo que se manda al apuntar, o `null` si es justo lo que decía el plan.
export function paraApuntar(a) {
  if (a.dishId == null && !a.tocado && a.parte === 1) return null
  return {
    status: a.dishId == null ? 'done' : 'swapped',
    dish_id: a.dishId,
    name: nombreDe(a).slice(0, 160),
    servings: a.parte,
    items: lineas(a),
  }
}
