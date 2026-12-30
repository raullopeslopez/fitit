import { useEffect, useRef } from 'react'

import { showGoogleSignIn } from './platform/googleIdentity.js'

// Si este build puede hablar con Google. Sin `VITE_GOOGLE_CLIENT_ID` —un
// servidor de desarrollo, una preview, un despliegue que la olvidó— no puede, y
// es mejor no enseñar el botón que enseñar uno que falla al tocarlo.
export const hayGoogle = () => Boolean(import.meta.env.VITE_GOOGLE_CLIENT_ID)

/**
 * El sitio del botón «Continuar con Google», más la tarjeta One Tap que Google
 * enseña por su cuenta a quien ya tiene la sesión abierta en el dispositivo.
 * `onCredential` recibe el ID token, o `null` si el selector no pudo.
 */
export default function GoogleSignIn({ texto, onCredential }) {
  const clientId = import.meta.env.VITE_GOOGLE_CLIENT_ID
  const slot = useRef(null)
  // Google se queda con la función que le dan al empezar; la pantalla cambia.
  const avisa = useRef(onCredential)
  avisa.current = onCredential

  useEffect(() => {
    if (!clientId) return undefined
    let live = true
    const hide = showGoogleSignIn({
      clientId,
      texto,
      slot: () => slot.current,
      isLive: () => live,
      onCredential: (credential) => avisa.current(credential),
    })
    return () => {
      live = false
      hide()
    }
  }, [clientId, texto])

  return clientId ? <div ref={slot} className="entrar-google" /> : null
}
