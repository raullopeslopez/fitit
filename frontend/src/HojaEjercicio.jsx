import { useEffect, useLayoutEffect, useRef, useState } from 'react'

import { fold } from './format.js'
import { buscarEjercicios, nombreNuevo } from './leerEntreno.js'
import { animar, quieto, VIVO } from './muelles.js'
import { MUSCLE_GROUPS } from './muscles.js'
import { pareceElMismo } from './parecidos.js'
import { tap } from './platform/haptics.js'
import Sheet from './ui/Sheet.jsx'
import { useAtras } from './useAtras.js'
import { NO_GUARDADO } from './useEntreno.js'

// La hoja de un ejercicio (DESIGN.md → «Entrenando» → La hoja del ejercicio;
// #520): nombre, nota, músculo, juntarlo con un repetido y borrarlo, sin salir
// del entreno. Cerrarla guarda; lo que no se puede deshacer se pregunta aquí
// mismo, en la misma hoja.

const CUANTOS = 3
// Lo que se queda a la vista después de juntarlos, para ver la suma.
const JUNTADOS_MS = 1150
const series = (n) => `${n} ${n === 1 ? 'serie' : 'series'}`

function Campo({ etiqueta, valor, onValor, onIntro, ...props }) {
  return (
    <textarea
      rows={1}
      aria-label={etiqueta}
      enterKeyHint="done"
      value={valor}
      onChange={(e) => onValor(e.target.value.replace(/\n/g, ' '))}
      onKeyDown={(e) => {
        if (e.key !== 'Enter') return
        e.preventDefault()
        onIntro()
      }}
      {...props}
    />
  )
}

// `ficha` es lo que la pantalla sabe del ejercicio; `mios`, los demás. Cuántas
// series tiene cada uno lo dice el servidor (`pedirFichas`), y sin esa cifra no
// se pregunta nada. `conHoy`: tiene series en este entreno. `choque`: el que ya
// tenía el nombre que se pidió, cuando lo descubre el servidor.
export default function HojaEjercicio({
  ficha,
  mios,
  pedirFichas,
  conHoy,
  sinRed,
  choque = null,
  onCerrar,
  onJuntar,
  onBorrar,
  onQuitar,
}) {
  const [lista, setLista] = useState(null)
  const [nombre, setNombre] = useState(ficha.name)
  const [nota, setNota] = useState(ficha.note ?? '')
  const [elegido, setElegido] = useState(null)
  // Lo que se pregunta: `{ que: 'juntar', sale, queda, chocan }`,
  // `{ que: 'distinto', otro }` o `{ que: 'borrar', suyo }`.
  const [pregunta, setPregunta] = useState(null)
  const [enviando, setEnviando] = useState(false)
  const [fallo, setFallo] = useState(null)
  const [sumadas, setSumadas] = useState(null)

  const pedidas = useRef(null)
  const viva = useRef(true)
  const hoja = useRef(null)
  const dentro = useRef(null)

  const buscarme = (todos) => todos?.find((x) => x.id === ficha.id) ?? todos?.find((x) => fold(x.name) === fold(ficha.name))
  const yo = { ...ficha, ...buscarme(lista) }
  const todos = lista ?? mios
  const musculo = elegido ?? yo.muscle_group ?? null
  // Creado y sin una sola serie: el servidor aún no sabe de él.
  const nuevo = yo.id == null && !conHoy
  const cardio = yo.kind === 'cardio'
  const mismaClase = (x) => (x.kind ?? 'strength') === (yo.kind ?? 'strength')
  const esOtro = (x) => x.name !== yo.name && (x.id == null || x.id !== yo.id)

  const pedir = () => {
    pedidas.current = pedirFichas()
      .then((l) => {
        if (viva.current) setLista(l)
        return l
      })
      .catch(() => null)
    return pedidas.current
  }

  useEffect(() => {
    viva.current = true
    const deDonde = document.activeElement
    dentro.current?.focus({ preventScroll: true })
    if (!sinRed) pedir().then((l) => choque && l && viva.current && preguntarJuntar(choque, true, l))
    return () => {
      viva.current = false
      if (deDonde?.isConnected) deDonde.focus?.({ preventScroll: true })
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Con quién se puede juntar: el que parece el mismo o, escribiendo, los que
  // encajan con lo escrito.
  const intacto = fold(nombre.trim()) === fold(yo.name)
  const repetidos = (() => {
    if (nuevo || sinRed) return []
    if (intacto) return [pareceElMismo(yo, todos)].filter(Boolean)
    if (nombre.trim().length < 3) return []
    return buscarEjercicios(nombre, todos).filter((x) => esOtro(x) && mismaClase(x)).slice(0, CUANTOS)
  })()

  // Escrito, se queda el nombre que has dicho; repetido, el que más series tiene.
  function preguntarJuntar(otro, dicho, todas) {
    const [a, b] = [buscarme(todas), todas.find((x) => x.id === otro.id)]
    if (!a || !b) return setFallo(NO_GUARDADO)
    const quedaOtro = dicho || b.set_count > a.set_count
    setFallo(null)
    return setPregunta({ que: 'juntar', sale: quedaOtro ? a : b, queda: quedaOtro ? b : a, chocan: dicho === true })
  }

  // Las cifras se piden al abrir; si fallaron entonces, se piden otra vez.
  async function conCifras(hacer) {
    const todas = lista ?? (await pedidas.current) ?? (await pedir())
    if (!viva.current) return
    if (todas) hacer(todas)
    else setFallo('Sin conexión')
  }

  // Contesta `false` si en vez de cerrarse pregunta (useAtras.js).
  function cerrar() {
    if (pregunta || sinRed) return onCerrar(null)
    const escrito = nombre.trim() && nombre !== yo.name ? nombreNuevo(nombre) : yo.name
    const suyo = todos.find((x) => esOtro(x) && fold(x.name) === fold(escrito))
    if (suyo && nuevo) return onCerrar({ name: suyo.name }, { esOtro: true })
    if (suyo) {
      if (mismaClase(suyo)) conCifras((todas) => preguntarJuntar(suyo, true, todas))
      else setPregunta({ que: 'distinto', otro: suyo })
      return false
    }
    const campos = {}
    if (escrito !== yo.name) campos.name = escrito
    if ((nota.trim() || null) !== (yo.note ?? null)) campos.note = nota.trim() || null
    if (musculo !== (yo.muscle_group ?? null)) campos.muscle_group = musculo
    return onCerrar(Object.keys(campos).length ? campos : null, { id: yo.id, nuevo })
  }
  useAtras(true, cerrar)

  async function mandar(hacer, alAcabar) {
    if (enviando) return
    setEnviando(true)
    setFallo(null)
    try {
      await hacer()
    } catch {
      if (!viva.current) return
      setEnviando(false)
      setFallo(NO_GUARDADO)
      return
    }
    tap()
    if (viva.current) alAcabar?.()
  }
  const juntar = () =>
    mandar(
      () => onJuntar(pregunta.sale, pregunta.queda),
      () => (quieto() ? onCerrar(null) : setSumadas(pregunta.queda.set_count)),
    )

  // La fila que se va entra en la que se queda, y sus series se suman.
  const filas = useRef(null)
  const cifra = useRef(null)
  const juntando = sumadas != null
  useEffect(() => {
    if (!juntando) return undefined
    const [queda, sale] = filas.current.children
    const sube = queda.offsetTop - sale.offsetTop
    animar(sale, [{ transform: 'none' }, { transform: `translateY(${sube}px)` }], { ms: 380, sale: true })
    animar(
      filas.current,
      [
        { clipPath: 'inset(0 0 0 0 round 16px)' },
        { clipPath: `inset(0 0 ${filas.current.offsetHeight - queda.offsetHeight}px 0 round 16px)` },
      ],
      { ms: 380, sale: true },
    )
    const [de, a] = [pregunta.queda.set_count, pregunta.queda.set_count + pregunta.sale.set_count]
    const empieza = performance.now() + 160
    let id
    const paso = (t) => {
      const f = Math.min(1, Math.max(0, (t - empieza) / 380))
      setSumadas(Math.round(de + (a - de) * (1 - (1 - f) ** 3)))
      if (f < 1) id = requestAnimationFrame(paso)
      else animar(cifra.current, [{ transform: 'scale(1.22)' }, { transform: 'none' }], { ms: 420, curva: VIVO })
    }
    id = requestAnimationFrame(paso)
    const fin = setTimeout(() => onCerrar(null), JUNTADOS_MS)
    return () => {
      cancelAnimationFrame(id)
      clearTimeout(fin)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [juntando])

  // De la ficha a la pregunta la hoja crece o encoge; no salta.
  const vista = pregunta?.que ?? 'ficha'
  const alto = useRef(null)
  useLayoutEffect(() => {
    const ahora = hoja.current.offsetHeight
    const antes = alto.current
    alto.current = ahora
    if (antes == null) return
    if (antes !== ahora && !quieto()) {
      animar(hoja.current, [{ height: `${antes}px`, overflow: 'hidden' }, { height: `${ahora}px`, overflow: 'hidden' }], { ms: 300 })
    }
    ;[...dentro.current.children].forEach((el, i) =>
      animar(el, [{ opacity: 0, transform: 'translateY(10px)' }, { opacity: 1, transform: 'none' }], { ms: 240, espera: i * 30 }),
    )
    dentro.current.focus({ preventScroll: true })
  }, [vista])

  // Lo que crece al escribir no es cambiar de vista: sólo se apunta cuánto mide.
  useLayoutEffect(() => {
    alto.current = hoja.current.offsetHeight
  })

  const volver = () => {
    setPregunta(null)
    setFallo(null)
    setNombre(yo.name)
  }
  const cabeza = (titulo, texto) => (
    <>
      <h2 className="ent-ej-titulo">{titulo}</h2>
      <p className="ent-ej-texto">{texto}</p>
    </>
  )
  const malo = fallo && (
    <p className="ent-ej-fallo" role="alert">
      {fallo}
    </p>
  )
  const cancelar = (texto = 'Cancelar') => (
    <button type="button" className="ent-ej-boton" disabled={enviando} onClick={volver}>
      {texto}
    </button>
  )

  return (
    <Sheet open label="Este ejercicio" hoja={hoja} onClose={cerrar}>
      <div ref={dentro} className="ent-ej" tabIndex={-1}>
        {vista === 'ficha' && (
          <>
            <div className="ent-ej-cabeza">
              <Campo etiqueta="Nombre" maxLength={120} valor={nombre} onValor={setNombre} onIntro={cerrar} disabled={sinRed} />
              <button type="button" className="ent-ej-hecho" onClick={cerrar}>
                Hecho
              </button>
            </div>
            {sinRed ? <p className="ent-ej-texto es-apagado">Sin conexión</p> : malo}
            <div className="ent-grupo">
              {repetidos.map((x) => (
                <button
                  key={x.name}
                  type="button"
                  className="ent-ej-juntar"
                  onClick={() => conCifras((todas) => preguntarJuntar(x, intacto ? false : 'elegido', todas))}
                >
                  <span>Juntar con {x.name}</span> {x.set_count != null && <small>{series(x.set_count)}</small>}
                </button>
              ))}
              <Campo
                etiqueta="Nota"
                placeholder="Nota"
                className="ent-ej-nota"
                maxLength={200}
                valor={nota}
                onValor={setNota}
                onIntro={cerrar}
                disabled={sinRed}
              />
              {!cardio && (
                <div className="ent-ej-musculos" role="radiogroup" aria-label="Músculo">
                  {MUSCLE_GROUPS.map((m) => (
                    <button key={m} type="button" role="radio" aria-checked={m === musculo} disabled={sinRed} onClick={() => setElegido(m)}>
                      {m}
                    </button>
                  ))}
                </div>
              )}
            </div>
            {!nuevo && (
              <button
                type="button"
                className="ent-ej-boton es-peligro"
                disabled={sinRed}
                onClick={() =>
                  conCifras((todas) => {
                    const suyo = buscarme(todas)
                    if (!suyo) return setFallo(NO_GUARDADO)
                    setFallo(null)
                    return setPregunta({ que: 'borrar', suyo })
                  })
                }
              >
                Borrar ejercicio
              </button>
            )}
          </>
        )}

        {vista === 'juntar' && (
          <>
            {cabeza(
              pregunta.chocan ? `Ya tienes ${pregunta.queda.name}` : `Juntarlos en ${pregunta.queda.name}`,
              `${
                pregunta.queda.muscle_group && pregunta.queda.muscle_group !== pregunta.sale.muscle_group
                  ? `Contarán en ${pregunta.queda.muscle_group}. `
                  : ''
              }No se puede deshacer.`,
            )}
            <div ref={filas} className="ent-grupo ent-ej-filas">
              <p>
                <b>{pregunta.queda.name}</b> <span ref={cifra}>{series(sumadas ?? pregunta.queda.set_count)}</span>
              </p>
              <p>
                <b>{pregunta.sale.name}</b> <span>{series(pregunta.sale.set_count)}</span>
              </p>
            </div>
            {malo}
            <button type="button" className="ent-ej-boton" disabled={enviando} onClick={juntar}>
              Juntar
            </button>
            {cancelar()}
          </>
        )}

        {vista === 'distinto' && (
          <>
            {cabeza(
              `Ya tienes ${pregunta.otro.name}, de ${pregunta.otro.kind === 'cardio' ? 'cardio' : 'fuerza'}`,
              'No se pueden juntar.',
            )}
            {cancelar('Otro nombre')}
          </>
        )}

        {vista === 'borrar' && (
          <>
            {cabeza(
              pregunta.suyo.set_count
                ? `¿Borrar ${pregunta.suyo.name} y ${pregunta.suyo.set_count === 1 ? 'su serie' : `sus ${pregunta.suyo.set_count} series`}?`
                : `¿Borrar ${pregunta.suyo.name}?`,
              `${pregunta.suyo.set_count ? 'De todos tus entrenos. ' : ''}No se puede deshacer.`,
            )}
            {malo}
            <button
              type="button"
              className="ent-ej-boton es-peligro"
              disabled={enviando}
              onClick={() => mandar(() => onBorrar(pregunta.suyo))}
            >
              Borrar
            </button>
            {conHoy && (
              <button type="button" className="ent-ej-boton" disabled={enviando} onClick={onQuitar}>
                Solo de este entreno
              </button>
            )}
            {cancelar()}
          </>
        )}
      </div>
    </Sheet>
  )
}
