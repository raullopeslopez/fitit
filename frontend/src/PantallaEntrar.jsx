import { useEffect, useLayoutEffect, useRef, useState } from 'react'

import LogoEntrada from './LogoEntrada.jsx'

// Lo que comparten entrar y crear cuenta: la pantalla con su logo, el formulario
// y qué se dice cuando el servidor no contesta que sí.

// A partir de aquí ya no es «un momento»: el servidor estaba dormido y puede
// tardar cerca de un minuto en despertar.
const TARDA_MS = 4000

// Un error sin `status` es que la petición no llegó. `rechazo` es lo que se dice
// cuando el servidor contestó y dijo que no.
export function avisoDe(error, rechazo) {
  const status = error?.status
  if (status == null) return 'Sin conexión. Inténtalo otra vez'
  if (status >= 500 || status === 408 || status === 429) return 'Fitit no responde. Inténtalo otra vez'
  return rechazo
}

export default function PantallaEntrar({ arriba = false, esperando = false, saliendo = false, onVolver, children }) {
  return (
    <main className={`entrar${arriba ? ' is-arriba' : ''}`} {...(saliendo ? { inert: '', 'aria-hidden': 'true' } : {})}>
      {arriba && (
        <div className="entrar-volver">
          {onVolver && !esperando && (
            <button type="button" aria-label="Volver" onClick={onVolver}>
              <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M15 5l-7 7 7 7" />
              </svg>
            </button>
          )}
        </div>
      )}
      <LogoEntrada arriba={arriba} rodando={esperando} />
      {children}
    </main>
  )
}

export function Aviso({ children }) {
  return (
    <p role="alert" className="entrar-aviso">
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
        <circle cx="12" cy="12" r="9" />
        <path d="M12 7.5v5.5M12 16.5v.01" />
      </svg>
      {children}
    </p>
  )
}

// El botón mientras contesta. `data-entrar`: de aquí crece la app al entrar.
export function BotonEsperando({ children = 'Entrando…' }) {
  return (
    <button type="button" className="primary entrar-boton is-esperando" data-entrar="" disabled>
      {children}
    </button>
  )
}

export function Tarda({ esperando }) {
  const [tarda, setTarda] = useState(false)
  useEffect(() => {
    if (!esperando) return undefined
    const cuando = setTimeout(() => setTarda(true), TARDA_MS)
    return () => {
      clearTimeout(cuando)
      setTarda(false)
    }
  }, [esperando])
  return tarda ? (
    <p role="status" className="entrar-tarda">
      Puede tardar un minuto.
    </p>
  ) : null
}

export function FormularioCuenta({ boton, botonEsperando, nueva = false, esperando, aviso, onCambia, onEnviar }) {
  const [usuario, setUsuario] = useState('')
  const [clave, setClave] = useState('')
  const [seVe, setSeVe] = useState(false)
  const campoUsuario = useRef(null)
  const campoClave = useRef(null)

  // Con el teclado ya abierto: el toque que cuesta llegar aquí se ahorra en no
  // tener que tocar el campo.
  useLayoutEffect(() => campoUsuario.current.focus({ preventScroll: true }), [])

  // Tras un «no», el cursor está donde toca corregir, con lo escrito elegido.
  useEffect(() => {
    if (!aviso) return
    campoClave.current.focus({ preventScroll: true })
    campoClave.current.select()
  }, [aviso])

  function envia(evento) {
    evento.preventDefault()
    if (!usuario.trim()) campoUsuario.current.focus()
    else if (!clave) campoClave.current.focus()
    else onEnviar(usuario, clave)
  }
  const cambia = (guarda) => (evento) => {
    guarda(evento.target.value)
    onCambia()
  }

  return (
    <form className="entrar-form" onSubmit={envia} noValidate>
      <div className="entrar-campos">
        <div className="entrar-campo">
          <label htmlFor="username">Usuario</label>
          <input
            ref={campoUsuario}
            id="username"
            name="username"
            autoComplete="username"
            autoCapitalize="none"
            autoCorrect="off"
            spellCheck="false"
            enterKeyHint="next"
            value={usuario}
            onChange={cambia(setUsuario)}
            readOnly={esperando}
          />
        </div>
        <div className="entrar-campo">
          <label htmlFor="password">Contraseña</label>
          <input
            ref={campoClave}
            id="password"
            name="password"
            type={seVe ? 'text' : 'password'}
            autoComplete={nueva ? 'new-password' : 'current-password'}
            autoCapitalize="none"
            autoCorrect="off"
            spellCheck="false"
            enterKeyHint="go"
            value={clave}
            onChange={cambia(setClave)}
            readOnly={esperando}
          />
          <button type="button" className="entrar-ver" aria-label={seVe ? 'Ocultar la contraseña' : 'Ver la contraseña'} onClick={() => setSeVe(!seVe)}>
            {seVe ? 'Ocultar' : 'Ver'}
          </button>
        </div>
      </div>
      {aviso && <Aviso>{aviso}</Aviso>}
      {esperando ? (
        <BotonEsperando>{botonEsperando}</BotonEsperando>
      ) : (
        <button type="submit" className="primary entrar-boton">
          {boton}
        </button>
      )}
      <Tarda esperando={esperando} />
    </form>
  )
}
