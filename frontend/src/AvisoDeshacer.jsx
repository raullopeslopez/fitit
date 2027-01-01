import { useEffect, useRef } from 'react'

// «Aceite de oliva: 1 cda → 2 cdas» · Deshacer, encima de la casilla: el mismo
// sitio para todo lo que se deshace (8A, #528). Se va solo.
export default function AvisoDeshacer({ texto, onDeshacer = null, onFin, ms = 5000 }) {
  // Lo que cambió se lee entero, y el nombre cede. Sin cambio, va todo seguido.
  const i = texto.includes('→') ? texto.lastIndexOf(': ') : -1
  const fin = useRef(onFin)
  fin.current = onFin
  useEffect(() => {
    const t = setTimeout(() => fin.current(), ms)
    return () => clearTimeout(t)
  }, [texto, ms])
  return (
    <div className="aviso-deshacer" role="status">
      <span className="aviso-deshacer-texto">
        {i > 0 ? (
          <>
            <span className="aviso-deshacer-nombre">{texto.slice(0, i)}</span>
            <span className="aviso-deshacer-cambio">{texto.slice(i)}</span>
          </>
        ) : (
          <span>{texto}</span>
        )}
      </span>
      {onDeshacer && (
        <button type="button" onClick={onDeshacer}>
          Deshacer
        </button>
      )}
    </div>
  )
}
