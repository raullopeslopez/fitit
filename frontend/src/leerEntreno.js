import { fold } from './format.js'

// Lo que escribes o dictas en Entrenando, leído (DESIGN.md → «Entrenando»).
//
// Lo mismo para las dos cosas: el servidor sólo pasa la voz a texto, y qué
// quiere decir se decide aquí, sin red y con pruebas. La regla de todo el
// fichero: **lo ambiguo no se apunta**. «curl 15 12 10 8 30» puede ser una quinta
// serie de treinta o cuatro con treinta kilos; se queda en la casilla, a la
// vista, y tú lo terminas.
//
// Devuelve `{ lineas, resto }`. Cada línea es `{ duration }` (minutos del
// entreno) o un ejercicio: `{ name, escrito, otros, nuevo }` con `sets`
// (`[{ reps, weight }]`, peso nulo es sin peso) o con `minutes` y `km`.

const MAX_SERIES = 12
const MAX = 1000

// ── Números en letra ───────────────────────────────────────────────────────
const UNIDADES =
  'cero un dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciseis diecisiete dieciocho diecinueve veinte veintiun veintidos veintitres veinticuatro veinticinco veintiseis veintisiete veintiocho veintinueve'.split(' ')
const DECENAS = { treinta: 30, cuarenta: 40, cincuenta: 50, sesenta: 60, setenta: 70, ochenta: 80, noventa: 90 }
const CIENTOS = { cien: 100, ciento: 100, doscientos: 200, trescientos: 300, cuatrocientos: 400, quinientos: 500 }
const VALOR = new Map(UNIDADES.map((palabra, n) => [palabra, n]))
VALOR.set('uno', 1).set('una', 1).set('veintiuno', 21).set('veintiuna', 21)

// Las palabras de `texto` que son un número, en cifras. «un» y «una» solos no:
// son artículos casi siempre.
function enCifras(texto) {
  const trozos = texto.split(/(\s+|[.,;\n]+)/)
  const out = []
  const palabra = (i) => fold(trozos[i] ?? '')
  // El siguiente trozo que no es sólo espacio, si lo que separa es espacio.
  const sig = (i) => (/^\s+$/.test(trozos[i + 1] ?? '') ? i + 2 : -1)
  for (let i = 0; i < trozos.length; i += 1) {
    let j = i
    let total = null
    const suma = (n) => {
      total = (total ?? 0) + n
    }
    if (palabra(j) in CIENTOS) {
      suma(CIENTOS[palabra(j)])
      const k = sig(j)
      if (k > 0 && (palabra(k) in DECENAS || VALOR.has(palabra(k)))) j = k
    }
    if (palabra(j) in DECENAS) {
      suma(DECENAS[palabra(j)])
      const y = sig(j)
      const u = y > 0 && palabra(y) === 'y' ? sig(y) : -1
      const n = u > 0 ? VALOR.get(palabra(u)) : undefined
      if (n >= 1 && n <= 9) {
        suma(n)
        j = u
      }
    } else if (VALOR.has(palabra(j)) && !(total == null && /^una?$/.test(palabra(j)))) {
      suma(VALOR.get(palabra(j)))
    }
    if (total == null) out.push(trozos[i])
    else {
      out.push(String(total))
      i = j
    }
  }
  return out.join('')
}

// El habla, a la forma escrita: «4 series de 10 repeticiones con 55 kilos» →
// «4x10 con 55 kg».
function normalizar(texto) {
  return enCifras(texto)
    .replace(/×/g, 'x')
    .replace(/(\d)\s+(?:y\s+medi[oa])\b/gi, '$1,5')
    .replace(/(\d)\s+(?:coma|punto)\s+(\d)/gi, '$1,$2')
    .replace(/(?:\buna\s+)?\bhora\s+y\s+media\b/gi, '90 min')
    .replace(/\b(\d+)\s*(?:h|horas?)\s*(?:y\s+)?(?:(\d+)\s*(?:min\w*|m)?)?(?=$|[\s.,;])/gi, (_, h, m) => `${h * 60 + Number(m ?? 0)} min`)
    .replace(/\buna\s+hora\b/gi, '60 min')
    .replace(/\bminutos?\b/gi, 'min')
    .replace(/\bkil[oó]metros?\b/gi, 'km')
    .replace(/\b(?:kilos?|kgs)\b/gi, 'kg')
    .replace(/\s*\b(?:repeticiones|repes|reps)\b/gi, '')
    .replace(/\s*\bsin\s+peso\b/gi, '')
    .replace(/(\d)\s*(?:series?\s+)?(?:de|por|x)\s*(?=\d)/gi, '$1x')
}

const NUM = '\\d+(?:[.,]\\d+)?'
const num = (s) => parseFloat(String(s).replace(',', '.'))
const nums = (s) => (s.match(new RegExp(NUM, 'g')) ?? []).map(num)

// Un trozo que sólo lleva cifras (y «kg», «con», «y») no es otro ejercicio: es
// el resto del anterior. «15, 15, 12, 10» es una sola lista.
const SOLO_CIFRAS = new RegExp(`^(?:${NUM}|x|kg|km|con|a|y|\\s|,)+$`, 'i')
const TIEMPO = /^\d+\s*min$/i
// «Remo T, 4 series de 10»: el nombre se quedó solo y las cifras van detrás.
const SIN_CIFRAS = /^[^\d]+$/

function partir(texto) {
  const crudos = texto
    .split(/\n|;|,(?!\d)|\.(?!\d)|\s+(?:y\s+)?(?:luego|despu[eé]s)\s+|\s+y\s+(?=[^\d\s])/i)
    .map((t) => t.trim().replace(/^(?:y|luego|despu[eé]s|en total|total)\s+(?=\S)/i, '').trim())
    .filter(Boolean)
  const out = []
  for (const t of crudos) {
    const antes = out.at(-1)
    const sigue =
      antes != null &&
      SOLO_CIFRAS.test(t) &&
      // «cinta 25 min, 3 km» sigue; «remo 4x10 55, 45 min» es otra cosa.
      (/\d/.test(antes) || SIN_CIFRAS.test(antes))
    if (sigue) out[out.length - 1] = `${antes} ${t}`
    else out.push(t)
  }
  return out
}

// ── Las cifras de un ejercicio de fuerza ───────────────────────────────────
// Devuelve las series, o null si se puede leer de dos maneras.
function leerSeries(cola) {
  const q = cola.trim().replace(/,(?=\s|$)/g, ' ')
  if (!SOLO_CIFRAS.test(q)) return null
  const pares = q.match(new RegExp(`${NUM}x${NUM}`, 'gi')) ?? []
  let sets = null
  if (pares.length === 1) {
    const m = q.match(/^(\d+)x(\d+)(?![.,]?\d)(.*)$/i)
    if (!m) return null
    const [n, reps] = [Number(m[1]), Number(m[2])]
    const pesos = nums(m[3])
    if (n < 1 || n > MAX_SERIES) return null
    if (pesos.length > 1 && pesos.length !== n) return null
    // «10x50» sin nada más: ¿diez series, o diez reps con cincuenta?
    if (pesos.length === 0 && n >= 6 && reps >= 20) return null
    sets = Array.from({ length: n }, (_, i) => ({
      reps,
      weight: pesos.length ? (pesos[i] ?? pesos.at(-1)) : null,
    }))
  } else if (pares.length > 1) {
    // «10x50 8x55 6x60»: reps por peso, y sólo si lo segundo parece un peso.
    if (nums(q).length !== pares.length * 2) return null
    const leidos = pares.map((p) => p.toLowerCase().split('x').map(num))
    if (!leidos.some(([, peso]) => peso > 20 || peso % 1)) return null
    sets = leidos.map(([reps, weight]) => ({ reps, weight }))
  } else {
    const [antes, despues] = q.split(/\s*\bcon\b\s*/i)
    let reps = nums(antes)
    let pesos = []
    if (despues !== undefined) pesos = nums(despues)
    else if (/kg/i.test(q)) pesos = reps.splice(-1)
    const conPeso = pesos.length > 0
    // Dos cifras sueltas son reps y peso, o dos series: no se sabe.
    if (reps.length < (conPeso ? 1 : 3)) return null
    if (conPeso && reps.length === 1 && despues === undefined) return null
    if (pesos.length > 1 && pesos.length !== reps.length) return null
    // La última, disparada respecto a las demás, puede ser el peso.
    if (!conPeso && reps.at(-1) > reps[0] && reps.at(-1) >= 2 * reps.at(-2)) return null
    if (reps.length > MAX_SERIES) return null
    sets = reps.map((r, i) => ({ reps: r, weight: conPeso ? (pesos[i] ?? pesos.at(-1)) : null }))
  }
  const valida = (s) =>
    Number.isInteger(s.reps) && s.reps >= 1 && s.reps <= MAX && (s.weight == null || s.weight <= MAX)
  if (!sets.every(valida)) return null
  return sets.map((s) => ({ ...s, weight: s.weight || null }))
}

// ── De quién habla ─────────────────────────────────────────────────────────

// Cada palabra buscada tiene que empezar alguna del nombre. El orden de `mios`
// —el que más haces primero— es el de los resultados.
export function buscarEjercicios(texto, mios) {
  const q = fold(texto).trim()
  if (!q) return []
  const palabras = q.split(/\s+/)
  return mios.filter((e) => {
    const suyas = fold(e.name).split(/\s+/)
    return palabras.every((p) => suyas.some((s) => s.startsWith(p)))
  })
}

const mayuscula = (s) => s.charAt(0).toUpperCase() + s.slice(1)
export const nombreNuevo = (texto) => mayuscula(texto.trim().replace(/\s+/g, ' '))

function quien(escrito, mios) {
  const exacto = mios.find((e) => fold(e.name) === fold(escrito))
  if (exacto) return { name: exacto.name, kind: exacto.kind, otros: [], nuevo: false }
  const encajan = buscarEjercicios(escrito, mios)
  if (encajan.length) {
    return {
      name: encajan[0].name,
      kind: encajan[0].kind,
      otros: encajan.slice(1, 4).map((e) => e.name),
      nuevo: false,
    }
  }
  // Un nombre nuevo con cifras dentro es casi siempre una frase mal partida.
  if (/\d/.test(escrito)) return null
  return { name: nombreNuevo(escrito), kind: null, otros: [], nuevo: true }
}

function leerTrozo(trozo, mios) {
  if (TIEMPO.test(trozo)) {
    const duration = parseInt(trozo, 10)
    return duration >= 1 && duration <= 1440 ? { duration } : null
  }

  // Uno tuyo con un número en el nombre («Press 45») va antes que las reglas.
  const mio = mios
    .filter((e) => /\d/.test(e.name) && fold(trozo).startsWith(`${fold(e.name)} `))
    .sort((a, b) => b.name.length - a.name.length)[0]
  const m = mio
    ? [trozo, trozo.slice(0, mio.name.length), trozo.slice(mio.name.length)]
    : trozo.match(/^(\D*[^\d\s])\s+(\d.*)$/)
  if (!m) return null
  const escrito = m[1].trim().replace(/[,:]$/, '')
  const cola = m[2].trim()
  const e = quien(escrito, mios)
  if (!e) return null
  const base = { name: e.name, escrito, otros: e.otros, nuevo: e.nuevo }

  const cardio = cola.match(new RegExp(`^(\\d+)\\s*min(?:[\\s,]+(${NUM})\\s*km)?$`, 'i'))
  if (cardio) {
    if (e.kind === 'strength') return null
    const minutes = Number(cardio[1])
    if (minutes < 1 || minutes > 1440) return null
    return { ...base, minutes, km: cardio[2] ? num(cardio[2]) : null }
  }
  if (e.kind === 'cardio') return null
  const sets = leerSeries(cola)
  return sets && { ...base, sets }
}

export function leerEntreno(texto, mios) {
  const entero = texto.trim()
  if (!entero) return { lineas: [], resto: '' }
  const lineas = []
  const dudas = []
  for (const trozo of partir(normalizar(entero))) {
    const linea = leerTrozo(trozo, mios)
    if (linea) lineas.push(linea)
    else dudas.push(trozo)
  }
  // Sin nada claro, la casilla se queda como la escribiste.
  return { lineas, resto: lineas.length ? dudas.join(', ') : entero }
}
