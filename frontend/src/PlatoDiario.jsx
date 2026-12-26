import { useEffect, useRef, useState } from 'react'

import { IconoFamilia, TomaContenido, medidaDe } from './ComidaNueva.jsx'
import { slotLabel } from './food.js'

// Un plato, una fila que abre su hoja (#503; propuesta «Platos en el diario»).
//
// Las tomas de un plato apuntado comparten `group_id`, y cada una trae el
// nombre y las raciones con que se apuntó (congelados, como las macros). Lo
// apuntado desde Tus platos antes de esto no tiene grupo: se junta por
// `dish_id` y hora, con el nombre de hoy del plato (lo pone el servidor en
// `group_name`) y sin raciones, que se dicen «—».
//
// Toques: corregir la ración, 2 (tocar la fila, «+»; cerrar guarda); borrar el
// plato, 2 (deslizar y «Borrar», o al final de su hoja); corregir un ingrediente, 2 (sube uno, aprobado
// a cambio de los otros dos).

const capital = (s) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : s)

function claveDe(entry) {
  if (entry.group_id) return `g-${entry.group_id}`
  if (entry.dish_id != null && entry.group_name) return `d-${entry.dish_id}-${entry.logged_at}`
  return null
}

// Las filas de una comida: tomas sueltas y platos, cada plato en el sitio de
// su primera toma. Las entradas ya vienen de una sola comida.
export function agrupar(entries) {
  const filas = []
  const platos = new Map()
  for (const entry of entries) {
    const key = claveDe(entry)
    if (!key) {
      filas.push({ tipo: 'toma', key: `t-${entry.id}`, entry })
      continue
    }
    let plato = platos.get(key)
    if (!plato) {
      plato = {
        tipo: 'plato',
        key,
        groupId: entry.group_id ?? null,
        nombre: capital(entry.group_name),
        raciones: entry.group_id ? (entry.group_servings ?? null) : null,
        entries: [],
      }
      platos.set(key, plato)
      filas.push(plato)
    }
    plato.entries.push(entry)
  }
  return filas
}

// «1 ración» · «½ ración» · «1½ raciones» · «2 raciones»; sin raciones, «—».
export function racionesTexto(n) {
  if (n == null) return { cifra: '—', unidad: '', texto: '—' }
  const entero = Math.floor(n)
  const medio = Math.abs(n - entero - 0.5) < 1e-9
  const cifra = Number.isInteger(n)
    ? String(n)
    : medio
      ? `${entero || ''}½`
      : n.toLocaleString('es-ES', { maximumFractionDigits: 2 })
  const unidad = n <= 1 ? 'ración' : 'raciones'
  return { cifra, unidad, texto: `${cifra} ${unidad}` }
}

// La cazuela, en el gris de «sin familia»: los platos compuestos ya son grises.
const OLLA = 'M5 11h14v4a4 4 0 0 1-4 4H9a4 4 0 0 1-4-4zM3 11h18M9 11V9a3 3 0 0 1 6 0v2'

export function IconoPlato() {
  return <IconoFamilia familia="sin" dibujo={OLLA} />
}

// De más a menos kcal, para leer: lo que no tiene medida, al final.
const kcalDe = (entries) => (entries.some((e) => e.kcal == null) ? -1 : entries.reduce((s, e) => s + e.kcal, 0))
const nombreDeToma = (e) => e.short_name ?? e.food_name
const sinRepetir = (nombres) => [...new Set(nombres)]

// Qué llevaba una comida (#528): sus alimentos por su nombre, y un plato por el
// suyo. `sinMedir` son los que dejan la comida en «— kcal»: van aparte, delante.
export function queLleva(filas) {
  const sinMedir = sinRepetir(
    filas.flatMap((f) => f.entries ?? [f.entry]).filter((e) => e.kcal == null).map(nombreDeToma),
  )
  const nombres = sinRepetir(
    filas
      .map((f) => ({ nombre: f.tipo === 'plato' ? f.nombre : nombreDeToma(f.entry), kcal: kcalDe(f.entries ?? [f.entry]) }))
      .sort((a, b) => b.kcal - a.kcal)
      .map((f) => f.nombre),
  ).filter((n) => !sinMedir.includes(n))
  return { sinMedir, nombres }
}

// La fila de un plato: la cazuela, su nombre, las raciones a la derecha y debajo
// lo que lleva. El «≈» va en cada ingrediente, no aquí.
export function PlatoContenido({ plato }) {
  const dentro = [...plato.entries].sort((a, b) => kcalDe([b]) - kcalDe([a])).map(nombreDeToma)
  return (
    <>
      <IconoPlato />
      <span className="toma-texto es-plato">
        <span className="toma-nombre">{plato.nombre}</span>
        <span className="toma-medida">{racionesTexto(plato.raciones).texto}</span>
        <span className="toma-dentro">{sinRepetir(dentro).join(', ')}</span>
      </span>
    </>
  )
}

function hora(iso) {
  return new Date(iso).toLocaleTimeString('es-ES', { hour: '2-digit', minute: '2-digit' })
}

// Las kcal del plato con `raciones` puestas: lo congelado de cada toma,
// reescalado como lo hará el servidor (`escalar_nutrientes`). Una toma sin kcal
// deja el plato en `null` («—»): un nutriente sin medir no suma como 0.
function kcalDelPlato(plato, raciones) {
  if (plato.entries.some((e) => e.kcal == null)) return null
  const total = plato.entries.reduce((s, e) => s + e.kcal, 0)
  return plato.raciones ? (total * raciones) / plato.raciones : total
}

// Cerrar guarda: devuelve lo que cambió, `null` en lo que no. Un nombre vacío
// o igual al de antes no es un cambio.
export function HojaPlato({ plato, onClose, onIngrediente, onDelete }) {
  const [raciones, setRaciones] = useState(plato.raciones)
  const [nombre, setNombre] = useState(null) // null: no se está renombrando
  const campo = useRef(null)
  const conRaciones = plato.raciones != null
  // Lo de Tus platos de antes no tiene grupo: no hay a qué cambiarle el nombre.
  const renombrable = plato.groupId != null
  const kcal = kcalDelPlato(plato, raciones)
  const { cifra, unidad } = racionesTexto(raciones)
  const primera = plato.entries[0]

  useEffect(() => {
    if (nombre != null && campo.current && document.activeElement !== campo.current) {
      campo.current.focus()
      campo.current.select()
    }
  }, [nombre])

  function cerrar() {
    const nuevo = nombre?.trim()
    onClose({
      raciones: conRaciones && raciones !== plato.raciones ? raciones : null,
      nombre: nuevo && nuevo !== plato.nombre ? nuevo : null,
    })
  }

  return (
    <div className="hoja-toma-scrim" onClick={cerrar}>
      <section
        className="hoja-toma hoja-plato"
        role="dialog"
        aria-modal="true"
        aria-label={`Editar ${plato.nombre}`}
        onClick={(e) => e.stopPropagation()}
      >
        <span className="hoja-toma-asa" aria-hidden="true" />
        <header className="hoja-toma-cabecera">
          <IconoPlato />
          <div className="hoja-toma-titulo">
            {nombre != null ? (
              <input
                ref={campo}
                className="hoja-plato-nombre-campo"
                aria-label="Nombre del plato"
                value={nombre}
                maxLength={160}
                enterKeyHint="done"
                onChange={(e) => setNombre(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') {
                    e.preventDefault()
                    cerrar()
                  }
                }}
              />
            ) : renombrable ? (
              <h2>
                <button
                  type="button"
                  className="hoja-plato-nombre"
                  aria-label={`Cambiar nombre de ${plato.nombre}`}
                  onClick={() => setNombre(plato.nombre)}
                >
                  {plato.nombre}
                  <svg className="hoja-plato-lapiz" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <path d="M4 20h4L19 9l-4-4L4 16zM13.5 6.5l4 4" />
                  </svg>
                </button>
              </h2>
            ) : (
              <h2>{plato.nombre}</h2>
            )}
            <p>
              {slotLabel(primera.meal_slot)} · {hora(primera.logged_at)}
            </p>
          </div>
          <button type="button" className="hoja-toma-cerrar" aria-label="Cerrar" onClick={cerrar}>
            <span aria-hidden="true">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round">
                <path d="M7 7l10 10M17 7L7 17" />
              </svg>
            </span>
          </button>
        </header>

        {conRaciones ? (
          <div className="hoja-toma-cantidad">
            <button
              type="button"
              className="hoja-toma-paso"
              aria-label="Media ración menos"
              onClick={() => setRaciones((r) => Math.max(0.5, r - 0.5))}
              disabled={raciones <= 0.5}
            >
              <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" aria-hidden="true">
                <path d="M5 12h14" />
              </svg>
            </button>
            <div className="hoja-toma-centro">
              <span className="hoja-toma-cifra hoja-plato-cifra" data-testid="plato-cifra">
                <span className="hoja-toma-numero">{cifra}</span> <span className="hoja-toma-unidad">{unidad}</span>
              </span>
              <span className="hoja-toma-sub" data-testid="plato-kcal">
                <span className="num">{kcal == null ? '—' : Math.round(kcal)}</span> kcal
              </span>
            </div>
            <button
              type="button"
              className="hoja-toma-paso"
              aria-label="Media ración más"
              onClick={() => setRaciones((r) => r + 0.5)}
            >
              <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" aria-hidden="true">
                <path d="M12 5v14M5 12h14" />
              </svg>
            </button>
          </div>
        ) : (
          <p className="hoja-toma-sub hoja-plato-total" data-testid="plato-kcal">
            <span className="num">{kcal == null ? '—' : Math.round(kcal)}</span> kcal
          </p>
        )}

        <p className="hoja-toma-grupo">Ingredientes</p>
        <ul className="hoja-plato-lista">
          {plato.entries.map((entry) => (
            <li key={entry.id}>
              <button
                type="button"
                className="toma"
                aria-label={`${entry.short_name ?? entry.food_name}, ${medidaDe(entry)}`}
                onClick={() => onIngrediente(entry.id)}
              >
                <TomaContenido entry={entry} />
                <svg className="hoja-plato-chevron" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
                  <path d="M9 6l6 6-6 6" />
                </svg>
              </button>
            </li>
          ))}
        </ul>

        <button type="button" className="hoja-toma-borrar" onClick={onDelete}>
          Borrar plato
        </button>
      </section>
    </div>
  )
}
