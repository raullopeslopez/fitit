import { useEffect, useLayoutEffect, useRef, useState } from 'react'

import ColdStart from './ColdStart.jsx'
import EntradaCapa from './EntradaCapa.jsx'
import Perfil from './Perfil.jsx'
import PreguntaTiendas, { usePreguntaTiendas } from './PreguntaTiendas.jsx'
import Login from './Login.jsx'
import Register from './Register.jsx'
import Entrenando from './Entrenando.jsx'
import { clearToken, getToken, setToken, setUnauthorizedHandler, setUpdateRequiredHandler } from './auth.js'
import { CLIENT_VERSION } from './platform/http.js'
import { olvidarConocidos } from './cambios.js'
import { useColdStart } from './coldstart.js'
import { quitarDescanso } from './descanso.js'
import { entrenoDe, entrenoDeHoy } from './entrenoDeHoy.js'
import { olvidarComida } from './comidaGuardada.js'
import { olvidarEntrenos } from './entrenosGuardados.js'
import { olvidarResumen } from './resumenGuardado.js'
import { olvidarTu } from './tuGuardado.js'
import { startNativeQueue, stopNativeQueue } from './offline.js'
import { session } from './platform/session.js'
import { renuevaSesion } from './sesion.js'
import { getOpenWorkout, olvidarDisenoViejo, setOpenWorkout, setRepeatTemplate } from './prefs.js'
import {
  BarraNueva,
  PESTANAS,
  RepComida,
  RepCuerpo,
  RepEjercicio,
  RepEntreno,
  RepMusculos,
  RepResumen,
  RepSemana,
  pestanaDe,
} from './Rediseno.jsx'
import { onResume } from './platform/lifecycle.js'
import { syncSteps } from './steps.js'
import { syncFood } from './widgetSummary.js'

// Donde vive la versión nueva del APK.
const UPDATE_URL = 'https://github.com/raullopeslopez/fitit/releases/latest'

// Las pestañas del diseño de antes y dónde viven ahora. Ninguna se guarda ya,
// pero una orden o un enlace con el nombre viejo no puede acabar en el vacío.
const VISTA_DE_ANTES = {
  food: 'comida',
  plan: 'semana',
  days: 'entreno',
  progress: 'entreno',
  profile: 'tu',
}

export default function App() {
  const [updateRequired, setUpdateRequired] = useState(false)
  const [token, setTokenState] = useState(getToken())
  // Resume where you were: mid-workout, the app reopens inside the workout.
  const [openWorkoutId, setOpenWorkoutId] = useState(getOpenWorkout)
  // The workout Días already had, handed over so Entreno draws immediately.
  // Deliberately not persisted — a resume goes through the fetch, because a
  // seed from a previous launch would be an unknown number of sets out of date.
  const [openWorkoutSeed, setOpenWorkoutSeed] = useState(null)
  // Cómo se abre: escuchando (`dictar`) o con las series de otro día (`repetir`).
  const [aperturaEntreno, setAperturaEntreno] = useState({})
  // Se abre en Comida: abrir en Resumen pondría un toque más delante de «lo
  // de siempre».
  const [view, setViewState] = useState('comida')
  const [showRegister, setShowRegister] = useState(false)
  // Con qué semana se abre Plan. El aviso de la revisión la abre en la que
  // viene; entrar por la pestaña, en la que estás viviendo.
  // El músculo o el ejercicio que abre un detalle de Entreno (E4.4).
  const [detalle, setDetalle] = useState(null)
  // Is the backend awake? Only asked once per launch, and only ever seen on the
  // launch that has to wake it.
  const boot = useColdStart({ enabled: Boolean(token) })
  // La pantalla de arranque sólo es de quien abre con la sesión puesta: después
  // de entrar no hay nada que arrancar.
  const [arrancando, setArrancando] = useState(() => Boolean(token))
  // La pantalla de entrar no la has abierto tú: el servidor ha dado la sesión
  // por caducada.
  const [caducada, setCaducada] = useState(false)
  // Entrando: `desde` es el botón del que crece la app y `tapada`, que ya cubre
  // la pantalla de entrar.
  const [entrada, setEntrada] = useState(null)

  function openWorkout(id, seed = null, apertura = {}) {
    setOpenWorkoutId(id)
    setOpenWorkoutSeed(seed)
    setAperturaEntreno(apertura)
  }

  // Entreno es un modo y se nota (lienzo «Movimiento → entrar en Entreno»): al
  // entrar, la barra de abajo se hunde; al salir con «‹», la pantalla se encoge
  // hacia su franja de Hoy (320 ms, acelera) y la barra vuelve a subir. Sin
  // motor de animaciones (jsdom) o con «reducir movimiento», todo es inmediato.
  const navRef = useRef(null)
  const [saliendoEntreno, setSaliendoEntreno] = useState(false)
  const [navSube, setNavSube] = useState(false)
  const animable = () =>
    typeof Element.prototype.animate === 'function' &&
    !(typeof window.matchMedia === 'function' && window.matchMedia('(prefers-reduced-motion: reduce)').matches)

  function salirDelEntreno() {
    if (!animable()) return openWorkout(null)
    // A su lista se vuelve por el camino de entrada, al revés (pasoEntreno.js).
    if (view === 'entreno') {
      openWorkout(null)
      setNavSube(true)
      setTimeout(() => setNavSube(false), 320)
      return undefined
    }
    if (saliendoEntreno) return undefined
    setSaliendoEntreno(true)
    setTimeout(() => {
      setSaliendoEntreno(false)
      openWorkout(null)
      setNavSube(true)
      setTimeout(() => setNavSube(false), 320)
    }, 320)
  }

  // Al cambiar de pestaña no hay entrada lateral: en iOS las pestañas no se
  // deslizan (rediseño §2b). Un nombre de vista del diseño de antes (Hoy,
  // Semana, Historial, Progreso, Perfil) abre su equivalente.
  function setView(target) {
    setViewState(VISTA_DE_ANTES[target] ?? target)
  }

  const habiaEntreno = useRef(openWorkoutId)
  useLayoutEffect(() => {
    const antes = habiaEntreno.current
    habiaEntreno.current = openWorkoutId
    const nav = navRef.current
    if (antes || !openWorkoutId || !nav || !animable()) return
    // La barra ya está oculta (`.is-workout`): se hunde una copia muda.
    const copia = nav.cloneNode(true)
    copia.setAttribute('aria-hidden', 'true')
    copia.inert = true
    copia.style.pointerEvents = 'none'
    document.body.appendChild(copia)
    const quitar = () => copia.remove()
    copia
      .animate([{ transform: 'none' }, { transform: 'translateY(calc(100% + 40px))' }], {
        duration: 320,
        easing: 'cubic-bezier(0.3, 0, 1, 1)',
        fill: 'forwards',
      })
      .finished.then(quitar, quitar)
    setTimeout(quitar, 380)
  }, [openWorkoutId])

  useEffect(() => {
    // A 401 from any API call drops us back to the login screen.
    setUnauthorizedHandler(() => {
      setCaducada(true)
      setEntrada(null)
      setTokenState(null)
    })
    setUpdateRequiredHandler(() => setUpdateRequired(true))
    return () => {
      setUnauthorizedHandler(null)
      setUpdateRequiredHandler(null)
    }
  }, [])

  // Cada día que abres la app, la sesión vuelve a durar siete días (sesion.js).
  // Con el servidor ya despierto: preguntar antes es una petición perdida.
  const servidorDespierto = boot.phase === 'ready'
  useEffect(() => {
    if (!token || !servidorDespierto) return undefined
    const renueva = () => renuevaSesion().then((nuevo) => nuevo && setTokenState(nuevo))
    renueva()
    return onResume(renueva)
  }, [token, servidorDespierto])

  // Los pasos del teléfono y la comida de hoy para el widget, al entrar y cada
  // vez que la app vuelve a primer plano. Fuera del APK no hacen nada.
  useEffect(() => {
    if (!token) return undefined
    syncSteps()
    syncFood()
    return onResume(() => {
      syncSteps()
      syncFood()
    })
  }, [token])

  // En el APK la cola de series la envía el nativo, también con la app cerrada,
  // y para eso necesita el token: al entrar, y en cada arranque con la sesión
  // ya iniciada (un token renovado, o el APK recién actualizado). Le entrega
  // también la cola que la página tuviera. En la web no hace nada.
  useEffect(() => {
    if (token) startNativeQueue(token)
  }, [token])

  // Abierta desde un widget (docs/widgets-entreno.md): «empieza el de
  // hoy» con la regla de siempre, la de «Empezar» en Entreno (entrenoDeHoy.js). Sólo con sesión: sin ella la orden
  // espera en el nativo a que entres. En la web no llega nunca.
  useEffect(() => {
    if (!token) return undefined
    return session.onLaunch(({ action } = {}) => {
      if (action === 'start') {
        // Al salir del entreno se vuelve a Entreno, como si se hubiera entrado
        // por «Empezar». Si no se puede abrir, te quedas allí con su botón.
        openWorkout(null)
        setView('entreno')
        train().catch(() => {})
      } else if (action === 'food') {
        // La pantalla Comida del widget. Si había un entreno abierto se
        // cierra, o taparía la vista.
        openWorkout(null)
        setView('comida')
      }
    })
  }, [token])

  // El ajuste «Diseño nuevo» ya no existe: lo que quedara guardado en el
  // dispositivo se borra y no cambia nada.
  useEffect(() => {
    olvidarDisenoViejo()
  }, [])

  // Runs on mount too, which is the point: every relaunch restamps the open
  // workout, so a long session doesn't age out from under you.
  useEffect(() => {
    setOpenWorkout(openWorkoutId)
  }, [openWorkoutId])

  // «¿Dónde sueles comprar?» (#566), una vez y sobre Comida, que es donde se abre.
  const [preguntaTiendas, cerrarPregunta] = usePreguntaTiendas(
    Boolean(token) && servidorDespierto,
    view === 'comida' && !openWorkoutId,
  )

  function handleAuthenticated(newToken) {
    const boton = animable() && document.querySelector('[data-entrar]')?.getBoundingClientRect()
    if (boton?.width) setEntrada({ desde: boton, tapada: false })
    else salDeEntrar()
    setArrancando(false)
    setToken(newToken)
    setTokenState(newToken)
  }

  // La pantalla de entrar ya no se ve: la próxima vez abre como nueva.
  function salDeEntrar() {
    setCaducada(false)
    setShowRegister(false)
  }

  function handleLogout() {
    clearToken()
    stopNativeQueue()
    quitarDescanso()
    olvidarConocidos()
    olvidarEntrenos()
    olvidarComida()
    olvidarResumen()
    olvidarTu()
    setTokenState(null)
    openWorkout(null)
    setView('comida')
  }

  // «Apuntar entreno» en Entreno, y «Empezar entreno» del widget: la única
  // puerta al entreno de hoy, y al de otro día (`fecha`). La pestaña sigue siendo la de antes, así que al
  // salir del entreno vuelves a ella. Si falla, lo dice quien llamó.
  async function train(fecha, apertura) {
    const workout = await (fecha ? entrenoDe(fecha) : entrenoDeHoy())
    openWorkout(workout.id, workout, apertura)
  }

  // «Repetir hoy»: lo de otro día, apuntado en el de hoy. Sus ejercicios quedan
  // también de plantilla, por si se deshace.
  async function repetir({ sets }) {
    const workout = await entrenoDeHoy()
    setRepeatTemplate(workout.id, [...new Set(sets.map((s) => s.exercise_name))])
    openWorkout(workout.id, workout, { repetir: sets })
  }

  function go(target, que = null) {
    openWorkout(null)
    setDetalle(que)
    setView(target)
  }

  // La única pantalla entera en naranja además del arranque. Una versión que
  // el servidor ya no acepta no puede hacer nada útil, así que no se finge.
  if (updateRequired) {
    return (
      <div className="container update-required" role="alert">
        <p className="update-required-sello">Versión {CLIENT_VERSION}</p>
        <h1 className="update-required-titulo">Esta versión ya no habla con el servidor</h1>
        <p className="update-required-texto">Tus datos están a salvo. Instala la nueva y sigue donde lo dejaste.</p>
        <a className="update-required-boton" href={UPDATE_URL} target="_blank" rel="noreferrer">
          Actualizar
        </a>
      </div>
    )
  }

  // Sin sesión, la pantalla de entrar; y un instante más con ella, mientras la app
  // crece desde el botón. Va siempre en el mismo sitio del árbol para que ese
  // instante sea la misma pantalla y no una nueva.
  const puerta = (!token || (entrada && !entrada.tapada)) &&
    (showRegister ? (
      <Register onAuthenticated={handleAuthenticated} onSwitchToLogin={() => setShowRegister(false)} saliendo={Boolean(token)} />
    ) : (
      <Login
        onAuthenticated={handleAuthenticated}
        onSwitchToRegister={() => setShowRegister(true)}
        caducada={caducada}
        saliendo={Boolean(token)}
      />
    ))

  // The launch gate. The app isn't mounted until there is something behind it:
  // `ready` has a backend, `local` works without one. The start screen covers it
  // from the first frame and stays on top while it opens (ColdStart.jsx).
  const dentro = token && (boot.phase === 'ready' || boot.phase === 'local')
  const v = PESTANAS.includes(pestanaDe(view)) ? view : 'comida'
  const app = dentro && (
    // Con un entreno abierto, Entreno ocupa la pantalla: sin barra.
    <div
      className={`container${openWorkoutId ? ' is-workout' : ''}${saliendoEntreno ? ' is-saliendo-entreno' : ''}`}
      // React 18: el atributo, con cadena vacía.
      inert={preguntaTiendas ? '' : undefined}
    >
      <main className="app-main">
        {openWorkoutId ? (
          <Entrenando
            key={openWorkoutId}
            workoutId={openWorkoutId}
            initialWorkout={openWorkoutSeed}
            onExit={salirDelEntreno}
            onRepetir={repetir}
            {...aperturaEntreno}
          />
        ) : v === 'resumen' ? (
          <RepResumen onIr={go} />
        ) : v === 'cuerpo' ? (
          <RepCuerpo onVolver={() => go('resumen')} />
        ) : v === 'entreno' ? (
          <RepEntreno onAbrir={openWorkout} onApuntar={train} onRepetir={repetir} onIr={go} />
        ) : v === 'musculos' ? (
          <RepMusculos grupo={detalle} onVolver={() => go('entreno')} />
        ) : v === 'ejercicio' ? (
          <RepEjercicio nombre={detalle} onVolver={() => go('entreno')} />
        ) : v === 'semana' ? (
          <RepSemana onVolver={() => go('comida')} />
        ) : v === 'tu' ? (
          <Perfil onLogout={handleLogout} />
        ) : (
          <RepComida onSemana={() => go('semana')} />
        )}
      </main>
      <BarraNueva navRef={navRef} vista={v} enEntreno={Boolean(openWorkoutId)} sube={navSube} onIr={go} />
    </div>
  )
  return (
    <>
      {app}
      {dentro && preguntaTiendas && <PreguntaTiendas onFin={cerrarPregunta} />}
      {puerta}
      {entrada && (
        <EntradaCapa
          desde={entrada.desde}
          onTapada={() => {
            setEntrada((e) => e && { ...e, tapada: true })
            salDeEntrar()
          }}
          onFin={() => setEntrada(null)}
        />
      )}
      {token && arrancando && (
        <ColdStart
          key="arranque"
          phase={boot.phase}
          attempt={boot.attempt}
          onRetry={boot.retry}
          onLocal={boot.goLocal}
          onFin={() => setArrancando(false)}
        />
      )}
    </>
  )
}
