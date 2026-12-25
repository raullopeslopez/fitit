import { useEffect, useLayoutEffect, useRef, useState } from 'react'

import Aviso, { botonDe } from './Aviso.jsx'
import Cuenta from './Cuenta.jsx'
import { refSerie } from './cambios.js'
import { cifra, numero } from './entrenoModelo.js'
import { Abajo, Atras, Mas, Menos } from './iconosEntreno.jsx'
import { animar, quieto, VIVO } from './muelles.js'
import { tap } from './platform/haptics.js'
import { holdScreenAwake } from './platform/wakelock.js'
import { useRepetir } from './repetir.js'
import { useAtras } from './useAtras.js'

// El marcador (DESIGN.md → «Entrenando» → El marcador): un ejercicio en grande,
// para mirarlo con el móvil lejos y apuntar con un toque. La serie siguiente ya
// viene puesta; el descanso vive en su cabecera; una serie hecha se toca y se
// corrige aquí mismo, sin perder lo que tenías puesto para la siguiente. Tocar el
// nombre abre la hoja del ejercicio (HojaEjercicio.jsx), que se pone encima.

const PASO_KG = 2.5

export const seriePuesta = (s) =>
  s.weight == null ? `${s.reps} reps` : `${cifra(s.weight)} × ${s.reps}`

function Cifra({ etiqueta, valor, menos, mas, onEscribir }) {
  const [escrito, setEscrito] = useState(null)
  const campo = useRef(null)
  const antes = useRef(valor)
  // La cifra entra por donde va: sube si creces, baja si no.
  useLayoutEffect(() => {
    const d = Math.sign(valor - antes.current)
    antes.current = valor
    if (d) {
      animar(campo.current, [{ opacity: 0.2, transform: `translateY(${d * 22}px)` }, { opacity: 1, transform: 'none' }], { ms: 200 })
    }
  }, [valor])
  const guardar = () => {
    const n = numero(escrito)
    if (escrito != null && n >= 0) onEscribir(n)
    setEscrito(null)
  }
  const texto = escrito ?? cifra(valor)
  return (
    <div className="marc-cifra">
      <button type="button" aria-label={`Menos ${etiqueta}`} {...menos}>
        <Menos lado={28} />
      </button>
      <label>
        <input
          ref={campo}
          className={texto.length > 4 ? 'es-larga' : ''}
          inputMode="decimal"
          aria-label={etiqueta}
          value={texto}
          onFocus={(e) => e.target.select()}
          onChange={(e) => setEscrito(e.target.value)}
          onBlur={guardar}
          onKeyDown={(e) => e.key === 'Enter' && e.target.blur()}
        />
        {etiqueta}
      </label>
      <button type="button" aria-label={`Más ${etiqueta}`} {...mas}>
        <Mas lado={28} />
      </button>
    </div>
  )
}

export default function Marcador({
  nombre,
  nota,
  sets,
  ultima,
  empieza,
  descanso,
  aviso,
  tapado,
  salida,
  onEditar,
  onApuntar,
  onCorregir,
  onQuitar,
  onAviso,
  onAjustar,
  onSaltar,
  onCerrar,
  hueco,
}) {
  const [puesto, setPuesto] = useState(empieza)
  const [elegida, setElegida] = useState(null)
  const [cerrando, setCerrando] = useState(false)
  const raiz = useRef(null)
  const cuerpo = useRef(null)
  const cabecera = useRef(null)
  const pie = useRef(null)
  const repetir = useRepetir()

  const indice = sets.findIndex((s) => refSerie(s) === elegida)
  const corrigiendo = indice >= 0
  const n = (corrigiendo ? indice : sets.length) + 1
  const vista = corrigiendo ? sets[indice] : puesto
  const vistaRef = useRef(vista)
  vistaRef.current = vista
  const antesFue = ultima[n - 1]

  // Con el móvil apoyado y lejos, la pantalla no puede apagarse.
  useEffect(() => holdScreenAwake(), [])

  // Sale de la fila que has tocado y vuelve a ella.
  useLayoutEffect(() => {
    const desde = hueco()
    animar(
      cuerpo.current,
      [{ clipPath: desde, opacity: 0 }, { opacity: 1, offset: 0.3 }, { clipPath: 'inset(0 0 0 0 round 0px)', opacity: 1 }],
      { ms: 360 },
    )
    animar(pie.current, [{ opacity: 0 }, { opacity: 1 }], { ms: 160, curva: 'linear' })
    raiz.current.focus({ preventScroll: true })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  function cerrar() {
    if (cerrando) return
    const hasta = salida ?? hueco()
    const sale = animar(
      cuerpo.current,
      [
        { clipPath: 'inset(0 0 0 0 round 0px)', opacity: 1 },
        { clipPath: hasta, opacity: 1, offset: 0.8 },
        { clipPath: hasta, opacity: 0 },
      ],
      { ms: 300, sale: true },
    )
    if (!sale) return onCerrar()
    setCerrando(true)
    animar(pie.current, [{ opacity: 1 }, { opacity: 0 }], { ms: 120, curva: 'linear', sale: true })
    sale.finished.then(onCerrar, onCerrar)
  }
  useAtras(true, cerrar)

  // Con su hoja encima, lo de aquí no se toca ni se lee.
  useEffect(() => {
    raiz.current.inert = Boolean(tapado)
  }, [tapado])

  // Borrado o quitado del entreno: se recoge en el sitio donde estaba su fila.
  useEffect(() => {
    if (salida) cerrar()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [salida])

  // El nombre nuevo entra; el de siempre no se mueve.
  const seLlamaba = useRef(nombre)
  useLayoutEffect(() => {
    if (seLlamaba.current === nombre) return
    seLlamaba.current = nombre
    animar(cabecera.current.querySelector('h2'), [{ opacity: 0, transform: 'translateY(14px)' }, { opacity: 1, transform: 'none' }])
  }, [nombre])

  // La cabecera crece y encoge al empezar y acabar el descanso.
  const alto = useRef(null)
  const descansando = descanso != null
  useLayoutEffect(() => {
    const el = cabecera.current
    const ahora = el.getBoundingClientRect().height
    if (alto.current != null && Math.abs(alto.current - ahora) > 1 && !quieto()) {
      animar(el, [{ height: `${alto.current}px` }, { height: `${ahora}px` }], { ms: 340 })
      animar(el.querySelector('.marc-reloj') ?? el.querySelector('h2'), [
        { opacity: 0, transform: 'translateY(16px)' },
        { opacity: 1, transform: 'none' },
      ])
    }
    alto.current = ahora
  }, [descansando])

  // Las series hechas que no caben se deslizan: a la vista, la elegida o la última.
  const fila = useRef(null)
  useLayoutEffect(() => {
    const el = fila.current
    const boton = corrigiendo ? el.children[indice] : null
    el.scrollLeft = boton ? boton.offsetLeft - el.clientWidth / 2 + boton.offsetWidth / 2 : el.scrollWidth
  }, [indice, corrigiendo, sets.length])

  // La serie recién apuntada vuela de las cifras a su sitio en la fila.
  const vuela = useRef(null)
  useLayoutEffect(() => {
    const desde = vuela.current
    vuela.current = null
    const el = fila.current.lastElementChild
    if (!desde || !el) return
    const q = el.getBoundingClientRect()
    animar(
      el,
      [
        {
          opacity: 0.3,
          transform: `translate(${desde.left + desde.width / 2 - q.left - q.width / 2}px, ${desde.top + desde.height / 2 - q.top - q.height / 2}px) scale(2.2)`,
        },
        { opacity: 1, transform: 'none' },
      ],
      { ms: 420, curva: VIVO },
    )
  }, [sets.length])

  const cambiar = (campo, valor) => {
    if (corrigiendo) onCorregir(sets[indice], { [campo]: valor }, indice + 1)
    else {
      vistaRef.current = { ...vistaRef.current, [campo]: valor }
      setPuesto((p) => ({ ...p, [campo]: valor }))
    }
  }
  const kg = (d) => () => {
    const valor = Math.max(0, vistaRef.current.weight + d * PASO_KG)
    vistaRef.current = { ...vistaRef.current, weight: valor }
    cambiar('weight', valor)
  }
  const reps = (d) => () => {
    const valor = Math.max(1, vistaRef.current.reps + d)
    vistaRef.current = { ...vistaRef.current, reps: valor }
    cambiar('reps', valor)
  }

  function apuntar() {
    tap()
    vuela.current = cuerpo.current.querySelector('.marc-cifra').getBoundingClientRect()
    onApuntar(puesto)
  }

  function quitar() {
    onQuitar(sets[indice], indice + 1)
    setElegida(null)
  }

  const titulo = (
    <h2>
      <button type="button" className="marc-nombre" aria-label={`Editar ${nombre}`} aria-haspopup="dialog" onClick={onEditar}>
        <span>{nombre}</span>
        <Abajo lado={18} />
      </button>
    </h2>
  )

  return (
    <div
      ref={raiz}
      className={`marc${cerrando ? ' is-cerrando' : ''}`}
      role="dialog"
      aria-modal="true"
      aria-label={nombre}
      tabIndex={-1}
      onKeyDown={(e) => e.key === 'Escape' && cerrar()}
    >
      <div ref={cuerpo} className="marc-cuerpo">
        <header ref={cabecera} className={`marc-cabecera sobre-tomate${descansando ? ' es-descanso' : ''}`}>
          {descansando && <Llenado key={`${descanso.fin}-${descanso.total}`} descanso={descanso} />}
          <button type="button" className="ent-volver" aria-label="Volver al entreno" onClick={cerrar}>
            <Atras />
          </button>
          {descansando ? (
            <>
              <div className="marc-linea">
                {titulo}
                <button type="button" onClick={onSaltar}>
                  Saltar
                </button>
              </div>
              <div className="marc-reloj">
                <button type="button" aria-label="Quitar 15 segundos" onClick={() => onAjustar(-15)}>
                  −15
                </button>
                <Cuenta descanso={descanso} role="timer" aria-label="Descanso" />
                <button type="button" aria-label="Añadir 15 segundos" onClick={() => onAjustar(15)}>
                  +15
                </button>
              </div>
            </>
          ) : (
            <>
              {titulo}
              {nota && <p>{nota}</p>}
            </>
          )}
        </header>

        <div ref={fila} className="marc-hechas">
          {sets.map((s, i) => (
            <button
              key={refSerie(s)}
              type="button"
              aria-pressed={i === indice}
              aria-label={`Corregir serie ${i + 1}: ${seriePuesta(s)}`}
              onClick={() => setElegida(i === indice ? null : refSerie(s))}
            >
              {s.weight == null ? s.reps : cifra(s.weight)}
              <small>{s.weight == null ? 'reps' : `× ${s.reps}`}</small>
            </button>
          ))}
        </div>

        <div className="marc-serie">
          <p className="marc-cual">
            <strong>Serie {n}</strong>
            {antesFue && <span>Última vez {seriePuesta(antesFue)}</span>}
          </p>
          {vista.weight != null && (
            <Cifra
              key={`kg-${elegida}`}
              etiqueta="kg"
              valor={vista.weight}
              menos={repetir(kg(-1))}
              mas={repetir(kg(1))}
              onEscribir={(v) => cambiar('weight', v)}
            />
          )}
          <Cifra
            key={`reps-${elegida}`}
            etiqueta="reps"
            valor={vista.reps}
            menos={repetir(reps(-1))}
            mas={repetir(reps(1))}
            onEscribir={(v) => cambiar('reps', Math.max(1, Math.round(v)))}
          />
        </div>
      </div>

      <div ref={pie} className="marc-pie">
        {corrigiendo ? (
          <>
            <button type="button" className="marc-quitar" onClick={quitar}>
              Quitar serie {n}
            </button>
            <button type="button" className="marc-apuntar" onClick={() => setElegida(null)}>
              Seguir con la serie {sets.length + 1}
            </button>
          </>
        ) : (
          <>
            {aviso && <Aviso key={aviso.texto} texto={aviso.texto} boton={botonDe(aviso)} onBoton={onAviso} />}
            <button type="button" className="marc-apuntar" onClick={apuntar}>
              Apuntar serie {n}
            </button>
          </>
        )}
      </div>
    </div>
  )
}

// Lo que ya has descansado, llenando la cabecera. Un solo recorrido calculado por
// la hora: el navegador lo mueve, no un temporizador.
function Llenado({ descanso }) {
  const ref = useRef(null)
  useEffect(() => {
    const el = ref.current
    const queda = Math.max(0, descanso.fin - Date.now())
    const hecho = 1 - Math.min(1, queda / (descanso.total * 1000))
    el.style.transform = `scaleX(${hecho})`
    if (typeof el.animate !== 'function' || quieto()) return undefined
    const a = el.animate([{ transform: `scaleX(${hecho})` }, { transform: 'scaleX(1)' }], {
      duration: queda,
      easing: 'linear',
      fill: 'forwards',
    })
    return () => a.cancel()
  }, [descanso])
  return <span ref={ref} className="marc-llenado" aria-hidden="true" />
}
