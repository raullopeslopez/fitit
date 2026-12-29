import { useRef, useState } from 'react'

import { CurvaPeso } from './CurvaPeso.jsx'
import { FASES, desdeLargo, diaLargo, formatKg, hoyIso, tramo } from './fases.js'
import { formatMacro } from './food.js'
import { formatIsoDayMonth } from './format.js'
import { IconoComida, IconoEntreno, IconoPasos } from './iconosNuevos.jsx'
import { ResumenSkeleton, useWaitFlag } from './Skeleton.jsx'
import { miles } from './steps.js'
import { useDedo } from './useDedo.js'
import { useResumen } from './useResumen.js'

// Resumen (#532): cómo voy, en unos segundos y sin leer una tabla. Manda la
// media del peso, con su dibujo; debajo, lo que la explica: comida, entreno y
// pasos de cuatro semanas. Hechos, sin juicio: nada se colorea por ir bien o mal.

// De qué se habla al decir el cambio. Lo que no se sabe no se dice.
function contraQue({ kg, change_kg: cambio, since, last }, fase) {
  if (kg == null) return last ? 'Con otra pesada tendrás tu media' : 'Aún no te has pesado'
  if (cambio == null) {
    if (since == null) return null
    if (!fase) return 'Tu primera media'
    return since <= fase.started_on ? 'Con esto empiezas la fase' : 'Tu primera media en esta fase'
  }
  const dia = diaLargo(since)
  if (Math.abs(cambio) < 0.05) return `Igual que el ${dia}`
  return `${formatKg(Math.abs(cambio))} ${cambio < 0 ? 'menos' : 'más'} que el ${dia}`
}

function deDonde({ kg, averaged, last }) {
  if (!last) return null
  const ultima = `última, ${formatKg(last.kg).replace(' kg', '')} el ${formatIsoDayMonth(last.measured_on)}`
  return kg == null ? `La ${ultima}` : `Media de ${averaged} pesadas · la ${ultima}`
}

// Pasar el dedo por la curva dice la media de ese día; tocar abre Cuerpo.
function Peso({ peso, fase, onIr }) {
  const { dia, gestos, acabaDeLeer } = useDedo()
  const leida = dia == null ? null : peso.weigh_ins[dia]
  const kg = leida ? leida.average_kg : peso.kg
  const linea = leida ? `${kg == null ? 'Sin' : 'Tu'} media el ${diaLargo(leida.measured_on)}` : contraQue(peso, fase)
  const pie = leida ? `Ese día pesaste ${formatKg(leida.kg).replace(' kg', '')}` : deDonde(peso)
  // Lo de ese día es más corto: sin guardar el alto, la curva se iría de debajo del dedo.
  const dicho = useRef(null)
  const alto = useRef(null)
  if (!leida) alto.current = null
  else alto.current ??= dicho.current?.getBoundingClientRect().height
  return (
    <button type="button" className="res-peso" onClick={() => acabaDeLeer() || onIr('cuerpo')}>
      <span ref={dicho} style={leida ? { minHeight: alto.current } : undefined}>
        <span className="res-cifra">
          <span className="res-num">{formatKg(kg).replace(' kg', '')}</span> kg
        </span>
        {linea && <span className="res-linea">{linea}</span>}
        {pie && <span className="res-pie">{pie}</span>}
      </span>
      <CurvaPeso pesadas={peso.weigh_ins} dia={dia} gestos={gestos} />
    </button>
  )
}

// Una barra por semana. Sin dato, sólo la raya: no es una semana de cero.
function Barras({ valores }) {
  const tope = Math.max(...valores.map((v) => v ?? 0), 1)
  return (
    <span className="res-barras" aria-hidden="true">
      {valores.map((v, i) => (
        <span key={i} className={v ? undefined : 'es-nada'} style={v ? { height: `${Math.max(4, Math.round((v / tope) * 30))}px` } : undefined} />
      ))}
    </span>
  )
}

function Fila({ a, icono, color, nombre, detalle, valores, cifra, unidad, onIr }) {
  return (
    <li>
      <button type="button" className="puerta res-fila" onClick={() => onIr(a)}>
        <span className={`puerta-icono puerta-icono-${color}`} aria-hidden="true">
          {icono}
        </span>
        <span className="puerta-texto">
          <span className="puerta-nombre">{nombre}</span>
          {detalle && <span className="puerta-detalle">{detalle}</span>}
        </span>
        <Barras valores={valores} />
        <span className="res-valor">
          <span className="puerta-cifra">{cifra}</span>
          <span className="puerta-detalle">{unidad}</span>
        </span>
        <span className="puerta-chevron" aria-hidden="true">
          ›
        </span>
      </button>
    </li>
  )
}

const enteros = (n) => (n === 0 ? 'Ningún día entero' : `${n} ${n === 1 ? 'día entero' : 'días enteros'}`)

function Semanas({ periodo: p, onIr }) {
  const titulo = p.days === 0 ? 'Desde hoy' : p.days < 28 ? `Desde el ${diaLargo(p.start)}` : 'Últimas 4 semanas'
  // Hoy no cuenta: el primer día de una fase no tiene nada que decir todavía.
  const manana = p.days === 0 ? 'Cuenta desde mañana' : null
  const antes = (v) => (v == null ? null : `Antes, ${miles(v)}`)
  return (
    <>
      <Cabecera>{titulo}</Cabecera>
      <ul className="rep-grupo res-semanas" aria-label={titulo}>
        <Fila
          a="comida"
          color="comida"
          icono={<IconoComida />}
          nombre="Comida"
          detalle={manana ?? enteros(p.full_days)}
          valores={p.weeks.map((s) => s.kcal_per_day)}
          cifra={formatMacro(p.kcal_per_day)}
          unidad="kcal al día"
          onIr={onIr}
        />
        <Fila
          a="entreno"
          color="entreno"
          icono={<IconoEntreno />}
          nombre="Entreno"
          detalle={manana ?? antes(p.previous_sessions)}
          valores={p.weeks.map((s) => s.sessions)}
          cifra={p.sessions ?? '—'}
          unidad={p.sessions === 1 ? 'entreno' : 'entrenos'}
          onIr={onIr}
        />
        <Fila
          a="cuerpo"
          color="cuerpo"
          icono={<IconoPasos />}
          nombre="Pasos"
          detalle={manana ?? antes(p.previous_steps_per_day)}
          valores={p.weeks.map((s) => s.steps_per_day)}
          cifra={p.steps_per_day == null ? '—' : miles(p.steps_per_day)}
          unidad="al día"
          onIr={onIr}
        />
      </ul>
    </>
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

function Cabecera({ children }) {
  return <h2 className="toma-cabecera rep-cabecera">{children}</h2>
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
            ['Entrenos', String(fase.sessions)],
            ...cruce(fase),
          ]}
        />
      )}
    </li>
  )
}

export function RepResumen({ onIr }) {
  const { resumen, estado, pedir } = useResumen()
  const esperando = useWaitFlag(!resumen && estado === 'cargando')
  const fase = resumen?.phase ?? null
  const reintentar = (
    <button type="button" className="entreno-enlace" onClick={pedir}>
      Reintentar
    </button>
  )
  return (
    <section className="rep res">
      <div className="res-cab">
        <h1 className="rep-titulo">Resumen</h1>
        {resumen && estado === 'sinred' && <p className="res-estado">Sin conexión</p>}
      </div>
      {resumen && estado === 'fallo' && <p className="entreno-estado">No se ha podido actualizar{reintentar}</p>}
      {!resumen && (estado === 'sinred' || estado === 'fallo') && (
        <div className="entreno-vacio">
          <p>{estado === 'sinred' ? 'Sin conexión' : 'No se ha podido cargar tu resumen'}</p>
          {reintentar}
        </div>
      )}
      {!resumen && esperando && <ResumenSkeleton />}
      {fase && (
        <p className="res-fase">
          {FASES[fase.kind]} · {fase.started_on === hoyIso() ? 'desde hoy' : desdeLargo(fase.started_on)}
        </p>
      )}
      {resumen && (
        <>
          <Peso peso={resumen.weight} fase={fase} onIr={onIr} />
          <Semanas periodo={resumen.period} onIr={onIr} />
          {resumen.previous.length > 0 && (
            <>
              <Cabecera>Fases anteriores</Cabecera>
              <ul className="rep-grupo" aria-label="Fases anteriores">
                {resumen.previous.map((f) => (
                  <Anterior key={f.started_on} fase={f} />
                ))}
              </ul>
            </>
          )}
        </>
      )}
    </section>
  )
}
