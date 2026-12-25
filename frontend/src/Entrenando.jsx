import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'

import Aviso, { botonDe } from './Aviso.jsx'
import Cuenta, { reloj } from './Cuenta.jsx'
import EntrenoLinea from './EntrenoLinea.jsx'
import HojaEjercicio from './HojaEjercicio.jsx'
import HojaEntreno from './HojaEntreno.jsx'
import Marcador from './Marcador.jsx'
import { refSerie } from './cambios.js'
import { minutosDe, nombreTramo, textoTramo } from './daysHistory.js'
import { ajustarDescanso, empezarDescanso, leerDescanso, quitarDescanso } from './descanso.js'
import { fechaLarga, igualQue, lineasDe, seriesNuevas, textoDe, tituloDe, traeRecord } from './entrenoModelo.js'
import { leerEntrenos } from './entrenosGuardados.js'
import { foodDayIso } from './food.js'
import { fold } from './format.js'
import { Abajo, Atras, Enviar, Mas, Micro, Parar } from './iconosEntreno.jsx'
import { buscarEjercicios, leerEntreno, nombreNuevo } from './leerEntreno.js'
import { anotarEntrenando, entrar } from './pasoEntreno.js'
import { doble, tap } from './platform/haptics.js'
import { isKnownOffline } from './platform/network.js'
import { canRecord } from './platform/recorder.js'
import { getRepeatTemplate } from './prefs.js'
import { ponTono } from './theme.js'
import { useWaitFlag } from './Skeleton.jsx'
import { useDictado } from './useDictado.js'
import { NO_GUARDADO, useEntreno } from './useEntreno.js'
import { useMovimientoLista } from './useMovimientoLista.js'

// Entrenando (DESIGN.md → «Entrenando»; #519): la lista del día y una casilla
// para escribir o dictar lo que has hecho. Dos formas de usarla, y las dos
// caben aquí: apuntar después, de una vez; o mirarla mientras entrenas, tocando
// un ejercicio para abrir su marcador.

// Cuántos ejercicios tuyos se ofrecen debajo: con la lista vacía son la pantalla.
const OFRECIDOS = 4
const OFRECIDOS_VACIA = 7
// Un descanso que acabó con la app dormida no vibra al volver.
const TARDE_MS = 2500

// `dictar` la abre escuchando; `repetir`, con esas series ya apuntadas. Las dos
// son de la apertura: volver a pintarla no las repite.
export default function Entrenando({ workoutId, initialWorkout = null, onExit, dictar = false, repetir = null, onRepetir }) {
  const oyente = useRef({})
  const [eraNuevo] = useState(() => !leerEntrenos()?.some((w) => w.id === workoutId))
  const alSalir = () => {
    anotarEntrenando(workoutId, eraNuevo)
    onExit()
  }
  const e = useEntreno(workoutId, initialWorkout, alSalir, oyente)
  const { workout, esHoy, usuales, aviso, setAviso, hacer, foto } = e

  const [texto, setTexto] = useState('')
  const [enfocada, setEnfocada] = useState(false)
  const [abierta, setAbierta] = useState(null)
  const [dudas, setDudas] = useState({})
  const [hoja, setHoja] = useState(false)
  const [marcador, setMarcador] = useState(null)
  // La hoja de un ejercicio, sobre el marcador o sobre la lista: `{ nombre, choque }`.
  const [ejercicio, setEjercicio] = useState(null)
  const hayHoja = useRef(false)
  hayHoja.current = ejercicio != null
  const [descanso, setDescanso] = useState(leerDescanso)
  // Cómo estaba el entreno al abrir la línea: lo que se le haga se deshace junto.
  const fotoLinea = useRef(null)
  const casilla = useRef(null)
  const lista = useRef(null)
  const cabecera = useRef(null)
  const fondo = useRef(null)
  const raiz = useRef(null)
  const llevar = useRef(null)
  const vez = useRef(0)

  const lineas = useMemo(() => lineasDe(workout?.sets ?? []), [workout?.sets])
  // Los tuyos, y los que has creado hoy y el servidor aún no cuenta entre ellos.
  const mios = useMemo(() => {
    const estan = new Set(usuales.lista.map((x) => x.name))
    return [
      ...usuales.lista,
      ...lineas.filter((l) => !estan.has(l.name)).map((l) => ({ name: l.name, kind: l.kind, last_sets: [], best_by_reps: [] })),
    ]
  }, [usuales.lista, lineas])
  const de = (name) => mios.find((x) => x.name === name)
  // La última vez que cuenta es la de antes de este día: al abrir uno de hace un
  // mes, lo que hiciste ayer no es su «última vez».
  const ultima = (x) => (x?.last_date && workout?.date && x.last_date <= workout.date ? x.last_sets : [])

  const filaDe = (nombre) => [...(lista.current?.querySelectorAll('[data-fila]') ?? [])].find((f) => f.dataset.fila === nombre)

  const escribiendo = texto.trim() !== ''
  const leido = useMemo(() => leerEntreno(texto, mios), [texto, mios])

  useEffect(() => ponTono('tomate'), [])
  useMovimientoLista(lista, cabecera)

  // Lo de detrás no se toca ni se lee mientras el marcador está encima.
  useEffect(() => {
    if (fondo.current) fondo.current.inert = marcador != null || ejercicio != null
  }, [marcador, ejercicio])

  // El descanso termina a su hora: vibra si estás delante y se quita.
  useEffect(() => {
    if (!descanso) return undefined
    const id = setTimeout(() => {
      if (document.visibilityState === 'visible' && Date.now() - descanso.fin < TARDE_MS) doble()
      setDescanso(quitarDescanso())
    }, Math.max(0, descanso.fin - Date.now()))
    return () => clearTimeout(id)
  }, [descanso])

  // Lo recién apuntado, a la vista.
  useEffect(() => {
    if (!llevar.current) return
    const fila = filaDe(llevar.current)
    llevar.current = null
    if (fila) lista.current.scrollTop = fila.offsetTop - 16
  })

  const dictado = useDictado({
    onTexto: (dicho) => {
      const { lineas: claras, resto } = leerEntreno(dicho, mios)
      if (claras.length) meter(claras, resto)
      else {
        setTexto(dicho)
        casilla.current?.focus()
      }
    },
    onFallo: ({ texto: que, reintentar }) => setAviso({ texto: que, reintentar }),
  })

  useLayoutEffect(() => entrar(raiz.current), [])
  const abierto = useRef(false)
  useEffect(() => {
    if (abierto.current || !workout) return
    abierto.current = true
    if (repetir) repetirSeries(repetir)
    if (dictar) dictado.dictar()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [!workout])

  const espera = useWaitFlag(!workout && !e.fallo)
  if (!workout) {
    return (
      <section className="ent">
        <header className="ent-cabecera sobre-tomate">
          <button type="button" className="ent-volver" aria-label="Volver" onClick={onExit}>
            <Atras />
          </button>
          <div className="ent-titulo">
            <h1>Entreno</h1>
            <p>{e.fallo ? 'No se ha podido cargar' : espera ? 'Cargando…' : '\u00a0'}</p>
          </div>
        </header>
      </section>
    )
  }

  const grupos = Object.fromEntries(mios.map((x) => [x.name, x.muscle_group ?? null]))
  const nSeries = workout.sets.length
  const tramos = e.borrado ? [] : (workout.blocks ?? [])
  const minutos = minutosDe({ ...workout, blocks: tramos })
  const resumen = [
    esHoy && (nSeries || tramos.length) ? 'Hoy' : fechaLarga(workout.date, nSeries > 0 || tramos.length > 0),
    nSeries ? `${nSeries} ${nSeries === 1 ? 'serie' : 'series'}` : '',
    minutos ? `${minutos} min` : '',
    e.sinEnviar ? 'sin enviar' : '',
  ].filter(Boolean)

  // Lo que ofrece debajo: lo que repites de otro día, entero, y si no lo que más
  // haces. Lo de hoy ya está arriba.
  const deHoy = new Set(lineas.map((l) => l.name))
  const plantilla = (getRepeatTemplate(workoutId) ?? []).map(de).filter((x) => x && !deHoy.has(x.name))
  const demas = usuales.lista.filter((x) => !deHoy.has(x.name) && !plantilla.includes(x))
  const ofrecidos = [
    ...plantilla,
    ...demas.slice(0, Math.max(0, (lineas.length || tramos.length ? OFRECIDOS : OFRECIDOS_VACIA) - plantilla.length)),
  ]

  // Lo de otro día, entero, menos lo que ya esté hoy. Lo deshecho no se pierde:
  // la plantilla lo deja ofrecido debajo.
  function repetirSeries(sets) {
    const estan = new Set(foto().sets.map((s) => s.exercise_name))
    const nuevas = lineasDe(sets.filter((s) => !estan.has(s.exercise_name))).flatMap((l) => igualQue({ ...l, last_sets: l.sets }))
    const n = new Set(nuevas.map((s) => s.exercise_name)).size
    if (n) hacer(`${n} ${n === 1 ? 'ejercicio apuntado' : 'ejercicios apuntados'}`, foto(), () => e.apuntarSeries(nuevas, false))
  }

  function meter(claras, resto = '') {
    const duracion = claras.find((l) => l.duration != null)?.duration
    const ejercicios = claras.filter((l) => l.duration == null)
    const nombres = [...new Set(ejercicios.map((l) => l.name))]
    const que = !nombres.length
      ? `Duración: ${duracion} min`
      : nombres.length === 1
        ? `${nombres[0]} apuntado`
        : `${nombres.length} ejercicios apuntados`
    tap()
    const nuevas = {}
    hacer(que, foto(), () => {
      if (duracion) e.corregirEntreno({ duration_seconds: duracion * 60 })
      for (const l of ejercicios) {
        const refs = e.apuntarSeries(seriesNuevas(l), false)
        if (l.otros.length) nuevas[l.name] = { escrito: l.escrito, otros: l.otros, refs }
      }
    })
    setDudas(nuevas)
    setAbierta(null)
    setTexto(resto)
    llevar.current = nombres[0] ?? null
  }

  function enviarTexto() {
    if (leido.lineas.length) meter(leido.lineas, leido.resto)
  }

  // Igual que la última vez, y abierto: si hoy cambió algo, está a un toque.
  function apuntarIgual(x) {
    tap()
    const antes = foto()
    hacer(`${x.name} apuntado`, antes, () => e.apuntarSeries(igualQue({ ...x, last_sets: ultima(x) }), false))
    fotoLinea.current = foto()
    setTexto('')
    setDudas({})
    setAbierta(x.name)
    llevar.current = x.name
  }

  function abrir(nombre) {
    // Abrir otra línea da por buena la dudosa que estabas mirando.
    if (abierta) setDudas(({ [abierta]: _, ...resto }) => resto)
    if (abierta === nombre) return setAbierta(null)
    fotoLinea.current = foto()
    if (aviso?.foto) setAviso(null)
    return setAbierta(nombre)
  }

  const enLinea = (nombre, que) => hacer(`${nombre} corregido`, fotoLinea.current, que)

  function esOtro(linea, nombre) {
    const duda = dudas[linea.name]
    const nuevo = nombre ?? nombreNuevo(duda.escrito)
    const suyas = duda ? linea.sets.filter((s) => duda.refs.includes(refSerie(s))) : linea.sets
    enLinea(nuevo, () => suyas.forEach((s) => e.corregir(s, { exercise_name: nuevo })))
    setDudas(({ [linea.name]: _, ...resto }) => resto)
    setAbierta(nuevo)
  }

  // De un ejercicio sin marcas se parte de 10 reps y 0 kg; el cero no se guarda.
  function abrirMarcador(nombre) {
    const hechas = lineas.find((l) => l.name === nombre)?.sets
    const base = hechas?.at(-1) ?? ultima(de(nombre))[0] ?? { reps: 10, weight: 0 }
    casilla.current?.blur()
    setTexto('')
    setAbierta(null)
    if (aviso) setAviso(null)
    vez.current += 1
    setMarcador({ vez: vez.current, nombre, empieza: { reps: base.reps, weight: base.weight ?? null } })
  }

  // El hueco de una fila en la pantalla, para que el marcador salga de ella y
  // vuelva a ella.
  function hueco(nombre) {
    const fila = filaDe(nombre)
    if (!fila) return 'inset(45% 16px 45% 16px round 16px)'
    const q = fila.getBoundingClientRect()
    const f = fondo.current.getBoundingClientRect()
    return `inset(${Math.max(0, q.top - f.top)}px 16px ${Math.max(0, f.bottom - q.bottom)}px 16px round 16px)`
  }

  function apuntarEnMarcador({ reps, weight }) {
    const { nombre } = marcador
    const n = (lineas.find((l) => l.name === nombre)?.sets.length ?? 0) + 1
    hacer(
      `Serie ${n} apuntada`,
      foto(),
      () => e.apuntarSeries([{ exercise_name: nombre, kind: 'strength', reps, weight: weight || null }], true),
      () => setDescanso(quitarDescanso()),
    )
    if (esHoy) setDescanso(empezarDescanso(workoutId, nombre))
  }

  // ── La hoja del ejercicio ──
  // Lo que está abierto sigue al ejercicio cuando cambia de nombre: el marcador
  // conserva lo puesto, y la línea sigue abierta.
  function llevarNombre(viejo, nuevo) {
    const suyo = (nombre) => (nombre === viejo ? nuevo : nombre)
    setMarcador((m) => m && { ...m, nombre: suyo(m.nombre) })
    setAbierta(suyo)
    setDudas((d) => Object.fromEntries(Object.entries(d).map(([k, v]) => [suyo(k), v])))
    setDescanso(leerDescanso())
  }
  oyente.current = {
    alCambiarNombre: llevarNombre,
    alChocar: (nombre, choque) => setEjercicio({ nombre, choque }),
  }

  const fichaDe = (nombre) => {
    const x = de(nombre)
    return { id: x?.id ?? null, name: nombre, kind: x?.kind ?? 'strength', muscle_group: x?.muscle_group ?? null, note: x?.note ?? null }
  }

  function cerrarEjercicio(campos, { id, nuevo, esOtro: elegido } = {}) {
    const { nombre } = ejercicio
    setEjercicio(null)
    if (!campos) return
    if (elegido) abrirMarcador(campos.name)
    // Sin series y sin más que el nombre, no hay nada que contarle al servidor.
    else if (nuevo && Object.keys(campos).join() === 'name') llevarNombre(nombre, campos.name)
    else e.editarEjercicio({ id, name: nombre }, campos)
  }

  // Se va de la pantalla, del todo o de este entreno: el marcador se recoge donde
  // estaba su fila, con lo que tenía puesto.
  async function recoger(nombre, irse) {
    const salida = hueco(nombre)
    const sets = lineas.find((l) => l.name === nombre)?.sets ?? []
    await irse(sets)
    setEjercicio(null)
    setAbierta(null)
    setDescanso(leerDescanso())
    setMarcador((m) => (m?.nombre === nombre ? { ...m, salida, sets } : m))
  }

  // Lo que falla lo dice la hoja que lo preguntó; si ya la cerraste, el aviso.
  const siSeFue = (hecho) =>
    hecho.catch((err) => {
      if (!hayHoja.current) setAviso({ texto: NO_GUARDADO })
      throw err
    })

  const alAviso = () => {
    if (aviso.foto || aviso.deshacer) {
      e.deshacer()
      if (aviso.foto) setAbierta(null)
    } else {
      setAviso(null)
      aviso.reintentar()
    }
  }

  const fila = (x) => {
    const antes = ultima(x)
    const cardio = x.kind === 'cardio'
    const marcar = () => {
      if (!cardio) return abrirMarcador(x.name)
      if (antes.length) return apuntarIgual(x)
      setTexto(`${x.name} `)
      return casilla.current?.focus()
    }
    return (
      <li key={x.name} className="ent-fila es-doble" data-fila={x.name}>
        <button type="button" className="ent-linea" onClick={marcar}>
          <span className="ent-nombre">{x.name}</span>
          {antes.length > 0 && (
            <span className="ent-detalle">
              <i>Última vez</i> {textoDe(antes)}
            </span>
          )}
        </button>
        {antes.length > 0 && (
          <button
            type="button"
            className="ent-igual"
            aria-label={`Apuntar ${x.name} igual que la última vez`}
            onClick={() => apuntarIgual(x)}
          >
            <Mas />
          </button>
        )}
      </li>
    )
  }

  const nota = (name) => de(name)?.note ?? null
  const oyendo = dictado.fase != null
  const sinRed = isKnownOffline()
  const chica = escribiendo || enfocada

  return (
    <section ref={raiz} className="ent">
      <div ref={fondo} className="ent-fondo">
        <header ref={cabecera} className={`ent-cabecera sobre-tomate${chica ? ' es-chica' : ''}`} data-chica={chica}>
          <button type="button" className="ent-volver" aria-label="Volver" onClick={e.salir}>
            <Atras />
          </button>
          <div className="ent-titulo">
            <h1>{tituloDe(workout, grupos, esHoy)}</h1>
            <p>
              {resumen.join(' · ')}
              {descanso && <Cuenta descanso={descanso} antes=" · descanso " />}
            </p>
          </div>
          <span className="ent-chevron">
            <Abajo />
          </span>
          <button
            type="button"
            className="ent-abrir-hoja"
            aria-label="Fecha y duración"
            aria-haspopup="dialog"
            onClick={() => {
              setAbierta(null)
              setHoja(true)
            }}
          />
        </header>

        <div ref={lista} className="ent-lista" hidden={escribiendo}>
          {tramos.length > 0 && (
            <ul className="ent-grupo es-hoy" aria-label="Lo que contaste al chat">
              {tramos.map((b) => (
                <li key={b.id} className="ent-fila ent-tramo" data-fila={`tramo-${b.id}`}>
                  <span className="ent-nombre">{nombreTramo(b)}</span>
                  <span className="ent-cifra">{textoTramo(b)}</span>
                  {b.note && <span className="ent-detalle">{b.note.split(/;\s*/).join('\n')}</span>}
                </li>
              ))}
            </ul>
          )}
          {lineas.length > 0 && (
            <ul className="ent-grupo es-hoy" aria-label="Lo de este entreno">
              {lineas.map((l) => {
                const x = de(l.name)
                const nueva = usuales.frescos && !x?.last_date
                const duda = dudas[l.name]
                const record = !duda && usuales.frescos && traeRecord(l.sets, x)
                return (
                  <EntrenoLinea
                    key={l.name}
                    linea={l}
                    abierta={abierta === l.name}
                    ultima={ultima(x)}
                    etiqueta={nueva ? 'Nuevo' : record ? 'Récord' : null}
                    duda={duda}
                    otros={usuales.lista
                      .filter((y) => y.kind === l.kind && y.name !== l.name && y.muscle_group === (x?.muscle_group ?? null))
                      .slice(0, 4)
                      .map((y) => y.name)}
                    nota={nota(l.name)}
                    onAbrir={() => abrir(l.name)}
                    onCambiar={(sets, campos) => enLinea(l.name, () => sets.forEach((s) => e.corregir(s, campos(s))))}
                    onQuitar={(s) => enLinea(l.name, () => e.quitar(s))}
                    onQuitarLinea={() => {
                      hacer(`${l.name} quitado`, foto(), () => l.sets.forEach(e.quitar))
                      setAbierta(null)
                    }}
                    onOtra={() => abrirMarcador(l.name)}
                    onEsOtro={(otro) => esOtro(l, otro)}
                    onEditar={() => setEjercicio({ nombre: l.name })}
                  />
                )
              })}
            </ul>
          )}
          {ofrecidos.length > 0 && (
            <>
              <h2 className="ent-rotulo">{lineas.length || tramos.length ? 'Otros que haces' : 'Lo que más haces'}</h2>
              <ul className="ent-grupo">{ofrecidos.map(fila)}</ul>
            </>
          )}
        </div>

        <div className="ent-pie">
          {escribiendo && (
            <Buscador
              texto={texto}
              leido={leido}
              mios={mios}
              lineas={lineas}
              fila={fila}
              onAbrir={abrirMarcador}
              onElegir={(escrito, nombre) => {
                setTexto((t) => t.replace(escrito, nombre))
                casilla.current?.focus()
              }}
            />
          )}
          {aviso && !marcador && !escribiendo && !oyendo && (
            <Aviso
              key={aviso.texto}
              texto={aviso.texto}
              boton={botonDe(aviso)}
              onBoton={alAviso}
            />
          )}
          <form
            className="ent-casilla"
            onSubmit={(ev) => {
              ev.preventDefault()
              enviarTexto()
            }}
          >
            {oyendo ? (
              <p className="ent-oyendo sobre-tomate" role="status">
                {dictado.fase === 'oyendo' ? `Escuchando… ${reloj(Math.floor(dictado.ms / 1000))}` : 'Entendiendo…'}
              </p>
            ) : (
              <input
                ref={casilla}
                value={texto}
                autoComplete="off"
                enterKeyHint="send"
                placeholder="Escribe o dicta"
                aria-label="Escribe o dicta tu entreno"
                onChange={(ev) => setTexto(ev.target.value)}
                onFocus={() => setEnfocada(true)}
                onBlur={() => setEnfocada(false)}
              />
            )}
            {escribiendo && !oyendo ? (
              <button type="submit" className="ent-boton" aria-label="Apuntar" disabled={!leido.lineas.length}>
                <Enviar />
              </button>
            ) : (
              <button
                type="button"
                className={`ent-boton${dictado.fase === 'oyendo' ? ' es-oyendo' : ''}`}
                aria-label={
                  dictado.fase === 'oyendo'
                    ? 'Terminar y apuntar'
                    : sinRed
                      ? 'Dictar necesita conexión'
                      : 'Dictar entreno'
                }
                disabled={dictado.fase === 'entendiendo' || (!oyendo && (sinRed || !canRecord()))}
                onClick={() => {
                  if (oyendo) return dictado.terminar()
                  setAviso(null)
                  setAbierta(null)
                  return dictado.dictar()
                }}
              >
                {oyendo ? <Parar /> : <Micro />}
              </button>
            )}
          </form>
        </div>
      </div>

      {marcador && (
        <Marcador
          key={marcador.vez}
          nombre={marcador.nombre}
          empieza={marcador.empieza}
          nota={nota(marcador.nombre)}
          sets={marcador.sets ?? lineas.find((l) => l.name === marcador.nombre)?.sets ?? []}
          ultima={ultima(de(marcador.nombre))}
          descanso={descanso}
          aviso={marcador.salida ? null : aviso}
          tapado={ejercicio != null}
          salida={marcador.salida}
          onEditar={() => setEjercicio({ nombre: marcador.nombre })}
          onApuntar={apuntarEnMarcador}
          onCorregir={(s, campos, n) => {
            // Los toques seguidos sobre la misma serie se deshacen juntos.
            const que = `Serie ${n} corregida`
            hacer(que, aviso?.texto === que ? aviso.foto : foto(), () => e.corregir(s, campos))
          }}
          onQuitar={(s, n) => hacer(`Serie ${n} quitada`, foto(), () => e.quitar(s))}
          onAviso={alAviso}
          onAjustar={(d) => {
            const queda = ajustarDescanso(d)
            if (!queda) doble()
            setDescanso(queda)
          }}
          onSaltar={() => setDescanso(quitarDescanso())}
          hueco={() => hueco(marcador.nombre)}
          onCerrar={() => {
            setMarcador(null)
            if (!marcador.salida) setAviso(null)
          }}
        />
      )}

      {ejercicio && (
        <HojaEjercicio
          key={`${ejercicio.nombre} ${ejercicio.choque?.id ?? ''}`}
          ficha={fichaDe(ejercicio.nombre)}
          mios={mios}
          pedirFichas={e.pedirFichas}
          conHoy={deHoy.has(ejercicio.nombre)}
          sinRed={sinRed}
          choque={ejercicio.choque}
          onCerrar={cerrarEjercicio}
          onJuntar={(sale, queda) => siSeFue(e.juntarEjercicios(sale, queda))}
          onBorrar={(ficha) => siSeFue(recoger(ejercicio.nombre, () => e.borrarEjercicio(ficha)))}
          onQuitar={() => {
            const { nombre } = ejercicio
            recoger(nombre, (sets) => hacer(`${nombre} quitado`, foto(), () => sets.forEach(e.quitar)))
          }}
        />
      )}

      {hoja && (
        <HojaEntreno
          workout={workout}
          hoy={foodDayIso()}
          onCerrar={(campos) => {
            setHoja(false)
            if (Object.keys(campos).length) hacer('Entreno cambiado', foto(), () => e.corregirEntreno(campos))
          }}
          onRepetir={
            onRepetir && !esHoy && nSeries > 0
              ? async () => {
                  setHoja(false)
                  try {
                    await onRepetir(workout)
                  } catch {
                    setAviso({ texto: sinRed ? 'Sin conexión no se puede empezar un entreno' : 'No se ha podido abrir. Inténtalo otra vez' })
                  }
                }
              : null
          }
          onBorrar={() => {
            setHoja(false)
            setDescanso(null)
            e.borrarEntreno()
          }}
        />
      )}
    </section>
  )
}

// Lo que sale encima de la casilla al escribir: lo que se ha entendido, y los
// ejercicios que encajan con lo que aún no.
function Buscador({ texto, leido, mios, lineas, fila, onAbrir, onElegir }) {
  const caja = useRef(null)
  useEffect(() => {
    caja.current.scrollTop = 0
  }, [texto])

  const q = leido.resto.split(/\n|;|,(?!\d)/).at(-1).trim()
  const encajan = q ? buscarEjercicios(q, mios) : []
  const conCifras = /\d/.test(q)
  const exacto = encajan.some((x) => fold(x.name) === fold(q))
  const deHoy = new Map(lineas.map((l) => [l.name, l]))
  // Por el nombre: «remo 3x» todavía no encaja con nada, «remo» sí.
  const sinCifras = conCifras ? buscarEjercicios(q.replace(/\d.*$/, ''), mios) : []

  const filas = (encajan.length ? encajan : sinCifras).map((x) => {
    const hoy = deHoy.get(x.name)
    if (!hoy) return fila(x)
    if (hoy.kind === 'cardio') return null
    return (
      <li key={x.name} className="ent-fila">
        <button type="button" className="ent-linea" onClick={() => onAbrir(x.name)}>
          <span className="ent-nombre">{x.name}</span>
          <span className="ent-detalle">
            <i>Hoy</i> {textoDe(hoy.sets)}
          </span>
        </button>
      </li>
    )
  })
  const crear = q.length > 2 && !conCifras && !exacto
  const nada = !leido.lineas.length && !filas.some(Boolean) && !conCifras && !crear
  return (
    <div ref={caja} className="ent-buscador" hidden={nada}>
      {leido.lineas.slice(-2).map((l, i) => (
        <div key={i} className="ent-leido">
          <p>
            <b>{l.duration != null ? 'Duración' : l.name}</b>{' '}
            {l.duration != null ? `${l.duration} min` : textoDe(seriesNuevas(l))}
            {l.nuevo && ' · nuevo'}
          </p>
          {l.otros?.length > 0 && (
            <div className="ent-opciones">
              {l.otros.map((o) => (
                <button key={o} type="button" onClick={() => onElegir(l.escrito, o)}>
                  {o}
                </button>
              ))}
            </div>
          )}
        </div>
      ))}
      <ul>{filas}</ul>
      {conCifras && (
        <p className="ent-pista">
          <b>«{q}»</b> Escribe series, reps y peso: 3x12 80
        </p>
      )}
      {crear && (
        <button type="button" className="ent-crear" onClick={() => onAbrir(nombreNuevo(q))}>
          Crear «{nombreNuevo(q)}»
        </button>
      )}
    </div>
  )
}
