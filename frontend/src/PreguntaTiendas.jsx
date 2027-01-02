import { useEffect, useRef, useState } from 'react'

import { getTargetProfile, saveTargetProfile } from './api.js'
import { EligeTiendas, useTiendas } from './Tiendas.jsx'
import { guardarTu, leerTu } from './tuGuardado.js'

// Lo que se sabe aquí, para no volver a mirarlo en cada arranque.
function recuerda(cambio) {
  const tu = leerTu()
  guardarTu({ ...tu, perfil: { ...tu.perfil, ...cambio } })
}

/**
 * ¿Hay que preguntar dónde compras? Lo decide el servidor (`ask_shops`): que no
 * lo hayas elegido, que no lo diga tu diario y que no hayas dicho «Ahora no».
 * Se mira una vez por arranque, y ninguna más en cuanto la respuesta es que no.
 *
 * `libre`: lo que hay en pantalla es la app recién abierta. Si al llegar la
 * respuesta ya la estás usando, no se te pone delante: queda para otro día.
 */
export function usePreguntaTiendas(listo, libre) {
  const [sale, setSale] = useState(false)
  const esta = useRef(libre)
  esta.current = libre

  useEffect(() => {
    if (!listo || leerTu().perfil?.ask_shops === false) return undefined
    let vivo = true
    let tocada = false
    const toca = () => {
      tocada = true
    }
    window.addEventListener('pointerdown', toca, true)
    Promise.resolve()
      .then(getTargetProfile)
      .then((perfil) => {
        if (!vivo || !perfil) return
        recuerda(perfil)
        setSale(Boolean(perfil.ask_shops) && !tocada && esta.current)
      })
      // Sin respuesta no se pregunta: la próxima vez.
      .catch(() => {})
      .finally(() => window.removeEventListener('pointerdown', toca, true))
    return () => {
      vivo = false
      setSale(false)
      window.removeEventListener('pointerdown', toca, true)
    }
  }, [listo])

  return [sale, () => setSale(false)]
}

/**
 * «¿Dónde sueles comprar?» (#566). La ubicación se pide al tocar «Buscar sitios
 * cerca», cuando se entiende para qué es, y nunca antes. Sin ella se elige igual:
 * de la lista, moviendo el mapa o escribiéndola.
 */
export default function PreguntaTiendas({ onFin }) {
  const de = useTiendas([])
  const titulo = useRef(null)
  // De la pregunta se pasa a elegir con la primera respuesta, y ya no se vuelve.
  const [eligiendo, setEligiendo] = useState(false)
  if (!eligiendo && de.busca && de.busca !== 'ubicando') setEligiendo(true)
  const [guardando, setGuardando] = useState(false)
  const [fallo, setFallo] = useState(false)

  // Un lector de pantalla empieza por la pregunta, no por la app que tapa.
  useEffect(() => titulo.current?.focus({ preventScroll: true }), [])

  function ahoraNo() {
    recuerda({ ask_shops: false })
    // Si no llega, este móvil ya no lo repite.
    saveTargetProfile({ shops_asked: true }).catch(() => {})
    onFin()
  }

  async function seguir() {
    const shops = de.todas()
    setFallo(false)
    setGuardando(true)
    try {
      await saveTargetProfile({ shops })
      recuerda({ shops, shops_from_diary: false, ask_shops: false })
      onFin()
    } catch {
      setFallo(true)
      setGuardando(false)
    }
  }

  return (
    <div className="food-screen tu-pregunta" role="dialog" aria-modal="true" aria-labelledby="tu-pregunta-titulo">
      <div className="tu-pregunta-cuerpo">
        <h1 id="tu-pregunta-titulo" className="rep-titulo" ref={titulo} tabIndex={-1}>
          ¿Dónde sueles comprar?
        </h1>
        <p className="tu-pregunta-nota" role="status">
          {eligiendo ? de.nota : 'Fitit usará los alimentos de esos sitios en tus recetas, tu semana y tu lista.'}
        </p>
        {eligiendo && (
          <div className="tu-pregunta-sitios">
            <EligeTiendas de={de} reserva />
          </div>
        )}
      </div>
      <div className="tu-pregunta-pie">
        {fallo && (
          <p className="tu-fallo" role="alert">
            No se ha podido guardar
          </p>
        )}
        {eligiendo ? (
          <button
            type="button"
            className="tu-tiendas-buscar"
            disabled={guardando || de.todas().length === 0}
            onClick={seguir}
          >
            Seguir
          </button>
        ) : (
          <button type="button" className="tu-tiendas-buscar" disabled={de.ocupada} onClick={de.buscar}>
            {de.ocupada ? 'Buscando sitios cerca…' : 'Buscar sitios cerca'}
          </button>
        )}
        <button type="button" className="tu-pregunta-no" disabled={guardando} onClick={ahoraNo}>
          Ahora no
        </button>
      </div>
    </div>
  )
}
