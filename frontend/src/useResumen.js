import { useEffect, useRef, useState } from 'react'

import { getSummary } from './api.js'
import { onResume } from './platform/lifecycle.js'
import { isKnownOffline } from './platform/network.js'
import { guardarResumen, leerResumen } from './resumenGuardado.js'
import { STEPS_SYNCED } from './steps.js'

// Lo último guardado desde el primer instante, y encima lo que conteste el
// servidor: al abrir, al volver a la app, al volver la red y al subir los pasos.
export function useResumen() {
  const [resumen, setResumen] = useState(leerResumen)
  // null · 'cargando' · 'sinred' · 'fallo'
  const [estado, setEstado] = useState('cargando')
  const vivo = useRef(true)
  const pedido = useRef(0)

  async function pedir() {
    const n = (pedido.current += 1)
    const vale = () => vivo.current && n === pedido.current
    try {
      const nuevo = await getSummary()
      if (!vale()) return
      guardarResumen(nuevo)
      setResumen(nuevo)
      setEstado(null)
    } catch (err) {
      if (vale()) setEstado(isKnownOffline() || err?.status == null ? 'sinred' : 'fallo')
    }
  }

  useEffect(() => {
    vivo.current = true
    pedir()
    const deja = onResume(pedir)
    const avisos = ['online', 'offline', STEPS_SYNCED]
    avisos.forEach((a) => window.addEventListener(a, pedir))
    return () => {
      vivo.current = false
      deja()
      avisos.forEach((a) => window.removeEventListener(a, pedir))
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  return { resumen, estado, pedir }
}
