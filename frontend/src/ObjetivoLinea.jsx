import { useCallback, useEffect, useState } from 'react'

import { getTargetProfile, getTargetProposal } from './api.js'
import ObjetivoSheet from './Objetivo.jsx'
import { Chip } from './ui'

/**
 * La invitación a fijar el objetivo, arriba de Comida, sólo mientras no hay uno.
 *
 * El objetivo vivía sólo en Perfil, y la propuesta se calculaba allí sin que
 * nada lo dijera: se podía pasar semanas con una cifra propuesta y Comida sin
 * objetivo, sin enterarse. Esta línea lo dice —como invitación, no como falta—
 * y abre la misma hoja «Tu objetivo» que Perfil, con su «Aceptar».
 *
 * Con objetivo no se dibuja (2026-12-11). Decía cada día el ritmo y la cifra
 * («Bajando 0,5 kg/sem · 2230 kcal · mañana 2569»): repetía el «de 2230» del
 * marcador y hacía creer que el objetivo había que calcularlo a diario, cuando
 * se acepta una vez y cada día lo copia. El ritmo, el plan y el objetivo que
 * rige desde mañana se leen en Tú.
 *
 * `targetKcal` es el del día que se está mirando (el congelado), no el del
 * perfil: sin objetivo hoy, el marcador no tiene «quedan» y esta línea es la
 * puerta para tenerlo.
 */
export default function ObjetivoLinea({ targetKcal, onAccepted }) {
  const [perfil, setPerfil] = useState(null)
  const [propuesta, setPropuesta] = useState(null)
  const [abierta, setAbierta] = useState(false)

  const pedirPerfil = useCallback(async () => {
    try {
      setPerfil((await getTargetProfile()) ?? {})
    } catch {
      // Sin perfil la línea sigue diciendo la cifra; sólo pierde el ritmo.
      setPerfil({})
    }
  }, [])

  const pedirPropuesta = useCallback(async () => {
    try {
      setPropuesta((await getTargetProposal()) ?? null)
    } catch {
      setPropuesta(null)
    }
  }, [])

  // Las dos a la vez: la línea ya dice en qué semana del plan vas, y eso sale de
  // la propuesta. Cuesta una consulta de 28 días al montar; es el precio de que
  // la línea cuente el plan y no sólo el ritmo.
  useEffect(() => {
    pedirPerfil()
    pedirPropuesta()
  }, [pedirPerfil, pedirPropuesta])

  // Y se vuelve a pedir al abrir: puede haber cambiado desde que se montó.
  async function abrir() {
    setAbierta(true)
    await pedirPropuesta()
  }

  if (perfil === null || targetKcal != null) return null

  return (
    <div className="food-objetivo">
      <Chip onClick={abrir}>
        Calcula tu objetivo
        <span className="food-objetivo-chevron" aria-hidden="true">
          ›
        </span>
      </Chip>
      {abierta && (
        <ObjetivoSheet
          perfil={perfil}
          propuesta={propuesta}
          onClose={() => setAbierta(false)}
          onSaved={async () => {
            await Promise.all([pedirPerfil(), pedirPropuesta()])
          }}
          onAccepted={async () => {
            setAbierta(false)
            await Promise.all([pedirPerfil(), pedirPropuesta(), onAccepted()])
          }}
        />
      )}
    </div>
  )
}
