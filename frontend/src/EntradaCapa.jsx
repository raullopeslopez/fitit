import { useLayoutEffect, useRef } from 'react'

const CRECE_MS = 340
const SUBE_MS = 400

const recorte = (arriba, lado, abajo, radio) => `inset(${arriba}px ${lado}px ${abajo}px ${lado}px round ${radio})`

/**
 * Entrar: el botón que has tocado crece hasta llenar la pantalla y se recoge en
 * la cabecera de Comida, que es del mismo cobalto. La app ya está montada debajo
 * desde el principio, así que nada espera a la animación. `desde` es el
 * rectángulo del botón; `onTapada`, que ya no se ve la pantalla de entrar.
 */
export default function EntradaCapa({ desde, onTapada, onFin }) {
  const capa = useRef(null)
  const avisa = useRef({})
  avisa.current = { onTapada, onFin }

  useLayoutEffect(() => {
    const el = capa.current
    let vivo = true
    const { innerWidth: ancho, innerHeight: alto } = window
    const lado = Math.min(desde.left, ancho - desde.right)
    const anima = (pasos, opciones) => el.animate(pasos, { fill: 'forwards', ...opciones }).finished
    async function entra() {
      await anima(
        [{ clipPath: recorte(desde.top, lado, alto - desde.bottom, '30px') }, { clipPath: recorte(0, 0, 0, '0px') }],
        { duration: CRECE_MS, easing: 'cubic-bezier(0.5, 0, 0.7, 0.7)' },
      )
      if (!vivo) return
      avisa.current.onTapada()
      // Si no se abre en cobalto (un entreno a medias), sube del todo y se va.
      const cabecera = document.querySelector('.app-main .cabecera-color.sobre-cobalto')
      const hasta = cabecera ? Math.max(0, cabecera.getBoundingClientRect().bottom) : 0
      await anima(
        [
          { clipPath: recorte(0, 0, 0, '0px 0px 0px 0px'), opacity: 1 },
          { opacity: 1, offset: 0.6 },
          { clipPath: recorte(0, 0, alto - hasta, '0px 0px 28px 28px'), opacity: 0 },
        ],
        { duration: SUBE_MS, easing: 'cubic-bezier(0.3, 0.9, 0.3, 1)' },
      )
      if (vivo) avisa.current.onFin()
    }
    // Una animación cancelada (la pestaña se cierra) rechaza su promesa.
    entra().catch(() => vivo && avisa.current.onFin())
    return () => {
      vivo = false
    }
  }, [desde])

  return <div ref={capa} className="entrada-capa" aria-hidden="true" />
}
