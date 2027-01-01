import { useEffect, useLayoutEffect, useRef, useState } from 'react'

import { formatAmount, formatMacro, measureLabel, shiftDay, slotLabel } from './food.js'
import { animar, quieto } from './muelles.js'
import { usePulsacion } from './usePulsacion.js'

// Las piezas de Comida: el día, una fila por comida (#524, #528; DESIGN.md → «El
// sistema» → «Comida»). Cerrada, una comida es lo que llevaba y sus kcal;
// abierta, sus alimentos con su icono y su medida. Vienen de E4.2 (#474) la semana, los iconos por
// familia y «Lo de siempre».

const DIAS = ['Domingo', 'Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado']

// «Domingo 20»: la fecha, tal cual.
export function fechaDia(dayIso) {
  const f = fecha(dayIso)
  return `${DIAS[f.getDay()]} ${f.getDate()}`
}

// «Hoy», «Ayer», «Domingo 20».
export function tituloDia(dayIso, hoyIso) {
  if (dayIso === hoyIso) return 'Hoy'
  if (dayIso === shiftDay(hoyIso, -1)) return 'Ayer'
  return fechaDia(dayIso)
}

const kcal = (v) => formatMacro(v == null ? null : Math.abs(v))

// La proteína, en la segunda línea. Lo que falta lo resta el servidor, que a ese
// único efecto cuenta lo desconocido como no comido; aquí un total sin medir se
// escribe «—» (CLAUDE.md: NULL no es 0).
function lineaProteina(day, isToday, pasado) {
  if (day.target_protein == null || day.remaining_protein == null) return null
  const queda = Math.round(day.remaining_protein)
  const g = day.totals?.protein == null && day.entries?.length ? '—' : Math.abs(queda)
  if (g !== '—' && queda < 0) return `${g} g de proteína por encima`
  if (!isToday) return `${g} g de proteína por debajo`
  return pasado ? `Quedan ${g} g de proteína` : `y ${g} g de proteína`
}

// La cifra grande. Si cambia estando delante —vuelves del chat, borras algo—
// rueda hasta la nueva; la de otro día, o la que pasa de «quedan» a «por encima»,
// sale puesta: entre las dos no hay cifras que sean verdad. `de` dice de cuál es.
function Cifra({ texto, de: cual }) {
  const el = useRef(null)
  const antes = useRef({ texto, cual })
  useLayoutEffect(() => {
    const previo = antes.current
    antes.current = { texto, cual }
    const [de, a] = [Number(previo.texto), Number(texto)]
    const nodo = el.current
    if (previo.cual !== cual || de === a || Number.isNaN(de) || Number.isNaN(a)) return undefined
    if (typeof nodo.animate !== 'function' || quieto()) return undefined
    const t0 = performance.now()
    let id = 0
    const paso = (t) => {
      const x = Math.min(Math.max((t - t0) / 600, 0), 1)
      nodo.textContent = x < 1 ? String(Math.round(de + (a - de) * (1 - (1 - x) ** 3))) : texto
      if (x < 1) id = requestAnimationFrame(paso)
    }
    paso(t0)
    return () => {
      cancelAnimationFrame(id)
      nodo.textContent = texto
    }
  }, [texto, cual])
  return (
    <span ref={el} className="comida-cifra">
      {texto}
    </span>
  )
}

// Lo de arriba: el día, un número y la proteína. El desglose, al tocarlo.
// Sin día todavía (cargando, o no ha llegado), sólo el título: es el mismo
// nodo antes y después, así que no parpadea ni se anuncia dos veces.
// `enlace` es lo de la derecha: `{ texto, ir }`, o nada. Tocar la fecha saca la
// semana (`abierta`), que es como se va a otro día.
export function CabeceraNueva({ titulo, dia, day, isToday, onDesglose, enlace = null, abierta = false, onFecha }) {
  const target = day?.target_kcal ?? null
  const comido = day?.totals?.kcal ?? null
  const queda = day?.remaining_kcal ?? null
  const pasado = queda != null && queda < 0
  let cifra
  let palabra
  if (target == null) {
    cifra = kcal(comido)
    palabra = isToday ? 'kcal hoy' : 'kcal ese día'
  } else if (pasado) {
    cifra = kcal(queda)
    palabra = 'kcal por encima'
  } else {
    // `null` es que algo del día no tiene kcal: «—», nunca 0 (CLAUDE.md).
    cifra = kcal(queda)
    palabra = isToday ? 'kcal quedan' : 'kcal por debajo'
  }
  const lleno = target && comido != null ? Math.min(comido / target, 1) : 0
  const proteina = day && lineaProteina(day, isToday, pasado)
  return (
    <header className="comida-cabecera">
      <div className="comida-arriba">
        <h1 className="comida-titulo">
          <button type="button" aria-expanded={abierta} onClick={onFecha}>
            {titulo !== dia && <span className="visually-hidden">{titulo}, </span>}
            {dia}
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M5 9l7 7 7-7" />
            </svg>
          </button>
        </h1>
        {enlace && (
          <button type="button" className="comida-plan" onClick={enlace.ir}>
            {enlace.texto}
          </button>
        )}
      </div>
      {day && (
        <button type="button" className="comida-numero" aria-label="Ver las cifras del día" onClick={onDesglose}>
          <span className="comida-numero-linea">
            <Cifra texto={cifra} de={`${day.date} ${palabra}`} /> <span className="comida-palabra">{palabra}</span>
          </span>
          {proteina && <span className="comida-proteina">{proteina}</span>}
          {target != null && (
            <span className="comida-raya" role="img" aria-label={`${kcal(comido)} de ${kcal(target)} kcal`}>
              <span className="comida-raya-lleno" style={{ width: `${lleno * 100}%` }} />
            </span>
          )}
        </button>
      )}
    </header>
  )
}

const LETRAS = ['D', 'L', 'M', 'X', 'J', 'V', 'S']
const NOMBRES = ['domingo', 'lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado']
const fecha = (iso) => new Date(`${iso}T12:00:00`)

const MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']

// «Semana del 18 al 24 de agosto», «Semana del 29 de noviembre al 5 de diciembre».
function nombreSemana(semana) {
  const [de, a] = [fecha(semana[0].date), fecha(semana.at(-1).date)]
  const mes = de.getMonth() === a.getMonth() ? '' : ` de ${MESES[de.getMonth()]}`
  return `Semana del ${de.getDate()}${mes} al ${a.getDate()} de ${MESES[a.getMonth()]}`
}

// Cuánto hay que deslizar la semana para pasarla.
const PASA_SEMANA = 48

// La semana: una barra por día, cada una dentro de la caja de **su** objetivo.
// Lo que pasa de la caja asoma por encima, en el mismo gris: sin rojo, sin
// juicio (rediseño §2, principio 4). El día que miras, en limón. La flecha y
// deslizar la llevan hacia atrás; deslizar al revés, hacia hoy (#528).
export function SemanaNueva({ semana, dayIso, esActual = true, onPick, onPasar }) {
  const tira = useRef(null)
  const fin = semana?.at(-1)?.date
  const antes = useRef(fin)
  const desde = useRef(null)
  const deslizado = useRef(false)
  useLayoutEffect(() => {
    const previo = antes.current
    antes.current = fin
    // Un día arriba o abajo es que ha amanecido, no que se haya pasado la semana.
    if (!previo || !fin || shiftDay(previo, 1) === fin || previo === fin) return
    animar(tira.current, [{ opacity: 0, transform: `translateX(${fin < previo ? -40 : 40}%)` }, { opacity: 1, transform: 'none' }])
  }, [fin])
  if (!semana?.length) return null
  const escala = Math.max(...semana.map((d) => d.target_kcal ?? d.kcal ?? 0), 1)
  const soltar = () => {
    desde.current = null
  }
  return (
    <div className="comida-tira">
      <button type="button" className="comida-atras" aria-label="Semana anterior" onClick={() => onPasar(-1)}>
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M15 5l-7 7 7 7" />
        </svg>
      </button>
      <div
        ref={tira}
        className="comida-semana"
        role="group"
        aria-label={esActual ? 'Esta semana' : nombreSemana(semana)}
        onPointerDown={(ev) => {
          desde.current = ev.clientX
          deslizado.current = false
        }}
        onPointerMove={(ev) => {
          if (desde.current == null) return
          const dx = ev.clientX - desde.current
          if (Math.abs(dx) < PASA_SEMANA) return
          soltar()
          deslizado.current = true
          if (dx > 0 || !esActual) onPasar(dx > 0 ? -1 : 1)
        }}
        onPointerUp={soltar}
        onPointerCancel={soltar}
        onClickCapture={(ev) => {
          // El dedo que ha pasado la semana no elige el día que tenía debajo.
          if (!deslizado.current) return
          deslizado.current = false
          ev.stopPropagation()
        }}
      >
        {semana.map((d) => {
          const f = fecha(d.date)
          const ref = d.target_kcal ?? escala
          const lleno = d.kcal == null ? 0 : d.kcal / ref
          const es = d.date === dayIso
          const cifras =
            d.kcal == null
              ? 'sin datos'
              : `${formatMacro(d.kcal)}${d.target_kcal != null ? ` de ${formatMacro(d.target_kcal)}` : ''} kcal`
          return (
            <button
              key={d.date}
              type="button"
              className={`comida-dia${es ? ' is-actual' : ''}`}
              aria-current={es ? 'date' : undefined}
              aria-label={`${NOMBRES[f.getDay()]} ${f.getDate()}: ${cifras}`}
              onClick={() => onPick(d.date)}
            >
              <span className="comida-dia-caja" aria-hidden="true">
                <span className="comida-dia-barra" style={{ height: `${Math.min(lleno, 1.2) * 100}%` }} />
              </span>
              <span className="comida-dia-letra" aria-hidden="true">
                {LETRAS[f.getDay()]}
              </span>
            </button>
          )
        })}
      </div>
    </div>
  )
}

// El dibujo de cada familia, en trazo (DESIGN.md → Iconos con color por familia).
const DIBUJOS = {
  pan: 'M5 11a4 4 0 0 1 2-7h10a4 4 0 0 1 2 7v8a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1z',
  grasa: 'M12 3c3 4 6 7 6 11a6 6 0 0 1-12 0c0-4 3-7 6-11z',
  bebida: 'M4 8h12v6a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5zM16 10h2a2 2 0 0 1 0 4h-2',
  proteina: 'M15 4a5 5 0 0 1 3 9l-6 6a3 3 0 0 1-4-4l1-1-2-2a2 2 0 1 1 3-3l2 2 1-1a5 5 0 0 1 2-6z',
  verdura: 'M5 19c0-9 6-14 14-14 0 8-5 14-14 14zM5 19l8-8',
  sin: 'M12 5a7 7 0 1 1 0 14a7 7 0 1 1 0-14zM12 9a3 3 0 1 1 0 6a3 3 0 1 1 0-6z',
}

// `dibujo` cambia el trazo sin cambiar el color: la cazuela de un plato (#503)
// lleva el gris de «sin familia».
export function IconoFamilia({ familia, previsto = false, dibujo = null }) {
  const f = DIBUJOS[familia] ? familia : 'sin'
  return (
    <span className={`toma-icono familia-${f}${previsto ? ' is-previsto' : ''}`} aria-hidden="true">
      <svg viewBox="0 0 24 24" fill="none" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
        <path d={dibujo ?? DIBUJOS[f]} />
      </svg>
    </span>
  )
}

// «2 cdas», «1 vaso», «290 g»: sólo la medida. Lo estimado, con «≈».
export function medidaDe(item) {
  const count = item.measure_count ?? null
  const base = item.measure ? measureLabel(item.measure, count ?? 1) : formatAmount(item.grams)
  const estimada = item.quantity_estimated === true || item.entry_source === 'estimated'
  return estimada ? `≈ ${base}` : base
}

// El contenido de la fila de una toma: icono, nombre corto y medida.
export function TomaContenido({ entry, provisional = false }) {
  return (
    <>
      <IconoFamilia familia={entry.familia} />
      <span className="toma-texto">
        <span className="toma-nombre">{entry.short_name ?? entry.food_name}</span>
        <span className="toma-medida">
          {medidaDe(entry)}
          {provisional && <span className="toma-nota"> · provisional</span>}
        </span>
      </span>
    </>
  )
}

// «›»: se abre. Va pegada a la última palabra; abierta, apunta abajo.
function Flecha() {
  return (
    <svg className="comida-flecha" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M9 5l7 7-7 7" />
    </svg>
  )
}

// Con la última palabra: si no caben las dos, bajan juntas.
export function ConFlecha({ texto }) {
  const corte = texto.lastIndexOf(' ') + 1
  return (
    <>
      {texto.slice(0, corte)}
      <span className="comida-fin">
        {texto.slice(corte)}
        <Flecha />
      </span>
    </>
  )
}

// Qué comida es, por su momento del día: el sol sale, está arriba, la taza, la luna.
const MOMENTOS = {
  desayuno: 'M3 18h18M7 18a5 5 0 0 1 10 0M12 6v3M4.5 11l1.6 1.4M19.5 11l-1.6 1.4',
  comida: 'M12 8a4 4 0 1 0 0 8a4 4 0 1 0 0-8zM12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4',
  snack: 'M5 9h11v5a5 5 0 0 1-5 5h-1a5 5 0 0 1-5-5zM16 10.5h1.5a2.3 2.3 0 0 1 0 4.6H16M8.5 3.5v2M12.5 3.5v2',
  cena: 'M20 14.5A8.5 8.5 0 1 1 9.5 4a6.8 6.8 0 0 0 10.5 10.5z',
}
export function Momento({ slot }) {
  return (
    <svg className="comida-momento" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={MOMENTOS[slot] ?? 'M6 12h.01M12 12h.01M18 12h.01'} />
    </svg>
  )
}

// Qué llevaba la comida, a todo lo ancho y sin cortar. Lo que está sin medir va
// delante y en tinta: es por lo que las kcal dicen «—».
const sinMedirTexto = (nombres) =>
  `${nombres.length > 1 ? `${nombres.slice(0, -1).join(', ')} y ${nombres.at(-1)}` : nombres[0]} sin medir.`

// Cerrada, la fila es lo que comiste; de qué comida es lo dice su icono. Abierta, su nombre.
export function ComidaCerrada({ slot, nombre, kcal: total, sinMedir = [], nombres, abierta = false }) {
  return (
    <span className="comida-linea">
      <Momento slot={slot} />
      <span className="comida-texto">
        {abierta ? (
          <span className="comida-nombre">
            <ConFlecha texto={nombre} />
          </span>
        ) : (
          <span className="comida-nombre visually-hidden">{nombre}</span>
        )}
        {!abierta && (
          <span className="comida-que">
            {sinMedir.length > 0 && (
              <b>{nombres.length ? sinMedirTexto(sinMedir) : <ConFlecha texto={sinMedirTexto(sinMedir)} />}</b>
            )}
            {sinMedir.length > 0 && nombres.length > 0 && ' '}
            {nombres.length > 0 && <ConFlecha texto={nombres.join(', ')} />}
          </span>
        )}
      </span>
      <span className="comida-kcal">{formatMacro(total ?? null)} kcal</span>
    </span>
  )
}

// «Deshacer», donde estaba «Apuntar». Se va solo, y queda el dato.
function DeshacerFila({ texto, onDeshacer, onFin, ms = 5000 }) {
  const fin = useRef(onFin)
  fin.current = onFin
  useEffect(() => {
    const t = setTimeout(() => fin.current(), ms)
    return () => clearTimeout(t)
  }, [ms])
  return (
    <>
      <span className="visually-hidden" role="status">
        {texto}
      </span>
      <button type="button" className="comida-deshacer" onClick={onDeshacer}>
        Deshacer
      </button>
    </>
  )
}

// Una comida del día. Tocarla la abre en su sitio, con `children`; mantenerla
// pulsada saca su menú. Las kcal son el subtotal del servidor: sin medir, «—».
// `reciente`, recién apuntada: `{ texto, onDeshacer, onFin }` en vez de sus kcal.
export function FilaComida({ slot, nombre, kcal: total, sinMedir, nombres, abierta, reciente = null, onAbrir, onMenu, acciones, children }) {
  const pulsacion = usePulsacion(onAbrir, onMenu)
  const linea = useRef(null)
  const recien = reciente != null
  // Recién apuntada, la línea en negrita encoge hasta ser una más.
  useLayoutEffect(() => {
    if (!recien) return
    animar(linea.current?.querySelector('.comida-que'), [{ transform: 'translateY(6px) scale(1.176)' }, { transform: 'none' }], { ms: 400 })
  }, [recien])
  const cifra = `${formatMacro(total ?? null)} kcal`
  const que = [sinMedir.length ? sinMedirTexto(sinMedir) : '', nombres.join(', ')].filter(Boolean).join(' ')
  return (
    <div ref={linea} className={`comida-fila${reciente ? ' es-reciente' : ''}`}>
      <h2 className="comida-nombre-linea">
        <button
          type="button"
          className="comida-abre"
          aria-expanded={abierta}
          aria-label={abierta ? `${nombre}, ${cifra}` : `${nombre}, ${cifra}: ${que}`}
          {...pulsacion}
        >
          <ComidaCerrada slot={slot} nombre={nombre} kcal={total} sinMedir={sinMedir} nombres={nombres} abierta={abierta} />
        </button>
      </h2>
      {abierta && (
        <div className="comida-dentro">
          <ul className="toma-lista">{children}</ul>
          <div className="comida-acciones">
            {acciones.map(({ texto, hacer, peligro }) => (
              <button key={texto} type="button" className={peligro ? 'es-peligro' : undefined} onClick={hacer}>
                {texto}
              </button>
            ))}
          </div>
        </div>
      )}
      {reciente && <DeshacerFila {...reciente} />}
    </div>
  )
}

// La comida que toca, todavía sin comer (#524): una línea más del día, en
// negrita, con «Apuntar» donde las demás llevan sus kcal. Es el plato del plan
// (`plan`, con sus kcal) o, sin plan, lo de siempre. Tocarla enseña lo que lleva.
export function FilaPrevista({ slot, nombre, alimentos, plan = false, kcal: total = null, ocupado, onAbrir, onApuntar, children }) {
  const [abierta, setAbierta] = useState(false)
  const que = alimentos.join(', ')
  const cifra = `${formatMacro(total)} kcal`
  return (
    <div role="group" aria-label={`${plan ? 'Del plan' : 'Lo de siempre'} en ${nombre.toLowerCase()}`}>
      <div className="comida-prevista">
        <button
          type="button"
          className="comida-abre"
          aria-expanded={abierta}
          aria-label={plan ? `${nombre}, del plan: ${que}, ${cifra}` : `${nombre}, lo de siempre: ${que}`}
          onClick={() => {
            if (!abierta) onAbrir?.()
            setAbierta(!abierta)
          }}
        >
          <span className="comida-linea">
            <Momento slot={slot} />
            <span className="comida-texto">
              <span className="comida-que">
                <ConFlecha texto={que} />
              </span>
              <span className="comida-sub">
                <span className="comida-nombre">{nombre}</span> · {plan ? cifra : 'lo de siempre'}
              </span>
            </span>
          </span>
        </button>
        <button type="button" className="siempre-apuntar" disabled={ocupado} onClick={onApuntar}>
          Apuntar
        </button>
      </div>
      {abierta && <ul className="toma-lista comida-dentro">{children}</ul>}
    </div>
  )
}

// Un ingrediente del plato del plan: lo que se va a apuntar, para leerlo.
export function PlanItem({ item }) {
  return (
    <li>
      <span className="toma">
        <span className="toma-texto">
          <span className="toma-nombre">{item.food_name}</span>
          <span className="toma-medida">{item.measure ?? formatAmount(item.grams)}</span>
        </span>
      </span>
    </li>
  )
}

// Uno solo de «Lo de siempre»: dos toques, la fila y su «+».
export function SiempreItem({ item, ocupado, onApuntar }) {
  const nombre = item.short_name ?? item.name
  return (
    <li>
      <button
        type="button"
        className="toma"
        aria-label={`Apuntar ${nombre}, ${medidaDe(item)}`}
        disabled={ocupado}
        onClick={onApuntar}
      >
        <IconoFamilia familia={item.familia} previsto />
        <span className="toma-texto">
          <span className="toma-nombre">{nombre}</span>
          <span className="toma-medida">{medidaDe(item)}</span>
        </span>
        <span className="siempre-mas" aria-hidden="true">
          +
        </span>
      </button>
    </li>
  )
}

// La casilla, fija sobre la barra de pestañas y una sola en la pantalla: abre
// Añadir; el micrófono, el dictado. Sin voz no lo ofrece. Sin red dice por qué
// no se toca. A su izquierda, «Recetas» (#530): leer no necesita red.
export function Casilla({ dia, onEscribir, onDictar = null, sinRed = false, onRecetas }) {
  const para = dia === 'Hoy' ? '' : ` para ${dia === 'Ayer' ? 'ayer' : `el ${dia.toLowerCase()}`}`
  return (
    <div className="comida-casilla">
      <div className="comida-casilla-dentro">
        <button type="button" className="comida-casilla-texto" disabled={sinRed} onClick={onEscribir}>
          {sinRed ? 'Apuntar necesita conexión' : `Añadir algo más${para}`}
        </button>
        {/* Sin red se leen las guardadas; con ella, están dentro de «Añadir algo más». */}
        {sinRed && (
          <button type="button" className="comida-casilla-recetas" onClick={onRecetas}>
            Recetas
          </button>
        )}
        {!sinRed && onDictar && (
          <button
            type="button"
            className="comida-casilla-micro"
            aria-label="Dictar"
            onClick={onDictar}
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <rect x="9" y="3" width="6" height="11" rx="3" />
              <path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21" />
            </svg>
          </button>
        )}
      </div>
    </div>
  )
}
