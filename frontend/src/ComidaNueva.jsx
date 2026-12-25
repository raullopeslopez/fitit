import { useState } from 'react'

import { formatAmount, formatMacro, measureLabel, shiftDay, slotLabel } from './food.js'
import { IconoSemana } from './iconosNuevos.jsx'

// Las piezas de Comida: el día, una línea por comida (#524, DESIGN.md → «El
// sistema» → «Comida»). Cerrada, una comida es su nombre, sus kcal y un icono por
// alimento; abierta, sus alimentos. Vienen de E4.2 (#474) la semana, los iconos por
// familia y «Lo de siempre».

const DIAS = ['Domingo', 'Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado']

// «Hoy», «Ayer», «Domingo 20».
export function tituloDia(dayIso, hoyIso) {
  if (dayIso === hoyIso) return 'Hoy'
  if (dayIso === shiftDay(hoyIso, -1)) return 'Ayer'
  const f = fecha(dayIso)
  return `${DIAS[f.getDay()]} ${f.getDate()}`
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

// Lo de arriba: el día, un número y la proteína. El desglose, al tocarlo.
// Sin día todavía (cargando, o no ha llegado), sólo el título: es el mismo
// nodo antes y después, así que no parpadea ni se anuncia dos veces.
export function CabeceraNueva({ titulo, day, isToday, onDesglose, onSemana = null }) {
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
        <h1 className="rep-titulo comida-titulo">{titulo}</h1>
        {onSemana && (
          <button type="button" className="comida-plan" aria-label="Semana y compra" onClick={onSemana}>
            <IconoSemana />
          </button>
        )}
      </div>
      {day && (
        <button type="button" className="comida-numero" aria-label="Ver las cifras del día" onClick={onDesglose}>
          <span className="comida-numero-linea">
            <span className="comida-cifra">{cifra}</span> <span className="comida-palabra">{palabra}</span>
          </span>
          {target != null && (
            <span className="comida-raya" role="img" aria-label={`${kcal(comido)} de ${kcal(target)} kcal`}>
              <span className="comida-raya-lleno" style={{ width: `${lleno * 100}%` }} />
            </span>
          )}
          {proteina && <span className="comida-proteina">{proteina}</span>}
        </button>
      )}
    </header>
  )
}

const LETRAS = ['D', 'L', 'M', 'X', 'J', 'V', 'S']
const NOMBRES = ['domingo', 'lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado']
const fecha = (iso) => new Date(`${iso}T12:00:00`)

// La semana: una barra por día, cada una dentro de la caja de **su** objetivo.
// Lo que pasa de la caja asoma por encima, en el mismo gris: sin rojo, sin
// juicio (rediseño §2, principio 4). El día que miras, en tinta.
export function SemanaNueva({ semana, dayIso, onPick }) {
  if (!semana?.length) return null
  const escala = Math.max(...semana.map((d) => d.target_kcal ?? d.kcal ?? 0), 1)
  return (
    <div className="comida-semana" role="group" aria-label="Esta semana">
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
// `clave` lo sigue de la línea de su comida a su fila (movimientoComidas.js).
export function IconoFamilia({ familia, previsto = false, dibujo = null, clave }) {
  const f = DIBUJOS[familia] ? familia : 'sin'
  return (
    <span
      className={`toma-icono familia-${f}${previsto ? ' is-previsto' : ''}`}
      data-icono={clave}
      aria-hidden="true"
    >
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
export function TomaContenido({ entry, provisional = false, clave }) {
  return (
    <>
      <IconoFamilia familia={entry.familia} clave={clave} />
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

function Flecha() {
  return (
    <svg className="comida-flecha" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M6 9l6 6 6-6" />
    </svg>
  )
}

// Una comida del día. Cerrada: nombre, kcal y sus iconos, sin nombres de alimento;
// el lector de pantalla sí los dice. Tocarla la abre en su sitio, con `children`.
// Las kcal son el subtotal del servidor: sin medir, «—».
export function FilaComida({ nombre, kcal: total, alimentos, iconos, abierta, onAbrir, children }) {
  const cifra = `${formatMacro(total ?? null)} kcal`
  return (
    <>
      <h2 className="comida-nombre-linea">
        <button
          type="button"
          className="comida-abre"
          aria-expanded={abierta}
          aria-label={abierta ? `${nombre}, ${cifra}` : `${nombre}, ${cifra}: ${alimentos.join(', ')}`}
          onClick={onAbrir}
        >
          <span className="comida-linea">
            <span className="comida-nombre">{nombre}</span>
            <span className="comida-kcal">{cifra}</span>
            <Flecha />
          </span>
          {!abierta && <span className="comida-iconos">{iconos}</span>}
        </button>
      </h2>
      {abierta && <ul className="toma-lista comida-dentro">{children}</ul>}
    </>
  )
}

// La comida que toca, todavía sin comer (#524): sus iconos en discontinuo y
// «Apuntar», que la registra entera de un toque. `origen` dice de dónde sale: «Lo
// de siempre» o «Como ayer». Tocar la fila enseña qué se va a apuntar.
export function FilaPrevista({ nombre, origen, alimentos, iconos, ocupado, onApuntar, children }) {
  const [abierta, setAbierta] = useState(false)
  return (
    <div role="group" aria-label={`${origen} en ${nombre.toLowerCase()}`}>
      <div className="comida-prevista">
        <button
          type="button"
          className="comida-abre"
          aria-expanded={abierta}
          aria-label={`${nombre}, ${origen.toLowerCase()}: ${alimentos.join(', ')}`}
          onClick={() => setAbierta((v) => !v)}
        >
          <span className="comida-linea">
            <span className="comida-nombre">{nombre}</span>
            <span className="comida-origen">{origen}</span>
          </span>
          <span className="comida-iconos">{iconos}</span>
        </button>
        <button type="button" className="siempre-apuntar" disabled={ocupado} onClick={onApuntar}>
          Apuntar
        </button>
      </div>
      {abierta && <ul className="toma-lista comida-dentro">{children}</ul>}
    </div>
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
// Añadir; el micrófono, el dictado. Sin voz no lo ofrece.
export function Casilla({ dia, onEscribir, onDictar = null, sinRed = false }) {
  const para = dia === 'Hoy' ? '' : ` para ${dia === 'Ayer' ? 'ayer' : `el ${dia.toLowerCase()}`}`
  return (
    <div className="comida-casilla">
      <div className="comida-casilla-dentro">
        <button type="button" className="comida-casilla-texto" onClick={onEscribir}>
          {onDictar ? `Escribe o dicta${para}` : `Escribe qué has comido${para && para.replace(' para', '')}`}
        </button>
        {onDictar && (
          <button
            type="button"
            className="comida-casilla-micro"
            aria-label={sinRed ? 'Dictar necesita conexión' : 'Dictar'}
            disabled={sinRed}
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
