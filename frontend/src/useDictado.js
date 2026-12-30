import { useEffect, useRef, useState } from 'react'

import { hearWorkout } from './api.js'
import { startRecording } from './platform/recorder.js'

// Dictar el entreno: grabar (para solo al callarte), pasarlo a texto en el
// servidor y devolver lo dicho. Lo grabado se queda hasta que se entiende: si se
// corta la conexión, un toque lo vuelve a mandar sin que lo repitas.
//
// `fase`: null · 'oyendo' · 'entendiendo'.
export function useDictado({ onTexto, onFallo }) {
  const [fase, setFase] = useState(null)
  const [ms, setMs] = useState(0)
  const grabacion = useRef(null)
  const vivo = useRef(true)
  const ocupado = useRef(false)
  // Lo que se oye lo lee la pantalla de cuando se acaba, no la de cuando se
  // empezó: entre medias han podido llegar tus ejercicios.
  const oyente = useRef(null)
  oyente.current = { onTexto, onFallo }

  useEffect(() => {
    vivo.current = true
    return () => {
      vivo.current = false
      grabacion.current?.stop()
    }
  }, [])

  async function entender(audio) {
    setFase('entendiendo')
    let fallo = null
    let oido = null
    try {
      oido = await hearWorkout(audio)
    } catch (err) {
      fallo =
        err?.status === 503
          ? { texto: 'Dictar no está disponible. Escríbelo' }
          : { texto: 'Se cortó la conexión', reintentar: () => entender(audio) }
    }
    if (!vivo.current) return
    setFase(null)
    ocupado.current = false
    if (oido?.refusal === 'quota' && oido.quota_scope === 'day') fallo = { texto: 'Hoy no se puede dictar más. Escríbelo' }
    else if (oido?.refusal === 'quota' || oido?.refusal === 'busy') {
      fallo = { texto: 'Prueba en un minuto', reintentar: () => entender(audio) }
    } else if (oido && !oido.transcript?.trim()) fallo = { texto: 'No se te ha oído', reintentar: dictar }
    if (fallo) oyente.current.onFallo(fallo)
    else oyente.current.onTexto(oido.transcript.trim())
  }

  async function dictar() {
    if (ocupado.current) return
    ocupado.current = true
    setMs(0)
    setFase('oyendo')
    try {
      const g = await startRecording({ onTick: (t) => vivo.current && setMs(t) })
      grabacion.current = g
      if (!vivo.current) return g.stop()
      const audio = await g.done
      grabacion.current = null
      if (vivo.current) await entender(audio)
    } catch (err) {
      ocupado.current = false
      if (!vivo.current) return undefined
      setFase(null)
      oyente.current.onFallo({
        texto: err?.name === 'NotAllowedError' ? 'Sin permiso para el micrófono' : 'No se ha podido grabar',
      })
    }
    return undefined
  }

  return { fase, ms, dictar, terminar: () => grabacion.current?.stop() }
}
