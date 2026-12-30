import { useEffect, useState } from 'react'

import { quedan } from './descanso.js'

export const reloj = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`

// El tiempo que queda de descanso. Late solo, para que la pantalla de detrás no
// se vuelva a pintar cuatro veces por segundo.
export default function Cuenta({ descanso, antes = '', ...rest }) {
  const [, latir] = useState(0)
  useEffect(() => {
    const id = setInterval(() => latir((n) => n + 1), 250)
    return () => clearInterval(id)
  }, [])
  return (
    <span {...rest}>
      {antes}
      {reloj(quedan(descanso))}
    </span>
  )
}
