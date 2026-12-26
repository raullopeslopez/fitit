import { useEffect, useRef, useState } from 'react'

import { getMe, getPhases, getTargetProfile, getTargetProposal } from './api.js'
import { onResume } from './platform/lifecycle.js'
import { isKnownOffline } from './platform/network.js'
import { STEPS_SYNCED } from './steps.js'
import { guardarTu, leerTu } from './tuGuardado.js'

const PIEZAS = { perfil: getTargetProfile, yo: getMe, propuesta: getTargetProposal, fases: getPhases }

// Lo que enseña Tú: lo último guardado desde el primer instante y encima lo que
// conteste el servidor, como en Resumen (`useResumen`). Cada pieza por su
// cuenta: que falle la propuesta no deja la altura sin leer.
export function useTu() {
  const [tu, setTu] = useState(leerTu)
  // null · 'cargando' · 'sinred' · 'fallo'
  const [estado, setEstado] = useState(() => (isKnownOffline() ? 'sinred' : 'cargando'))
  const vivo = useRef(true)
  const pedido = useRef(0)

  async function pedir() {
    const n = (pedido.current += 1)
    const claves = Object.keys(PIEZAS)
    const vueltas = await Promise.allSettled(claves.map(async (c) => PIEZAS[c]()))
    if (!vivo.current || n !== pedido.current) return
    const nuevo = {}
    vueltas.forEach((v, i) => {
      if (v.status === 'fulfilled') nuevo[claves[i]] = v.value ?? {}
    })
    guardarTu({ ...leerTu(), ...nuevo })
    setTu((t) => ({ ...t, ...nuevo }))
    const fallo = vueltas.find((v) => v.status === 'rejected')?.reason
    if (!fallo) setEstado(null)
    else setEstado(isKnownOffline() || fallo?.status == null ? 'sinred' : 'fallo')
  }

  // Lo que acabas de cambiar, en pantalla sin esperar al servidor. Una respuesta
  // que venía de camino ya no lo pisa. Se guarda cuando el servidor lo diga.
  function pon(cambio) {
    pedido.current += 1
    setTu((t) => ({ ...t, ...cambio }))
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

  return { ...tu, estado, pedir, pon }
}
