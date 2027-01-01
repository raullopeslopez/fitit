import {
  correctFoodEntry, deleteFoodEntry, moveFoodEntries, restoreFood, swapFoodEntries, updateFoodGroup, weighLeftoverBone,
} from './api.js'
import { formatAmount, previewNutrients, slotLabel } from './food.js'
import { cifraDe, nombreDe as nombreConLoQueLleva } from './platoAjustado.js'

// Lo que se cambia de una comida ya apuntada antes de cerrarla (#562): cuánto,
// cuántos platos, qué. Las tomas están congeladas: aquí sólo se escala lo que se
// ve, y quien escribe las cifras de verdad es el servidor.
//
// `cambios` guarda lo que se ha puesto, por toma (`cantidades`, en la unidad en que
// se cuenta) o por plato (`raciones`). Una toma que no está es la que era. Lo que
// entra son tomas con `nueva` y un id de aquí: `puestas`, en el sitio de otra (por
// su id); `mas`, añadidas, por plato o sueltas; `platos`, uno en el sitio de otro.
export const SIN_CAMBIOS = { cantidades: {}, raciones: {}, quitadas: [], huesos: {}, puestas: {}, mas: {}, platos: {} }
export const SUELTAS = 'sueltas'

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

let siguiente = 0
const nuevoId = () => `n${(siguiente += 1)}`
const DEL_PLATO = ['dish_id', 'group_id', 'group_name', 'group_servings']

// Uno de tus alimentos como una toma más, con la cantidad que repites. `junto` es la
// toma a cuyo lado va: su comida, su hora y, si va en un plato, su plato.
function tomaDe(f, junto, enPlato) {
  return {
    id: nuevoId(), nueva: true, food_id: f.food_id, food_name: f.name, short_name: f.short_name ?? null,
    grams: f.grams, kcal: f.kcal ?? null, edible_grams: f.with_bone ? f.grams : null,
    measure: f.measure ?? null, measure_count: f.measure ? (f.measure_count ?? 1) : null, entry_source: 'manual',
    meal_slot: junto.meal_slot, logged_at: junto.logged_at, log_date: junto.log_date,
    ...Object.fromEntries(DEL_PLATO.map((k) => [k, enPlato ? (junto[k] ?? null) : null])),
  }
}
// Entra con su cantidad, aunque ya no sea un plato sino dos.
const conLaSuya = (c, e) => ponCantidad(c, e, deAntes(e))

export function cambiar(c, e, alimento) {
  const otra = { ...tomaDe(alimento, e, true), de: e.de ?? e.id }
  const ya = conLaSuya(c, otra)
  if (!e.nueva) return { ...ya, puestas: { ...c.puestas, [e.id]: otra } }
  // Cambiar lo que se acababa de poner.
  const pon = (x) => (x.id === e.id ? otra : x)
  const enCada = (o, f) => Object.fromEntries(Object.entries(o).map(([k, v]) => [k, f(v)]))
  return {
    ...ya,
    puestas: enCada(c.puestas, pon),
    mas: enCada(c.mas, (v) => v.map(pon)),
    platos: enCada(c.platos, (p) => ({ ...p, entries: p.entries.map(pon) })),
  }
}

// En `plato`, o suelta en la comida.
export function anadir(c, plato, junto, alimento) {
  const otra = tomaDe(alimento, junto, Boolean(plato))
  const donde = plato?.key ?? SUELTAS
  return { ...conLaSuya(c, otra), mas: { ...c.mas, [donde]: [...(c.mas[donde] ?? []), otra] } }
}

// Otro plato tuyo en el sitio de `fila`: una ración.
export function cambiarPlato(c, fila, plato) {
  const key = nuevoId()
  const de = fila.de ?? fila.key
  const [junto] = fila.entries
  const suyo = { dish_id: plato.id, group_id: key, group_name: plato.name, group_servings: 1 }
  const entries = (plato.ingredients ?? []).map((i) => {
    const grams = dos(i.grams / (plato.servings || 1))
    const f = { food_id: i.food_id, name: i.food_name, short_name: i.short_name, grams, kcal: previewNutrients(i, grams)?.kcal }
    return { ...tomaDe(f, junto, false), entry_source: 'dish', quantity_estimated: i.estimated || null, ...suyo }
  })
  return { ...c, platos: { ...c.platos, [de]: { tipo: 'plato', key, de, groupId: key, nombre: plato.name, raciones: 1, entries } } }
}
export const quitarPlato = (c, plato) => plato.entries.reduce(quitar, c)

// La comida como queda: con lo que ha entrado y sin lo que se ha quitado. Un plato
// sin nada dentro ya no está, y el nombre del que sigue dice lo que lleva.
export function quedan(filas, c) {
  const sigue = (e) => !c.quitadas.includes(e.id)
  const puesta = (e) => c.puestas[e.id] ?? e
  const quedan = []
  for (const original of filas) {
    if (!original.entries) {
      const entry = puesta(original.entry)
      if (sigue(entry)) quedan.push({ ...original, entry })
      continue
    }
    const fila = c.platos[original.key] ?? original
    const entries = [...fila.entries.map(puesta), ...(c.mas[fila.key] ?? [])].filter(sigue)
    if (entries.length) quedan.push({ ...fila, entries, nombre: nombreAlDia(fila, entries) })
  }
  for (const entry of (c.mas[SUELTAS] ?? []).filter(sigue)) quedan.push({ tipo: 'toma', key: `t-${entry.id}`, entry })
  return quedan
}
const comoItem = (e) => ({ uid: e.de ?? e.id, food_id: e.food_id, nombre: nombreDe(e) })
const nombreAlDia = (fila, entries) =>
  nombreConLoQueLleva({ nombre: fila.nombre, antes: fila.entries.map(comoItem), items: entries.map(comoItem) })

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

// Una toma que entra, tal como se ha dejado.
function comoQueda(e, fila, c) {
  const valor = valorDe(e, fila, c)
  const grams = dos((e.grams * valor) / deAntes(e))
  return {
    ...e,
    grams,
    measure_count: contada(e) ? valor : null,
    edible_grams: e.edible_grams == null ? null : grams,
    quantity_estimated: c.cantidades[e.id] == null ? (e.quantity_estimated ?? null) : null,
    group_servings: fila.entries ? racionesDe(fila, c) : null,
    group_name: fila.entries ? fila.nombre.slice(0, 160) : null,
  }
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
  const cambiadas = []
  const entran = []
  const nombres = []
  let reversible = true
  // Los ids que el servidor da a lo que entra, por el de aquí.
  const creadas = {}
  const idDe = (e) => creadas[e.id] ?? e.id
  const vivas = quedan(filas, c)
  const entra = (e, fila) => entran.push(comoQueda(e, fila, c))

  // Devolverlo a su comida va primero: el plato se corrige entero.
  const movidas = mueve?.entries ?? []
  const soloNueva = movidas.length === 1 && movidas[0].nueva
  const mover = (mealSlot, groupId) => () => moveFoodEntries({ ids: movidas.map(idDe), mealSlot, groupId })
  if (mueve && !soloNueva) deshacer.push(mover(mueve.de, mueve.groupId ?? null))

  for (const fila of filas) {
    const viva = vivas.find((v) => (v.de ?? v.key) === fila.key)
    if (!viva && fila.entries?.length > 1) {
      quitadas.push(...fila.entries)
      textos.push(`Quitado: ${fila.nombre}`)
      continue
    }
    if (viva?.de) {
      cambiadas.push(...fila.entries)
      textos.push(`${fila.nombre} → ${viva.nombre}`)
      for (const e of viva.entries) entra(e, viva)
      continue
    }
    if (viva && fila.raciones != null && racionesDe(fila, c) !== fila.raciones) {
      const antes = platosDe(fila, SIN_CAMBIOS)
      textos.push(`${fila.nombre}: ${cifraDe(antes.valor, MEDIA)} → ${platosDe(fila, c).texto}`)
      hacer.push(() => updateFoodGroup(fila.groupId, { servings: racionesDe(fila, c) }))
      deshacer.push(() => updateFoodGroup(fila.groupId, { servings: fila.raciones }))
    }
    for (const e of tomasDe(fila)) {
      const puesta = c.puestas[e.id]
      if (c.quitadas.includes(puesta?.id ?? e.id)) {
        quitadas.push(e)
        textos.push(`Quitado: ${nombreDe(e)}`)
        continue
      }
      if (puesta) {
        cambiadas.push(e)
        textos.push(`${nombreDe(e)} → ${nombreDe(puesta)}`)
        entra(puesta, viva)
        continue
      }
      const campo = contada(e) ? 'measure_count' : 'grams'
      const cuanto = c.cantidades[e.id]
      if (cuanto != null && cuanto !== dos(deAntes(e) * factorDe(fila, c))) {
        const antes = cifraDe(deAntes(e), contada(e) ? MEDIA : 10)
        textos.push(`${nombreDe(e)}: ${antes} → ${cantidadDe(e, fila, c).texto}`)
        hacer.push(() => correctFoodEntry(e.id, { [campo]: cuanto }))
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
    if (viva?.groupId && viva.nombre !== fila.nombre) nombres.push([fila.groupId, viva.nombre, fila.entries[0].group_name])
  }
  for (const fila of vivas)
    for (const e of tomasDe(fila)) {
      if (!e.nueva || entran.some((x) => x.id === e.id)) continue
      textos.push(`Añadido: ${nombreDe(e)}`)
      entra(e, fila)
    }

  if (entran.length) {
    // Todo en una llamada: un plato que se queda sin lo suyo no desaparece a medias.
    const salen = [...cambiadas, ...quitadas]
    hacer.push(async () => {
      const llegan = await swapFoodEntries({ remove: salen.map((e) => e.id), add: entran })
      entran.forEach((e, n) => (creadas[e.id] = llegan[n].id))
    })
    deshacer.push(async () => {
      const ids = entran.map(idDe)
      if (salen.length) await swapFoodEntries({ remove: ids, add: salen })
      else for (const id of ids) await deleteFoodEntry(id)
    })
  } else if (quitadas.length) {
    for (const e of quitadas) hacer.push(() => deleteFoodEntry(e.id))
    deshacer.push(() => restoreFood(quitadas))
  }
  for (const [grupo, nombre, antes] of nombres) {
    hacer.push(() => updateFoodGroup(grupo, { name: nombre.slice(0, 160) }))
    deshacer.push(() => updateFoodGroup(grupo, { name: antes }))
  }
  if (mueve) {
    textos.push(mueve.texto)
    hacer.push(mover(mueve.a, null))
  }
  return { textos, hacer, deshacer: reversible ? deshacer : null, a: mueve?.a, entera: Boolean(mueve?.entera) }
}

// «Yogur: cena → snack».
export const deAqui = (e, a) => `${nombreDe(e)}: ${slotLabel(e.meal_slot).toLowerCase()} → ${slotLabel(a).toLowerCase()}`
