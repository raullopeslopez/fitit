import { useState } from 'react'

import { register } from './api.js'
import PantallaEntrar, { avisoDe, FormularioCuenta } from './PantallaEntrar.jsx'

// Crear cuenta con usuario y contraseña. Sólo existe fuera de producción (Login
// no enseña el enlace allí). Google no hace falta aquí: su primer toque ya abre
// la cuenta, y está en la pantalla de antes.
export default function Register({ onAuthenticated, onSwitchToLogin, saliendo = false }) {
  const [esperando, setEsperando] = useState(false)
  const [aviso, setAviso] = useState(null)

  async function crea(usuario, clave) {
    setAviso(null)
    setEsperando(true)
    try {
      onAuthenticated(await register(usuario, clave))
    } catch (error) {
      setEsperando(false)
      setAviso(
        error?.status === 409
          ? 'Ese usuario ya existe'
          : avisoDe(error, 'No se pudo crear la cuenta. La contraseña debe tener al menos 8 caracteres, sin pasarse de larga'),
      )
    }
  }

  return (
    <PantallaEntrar arriba esperando={esperando} saliendo={saliendo}>
      <FormularioCuenta
        nueva
        boton="Crear cuenta"
        botonEsperando="Creando cuenta…"
        esperando={esperando}
        aviso={aviso}
        onCambia={() => setAviso(null)}
        onEnviar={crea}
      />
      {!esperando && (
        <button type="button" className="entrar-otra" onClick={onSwitchToLogin}>
          Ya tengo cuenta
        </button>
      )}
    </PantallaEntrar>
  )
}
