import { useEffect, useState } from 'react'

import { getFoodDay, getPhases, getSteps, listBodyWeights, listDays } from './api.js'
import { FASES, desdeLargo, formatKg, hoyIso, sumarDias, tramo } from './fases.js'
import { foodDayIso, formatMacro } from './food.js'
import { formatIsoDayMonth } from './format.js'
import { IconoComida, IconoCuerpo, IconoEntreno } from './iconosNuevos.jsx'
import { formatSteps } from './steps.js'

// El Resumen del diseño nuevo (E4.5, #477; rediseño §3). Elegido en el canvas
// «Sistema de diseño Fitit» el 2026-12-12: las puertas en fila con su cifra a
// la derecha (17B) y «Conocerte» con las cifras de la fase a la vista (18B).
// Hechos, sin juicio: nada se colorea por ir bien o mal (rediseño §2.4).

// Lo que algo tarda en contestar no tumba la pantalla: cada pieza llega sola.
function usePedir(pedir) {
  const [dato, setDato] = useState(undefined)
  useEffect(() => {
    let vivo = true
    Promise.resolve()
      .then(pedir)
      .then((d) => vivo && setDato(d ?? null))
      .catch(() => vivo && setDato(null))
    return () => {
      vivo = false
    }
    // `pedir` se fija al montar: el Resumen se vuelve a montar al volver a él.
  }, [])
  return dato
}

function lunesIso(now = new Date()) {
  const hoy = hoyIso(now)
  return sumarDias(hoy, -((now.getDay() + 6) % 7))
}

// Sesiones de esta semana (lunes a hoy): entrenos con al menos una serie, como
// cuenta los días cuidados.
export function sesionesDeLaSemana(days, now = new Date()) {
  const desde = lunesIso(now)
  return (days ?? [])
    .filter((d) => d.date >= desde)
    .reduce((n, d) => n + (d.workouts ?? []).filter((w) => (w.sets ?? []).length > 0).length, 0)
}

function cifraComida(dia) {
  if (dia == null) return { detalle: 'Hoy', cifra: null }
  if (dia.target_kcal == null) return { detalle: 'Hoy', cifra: `${formatMacro(dia.totals?.kcal ?? null)} kcal` }
  const queda = dia.remaining_kcal
  if (queda != null && queda < 0) return { detalle: 'Por encima hoy', cifra: `${formatMacro(-queda)} kcal` }
  return { detalle: 'Quedan hoy', cifra: `${formatMacro(queda ?? null)} kcal` }
}

function Puerta({ a, nombre, detalle, cifra, icono, onIr }) {
  return (
    <li>
      <button type="button" className="puerta" onClick={() => onIr(a)}>
        <span className={`puerta-icono puerta-icono-${a}`} aria-hidden="true">
          {icono}
        </span>
        <span className="puerta-texto">
          <span className="puerta-nombre">{nombre}</span>
          {detalle && <span className="puerta-detalle">{detalle}</span>}
        </span>
        {cifra != null && <span className="puerta-cifra">{cifra}</span>}
        <span className="puerta-chevron" aria-hidden="true">
          ›
        </span>
      </button>
    </li>
  )
}

function Puertas({ onIr }) {
  const hoy = hoyIso()
  const days = usePedir(() => listDays())
  const dia = usePedir(() => getFoodDay(foodDayIso()))
  const pesos = usePedir(() => listBodyWeights())
  const pasos = usePedir(() => getSteps(hoy, hoy))

  const comida = cifraComida(dia)
  const ultimo = pesos?.[0] ?? null
  const pasosHoy = (pasos ?? []).find((p) => p.date === hoy)?.steps
  const detalleCuerpo =
    pasosHoy != null ? `${formatSteps(pasosHoy)} hoy` : ultimo ? `Pesado el ${formatIsoDayMonth(ultimo.measured_on)}` : 'Peso y pasos'

  return (
    <ul className="rep-grupo" aria-label="Tus apartados">
      <Puerta
        a="entreno"
        nombre="Entreno"
        detalle="Esta semana"
        cifra={days === undefined ? null : String(sesionesDeLaSemana(days))}
        icono={<IconoEntreno />}
        onIr={onIr}
      />
      <Puerta
        a="comida"
        nombre="Comida"
        detalle={comida.detalle}
        cifra={dia === undefined ? null : comida.cifra}
        icono={<IconoComida />}
        onIr={onIr}
      />
      <Puerta
        a="cuerpo"
        nombre="Cuerpo"
        detalle={detalleCuerpo}
        cifra={ultimo ? formatKg(ultimo.kg) : null}
        icono={<IconoCuerpo />}
        onIr={onIr}
      />
    </ul>
  )
}

const kcalDe = (v) => (v == null ? '—' : `${formatMacro(v)} kcal`)

function Cifras({ etiqueta, filas }) {
  return (
    <ul className="rep-grupo rep-cifras" aria-label={etiqueta}>
      {filas.map(([nombre, valor]) => (
        <li key={nombre} className="rep-cifra">
          <span className="rep-cifra-nombre">{nombre}</span>
          <span className="rep-cifra-valor">{valor}</span>
        </li>
      ))}
    </ul>
  )
}

function Cabecera({ children, cifra }) {
  return (
    <h2 className="toma-cabecera rep-cabecera">
      <span>{children}</span>
      {cifra && <span className="rep-cabecera-cifra">{cifra}</span>}
    </h2>
  )
}

const cruce = (f) => [
  ['Días que entrenas', kcalDe(f.kcal_training_days)],
  ['Días que no', kcalDe(f.kcal_rest_days)],
]

function Anterior({ fase }) {
  const [abierta, setAbierta] = useState(false)
  const nombre = FASES[fase.kind]
  return (
    <li className="rep-anterior">
      <button type="button" className="puerta rep-fila" aria-expanded={abierta} onClick={() => setAbierta((a) => !a)}>
        <span className="rep-cifra-nombre">
          {nombre} · {tramo(fase.started_on, fase.ended_on)}
        </span>
        <span className="rep-cifra-valor">{formatKg(fase.change_kg, { signo: true })}</span>
        <span className={`puerta-chevron${abierta ? ' is-abierta' : ''}`} aria-hidden="true">
          ›
        </span>
      </button>
      {abierta && (
        <Cifras
          etiqueta={`${nombre} en cifras`}
          filas={[
            ['Días', String(fase.days)],
            ['Kcal al día', formatMacro(fase.kcal_per_day ?? null)],
            ['Sesiones', String(fase.sessions)],
            ...cruce(fase),
          ]}
        />
      )}
    </li>
  )
}

function Conocerte({ fase, anteriores }) {
  // Hoy no cuenta en lo apuntado: el día sigue abierto (backend, `app/phases.py`).
  const cerrados = Math.max(fase.days - 1, 0)
  return (
    <>
      <Cabecera cifra={`${fase.days} ${fase.days === 1 ? 'día' : 'días'}`}>Tu fase en cifras</Cabecera>
      <Cifras
        etiqueta="Tu fase en cifras"
        filas={[
          ['Peso', formatKg(fase.change_kg, { signo: true })],
          ['Kcal al día', formatMacro(fase.kcal_per_day ?? null)],
          // El primer día no hay ningún día cerrado: «0 de 0» no dice nada.
          ...(cerrados > 0 ? [['Días apuntados', `${fase.logged_days} de ${cerrados}`]] : []),
          ['Sesiones', String(fase.sessions)],
        ]}
      />
      <Cabecera>Comida y entreno</Cabecera>
      <Cifras etiqueta="Comida y entreno" filas={cruce(fase)} />
      {anteriores.length > 0 && (
        <>
          <Cabecera>Fases anteriores</Cabecera>
          <ul className="rep-grupo" aria-label="Fases anteriores">
            {anteriores.map((f) => (
              <Anterior key={f.started_on} fase={f} />
            ))}
          </ul>
        </>
      )}
    </>
  )
}

export function RepResumen({ onIr }) {
  const fases = usePedir(() => getPhases())
  const actual = fases?.current ?? null
  return (
    <section className="rep">
      <h1 className="rep-titulo">Resumen</h1>
      {actual && (
        <p className="comida-fase rep-fase">
          {FASES[actual.kind]} · {desdeLargo(actual.started_on)}
        </p>
      )}
      <Puertas onIr={onIr} />
      {actual && <Conocerte fase={actual} anteriores={fases.previous ?? []} />}
    </section>
  )
}
