import { useLayoutEffect, useRef, useState } from 'react'
import { flushSync } from 'react-dom'

import { ConFlecha, Momento } from './ComidaNueva.jsx'
import ElegirEnSuSitio from './ElegirEnSuSitio.jsx'
import { formatMacro } from './food.js'
import Ingredientes, { DosPuntas } from './Ingredientes.jsx'
import { animar, useCrece } from './muelles.js'
import { candidatos } from './Plan.jsx'
import { conMitad, desdeFila, desdePlato, kcalDe, nombreDe, paraApuntar } from './platoAjustado.js'

// El plato del plan que toca, por apuntar (#524, #559). Cerrado, una línea en
// negrita con «Apuntar»; tocar el nombre lo abre en su sitio, y ahí se cambia
// cuánto, qué o el plato entero. Cambia lo de hoy: ni la receta ni el plan. Lo
// cambiado se queda al cerrarlo, y es lo que apunta «Apuntar», abierto o cerrado.

const PLATO = 'plato'
export const OTRO = { desayuno: 'Otro desayuno', comida: 'Otra comida', cena: 'Otra cena', snack: 'Otro snack' }

// Los platos tuyos que pueden ir en su lugar. Uno con algo sin reconocer no se puede
// apuntar entero: no se ofrece.
export const otrosPlatos = (platos, slot, salvo) =>
  candidatos(platos, slot, salvo)
    .filter((p) => p.kind !== 'fuera' && !p.pending?.length)
    .map((p) => ({ id: p.id, nombre: p.name, detalle: '1 plato', favorito: p.favorite, dato: p }))

export default function PorApuntar({ fila, nombre, platos, ocupado, onAbrir, onApuntar }) {
  const caja = useRef(null)
  const linea = useRef(null)
  const [ajuste, setAjuste] = useState(() => desdeFila(fila))
  const [abierta, setAbierta] = useState(false)
  // Qué se está eligiendo: un ingrediente, uno nuevo (Ingredientes.jsx) o PLATO.
  const [eligiendo, setEligiendo] = useState(null)
  const otroPlato = eligiendo === PLATO
  const medir = useCrece(caja, `${abierta} ${otroPlato}`)
  const dentro = useRef(null)
  const cambiaPlato = useRef(null)

  // El nombre va a su sitio de dentro, o vuelve; no salta.
  const antes = useRef(abierta)
  useLayoutEffect(() => {
    if (antes.current === abierta) return
    antes.current = abierta
    const d = abierta ? -12 : 12
    animar(linea.current, [{ transform: `translate(${d}px, ${d / 2}px)` }, { transform: 'none' }])
    // «Apuntar» y «1 plato» se turnan el sitio: el que llega, fundido.
    const llega = caja.current.querySelector('.por-apuntar-plato, .siempre-apuntar')
    animar(llega, [{ opacity: 0 }, { opacity: 1 }], { ms: 200 })
  }, [abierta])

  // Los ingredientes y los platos se turnan el sitio.
  const habiaPlatos = useRef(false)
  useLayoutEffect(() => {
    if (habiaPlatos.current === otroPlato) return
    habiaPlatos.current = otroPlato
    if (otroPlato || !abierta) return
    animar(dentro.current, [{ opacity: 0 }, { opacity: 1 }], { ms: 260 })
    if (document.activeElement === document.body) cambiaPlato.current?.focus({ preventScroll: true })
  }, [otroPlato, abierta])

  // Lo que se abre, a la vista.
  function elegir(que) {
    medir()
    setEligiendo(que)
    if (que) onAbrir?.()
  }

  function abrir() {
    altoCerrada.current = caja.current.offsetHeight
    medir()
    onAbrir?.()
    setAbierta(true)
  }

  // Se recoge con lo de dentro puesto, y entonces se cierra: no desaparece de golpe.
  const altoCerrada = useRef(null)
  const cerrando = useRef(false)
  function cerrar() {
    if (cerrando.current) return
    const el = caja.current
    const a = animar(el, [{ height: `${el.offsetHeight}px` }, { height: `${altoCerrada.current}px` }], { ms: 240, sale: true })
    const cerrada = () => {
      setAbierta(false)
      setEligiendo(null)
    }
    if (!a) return cerrada()
    cerrando.current = true
    el.style.overflow = 'clip'
    const fin = () => {
      flushSync(cerrada)
      cerrando.current = false
      el.style.overflow = ''
      a.cancel()
    }
    a.finished.then(fin, fin)
  }

  const que = nombreDe(ajuste)
  // Una línea más, o menos, en el nombre tampoco da un salto.
  const titulo = useRef(null)
  useCrece(titulo, que)
  const cifra = `${formatMacro(redondas(kcalDe(ajuste)))} kcal`
  const medio = ajuste.parte !== 1
  const apuntar = (
    <button
      type="button"
      className={abierta ? 'por-apuntar-boton' : 'siempre-apuntar'}
      disabled={ocupado || ajuste.items.length === 0}
      onClick={() => onApuntar(paraApuntar(ajuste))}
    >
      Apuntar
    </button>
  )
  return (
    <div
      ref={caja}
      role="group"
      aria-label={`Del plan en ${nombre.toLowerCase()}`}
      className={`por-apuntar${abierta ? ' is-abierta' : ''}`}
    >
      <div className="comida-prevista">
        <button
          type="button"
          className="comida-abre"
          aria-expanded={abierta}
          aria-label={`${nombre}, del plan: ${que}, ${medio ? '½ plato, ' : ''}${cifra}`}
          onClick={abierta ? cerrar : abrir}
        >
          <span ref={linea} className="comida-linea">
            <Momento slot={fila.slot} />
            <span className="comida-texto">
              <span ref={titulo} className="comida-que">
                <ConFlecha texto={que} />
              </span>
              <span className="comida-sub">
                <span className="comida-nombre">{nombre}</span> · {medio && !abierta && '½ plato · '}
                {cifra}
              </span>
            </span>
          </span>
        </button>
        {abierta ? (
          <button
            type="button"
            className="ingrediente-cuanto por-apuntar-plato"
            aria-label={medio ? '½ plato: cambiar a uno entero' : '1 plato: cambiar a medio'}
            onClick={() => setAjuste(conMitad(ajuste))}
          >
            {medio ? '½ plato' : '1 plato'}
            <DosPuntas />
          </button>
        ) : (
          apuntar
        )}
      </div>
      {abierta && (
        <div className="por-apuntar-dentro">
          <div ref={dentro} hidden={otroPlato}>
            <Ingredientes ajuste={ajuste} slot={fila.slot} onAjuste={setAjuste} eligiendo={eligiendo} onEligiendo={elegir} pie={apuntar}>
              <button ref={cambiaPlato} type="button" onClick={() => elegir(PLATO)}>
                Cambiar plato
              </button>
            </Ingredientes>
          </div>
          {otroPlato && (
            <ElegirEnSuSitio
              titulo={OTRO[fila.slot] ?? 'Otro plato'}
              aLaVista
              busca="Busca en tus platos"
              vacio="Ningún plato tuyo se llama así."
              sinNada="No tienes otro plato para esta comida."
              opciones={otrosPlatos(platos, fila.slot, ajuste.dishId ?? fila.dish_id)}
              onElegir={(p) => {
                setAjuste(desdePlato(p))
                elegir(null)
              }}
              onCerrar={() => elegir(null)}
            />
          )}
        </div>
      )}
    </div>
  )
}

const redondas = (kcal) => (kcal == null ? null : Math.round(kcal))
