import { useState } from 'react'

import { FASES } from './fases.js'
import { formatAmount, formatMacro, measureLabel, slotLabel } from './food.js'

// Comida con el diseño nuevo (E4.2, #474; docs/rediseno.md §4). Las piezas que
// se eligieron en el canvas «Sistema de diseño Fitit» el 2026-12-12 y que
// DESIGN.md describe en «El sistema» → «Comida»: el número con la fase bajo el
// título y una raya del día (C), la semana con cada día contra su objetivo
// (C), la toma en dos líneas (A) y lo de siempre en una fila (B).

// La meta del perfil, dicha como fase. Hasta E4.5 no hay «semana 2».
// Con el mismo nombre que en Resumen y Tú (#477): «Volumen», no «Subir».

const kcal = (v) => formatMacro(v == null ? null : Math.abs(v))

// Lo de arriba: «Comida», la fase, y un número. El desglose, al tocarlo.
// Sin día todavía (cargando, o no ha llegado), sólo el título: es el mismo
// nodo antes y después, así que no parpadea ni se anuncia dos veces.
export function CabeceraNueva({ day, isToday, onDesglose }) {
  if (!day) {
    return (
      <header className="comida-cabecera">
        <h1 className="rep-titulo comida-titulo">Comida</h1>
      </header>
    )
  }
  const fase = FASES[day.goal]
  const target = day.target_kcal ?? null
  const comido = day.totals?.kcal ?? null
  const queda = day.remaining_kcal ?? null
  let cifra
  let palabra
  if (target == null) {
    cifra = kcal(comido)
    palabra = isToday ? 'kcal hoy' : 'kcal ese día'
  } else if (queda != null && queda < 0) {
    cifra = kcal(queda)
    palabra = 'kcal por encima'
  } else {
    // `null` es que algo del día no tiene kcal: «—», nunca 0 (CLAUDE.md).
    cifra = kcal(queda)
    palabra = isToday ? 'kcal quedan' : 'kcal por debajo'
  }
  const lleno = target && comido != null ? Math.min(comido / target, 1) : 0
  return (
    <header className="comida-cabecera">
      <h1 className="rep-titulo comida-titulo">Comida</h1>
      {fase && <p className="comida-fase">{fase}</p>}
      <button type="button" className="comida-numero" aria-label="Ver las cifras del día" onClick={onDesglose}>
        <span className="comida-numero-linea">
          <span className="comida-cifra">{cifra}</span> <span className="comida-palabra">{palabra}</span>
        </span>
        {target != null && (
          <span className="comida-raya" role="img" aria-label={`${kcal(comido)} de ${kcal(target)} kcal`}>
            <span className="comida-raya-lleno" style={{ width: `${lleno * 100}%` }} />
          </span>
        )}
      </button>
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
            <span className="comida-dia-num" aria-hidden="true">
              {f.getDate()}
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
export function IconoFamilia({ familia, previsto = false, pequeno = false, dibujo = null }) {
  const f = DIBUJOS[familia] ? familia : 'sin'
  return (
    <span
      className={`toma-icono familia-${f}${previsto ? ' is-previsto' : ''}${pequeno ? ' is-pequeno' : ''}`}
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

// El contenido de la fila de una toma: icono, nombre corto y medida. Nada a la
// derecha (rediseño §2c).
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

// «COMIDA · 14:20»: la hora de la primera toma. Sin kcal.
export function cabeceraDe(slot, entries) {
  const label = slotLabel(slot)
  if (!entries.length) return label
  const hora = new Date(entries[0].logged_at).toLocaleTimeString('es-ES', {
    hour: '2-digit',
    minute: '2-digit',
  })
  return `${label} · ${hora}`
}

// Añadir lo que no es lo de siempre. Una sola vez en la pantalla (2026-12-24).
export function OtraCosa({ onClick }) {
  return (
    <button type="button" className="toma toma-otra" onClick={onClick}>
      <span className="toma-otra-icono" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
          <circle cx="11" cy="11" r="6" />
          <path d="M20 20l-4.5-4.5" />
        </svg>
      </span>
      <span className="toma-nombre">Otra cosa…</span>
    </button>
  )
}

// Lo de siempre (opción B): una fila con lo que sueles tomar en esa comida y
// «Apuntar», que lo apunta todo de un toque. Tocar la fila la despliega en sus
// alimentos, cada uno apuntable por separado (dos toques para uno solo).
export function LoDeSiempre({ slot, items, ocupado, onApuntar }) {
  const [abierta, setAbierta] = useState(false)
  const nombre = (i) => i.short_name ?? i.name
  return (
    <li className="siempre" role="group" aria-label={`Lo de siempre en ${slotLabel(slot).toLowerCase()}`}>
      <div className="siempre-fila">
        <button
          type="button"
          className="toma siempre-toggle"
          aria-expanded={abierta}
          onClick={() => setAbierta((v) => !v)}
        >
          <span className="siempre-iconos" aria-hidden="true">
            {items.slice(0, 2).map((i) => (
              <IconoFamilia key={i.food_id} familia={i.familia} previsto pequeno />
            ))}
          </span>
          <span className="toma-texto">
            <span className="toma-nombre">Lo de siempre</span>
            <span className="siempre-lista">{items.map(nombre).join(' · ')}</span>
          </span>
        </button>
        <button type="button" className="siempre-apuntar" disabled={ocupado} onClick={() => onApuntar(items)}>
          Apuntar
        </button>
      </div>
      {abierta && (
        <ul className="siempre-items">
          {items.map((i) => (
            <li key={i.food_id}>
              <button
                type="button"
                className="toma"
                aria-label={`Apuntar ${nombre(i)}, ${medidaDe(i)}`}
                disabled={ocupado}
                onClick={() => onApuntar([i])}
              >
                <IconoFamilia familia={i.familia} previsto />
                <span className="toma-texto">
                  <span className="toma-nombre">{nombre(i)}</span>
                  <span className="toma-medida">{medidaDe(i)}</span>
                </span>
                <span className="siempre-mas" aria-hidden="true">
                  +
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </li>
  )
}
