import { useEffect, useRef, useState } from 'react'

import { changePlanItems } from './api.js'
import { paraPlan } from './platoAjustado.js'

// Lo que vas cambiando de las comidas de un día del plan (#563). Se ve al momento y
// se guarda solo: al dejar de tocar, al cerrar la comida o al irte. Uno detrás de
// otro, para que no llegue antes lo último que lo primero.
const QUIETO = 700

export function usePlanCambiado(hoy, onGuardado) {
  // id de la comida → su ajuste (platoAjustado.js).
  const [ajustes, setAjustes] = useState({})
  // { id, texto } de lo que no se ha podido guardar.
  const [fallo, setFallo] = useState(null)
  const sinGuardar = useRef(new Map())
  const reloj = useRef(null)
  const cola = useRef(Promise.resolve())
  const avisar = useRef(onGuardado)
  avisar.current = onGuardado

  function guardarYa() {
    clearTimeout(reloj.current)
    for (const [id, ajuste] of sinGuardar.current) {
      sinGuardar.current.delete(id)
      cola.current = cola.current.then(async () => {
        try {
          await changePlanItems(id, paraPlan(ajuste), hoy)
          // La compra y las kcal del servidor, al día.
          if (sinGuardar.current.size === 0) await avisar.current()
        } catch (err) {
          const porque = err?.detail?.motivo
          setFallo({ id, texto: porque ? `No se ha podido guardar: ${porque}.` : 'No se ha podido guardar.' })
        }
      })
    }
    return cola.current
  }

  function cambiar(id, ajuste) {
    setAjustes((a) => ({ ...a, [id]: ajuste }))
    setFallo(null)
    sinGuardar.current.set(id, ajuste)
    clearTimeout(reloj.current)
    reloj.current = setTimeout(guardarYa, QUIETO)
  }

  // Irse a otro día, o de la app, también es acabar.
  const alIrse = useRef(guardarYa)
  alIrse.current = guardarYa
  useEffect(() => {
    const fuera = () => document.visibilityState === 'hidden' && alIrse.current()
    document.addEventListener('visibilitychange', fuera)
    return () => {
      document.removeEventListener('visibilitychange', fuera)
      alIrse.current()
    }
  }, [])

  return {
    ajustes,
    fallo,
    cambiar,
    guardarYa,
    reintentar: (id) => {
      setFallo(null)
      sinGuardar.current.set(id, ajustes[id])
      guardarYa()
    },
    // Otro plato: lo cambiado era del de antes.
    olvidar: (id) => {
      setFallo(null)
      setAjustes(({ [id]: _, ...otros }) => otros)
    },
  }
}
