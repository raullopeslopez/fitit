import { useState } from 'react'

import { googleLogin, login } from './api.js'
import GoogleSignIn, { hayGoogle } from './GoogleSignIn.jsx'
import PantallaEntrar, { Aviso, avisoDe, BotonEsperando, FormularioCuenta, Tarda } from './PantallaEntrar.jsx'

const GOOGLE_NO = 'No se pudo entrar con Google. Inténtalo otra vez'

// La pantalla de entrar (DESIGN.md → Marca → Entrar). Google delante, que es un
// toque; usuario y contraseña, detrás de otro. `caducada`: no has salido tú, te
// ha echado la sesión. `saliendo`: ya has entrado y la app crece por encima.
export default function Login({ onAuthenticated, onSwitchToRegister, caducada = false, saliendo = false }) {
  const google = hayGoogle()
  const [conClave, setConClave] = useState(!google)
  const [esperando, setEsperando] = useState(false)
  const [aviso, setAviso] = useState(null)
  const [sinAcceso, setSinAcceso] = useState(false)

  function limpia() {
    setAviso(null)
    setSinAcceso(false)
  }

  // Si entra, la espera no se apaga: los puntos siguen botando hasta que los tapa la app.
  async function pide(entrar, siDiceQueNo) {
    limpia()
    setEsperando(true)
    try {
      onAuthenticated(await entrar())
    } catch (error) {
      setEsperando(false)
      siDiceQueNo(error)
    }
  }

  async function conGoogle(credencial) {
    // `null` es el selector nativo diciendo que no pudo: mismo aviso.
    if (!credencial) return setAviso(GOOGLE_NO)
    return pide(
      () => googleLogin(credencial),
      (error) => {
        // 403: el servidor no abre cuentas nuevas a este email (producción,
        // ALLOWED_EMAILS). Reintentar no lo arregla; otra cuenta, sí.
        if (error?.status === 403) setSinAcceso(true)
        else setAviso(avisoDe(error, GOOGLE_NO))
      },
    )
  }

  function va(aClave) {
    limpia()
    setConClave(aClave)
  }

  const sesionCaducada = caducada && !aviso && !sinAcceso && (
    <div className="entrar-dice">
      <h2>Sesión caducada</h2>
      <p>Tus series siguen guardadas.</p>
    </div>
  )

  if (conClave) {
    return (
      <PantallaEntrar arriba esperando={esperando} saliendo={saliendo} onVolver={google ? () => va(false) : undefined}>
        {!google && sesionCaducada}
        <FormularioCuenta
          boton="Entrar"
          esperando={esperando}
          aviso={aviso}
          onCambia={limpia}
          onEnviar={(usuario, clave) =>
            pide(
              () => login(usuario, clave),
              (error) => setAviso(avisoDe(error, 'Usuario o contraseña incorrectos')),
            )
          }
        />
        {/* En producción el registro está cerrado (backend/app/routers/auth.py):
            el enlace llevaría a un formulario que acaba en un rechazo. */}
        {!import.meta.env.PROD && !esperando && (
          <button type="button" className="entrar-otra" onClick={onSwitchToRegister}>
            Crear cuenta
          </button>
        )}
      </PantallaEntrar>
    )
  }

  return (
    <PantallaEntrar esperando={esperando} saliendo={saliendo}>
      <div className="entrar-pie">
        {sesionCaducada}
        {sinAcceso && (
          <div role="alert" className="entrar-dice">
            <h2>Cuenta sin acceso</h2>
          </div>
        )}
        {aviso && <Aviso>{aviso}</Aviso>}
        <Tarda esperando={esperando} />
        {/* Oculto y no fuera mientras espera: quitarlo y volver a ponerlo le
            haría a Google sacar otra vez su tarjeta. */}
        <div hidden={esperando}>
          <GoogleSignIn texto={sinAcceso ? 'Usar otra cuenta de Google' : 'Continuar con Google'} onCredential={conGoogle} />
        </div>
        {esperando && <BotonEsperando />}
        <button type="button" className={`entrar-otra${esperando ? ' is-oculto' : ''}`} onClick={() => va(true)}>
          Entrar con contraseña
        </button>
      </div>
    </PantallaEntrar>
  )
}
