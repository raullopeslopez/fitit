import { storage } from './platform/storage.js'

// Los últimos días y semanas que has mirado en Comida, tal como los dijo el
// servidor: con ellos se abre al momento, y sin conexión son lo que hay (#528).
// Sólo se leen; apuntar sigue necesitando red.

const CLAVE = 'fitit_comida'
const DIAS = 14
const SEMANAS = 4

function leer() {
  try {
    const { dias = {}, semanas = {} } = JSON.parse(storage.getItem(CLAVE)) ?? {}
    return { dias, semanas }
  } catch {
    return { dias: {}, semanas: {} }
  }
}

// El que entra se queda el último; de los más viejos se prescinde.
function con(antes, clave, valor, tope) {
  const { [clave]: _, ...otros } = antes
  return Object.fromEntries([...Object.entries(otros), [clave, valor]].slice(-tope))
}

function escribir(todo) {
  try {
    storage.setItem(CLAVE, JSON.stringify(todo))
  } catch {
    // Sin sitio: sin red no habrá nada que enseñar, y nada más.
    storage.removeItem(CLAVE)
  }
}

export const leerDia = (iso) => leer().dias[iso] ?? null
export const leerSemana = (fin) => leer().semanas[fin] ?? null

export function guardarDia(day) {
  if (!day?.date) return
  const todo = leer()
  escribir({ ...todo, dias: con(todo.dias, day.date, day, DIAS) })
}

export function guardarSemana(fin, semana) {
  const todo = leer()
  escribir({ ...todo, semanas: con(todo.semanas, fin, semana, SEMANAS) })
}

// Tus recetas, enteras: se cocina con ellas donde no llega el wifi (#530).
const RECETAS = 'fitit_recetas'
export function leerRecetas() {
  try {
    const guardadas = JSON.parse(storage.getItem(RECETAS))
    return Array.isArray(guardadas) ? guardadas : null
  } catch {
    return null
  }
}
export function guardarRecetas(recetas) {
  try {
    storage.setItem(RECETAS, JSON.stringify(recetas))
  } catch {
    storage.removeItem(RECETAS)
  }
}

export function olvidarComida() {
  storage.removeItem(RECETAS)
  storage.removeItem(CLAVE)
}
