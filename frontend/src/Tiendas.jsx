import { useRef, useState } from 'react'

import { Sheet } from './ui'

// Las cadenas que salen de partida, por comodidad: cualquier otra se escribe y
// vale igual (docs/super-cercanos.md).
const CADENAS = ['Mercadona', 'Carrefour', 'Lidl', 'Dia', 'Aldi', 'Alcampo', 'Eroski', 'Consum']
const MAXIMO = 8

const lista = new Intl.ListFormat('es', { type: 'conjunction' })
/** «Mercadona, Lidl y Dia». */
export const enFrase = (nombres) => lista.format(nombres)

/** Lo que cabe en la fila de Ajustes: «Mercadona y Lidl», «Mercadona y 2 más». */
export const enCorto = (nombres) =>
  nombres.length > 2 ? `${nombres[0]} y ${nombres.length - 1} más` : enFrase(nombres)

const igual = (a, b) => a.localeCompare(b, 'es', { sensitivity: 'base' }) === 0

/**
 * Dónde compras (#549): uno o varios, el primero es el principal. Sin
 * «Guardar»: salir es guardar, como en el año. Lo escrito y sin añadir también
 * cuenta.
 *
 * `delDiario`: vienen marcadas porque lo dice lo que apuntas, y se dice. Salir
 * sin tocar nada no lo convierte en algo que hayas dicho tú.
 */
export default function HojaTiendas({ tiendas, delDiario = false, onPoner, onClose }) {
  const [elegidas, setElegidas] = useState(tiendas)
  const [otra, setOtra] = useState('')
  // Las tuyas que no son de la lista de partida, y las que vas escribiendo: no
  // se van de su sitio al desmarcarlas.
  const [propias, setPropias] = useState(() => tiendas.filter((t) => !CADENAS.some((c) => igual(c, t))))
  const campo = useRef(null)
  const llena = elegidas.length >= MAXIMO

  const alternar = (nombre) =>
    setElegidas((antes) => {
      if (antes.includes(nombre)) return antes.filter((t) => t !== nombre)
      return antes.length < MAXIMO ? [...antes, nombre] : antes
    })

  // Lo escrito, con lo que ya había: la que ya está en la lista se marca, no se repite.
  function conOtra() {
    const nombre = otra.trim().replace(/\s+/g, ' ')
    if (!nombre || llena) return { elegidas, nombre: null }
    const conocida = [...propias, ...CADENAS].find((t) => igual(t, nombre))
    const final = conocida ?? nombre
    return {
      elegidas: elegidas.includes(final) ? elegidas : [...elegidas, final],
      nombre: conocida ? null : final,
    }
  }

  function anadir(event) {
    event.preventDefault()
    const { elegidas: nuevas, nombre } = conOtra()
    setElegidas(nuevas)
    if (nombre) setPropias((antes) => [...antes, nombre])
    if (!llena) setOtra('')
    campo.current?.focus()
  }

  function salir() {
    const { elegidas: nuevas } = conOtra()
    const iguales = nuevas.length === tiendas.length && nuevas.every((t, i) => t === tiendas[i])
    return iguales ? onClose() : onPoner(nuevas)
  }

  return (
    <Sheet open title="Dónde compras" clase="hoja-tiendas" onClose={salir}>
      <p className="tu-tiendas-nota">
        {delDiario && elegidas === tiendas ? 'Lo sé por lo que apuntas. Cámbialo si no es así.' : 'Elige uno o varios. El primero es el principal.'}
      </p>
      <ul className="tu-tiendas-lista">
        {[...propias, ...CADENAS].map((nombre) => {
          const puesta = elegidas.includes(nombre)
          return (
            <li key={nombre}>
              <button
                type="button"
                className="tu-tiendas-fila"
                aria-pressed={puesta}
                disabled={llena && !puesta}
                onClick={() => alternar(nombre)}
              >
                <span className="tu-tiendas-marca" aria-hidden="true">
                  {puesta && (
                    <svg width="12" height="10" viewBox="0 0 12 10">
                      <path d="M1 5l3.5 3.5L11 1" />
                    </svg>
                  )}
                </span>
                <span className="tu-tiendas-nombre">{nombre}</span>
                {elegidas[0] === nombre && <span className="tu-tiendas-principal">Principal</span>}
              </button>
            </li>
          )
        })}
      </ul>
      <form className="tu-tiendas-otra" onSubmit={anadir}>
        <input
          ref={campo}
          aria-label="Otra tienda"
          placeholder="Otra tienda"
          autoComplete="off"
          enterKeyHint="done"
          maxLength={60}
          disabled={llena}
          value={otra}
          onChange={(e) => setOtra(e.target.value)}
        />
        {otra.trim() && (
          <button type="submit" className="tu-enlace es-accion">
            Añadir
          </button>
        )}
      </form>
    </Sheet>
  )
}
