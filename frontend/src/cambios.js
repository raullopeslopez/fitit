import { deleteSet, editSet, getWorkout, logSet, patchWorkout } from './api.js'
import {
  cacheWorkout,
  dropQueued,
  dropQueuedFor,
  flushNatively,
  forgetWorkout,
  holdQueue,
  nativeQueueEmpty,
  queuedFor,
  readQueue,
  releaseQueue,
  renameQueued,
  retryable,
  sendsNatively,
} from './offline.js'
import { storage } from './platform/storage.js'

// Lo corregido en Entrenando que el servidor aún no tiene.
//
// Las series nuevas tienen su cola (offline.js; en el APK, la del nativo). Ésta
// es la otra: lo que **cambia** algo que ya existe —una serie corregida o
// quitada, la fecha o la duración del entreno—. En pantalla se pinta encima de
// lo que dijo el servidor y sale cuando pueda, así que corregir funciona igual
// en un sótano.
//
// Guarda sólo los campos tocados. El PATCH de una serie la sustituye entera, y
// una copia tomada al corregir pisaría lo que haya cambiado después: el resto
// se rellena al enviar con lo que la serie dice en ese momento.
//
// Una serie que aún está en su cola no tiene id de servidor. La corrección se
// ata al `client_id` con que se encoló y espera a que vuelva con él.

const CLAVE = 'fitit_set_changes'
const CLAVE_RIR = 'fitit_rir_outbox'

// [{ n, workoutId, setId?, clientId?, fields? | borrar? }] o, para el entreno,
// [{ n, workoutId, entreno }]. Una por serie: corregir otra vez se suma. `n`
// cambia con cada toque, para que lo corregido mientras lo anterior viaja no se
// dé por enviado.
function leer() {
  let lista = []
  try {
    const guardado = JSON.parse(storage.getItem(CLAVE))
    if (Array.isArray(guardado)) lista = guardado
  } catch {
    // Un JSON roto no puede tirar la pantalla de entrenar.
  }
  // La cola de «¿Cuántas te quedaban?» de la versión anterior: se adopta una vez.
  const antes = storage.getItem(CLAVE_RIR)
  if (antes) {
    try {
      for (const { rpe, ...de } of JSON.parse(antes)) lista.push({ n: marca(), ...de, fields: { rpe } })
    } catch {
      // Ilegible: no hay nada que salvar.
    }
    storage.removeItem(CLAVE_RIR)
    escribir(lista)
  }
  return lista
}

function escribir(lista) {
  if (lista.length === 0) storage.removeItem(CLAVE)
  else storage.setItem(CLAVE, JSON.stringify(lista))
}

let cuenta = 0
const marca = () => `${Date.now()}-${(cuenta += 1)}`

// De qué serie habla: la misma antes y después de llegar al servidor.
export const refSerie = (s) => s.client_id ?? `${s.pending ? 'tmp' : 'id'}:${s.id}`

const de = (s) => ({
  ...(s.pending ? {} : { setId: s.id }),
  ...(s.client_id ? { clientId: s.client_id } : {}),
})
const esDe = (c, s) =>
  (c.setId != null && !s.pending && s.id === c.setId) || (c.clientId != null && s.client_id === c.clientId)

function poner(workoutId, serie, cambio) {
  const lista = leer()
  const suya = lista.find((c) => c.workoutId === workoutId && !c.entreno && esDe(c, serie))
  const nueva = {
    ...suya,
    ...de(serie),
    n: marca(),
    workoutId,
    ...cambio,
    ...(cambio.fields ? { fields: { ...suya?.fields, ...cambio.fields } } : {}),
  }
  escribir(suya ? lista.map((c) => (c === suya ? nueva : c)) : [...lista, nueva])
  return nueva
}

export function corregirSerie(workoutId, serie, fields) {
  poner(workoutId, serie, { fields })
}

// Los borrados se retienen mientras haya un «Deshacer» a la vista: borrada en
// el servidor, una serie no vuelve. Sólo en memoria: si la app se cierra, no
// queda «Deshacer» que esperar y salen en el siguiente envío.
const retenidos = new Set()

export function quitarSerie(workoutId, serie, { retener = true } = {}) {
  const { setId, clientId } = poner(workoutId, serie, { borrar: true })
  if (retener) retenidos.add(clientId ?? setId)
}

export function cancelarBorrado(workoutId, serie) {
  const lista = leer()
  escribir(
    lista.flatMap((c) => {
      if (c.workoutId !== workoutId || c.entreno || !c.borrar || !esDe(c, serie)) return [c]
      retenidos.delete(c.clientId ?? c.setId)
      const { borrar: _, ...queda } = c
      return queda.fields ? [queda] : []
    }),
  )
}

export function soltarBorrados() {
  retenidos.clear()
}

export function corregirEntreno(workoutId, campos) {
  const lista = leer()
  const suya = lista.find((c) => c.workoutId === workoutId && c.entreno)
  const nueva = { n: marca(), workoutId, entreno: { ...suya?.entreno, ...campos } }
  escribir(suya ? lista.map((c) => (c === suya ? nueva : c)) : [...lista, nueva])
}

// ¿Queda algo de este entreno por enviar? Lo retenido no cuenta: no espera a la
// red, espera a que decidas.
export function porEnviar(workoutId) {
  return (
    queuedFor(workoutId).length > 0 ||
    leer().some((c) => c.workoutId === workoutId && !(c.borrar && retenidos.has(c.clientId ?? c.setId)))
  )
}

// El entreno como se ve: lo del servidor, detrás lo encolado, y lo corregido
// encima.
export function conCambios(workout) {
  if (!workout) return workout
  const suyos = leer().filter((c) => c.workoutId === workout.id)
  const sets = [
    ...workout.sets.filter((s) => !s.pending),
    ...queuedFor(workout.id).map((e) => ({ id: e.tmpId, pending: true, ...e.payload })),
  ].flatMap((s) => {
    const c = suyos.find((x) => !x.entreno && esDe(x, s))
    if (c?.borrar) return []
    return [c?.fields ? { ...s, ...c.fields } : s]
  })
  const entreno = suyos.find((c) => c.entreno)?.entreno ?? {}
  const dicha = 'duration_seconds' in entreno ? { duration_stated: entreno.duration_seconds != null } : {}
  return { ...workout, ...entreno, ...dicha, sets }
}

// ── Enviar ─────────────────────────────────────────────────────────────────

const oyentes = new Set()

// `{ workout }` cuando el servidor contesta con uno, `{ rechazado: true }`
// cuando ha juzgado algo y no lo quiere, `{}` si algo salió de la cola.
export function alEnviar(oyente) {
  oyentes.add(oyente)
  return () => oyentes.delete(oyente)
}
const avisar = (que) => oyentes.forEach((o) => o(que))

// Lo último que el servidor dijo de cada entreno, para rellenar un PATCH.
const conocidos = new Map()

export function conocer(workout) {
  if (workout?.id == null) return
  conocidos.set(workout.id, { ...workout, sets: workout.sets.filter((s) => !s.pending) })
  cacheWorkout(conocidos.get(workout.id))
}

export const conocido = (id) => conocidos.get(id) ?? null

export function olvidarConocidos() {
  conocidos.clear()
  retenidos.clear()
}

const soltar = (c) => {
  escribir(leer().filter((x) => x.n !== c.n))
  retenidos.delete(c.clientId ?? c.setId)
}

// Una sola ida a la vez. Lo que se pida mientras tanto da otra vuelta al
// terminar, en vez de abrir una segunda que se cruce con la primera.
//
// `series: false` es para cuando el nativo acaba de contar su envío: pedirle
// otro contestaría con otro aviso, y así sin fin.
let ida = null
let otra = null
// Mientras se cambia un ejercicio en el servidor, nada sale de aquí.
let parada = null

export function enviar({ series = true } = {}) {
  if (ida) {
    otra = { series: series || Boolean(otra?.series) }
    return ida
  }
  ida = (async () => {
    let vuelta = { series }
    while (vuelta) {
      while (parada) await parada
      otra = null
      if (vuelta.series) await enviarSeries()
      await enviarCambios()
      vuelta = otra
    }
  })().finally(() => {
    ida = null
  })
  return ida
}

async function enviarSeries() {
  // En el APK envía el nativo; aquí sólo se le pide.
  if (sendsNatively()) {
    await flushNatively()
    return
  }
  // La cabeza se relee en cada paso: lo apuntado durante la espera entra en esta
  // misma ida. Cada rama suelta una entrada o para, así que termina.
  for (;;) {
    const [entrada] = readQueue()
    if (!entrada) return
    try {
      const workout = await logSet(entrada.workoutId, entrada.payload)
      dropQueued(entrada.tmpId)
      conocer(workout)
      avisar({ workout })
    } catch (err) {
      // El orden lo pone el servidor al llegar: lo de detrás espera su turno.
      if (retryable(err)) return
      // Juzgada y rechazada. Reintentar un 422 para siempre frenaría a todas.
      dropQueued(entrada.tmpId)
      avisar({ rechazado: true })
    }
  }
}

async function enviarCambios() {
  const idos = [...new Set(leer().map((c) => c.workoutId))]
  for (const id of idos) if (!(await enviarDe(id))) return
}

// Devuelve false si no hay red y no merece la pena seguir.
async function enviarDe(workoutId) {
  let preguntado = false
  const preguntar = async () => {
    preguntado = true
    conocer(await getWorkout(workoutId))
  }
  try {
    if (!conocidos.has(workoutId)) await preguntar()
    const vistos = new Set()
    for (;;) {
      const c = leer().find((x) => {
        if (x.workoutId !== workoutId || vistos.has(x.n)) return false
        return !(x.borrar && retenidos.has(x.clientId ?? x.setId))
      })
      if (!c) return true
      vistos.add(c.n)
      if (c.entreno) {
        await intentar(c, async () => conocer(await patchWorkout(workoutId, c.entreno)))
        continue
      }
      let serie = conocidos.get(workoutId).sets.find((s) => esDe(c, s))
      if (!serie) {
        // Todavía en su cola: sale cuando el servidor la devuelva con su id.
        if (queuedFor(workoutId).some((e) => c.clientId != null && e.payload.client_id === c.clientId)) continue
        // Acaba de llegar por otro lado (el nativo), o ya no existe.
        if (!preguntado) await preguntar()
        serie = conocidos.get(workoutId).sets.find((s) => esDe(c, s))
        if (!serie) {
          soltar(c)
          continue
        }
      }
      await intentar(c, async () => {
        const base = () => conocidos.get(workoutId)
        if (c.borrar) {
          await deleteSet(serie.id).catch((err) => {
            if (err?.status !== 404) throw err
          })
          conocer({ ...base(), sets: base().sets.filter((s) => s.id !== serie.id) })
        } else {
          const nueva = await editSet(serie.id, {
            exercise_name: serie.exercise_name,
            kind: serie.kind,
            reps: serie.reps ?? null,
            weight: serie.weight ?? null,
            rpe: serie.rpe ?? null,
            note: serie.note ?? null,
            duration_seconds: serie.duration_seconds ?? null,
            distance: serie.distance ?? null,
            ...c.fields,
          })
          conocer({ ...base(), sets: base().sets.map((s) => (s.id === nueva.id ? nueva : s)) })
        }
      })
    }
  } catch (err) {
    // Ese entreno ya no está: no se le debe nada.
    if (err?.status === 404) {
      forgetWorkout(workoutId)
      conocidos.delete(workoutId)
      return true
    }
    return false
  }
}

async function intentar(c, hacer) {
  try {
    await hacer()
  } catch (err) {
    if (retryable(err)) throw err
    soltar(c)
    avisar({ rechazado: true })
    return
  }
  soltar(c)
  avisar({ workout: conocidos.get(c.workoutId) })
}

// ── Un ejercicio que cambia de nombre, se junta o se borra ───────────────────
//
// El servidor busca el ejercicio de cada serie por su nombre y, si no está, lo
// crea. Un nombre viejo que salga de este móvil después del cambio vuelve a
// levantar el ejercicio que se acaba de quitar.

// `hacer` habla con el servidor. Antes sale lo pendiente, con el nombre que él
// conoce; mientras contesta no sale nada, y lo apuntado entre tanto sale después,
// ya con el nombre que haya quedado. Dos a la vez van en fila.
export async function conColaParada(hacer) {
  while (parada) await parada
  await enviar()
  await nativeQueueEmpty()
  while (parada) await parada
  // Algo pidió otra ida justo al acabar la primera.
  if (ida) return conColaParada(hacer)
  let seguir
  parada = new Promise((r) => (seguir = r))
  holdQueue()
  try {
    return await hacer()
  } finally {
    releaseQueue()
    parada = null
    seguir()
    enviar()
  }
}

const enConocidos = (cambiar) => {
  for (const w of [...conocidos.values()]) conocer({ ...w, sets: cambiar(w.sets) })
}

export function renombrarEjercicio(viejo, nuevo) {
  renameQueued(viejo, nuevo)
  const lista = leer()
  if (lista.some((c) => c.fields?.exercise_name === viejo)) {
    escribir(
      lista.map((c) =>
        c.fields?.exercise_name === viejo ? { ...c, fields: { ...c.fields, exercise_name: nuevo } } : c,
      ),
    )
  }
  enConocidos((sets) => sets.map((s) => (s.exercise_name === viejo ? { ...s, exercise_name: nuevo } : s)))
}

export function olvidarEjercicio(nombre) {
  dropQueuedFor(nombre)
  const suyas = [...conocidos.values()].flatMap((w) => w.sets.filter((s) => s.exercise_name === nombre))
  escribir(
    leer().flatMap((c) => {
      // Movida a él y sin enviar: se veía suya, así que se va con él.
      if (c.fields?.exercise_name === nombre) {
        const { fields: _, ...queda } = c
        return [{ ...queda, borrar: true }]
      }
      return !c.entreno && suyas.some((s) => esDe(c, s)) ? [] : [c]
    }),
  )
  enConocidos((sets) => sets.filter((s) => s.exercise_name !== nombre))
}

// Un entreno borrado se lleva lo que se le debía (offline.js → forgetWorkout).
export function olvidarCambios(workoutId) {
  const lista = leer()
  const quedan = lista.filter((c) => c.workoutId !== workoutId)
  if (quedan.length !== lista.length) escribir(quedan)
}
