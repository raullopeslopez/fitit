import { useEffect, useLayoutEffect, useRef, useState } from 'react'

import { EsFavorito, favoritosPrimero } from './Favorito.jsx'
import { medidaDe } from './ComidaNueva.jsx'
import { formatAmount, formatMacro } from './food.js'
import { fold } from './format.js'
import { animar, useCrece } from './muelles.js'
import { useAtras } from './useAtras.js'

// El panel de «Añadir algo más» (#560, #561): la barra crece con lo de siempre, los
// favoritos delante, y el «+» lo apunta. Cuatro filas a la vista; lo demás, rodando
// dentro o escribiendo. Busca en lo tuyo; en todos los alimentos, sólo si se pide.
//
// Aquí sólo se pinta: qué se apunta y dónde lo sabe `AddFood` (Comida.jsx).
const CUANTAS = 20

const palabras = (q) => fold(q).split(/\s+/).filter(Boolean)
const principios = (nombre) => fold(nombre).split(/[^\p{L}\p{N}%]+/u)

// Un plato y un alimento, dichos igual.
const deAlimento = (f) => ({ key: `a${f.food_id}`, nombre: f.short_name ?? f.name, marca: f.brand, kcal: f.kcal, cuanto: medidaDe(f), favorite: f.favorite, times: f.times, alimento: f })
const dePlato = (d) => ({ key: `p${d.id}`, nombre: d.name, cuanto: '1 ración', favorite: d.favorite, times: d.times, plato: d })
const deCatalogo = (f) => {
  const grams = f.portions?.find((p) => p.is_default)?.grams ?? 100
  return { key: `a${f.id}`, nombre: f.name, marca: f.brand, kcal: f.kcal_100g, cuanto: formatAmount(grams), favorite: f.favorite, alimento: { ...f, food_id: f.id, grams } }
}

/** Lo tuyo en una sola lista; `null` mientras no se sabe cuáles son tus alimentos. */
export const loTuyo = (mios, platos) =>
  mios && favoritosPrimero([...mios.map(deAlimento), ...platos.filter((d) => d.kind !== 'fuera').map(dePlato)])

/** Lo de siempre: tus favoritos y lo que has repetido alguna vez. */
export const loDeSiempre = (tuyo) => tuyo.filter((f) => f.favorite || f.times > 0).slice(0, CUANTAS)

// Con cada palabra escrita, lo que empieza por ella; si nada empieza, lo que la lleva.
export function loQueCoincide(tuyo, q) {
  const busca = palabras(q)
  const donde = (f) => `${f.nombre} ${f.alimento?.name ?? ''} ${f.marca ?? ''}`
  const empiezan = tuyo.filter((f) => busca.every((p) => principios(donde(f)).some((w) => w.startsWith(p))))
  const salen = empiezan.length ? empiezan : tuyo.filter((f) => busca.every((p) => fold(donde(f)).includes(p)))
  return salen.slice(0, CUANTAS)
}

/** Los de todos: tus favoritos, lo que más repites, lo tuyo y luego la base. */
export function deTodos(encontrados, mios) {
  const conocidos = new Map((mios ?? []).filter((m) => m.times > 0).map((m) => [m.food_id, m]))
  const tuyos = encontrados.filter((f) => f.is_mine)
  const orden = [...tuyos, ...encontrados.filter((f) => !f.is_mine)]
  return favoritosPrimero(orden.map((f) => (conocidos.has(f.id) ? deAlimento(conocidos.get(f.id)) : deCatalogo(f))))
}

// Lo escrito, en negrita dentro del nombre. Letra a letra, para que una tilde no
// descuadre el corte.
function Resaltado({ texto, q }) {
  const busca = palabras(q)
  if (!busca.length) return texto
  const letras = [...texto]
  const plegadas = letras.map((l) => fold(l) || ' ')
  const marcada = letras.map(() => false)
  for (const p of busca) {
    const caben = plegadas.map((_, i) => i).filter((i) => plegadas.slice(i, i + p.length).join('').startsWith(p))
    const en = caben.find((i) => i === 0 || !/[\p{L}\p{N}]/u.test(plegadas[i - 1])) ?? caben[0]
    if (en != null) for (let i = en; i < en + p.length; i += 1) marcada[i] = true
  }
  const trozos = []
  letras.forEach((l, i) => {
    if (trozos.length && trozos.at(-1).si === marcada[i]) trozos.at(-1).t += l
    else trozos.push({ si: marcada[i], t: l })
  })
  return trozos.map((x, i) => (x.si ? <mark key={i}>{x.t}</mark> : x.t))
}

function Fila({ fila, q, detalle, onAbrir, onApuntar }) {
  return (
    <li className="anadir-fila">
      <button type="button" className="anadir-nombre" aria-label={`Abrir ${fila.nombre}${fila.favorite ? ', favorito' : ''}`} onClick={(e) => onAbrir(fila, e.currentTarget)}>
        <span className="anadir-texto">
          <span className="anadir-que">
            <Resaltado texto={fila.nombre} q={q} />
          </span>
          {detalle && <span className="anadir-detalle">{detalle}</span>}
        </span>
        <EsFavorito si={fila.favorite} />
        <svg className="anadir-flecha" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M9 5l7 7-7 7" />
        </svg>
      </button>
      <span className="anadir-cuanto">{fila.cuanto}</span>
      <button type="button" className="anadir-mas" aria-label={`Apuntar ${fila.nombre}`} onClick={() => onApuntar(fila)}>
        <span aria-hidden="true">+</span>
      </button>
    </li>
  )
}

/**
 * `filas` es lo que sale, o `null` mientras llega. `modo`: 'siempre' · 'tuyo' ·
 * 'todos'. `fallo`, que no ha llegado. `onFrase`, apuntar entero lo escrito, o `null`.
 * `botones` son los de dentro del buscador (dictar y la cámara) y `aviso`, lo que
 * tenga que decir la cámara. Con algo abierto encima (`tapado`), atrás es de eso.
 * `ficha`, la de un alimento, va en el sitio de la lista y del buscador: `onCerrarFicha`.
 */
export default function PanelAnadir({
  q, onQ, modo, filas, fallo, tapado, onReintentar, onAbrir, onApuntar, onTodos, onCrear, onFrase, botones, aviso, ficha = null, onCerrarFicha, onCerrar,
}) {
  const caja = useRef(null)
  const cuerpo = useRef(null)
  const lista = useRef(null)
  const campo = useRef(null)
  // De dónde sale el nombre que se ha tocado, dentro del panel.
  const sale = useRef(null)
  const termino = q.trim()
  const n = filas?.length ?? -1

  // La barra crece hasta ser el panel: lo de dentro se destapa desde ella.
  useLayoutEffect(() => {
    const alto = caja.current.offsetHeight
    animar(
      caja.current,
      [{ clipPath: `inset(${Math.max(0, alto - 64)}px 8px 8px 8px round 28px)` }, { clipPath: 'inset(0px 0px 0px 0px round 36px)' }],
      { ms: 380 },
    )
    // El foco entra en el panel, no en el buscador: abrirlo no saca el teclado.
    // Recién creado un alimento se vuelve ya con su ficha, que lleva el suyo.
    if (ficha) return
    if (q) campo.current.focus()
    else caja.current.focus({ preventScroll: true })
  }, [])
  useCrece(cuerpo, `${modo} ${Math.min(n, 4)} ${Boolean(termino)} ${fallo}`)
  // La fila tocada crece hasta ser la ficha: el nombre sube a su título y el buscador se
  // vuelve «Añadir». Cerrarla vuelve a la lista.
  const conFicha = Boolean(ficha)
  const medir = useCrece(caja, conFicha, { ms: 380 })
  function abrir(fila, boton) {
    medir()
    const r = boton.getBoundingClientRect()
    const c = caja.current.getBoundingClientRect()
    sale.current = { x: r.left - c.left, y: r.top + r.height / 2 - c.top }
    onAbrir(fila)
  }
  const habia = useRef(false)
  useLayoutEffect(() => {
    if (habia.current === conFicha) return
    habia.current = conFicha
    if (!conFicha) {
      sale.current = null
      animar(cuerpo.current, [{ opacity: 0 }, { opacity: 1 }], { ms: 260 })
      caja.current.focus({ preventScroll: true })
      return
    }
    // El teclado se va con el buscador.
    caja.current.focus({ preventScroll: true })
    const nombre = caja.current.querySelector('.ficha-nombre')
    if (sale.current) {
      const r = nombre.getBoundingClientRect()
      const c = caja.current.getBoundingClientRect()
      const dx = sale.current.x - (r.left - c.left)
      const dy = sale.current.y - (r.top + r.height / 2 - c.top)
      animar(nombre, [{ transform: `translate(${dx}px, ${dy}px) scale(0.81)` }, { transform: 'none' }], { ms: 380 })
    }
    animar(caja.current.querySelector('.ficha-dentro'), [{ opacity: 0 }, { opacity: 1 }], { ms: 260, espera: 100 })
    animar(
      caja.current.querySelector('.ficha-anadir'),
      [{ backgroundColor: 'var(--relleno-suave)', color: 'transparent' }, { backgroundColor: 'var(--accent)', color: 'var(--on-accent)' }],
      { ms: 380 },
    )
  }, [conFicha])
  // Que hay más debajo se ve: la última fila a la vista se desvanece por su pie.
  const [hayMas, setHayMas] = useState(false)
  const mirar = () => {
    const el = lista.current
    setHayMas(Boolean(el) && el.scrollHeight - el.clientHeight - el.scrollTop > 4)
  }
  // Otra letra, otra lista: se lee desde arriba.
  useLayoutEffect(() => {
    if (lista.current) lista.current.scrollTop = 0
    mirar()
  }, [q, modo, n, conFicha])

  const alCerrar = useRef(onCerrar)
  alCerrar.current = ficha ? onCerrarFicha : onCerrar
  useAtras(true, () => alCerrar.current())
  useEffect(() => {
    if (tapado) return undefined
    const tecla = (e) => e.key === 'Escape' && alCerrar.current()
    document.addEventListener('keydown', tecla)
    return () => document.removeEventListener('keydown', tecla)
  }, [tapado])

  // Dos que se llaman igual se distinguen por su marca y, si es la misma, por sus kcal.
  const iguales = (f, campos) => filas.filter((g) => campos.every((c) => fold(g[c]) === fold(f[c]))).length > 1
  const detalle = (f) => {
    if (modo !== 'todos' && !iguales(f, ['nombre'])) return null
    const gemelo = f.alimento && iguales(f, ['nombre', 'marca'])
    return [f.marca, gemelo && `${formatMacro(f.kcal)} kcal`].filter(Boolean).join(' · ') || null
  }

  const titulo = { siempre: 'Lo de siempre', tuyo: 'En tus alimentos', todos: 'En todos los alimentos' }[modo]
  const vacio = { siempre: 'Aquí saldrá lo que más comes.', tuyo: 'No lo has comido antes.', todos: 'Ningún alimento se llama así.' }[modo]

  return (
    <div className={`anadir-velo${tapado ? ' es-tapado' : ''}`} onClick={ficha ? onCerrarFicha : onCerrar}>
      <div ref={caja} className={`anadir${modo === 'siempre' || ficha ? '' : ' es-buscando'}`} role="dialog" aria-modal="true" aria-label={ficha ? 'Detalle del alimento' : 'Añadir algo más'} tabIndex={-1} onClick={(e) => e.stopPropagation()}>
        {ficha || (
          <>
            {/* Tocar una fila no cierra el teclado antes de tiempo: se movería bajo el dedo. */}
            <div ref={cuerpo} className="anadir-cuerpo" onMouseDown={(e) => e.preventDefault()}>
              <h2 className="anadir-titulo">{titulo}</h2>
              {n > 0 && (
                <ul ref={lista} className={`anadir-lista${hayMas ? ' hay-mas' : ''}`} onScroll={mirar}>
                  {filas.map((f) => (
                    <Fila key={f.key} fila={f} q={q} detalle={detalle(f)} onAbrir={abrir} onApuntar={onApuntar} />
                  ))}
                </ul>
              )}
              {fallo ? (
                <p className="anadir-nota" role="alert">
                  {modo === 'todos' ? 'No se ha podido buscar.' : 'No se ha podido cargar.'}
                  <button type="button" className="anadir-accion" onClick={onReintentar}>
                    Reintentar
                  </button>
                </p>
              ) : (
                n < 1 && <p className="anadir-nota">{n < 0 ? (modo === 'todos' ? 'Buscando…' : 'Cargando…') : vacio}</p>
              )}
              {onFrase && (
                <button type="button" className="anadir-accion" onClick={onFrase}>
                  Apuntar lo que has escrito
                </button>
              )}
              {modo === 'tuyo' && (
                <button type="button" className="anadir-accion" onClick={onTodos}>
                  Buscar «{termino}» en todos los alimentos
                </button>
              )}
              {modo === 'todos' && n >= 0 && !fallo && (
                <button type="button" className="anadir-accion" onClick={onCrear}>
                  Crear «{termino}»
                </button>
              )}
              {aviso}
            </div>
            <div className="anadir-busca">
              <input
                ref={campo}
                type="search"
                aria-label="Busca alimentos o platos"
                placeholder="Busca alimentos o platos"
                autoComplete="off"
                enterKeyHint="search"
                value={q}
                onChange={(e) => onQ(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && e.target.blur()}
              />
              {q ? (
                <button
                  type="button"
                  className="anadir-icono"
                  aria-label="Borrar lo escrito"
                  onClick={() => {
                    onQ('')
                    campo.current.focus()
                  }}
                >
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true">
                    <path d="M6 6l12 12M18 6L6 18" />
                  </svg>
                </button>
              ) : (
                botones
              )}
            </div>
          </>
        )}
      </div>
    </div>
  )
}
