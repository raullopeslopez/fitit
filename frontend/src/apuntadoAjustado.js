import { correctFoodEntry, deleteFoodEntry, moveFoodEntries, restoreFood, updateFoodGroup, weighLeftoverBone } from './api.js'
import { formatAmount, slotLabel } from './food.js'
import { cifraDe } from './platoAjustado.js'

// Lo que se cambia de una comida ya apuntada antes de cerrarla (#562): cuánto,
// cuántos platos, qué se quita. Las tomas están congeladas: aquí sólo se escala lo
// que se ve, y quien escala de verdad es el servidor.
//
// `cambios` guarda lo que se ha puesto, por toma (`cantidades`, en la unidad en que
// se cuenta) o por plato (`raciones`). Una toma que no está es la que era.
export const SIN_CAMBIOS = { cantidades: {}, raciones: {}, quitadas: [], huesos: {} }

const dos = (n) => Math.round(n * 100) / 100
const contada = (e) => Boolean(e.measure && e.measure_count)
const deAntes = (e) => (contada(e) ? e.measure_count : e.grams)
const MEDIA = 0.5
export const nombreDe = (e) => e.short_name ?? e.food_name
const tomasDe = (fila) => fila.entries ?? [fila.entry]

export const racionesDe = (plato, c) => c.raciones[plato.key] ?? plato.raciones
const factorDe = (fila, c) => (fila.raciones ? racionesDe(fila, c) / fila.raciones : 1)
const valorDe = (e, fila, c) => c.cantidades[e.id] ?? dos(deAntes(e) * factorDe(fila, c))

// Cómo se dice y cómo se gira: «1½ cdas» de media en media, «150 g» de diez en diez.
export function cantidadDe(e, fila, c) {
  const valor = valorDe(e, fila, c)
  const estimada = c.cantidades[e.id] == null && (e.quantity_estimated === true || e.entry_source === 'estimated')
  const unidad = contada(e) ? `${e.measure}${valor > 1 ? 's' : ''}` : 'g'
  const texto = contada(e) ? `${cifraDe(valor, MEDIA)} ${unidad}` : formatAmount(valor)
  return { valor, unidad, paso: contada(e) ? MEDIA : 10, texto: estimada ? `≈ ${texto}` : texto }
}

export function platosDe(plato, c) {
  const valor = racionesDe(plato, c)
  const unidad = valor > 1 ? 'platos' : 'plato'
  return { valor, unidad, paso: MEDIA, texto: `${cifraDe(valor, MEDIA)} ${unidad}` }
}

export const ponCantidad = (c, e, valor) => ({ ...c, cantidades: { ...c.cantidades, [e.id]: valor } })
export const quitar = (c, e) => ({ ...c, quitadas: [...c.quitadas, e.id] })
export const ponHueso = (c, e, gramos) => ({ ...c, huesos: { ...c.huesos, [e.id]: gramos } })

// Otro número de platos: lo que se había corregido dentro crece con él.
export function ponRaciones(c, plato, valor) {
  const factor = valor / racionesDe(plato, c)
  const cantidades = { ...c.cantidades }
  for (const e of plato.entries) if (cantidades[e.id] != null) cantidades[e.id] = dos(cantidades[e.id] * factor)
  return { ...c, cantidades, raciones: { ...c.raciones, [plato.key]: valor } }
}

// Sin lo que se ha quitado. Un plato sin nada dentro ya no está.
export const quedan = (filas, c) =>
  filas
    .map((f) => (f.entries ? { ...f, entries: f.entries.filter((e) => !c.quitadas.includes(e.id)) } : f))
    .filter((f) => tomasDe(f).some((e) => !c.quitadas.includes(e.id)))

// `null` con algo sin medir: se imprime «—» (CLAUDE.md: NULL no es 0).
export function kcalDe(filas, c) {
  let total = 0
  for (const fila of quedan(filas, c)) {
    for (const e of tomasDe(fila)) {
      if (e.kcal == null) return null
      const antes = deAntes(e)
      total += antes ? (e.kcal * valorDe(e, fila, c)) / antes : e.kcal
    }
  }
  return total
}

/**
 * Lo que hay que escribir al cerrar: `textos`, uno por cosa cambiada; `hacer`, en
 * orden, y `deshacer`, que deja cada toma como estaba, o `null` si no se puede.
 * `mueve` es lo último: `{ entries, de, a, texto, groupId, entera }`.
 */
export function cambiosDe(filas, c, mueve = null) {
  const textos = []
  const hacer = []
  const deshacer = []
  const quitadas = []
  let reversible = true
  // Devolverlo a su comida va primero: el plato se corrige entero.
  if (mueve) deshacer.push(() => moveFoodEntries({ ids: mueve.entries.map((e) => e.id), mealSlot: mueve.de, groupId: mueve.groupId ?? null }))
  for (const fila of filas) {
    const siguen = tomasDe(fila).filter((e) => !c.quitadas.includes(e.id))
    const platos = fila.raciones != null && siguen.length ? racionesDe(fila, c) : fila.raciones
    if (platos !== fila.raciones) {
      const antes = platosDe(fila, SIN_CAMBIOS)
      textos.push(`${fila.nombre}: ${cifraDe(antes.valor, MEDIA)} → ${platosDe(fila, c).texto}`)
      hacer.push(() => updateFoodGroup(fila.groupId, { servings: platos }))
      deshacer.push(() => updateFoodGroup(fila.groupId, { servings: fila.raciones }))
    }
    for (const e of tomasDe(fila)) {
      if (!siguen.includes(e)) {
        quitadas.push(e)
        textos.push(`Quitado: ${nombreDe(e)}`)
        hacer.push(() => deleteFoodEntry(e.id))
        continue
      }
      const campo = contada(e) ? 'measure_count' : 'grams'
      const puesta = c.cantidades[e.id]
      if (puesta != null && puesta !== dos(deAntes(e) * factorDe(fila, c))) {
        const antes = cifraDe(deAntes(e), contada(e) ? MEDIA : 10)
        textos.push(`${nombreDe(e)}: ${antes} → ${cantidadDe(e, fila, c).texto}`)
        hacer.push(() => correctFoodEntry(e.id, { [campo]: puesta }))
        deshacer.push(() => correctFoodEntry(e.id, { [campo]: deAntes(e) }))
      }
      const hueso = c.huesos[e.id]
      if (hueso > 0 && hueso < e.grams) {
        // Pesado el hueso, no se vuelve atrás corrigiendo los gramos.
        reversible = false
        textos.push(`${nombreDe(e)}: hueso apuntado`)
        hacer.push(() => weighLeftoverBone(e.id, hueso))
      }
    }
  }
  if (quitadas.length) deshacer.push(() => restoreFood(quitadas))
  if (mueve) {
    textos.push(mueve.texto)
    hacer.push(() => moveFoodEntries({ ids: mueve.entries.map((e) => e.id), mealSlot: mueve.a, groupId: null }))
  }
  return { textos, hacer, deshacer: reversible ? deshacer : null, a: mueve?.a, entera: Boolean(mueve?.entera) }
}

// «Yogur: cena → snack».
export const deAqui = (e, a) => `${nombreDe(e)}: ${slotLabel(e.meal_slot).toLowerCase()} → ${slotLabel(a).toLowerCase()}`
