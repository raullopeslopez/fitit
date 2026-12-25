import { useEffect, useReducer, useRef, useState } from 'react'

import { deleteEmptyWorkout, deleteWorkout, getWorkout, setExerciseNote, usualExercises } from './api.js'
import {
  alEnviar,
  cancelarBorrado,
  conCambios,
  conocer,
  conocido,
  corregirEntreno,
  corregirSerie,
  enviar,
  porEnviar,
  quitarSerie,
  refSerie,
  soltarBorrados,
} from './cambios.js'
import { quitarDescanso } from './descanso.js'
import { foodDayIso, foodMomentIso } from './food.js'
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

// El entreno abierto: lo que hay, lo que se le hace y cómo se deshace. La
// pantalla (Entrenando.jsx) sólo pinta.
//
// Todo pasa primero por el móvil —la cola de series (offline.js) y la de
// correcciones (cambios.js)— y sale cuando haya red. «Deshacer» no guarda cómo
// se deshace cada cosa: guarda cómo estaba el entreno, y volver es corregir lo
// que haya cambiado desde entonces.

const CAMPOS = ['exercise_name', 'reps', 'weight', 'duration_seconds', 'distance']
const AVISO_RECHAZO = 'Una serie no se ha podido guardar. Apúntala otra vez'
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

export function useEntreno(workoutId, inicial, onExit) {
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
  const tmp = useRef({ prefijo: `tmp-${Date.now()}`, n: 0 })
  const permisoPedido = useRef(false)
  // «Borrar entreno» quita lo que se ve; el entreno en sí se va al salir, que es
  // cuando ya no queda «Deshacer».
  const borrado = useRef(false)

  const pedirUsuales = () =>
    usualExercises(workoutId)
      .then((lista) => {
        if (!Array.isArray(lista)) return
        cacheUsual(lista)
        setUsuales({ lista, frescos: true })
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

  const workout = conCambios(servidor)
  const esHoy = workout?.date === foodDayIso()

  // Todo lo que se puede deshacer pasa por aquí: `foto` es cómo estaba antes.
  // Varias cosas seguidas con la misma foto (corregir una línea) se deshacen
  // juntas; con una foto nueva, lo quitado antes ya no tiene vuelta y sale.
  function hacer(texto, foto, que, alDeshacer) {
    if (avisoRef.current?.foto !== foto) soltarBorrados()
    const hecho = que()
    const nuevo = { texto, foto, alDeshacer }
    avisoRef.current = nuevo
    setAviso(nuevo)
    repintar()
    enviar()
    return hecho
  }

  function volverA(foto) {
    const estan = new Set(ahora().sets.map(refSerie))
    for (const s of foto.sets) if (!estan.has(refSerie(s))) cancelarBorrado(workoutId, s)
    const de = new Map(foto.sets.map((s) => [refSerie(s), s]))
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
    const { foto, alDeshacer } = avisoRef.current ?? {}
    if (!foto) return
    volverA(foto)
    borrado.current = false
    alDeshacer?.()
    avisoRef.current = null
    setAviso(null)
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
        payload: { ...serie, timed: cronometra && esHoy, performed_at: foodMomentIso() },
      })
      return refSerie({ ...payload, id: tmpId, pending: true })
    })
  }

  // La nota es del ejercicio, no de la sesión, y no tiene cola: sin red se dice.
  async function anotar(ejercicioId, nota) {
    const poner = (note) =>
      setUsuales((u) => ({ ...u, lista: u.lista.map((e) => (e.id === ejercicioId ? { ...e, note } : e)) }))
    const antes = usuales.lista.find((e) => e.id === ejercicioId)?.note ?? null
    poner(nota || null)
    try {
      await setExerciseNote(ejercicioId, nota || null)
    } catch {
      poner(antes)
      setAviso({ texto: 'La nota no se ha guardado. Necesita conexión' })
    }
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
    if ((vacio || porEnviar(workoutId)) && !isKnownOffline()) {
      await Promise.race([recoger().catch(() => {}), espera(ESPERA_AL_SALIR)])
    }
    onExit()
  }

  return {
    workout,
    esHoy,
    fallo,
    usuales,
    aviso,
    setAviso,
    sinEnviar: atrasado && pendiente,
    foto: ahora,
    hacer,
    deshacer,
    apuntarSeries,
    corregir: (s, fields) => corregirSerie(workoutId, s, fields),
    quitar: (s) => quitarSerie(workoutId, s),
    corregirEntreno: (campos) => corregirEntreno(workoutId, campos),
    anotar,
    borrarEntreno,
    salir,
  }
}
