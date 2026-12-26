import { useEffect, useMemo, useReducer, useRef, useState } from 'react'

import { deleteWorkout, listDays } from './api.js'
import { alEnviar, conCambios } from './cambios.js'
import { buildBootSummary } from './coldstart.js'
import { leerDescanso, quitarDescanso } from './descanso.js'
import { aplanar, borrados, guardarEntrenos, leerEntrenos, ponerEntreno, quitarEntreno } from './entrenosGuardados.js'
import { cacheBootSummary, forgetWorkout } from './offline.js'
import { onResume } from './platform/lifecycle.js'
import { isKnownOffline } from './platform/network.js'
import { publishLastWorkout } from './widgetSummary.js'

// Los entrenos de la pestaña Entreno: lo último guardado, desde el primer
// instante, y encima lo que conteste el servidor y lo que este móvil aún le debe.

// Cuánto espera «Deshacer» antes de borrar de verdad.
export const ESPERA_BORRAR_MS = 7000

export function useEntrenos() {
  const [cambios, repintar] = useReducer((n) => n + 1, 0)
  const [guardados, setGuardados] = useState(leerEntrenos)
  // null · 'cargando' · 'sinred' · 'fallo'
  const [estado, setEstado] = useState('cargando')
  const [aviso, setAviso] = useState(null)
  const vivo = useRef(true)
  const pendiente = useRef(null)
  const pedido = useRef(0)

  async function pedir() {
    const n = (pedido.current += 1)
    try {
      const days = (await listDays()) ?? []
      const lista = guardarEntrenos(aplanar(days))
      // Para la pantalla de arranque y para el widget, que no preguntan a nadie.
      cacheBootSummary(buildBootSummary(days))
      publishLastWorkout(days)
      if (!vivo.current || n !== pedido.current) return
      setGuardados(lista)
      setEstado(null)
    } catch (err) {
      if (vivo.current && n === pedido.current) setEstado(isKnownOffline() || err?.status == null ? 'sinred' : 'fallo')
    }
  }

  // Se borra al acabar la espera, al irte o al borrar otro. Si la app se cierra
  // antes, no se ha borrado nada: es el lado seguro.
  async function confirmar() {
    const que = pendiente.current
    if (!que) return
    pendiente.current = null
    clearTimeout(que.reloj)
    if (vivo.current) setAviso(null)
    try {
      await deleteWorkout(que.w.id)
    } catch (err) {
      // Que ya no esté es lo que se pedía.
      if (err?.status !== 404) {
        borrados.delete(que.w.id)
        if (vivo.current) setAviso({ texto: 'No se ha podido borrar' })
        return
      }
    }
    quitarEntreno(que.w.id)
    forgetWorkout(que.w.id)
    if (leerDescanso()?.workoutId === que.w.id) quitarDescanso()
    publishLastWorkout((leerEntrenos() ?? []).map((w) => ({ date: w.date, workouts: [w] })))
    if (vivo.current) setGuardados(leerEntrenos())
  }

  function borrar(w) {
    if (isKnownOffline()) return setAviso({ texto: 'Sin conexión no se puede borrar' })
    confirmar()
    borrados.add(w.id)
    pendiente.current = { w, reloj: setTimeout(confirmar, ESPERA_BORRAR_MS) }
    return setAviso({
      texto: 'Entreno borrado',
      deshacer: () => {
        clearTimeout(pendiente.current?.reloj)
        pendiente.current = null
        borrados.delete(w.id)
        setAviso(null)
      },
    })
  }

  useEffect(() => {
    vivo.current = true
    pedir()
    const deja = onResume(pedir)
    const alEsconder = () => document.visibilityState === 'hidden' && confirmar()
    window.addEventListener('online', pedir)
    window.addEventListener('offline', pedir)
    document.addEventListener('visibilitychange', alEsconder)
    const callar = alEnviar(({ workout }) => {
      if (workout) ponerEntreno(workout)
      setGuardados(leerEntrenos())
      repintar()
    })
    return () => {
      vivo.current = false
      confirmar()
      deja()
      callar()
      window.removeEventListener('online', pedir)
      window.removeEventListener('offline', pedir)
      document.removeEventListener('visibilitychange', alEsconder)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Un aviso sin nada que tocar se va solo.
  useEffect(() => {
    if (!aviso || aviso.deshacer) return undefined
    const id = setTimeout(() => setAviso(null), 5000)
    return () => clearTimeout(id)
  }, [aviso])

  const entrenos = useMemo(
    () =>
      guardados
        ?.map((w) => [w, conCambios(w)])
        .filter(([w, hoy]) => !borrados.has(w.id) && (hoy.sets.length > 0 || w.sets.length === 0))
        .map(([, hoy]) => hoy)
        .sort((a, b) => (a.date < b.date ? 1 : a.date > b.date ? -1 : 0)) ?? null,
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [guardados, aviso, estado, cambios],
  )

  return { entrenos, estado, aviso, setAviso, pedir, borrar, confirmar }
}
