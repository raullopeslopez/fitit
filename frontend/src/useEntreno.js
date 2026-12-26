import { useEffect, useReducer, useRef, useState } from 'react'

import {
  createExercise,
  deleteEmptyWorkout,
  deleteExercise,
  deleteWorkout,
  getWorkout,
  listExercises,
  mergeExercise,
  updateExercise,
  usualExercises,
} from './api.js'
import {
  alEnviar,
  cancelarBorrado,
  conCambios,
  conColaParada,
  conocer,
  conocido,
  corregirEntreno,
  corregirSerie,
  enviar,
  olvidarEjercicio,
  porEnviar,
  quitarSerie,
  refSerie,
  renombrarEjercicio,
  soltarBorrados,
} from './cambios.js'
import { leerDescanso, olvidarDescanso, quitarDescanso, renombrarDescanso } from './descanso.js'
import { ponerEntreno, quitarEntreno } from './entrenosGuardados.js'
import { foodDayIso, foodMomentIso } from './food.js'
import { fold } from './format.js'
import {
  cachedUsual,
  cachedWorkout,
  cacheUsual,
  checkInNativeQueue,
  enqueueSet,
  forgetWorkout,
  onNativeSend,
  sendsNatively,
} from './offline.js'
import { isKnownOffline } from './platform/network.js'
import { nativeSession, session } from './platform/session.js'
import { renameInRepeatTemplate } from './prefs.js'

// El entreno abierto: lo que hay, lo que se le hace y cómo se deshace. La
// pantalla (Entrenando.jsx) sólo pinta.
//
// Todo pasa primero por el móvil —la cola de series (offline.js) y la de
// correcciones (cambios.js)— y sale cuando haya red. «Deshacer» no guarda cómo
// se deshace cada cosa: guarda cómo estaba el entreno, y volver es corregir lo
// que haya cambiado desde entonces.

const CAMPOS = ['exercise_name', 'reps', 'weight', 'duration_seconds', 'distance']
const AVISO_RECHAZO = 'Una serie no se ha podido guardar. Apúntala otra vez'
export const NO_GUARDADO = 'No se ha guardado'
// Cuánto se espera al servidor al salir. Lo que no llegue sale igual después.
const ESPERA_AL_SALIR = 800

const espera = (ms) => new Promise((r) => setTimeout(r, ms))
const mismo = (a, b) => (a ?? null) === (b ?? null)
// Lo que tú has dicho del entreno. La duración que miden las series no es tuya:
// deshacer no puede dejarla escrita como si lo fuera.
const dicho = (w) => ({
  date: w.date ?? null,
  name: w.name ?? null,
  duration_seconds: w.duration_stated ? w.duration_seconds : null,
})

// Cuántas series hay de cada ejercicio.
const porNombre = (sets) => sets.reduce((m, s) => m.set(s.exercise_name, (m.get(s.exercise_name) ?? 0) + 1), new Map())

// `oyente.current` cuenta a la pantalla lo que cambia de un ejercicio:
// `alCambiarNombre(viejo, nuevo)` y `alChocar(nombre, conCual)`.
export function useEntreno(workoutId, inicial, onExit, oyente) {
  const [servidor, setServidorEstado] = useState(() => (inicial?.id === workoutId ? inicial : null))
  const [fallo, setFallo] = useState(false)
  const [usuales, setUsuales] = useState(() => ({ lista: cachedUsual(), frescos: false }))
  const [aviso, setAviso] = useState(null)
  const [atrasado, setAtrasado] = useState(false)
  const [, repintar] = useReducer((n) => n + 1, 0)

  const servidorRef = useRef(servidor)
  const setServidor = (w) => {
    servidorRef.current = w
    setServidorEstado(w)
  }
  const ahora = () => conCambios(servidorRef.current)
  const avisoRef = useRef(null)
  avisoRef.current = aviso
  const avisar = (nuevo) => {
    avisoRef.current = nuevo
    setAviso(nuevo)
  }
  const tmp = useRef({ prefijo: `tmp-${Date.now()}`, n: 0 })
  const permisoPedido = useRef(false)
  // «Borrar entreno» quita lo que se ve; el entreno en sí se va al salir, que es
  // cuando ya no queda «Deshacer».
  const borrado = useRef(false)

  const usualesRef = useRef(usuales)
  const ponUsuales = (nuevos) => {
    usualesRef.current = nuevos
    cacheUsual(nuevos.lista)
    setUsuales(nuevos)
  }
  const pedirUsuales = () =>
    usualExercises(workoutId)
      .then((lista) => {
        if (Array.isArray(lista)) ponUsuales({ lista, frescos: true })
      })
      .catch(() => {})

  useEffect(() => {
    let vivo = true
    if (servidorRef.current && !conocido(workoutId)) conocer(servidorRef.current)
    const antes = conocido(workoutId)
    getWorkout(workoutId)
      .then((w) => {
        // Lo apuntado mientras esto viajaba ya trajo una respuesta más nueva.
        if (conocido(workoutId) === antes) conocer(w)
        return conocido(workoutId)
      })
      .catch((err) => {
        // Ya no está (borrado desde Días o desde otro móvil), que no es lo mismo
        // que no llegar: la copia es para cuando no hay red, nunca para llevarle
        // la contraria al servidor.
        if (err?.status === 404) {
          forgetWorkout(workoutId)
          quitarEntreno(workoutId)
          if (vivo) onExit()
          return null
        }
        return servidorRef.current ?? cachedWorkout(workoutId)
      })
      .then((w) => {
        if (!vivo) return
        if (w) setServidor(w)
        else setFallo(true)
        enviar()
      })
    pedirUsuales()
    return () => {
      vivo = false
      soltarBorrados()
      enviar()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [workoutId])

  useEffect(
    () =>
      alEnviar(({ workout, rechazado }) => {
        if (workout?.id === workoutId) setServidor(workout)
        else repintar()
        if (rechazado) setAviso({ texto: AVISO_RECHAZO })
      }),
    [workoutId],
  )

  // Los dos momentos en que un móvil en un sótano recupera la red: cuando el
  // navegador lo nota y cuando vuelves a la app. Sin sondeo: cuesta batería en
  // todas las sesiones para ayudar a la rara. Al irte, lo quitado se da por
  // quitado: nadie va a tocar ya «Deshacer».
  useEffect(() => {
    const alVolver = () => {
      enviar()
      pedirUsuales()
    }
    const alCambiar = () => {
      if (document.visibilityState === 'visible') return alVolver()
      if (avisoRef.current?.foto) setAviso(null)
      soltarBorrados()
      return enviar()
    }
    window.addEventListener('online', alVolver)
    window.addEventListener('offline', repintar)
    document.addEventListener('visibilitychange', alCambiar)
    return () => {
      window.removeEventListener('online', alVolver)
      window.removeEventListener('offline', repintar)
      document.removeEventListener('visibilitychange', alCambiar)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [workoutId])

  // En el APK las series las envía el nativo, con la app abierta o cerrada, y
  // cuenta aquí lo que ha pasado.
  useEffect(() => {
    if (!sendsNatively()) return undefined
    checkInNativeQueue().then((rechazadas) => {
      repintar()
      if (rechazadas > 0) setAviso({ texto: AVISO_RECHAZO })
    })
    return onNativeSend(({ workout, rejected }) => {
      if (workout) conocer(workout)
      if (workout?.id === workoutId) setServidor(conocido(workoutId))
      else repintar()
      if (rejected > 0) setAviso({ texto: AVISO_RECHAZO })
      // Acaba de hablar con el servidor: hay red para lo corregido.
      enviar({ series: false })
    })
  }, [workoutId])

  // «sin enviar» sólo cuando de verdad se ha quedado: con red, cada serie está
  // en camino medio segundo y un aviso que parpadea no dice nada.
  const pendiente = porEnviar(workoutId)
  useEffect(() => {
    if (!pendiente) {
      setAtrasado(false)
      return undefined
    }
    const id = setTimeout(() => setAtrasado(true), 2000)
    return () => clearTimeout(id)
  }, [pendiente])

  // Un ejercicio que se está cambiando: `{ de, a, campos }`. Mientras el servidor
  // contesta, en el móvil todo sigue con el nombre que él conoce y lo nuevo se
  // pinta encima; si falla, basta con dejar de pintarlo.
  const [vuelo, setVuelo] = useState(null)
  const vueloRef = useRef(null)
  const ponVuelo = (v) => {
    vueloRef.current = v
    setVuelo(v)
  }
  const real = (nombre) => (vueloRef.current?.a === nombre ? vueloRef.current.de : nombre)
  // Cómo se llama hoy cada ejercicio que ha cambiado: una foto de antes no puede
  // devolver a una serie un nombre que ya no es de nadie.
  const movidos = useRef(new Map())

  const conVuelo = (w) =>
    vuelo && w ? { ...w, sets: w.sets.map((s) => (s.exercise_name === vuelo.de ? { ...s, exercise_name: vuelo.a } : s)) } : w
  const workout = conVuelo(conCambios(servidor))
  const pintados = vuelo
    ? { ...usuales, lista: usuales.lista.map((x) => (x.name === vuelo.de ? { ...x, ...vuelo.campos } : x)) }
    : usuales
  const esHoy = workout?.date === foodDayIso()

  // Todo lo que se puede deshacer pasa por aquí: `foto` es cómo estaba antes.
  // Varias cosas seguidas con la misma foto (corregir una línea) se deshacen
  // juntas; con una foto nueva, lo quitado antes ya no tiene vuelta y sale.
  function hacer(texto, foto, que, alDeshacer) {
    if (avisoRef.current?.foto !== foto) soltarBorrados()
    const hecho = que()
    avisar({ texto, foto, alDeshacer })
    repintar()
    enviar()
    return hecho
  }

  function volverA(foto) {
    const estan = new Set(ahora().sets.map(refSerie))
    for (const s of foto.sets) if (!estan.has(refSerie(s))) cancelarBorrado(workoutId, s)
    const seLlama = (nombre) => movidos.current.get(nombre) ?? nombre
    const de = new Map(foto.sets.map((s) => [refSerie(s), { ...s, exercise_name: seLlama(s.exercise_name) }]))
    for (const s of ahora().sets) {
      const antes = de.get(refSerie(s))
      if (!antes) quitarSerie(workoutId, s, { retener: false })
      else {
        const cambia = CAMPOS.filter((k) => !mismo(s[k], antes[k]))
        if (cambia.length) corregirSerie(workoutId, s, Object.fromEntries(cambia.map((k) => [k, antes[k] ?? null])))
      }
    }
    const [w, antes] = [dicho(ahora()), dicho(foto)]
    const cambia = Object.keys(antes).filter((k) => w[k] !== antes[k])
    if (cambia.length) corregirEntreno(workoutId, Object.fromEntries(cambia.map((k) => [k, antes[k]])))
  }

  function deshacer() {
    const { foto, alDeshacer, deshacer: aSuManera } = avisoRef.current ?? {}
    if (!foto && !aSuManera) return
    avisar(null)
    if (aSuManera) {
      aSuManera()
      return
    }
    volverA(foto)
    borrado.current = false
    alDeshacer?.()
    repintar()
    enviar()
  }

  // Encola las series y devuelve con qué se reconocen. `cronometra` es falso en
  // lo escrito o dictado: la hora a la que lo cuentas no es la hora a la que lo
  // hiciste.
  function apuntarSeries(series, cronometra) {
    if (nativeSession() && !permisoPedido.current) {
      permisoPedido.current = true
      session.ensureNotifications().catch(() => {})
    }
    return series.map((serie) => {
      const { tmpId, payload } = enqueueSet({
        tmpId: `${tmp.current.prefijo}-${(tmp.current.n += 1)}`,
        workoutId,
        payload: { ...serie, exercise_name: real(serie.exercise_name), timed: cronometra && esHoy, performed_at: foodMomentIso() },
      })
      return refSerie({ ...payload, id: tmpId, pending: true })
    })
  }

  // ── El ejercicio ──────────────────────────────────────────────────────────
  // Nombre, músculo y nota son suyos, no de la sesión, y no tienen cola: sin red
  // no se cambian. Lo que sí tiene cola son sus series, que van detrás del nombre.

  // Todo lo que en este móvil llama al ejercicio por su nombre.
  function mover(viejo, nuevo) {
    if (viejo === nuevo) return
    renombrarEjercicio(viejo, nuevo)
    renombrarDescanso(viejo, nuevo)
    renameInRepeatTemplate(viejo, nuevo)
    for (const [k, v] of movidos.current) if (v === viejo) movidos.current.set(k, nuevo)
    movidos.current.set(viejo, nuevo)
    movidos.current.delete(nuevo)
    const w = servidorRef.current
    if (w) {
      setServidor(
        conocido(workoutId) ?? {
          ...w,
          sets: w.sets.map((s) => (s.exercise_name === viejo ? { ...s, exercise_name: nuevo } : s)),
        },
      )
    }
  }

  // Cambia lo que venga en `campos` (`name`, `muscle_group`, `note`). Se ve ya; si
  // el servidor no lo guarda, vuelve a estar como estaba y se puede reintentar.
  // Deshacer es cambiarlo otra vez, y no ofrece deshacerse a su vez.
  async function editarEjercicio({ id, name: de }, campos, { deshaciendo = false } = {}) {
    soltarBorrados()
    const suyo = usualesRef.current.lista.find((x) => x.name === de)
    const antes = { name: de, muscle_group: suyo?.muscle_group ?? null, note: suyo?.note ?? null }
    const a = campos.name ?? de
    let quien = { id: id ?? suyo?.id ?? null, name: a }
    const mio = { de, a, campos }
    ponVuelo(mio)
    if (a !== de) oyente.current.alCambiarNombre(de, a)
    avisar(
      deshaciendo
        ? null
        : {
            texto: 'Cambiado',
            deshacer: () =>
              editarEjercicio(quien, Object.fromEntries(Object.keys(campos).map((k) => [k, antes[k]])), { deshaciendo: true }),
          },
    )
    try {
      await conColaParada(async () => {
        // Uno creado en este entreno: su número sólo lo sabe el servidor.
        const suId = quien.id ?? (await listExercises()).find((x) => fold(x.name) === fold(de))?.id
        const nuevo = suId != null ? await updateExercise(suId, campos) : await crearEjercicio({ ...campos, name: a })
        quien = { id: nuevo.id, name: nuevo.name }
        mover(de, nuevo.name)
        const suyos = { id: nuevo.id, name: nuevo.name, kind: nuevo.kind, muscle_group: nuevo.muscle_group, note: nuevo.note }
        const { lista } = usualesRef.current
        ponUsuales({
          ...usualesRef.current,
          lista: lista.some((x) => x.id === nuevo.id)
            ? lista.map((x) => (x.id === nuevo.id ? { ...x, ...suyos } : x))
            : [...lista, { ...suyos, last_date: null, last_sets: [], best_by_reps: [] }],
        })
        if (vueloRef.current === mio) ponVuelo(null)
        // El servidor tiene la última palabra sobre cómo se escribe.
        if (nuevo.name !== a) oyente.current.alCambiarNombre(a, nuevo.name)
      })
    } catch (err) {
      // Ya se ha cambiado otra cosa encima: manda lo último.
      if (vueloRef.current !== mio) return
      ponVuelo(null)
      if (a !== de) oyente.current.alCambiarNombre(a, de)
      const choque = err?.status === 409 ? err.detail?.exercise : null
      avisar(choque ? null : { texto: NO_GUARDADO, reintentar: () => editarEjercicio({ id, name: de }, campos, { deshaciendo }) })
      if (choque) oyente.current.alChocar(de, choque)
    }
  }

  async function crearEjercicio({ note, ...campos }) {
    const nuevo = await createExercise(campos)
    return note ? updateExercise(nuevo.id, { note }) : nuevo
  }

  // Juntar y borrar no se deshacen, así que no se dan por hechos: primero
  // contesta el servidor. Si falla, lo dice quien pregunta.
  async function juntarEjercicios(sale, queda) {
    soltarBorrados()
    await conColaParada(async () => {
      const junto = await mergeExercise(sale.id, queda.id)
      mover(sale.name, junto.name)
      const { lista } = usualesRef.current
      ponUsuales({
        ...usualesRef.current,
        lista: lista.filter((x) => x.id !== sale.id).map((x) => (x.id === junto.id ? { ...x, note: junto.note } : x)),
      })
      oyente.current.alCambiarNombre(sale.name, junto.name)
      avisar({ texto: 'Juntados' })
    })
    // Su última vez y sus marcas son ahora las de los dos.
    pedirUsuales()
  }

  async function borrarEjercicio({ id, name }) {
    soltarBorrados()
    await conColaParada(async () => {
      await deleteExercise(id)
      olvidarEjercicio(name)
      if (leerDescanso()?.ejercicio === name) quitarDescanso()
      olvidarDescanso(name)
      renameInRepeatTemplate(name, null)
      const w = servidorRef.current
      setServidor(conocido(workoutId) ?? { ...w, sets: w.sets.filter((s) => s.exercise_name !== name) })
      ponUsuales({ ...usualesRef.current, lista: usualesRef.current.lista.filter((x) => x.id !== id) })
      avisar({ texto: `${name} borrado` })
    })
  }

  // Todos tus ejercicios con cuántas series tiene cada uno, contando las que aún
  // no han salido de aquí y sin las que acabas de quitar.
  async function pedirFichas() {
    await enviar()
    const lista = await listExercises()
    const [seVen, tiene] = [ahora(), conocido(workoutId) ?? servidorRef.current].map((w) => porNombre(w?.sets ?? []))
    return lista.map((x) => ({
      ...x,
      set_count: Math.max(0, (x.set_count ?? 0) + (seVen.get(x.name) ?? 0) - (tiene.get(x.name) ?? 0)),
    }))
  }

  function borrarEntreno() {
    const foto = ahora()
    hacer('Entreno borrado', foto, () => {
      for (const s of foto.sets) quitarSerie(workoutId, s)
      corregirEntreno(workoutId, { name: null, duration_seconds: null })
      borrado.current = true
      quitarDescanso()
    })
  }

  // Salir sin nada apuntado no deja un entreno vacío en el historial.
  const saliendo = useRef(false)
  async function salir() {
    if (saliendo.current) return
    saliendo.current = true
    soltarBorrados()
    const vacio = servidorRef.current && ahora().sets.length === 0
    const recoger = async () => {
      await enviar()
      // Sin haber quitado antes lo que se debía, el servidor lo vería lleno.
      if (!vacio || (porEnviar(workoutId) && !borrado.current)) return
      await (borrado.current ? deleteWorkout : deleteEmptyWorkout)(workoutId)
      forgetWorkout(workoutId)
    }
    if (vacio) quitarDescanso()
    // La lista de Entreno se pinta al volver sin esperar al servidor.
    const alVolver = () => {
      if (vacio && (borrado.current || !servidorRef.current.blocks?.length)) quitarEntreno(workoutId)
      else if (servidorRef.current) ponerEntreno(servidorRef.current)
      onExit()
    }
    if ((vacio || porEnviar(workoutId)) && !isKnownOffline()) {
      await Promise.race([recoger().catch(() => {}), espera(ESPERA_AL_SALIR)])
    }
    alVolver()
  }

  return {
    workout,
    esHoy,
    fallo,
    usuales: pintados,
    aviso,
    setAviso,
    sinEnviar: atrasado && pendiente,
    foto: ahora,
    hacer,
    deshacer,
    apuntarSeries,
    corregir: (s, fields) =>
      corregirSerie(workoutId, s, fields.exercise_name ? { ...fields, exercise_name: real(fields.exercise_name) } : fields),
    quitar: (s) => quitarSerie(workoutId, s),
    corregirEntreno: (campos) => corregirEntreno(workoutId, campos),
    editarEjercicio,
    juntarEjercicios,
    borrarEjercicio,
    pedirFichas,
    borrarEntreno,
    borrado: borrado.current,
    salir,
  }
}
