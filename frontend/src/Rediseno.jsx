import { useEffect, useState } from 'react'

import { listDays } from './api.js'
import Comida from './Comida.jsx'
import Days from './Days.jsx'
import { PorMusculo, Records, SeguirEntreno } from './EntrenoNuevo.jsx'
import { foodDayIso } from './food.js'
import PlanPantalla from './PlanPantalla.jsx'
import Progress from './Progress.jsx'

// Diseño nuevo, E4.1 (#473): las cuatro pestañas Resumen · Entreno · Comida ·
// Tú con las pantallas de hoy **recolocadas, sin rediseñarlas** (docs/rediseno.md
// §3 y §7; cada fila de docs/rediseno-mapa.md tiene aquí su sitio). El rediseño
// de cada una llega en su apartado (E4.2–E4.5).

// Las pestañas, en orden, y los detalles que cuelgan de cada una: un detalle
// enciende la pestaña de la que sale, y tocarla vuelve a su raíz.
export const PESTANAS = ['resumen', 'entreno', 'comida', 'tu']
const DETALLES = { cuerpo: 'resumen', semana: 'comida', musculos: 'entreno', ejercicio: 'entreno' }

export function pestanaDe(vista) {
  return DETALLES[vista] ?? vista
}

// Resumen, de momento, mínimo: una puerta por dominio. Las cifras de cada
// puerta y «Conocerte» son su rediseño (E4.5).
const PUERTAS = [
  { a: 'entreno', nombre: 'Entreno', detalle: 'Seguir o empezar, récords y todos tus entrenos', icono: <IconoEntreno /> },
  { a: 'comida', nombre: 'Comida', detalle: 'El día, lo de siempre y la semana del plan', icono: <IconoComida /> },
  { a: 'cuerpo', nombre: 'Cuerpo', detalle: 'Peso, pasos y días que te cuidaste', icono: <IconoCuerpo /> },
]

export function RepResumen({ onIr }) {
  return (
    <section className="rep">
      <h1 className="rep-titulo">Resumen</h1>
      <ul className="rep-grupo" aria-label="Tus apartados">
        {PUERTAS.map((p) => (
          <li key={p.a}>
            <button type="button" className="puerta" onClick={() => onIr(p.a)}>
              <span className={`puerta-icono puerta-icono-${p.a}`} aria-hidden="true">
                {p.icono}
              </span>
              <span className="puerta-texto">
                <span className="puerta-nombre">{p.nombre}</span>
                <span className="puerta-detalle">{p.detalle}</span>
              </span>
              <span className="puerta-chevron" aria-hidden="true">
                ›
              </span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}

// El detalle de la puerta Cuerpo (mapa, «Por decidir» 1 y 2): la sección
// Cuerpo de Progreso tal cual —peso, pasos de siete días, días cuidados—.
export function RepCuerpo({ onVolver }) {
  return (
    <section className="rep">
      <Volver a="Resumen" onClick={onVolver} />
      <Progress partes={['cuerpo']} titulo="Cuerpo" initialTab="ritmo" />
    </section>
  )
}

// Entreno (E4.4, #476; DESIGN.md → «Diseño nuevo: Entreno»): «Seguir» o
// «Empezar» arriba (15B), una lista por músculo y los récords (16C) y todos tus
// entrenos (14C). Los detalles —un músculo, un ejercicio— cuelgan de la pestaña
// como Cuerpo del Resumen: `onIr('musculos', grupo)`, `onIr('ejercicio', nombre)`.
export function RepEntreno({ onTrain, onOpenWorkout, onIr }) {
  const [days, setDays] = useState(null)
  useEffect(() => {
    let vivo = true
    Promise.resolve()
      .then(() => listDays())
      .then((d) => vivo && setDays(d ?? []))
      .catch(() => vivo && setDays([]))
    return () => {
      vivo = false
    }
  }, [])
  const hoy = foodDayIso()
  return (
    <section className="rep entreno-nuevo">
      <h1 className="rep-titulo">Entreno</h1>
      <SeguirEntreno days={days} hoy={hoy} onTrain={onTrain} />
      {days && days.length > 0 && (
        <>
          <PorMusculo
            days={days}
            hoy={hoy}
            onAbrir={(g) => onIr('musculos', g)}
            onVerTodos={() => onIr('musculos')}
          />
          <Records days={days} onAbrir={(n) => onIr('ejercicio', n)} onVerTodos={() => onIr('ejercicio')} />
        </>
      )}
      <Days onOpenWorkout={onOpenWorkout} titulo="Todos tus entrenos" anidada nuevo />
    </section>
  )
}

// Los detalles de Entreno: las secciones de Progreso tal cual, con su vuelta.
// «Por músculo» abre en la fila tocada (su calendario y su última sesión);
// «Ejercicio», en el tocado, o en el más entrenado sin ninguno.
export function RepMusculos({ grupo, onVolver }) {
  return (
    <section className="rep rep-detalle">
      <Volver a="Entreno" onClick={onVolver} />
      <Progress partes={['musculos']} titulo="Por músculo" initialTab="ritmo" ritmoAbierto={grupo} />
    </section>
  )
}

export function RepEjercicio({ nombre, onVolver }) {
  return (
    <section className="rep rep-detalle">
      <Volver a="Entreno" onClick={onVolver} />
      <Progress partes={['ejercicio']} titulo="Ejercicio" ejercicioInicial={nombre} />
    </section>
  )
}

// Comida: el día con el diseño nuevo (E4.2, #474; rediseño §4) y, al pie, la
// puerta a «Semana y compra». Sin «Entrenar»: su sitio es la pestaña Entreno.
// «Semana y compra» se ve siempre: el ajuste que enciende el plan aún no
// existe (E4.3).
export function RepComida({ onPlan, onSemana }) {
  return (
    <>
      <Comida nuevo onPlan={onPlan} />
      <ul className="rep-grupo rep-grupo-pie" aria-label="Más de Comida">
        <li>
          <button type="button" className="puerta" onClick={onSemana}>
            <span className="puerta-icono puerta-icono-semana" aria-hidden="true">
              <IconoSemana />
            </span>
            <span className="puerta-texto">
              <span className="puerta-nombre">Semana y compra</span>
              <span className="puerta-detalle">El plan de la semana, tus platos y la lista de la compra</span>
            </span>
            <span className="puerta-chevron" aria-hidden="true">
              ›
            </span>
          </button>
        </li>
      </ul>
    </>
  )
}

export function RepSemana({ inicial, onVolver }) {
  return (
    <section className="rep">
      <Volver a="Comida" onClick={onVolver} />
      <PlanPantalla key={inicial} inicial={inicial} />
    </section>
  )
}

function Volver({ a, onClick }) {
  return (
    <button type="button" className="rep-volver" aria-label={`Volver a ${a}`} onClick={onClick}>
      <span aria-hidden="true">‹</span> {a}
    </button>
  )
}

// La barra flotante de la base común (DESIGN.md → Diseño nuevo → Barra de
// pestañas): las cuatro con icono y nombre; la activa, con el tinte del acento.
export function BarraNueva({ navRef, vista, enEntreno, sube = false, onIr }) {
  const activa = enEntreno ? null : pestanaDe(vista)
  const tabs = [
    { key: 'resumen', label: 'Resumen', icon: <IconoResumen /> },
    { key: 'entreno', label: 'Entreno', icon: <IconoEntreno /> },
    { key: 'comida', label: 'Comida', icon: <IconoComida /> },
    { key: 'tu', label: 'Tú', icon: <IconoTu /> },
  ]
  return (
    <nav ref={navRef} className={`bottom-nav barra-nueva${sube ? ' is-sube' : ''}`} aria-label="Navegación principal">
      {tabs.map((tab) => (
        <button
          key={tab.key}
          type="button"
          className={`tab${activa === tab.key ? ' is-active' : ''}`}
          aria-current={activa === tab.key ? 'page' : undefined}
          onClick={() => onIr(tab.key)}
        >
          <span className="tab-ind" aria-hidden="true">
            {tab.icon}
          </span>
          <span className="tab-label">{tab.label}</span>
        </button>
      ))}
    </nav>
  )
}

function Trazo({ children }) {
  return (
    <svg
      width="22"
      height="22"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      {children}
    </svg>
  )
}

function IconoResumen() {
  return (
    <Trazo>
      <rect x="3.5" y="3.5" width="7" height="7" rx="2" />
      <rect x="13.5" y="3.5" width="7" height="7" rx="2" />
      <rect x="3.5" y="13.5" width="7" height="7" rx="2" />
      <rect x="13.5" y="13.5" width="7" height="7" rx="2" />
    </Trazo>
  )
}

function IconoEntreno() {
  return (
    <Trazo>
      <path d="M6.5 7v10M17.5 7v10M3.5 9.5v5M20.5 9.5v5M6.5 12h11" />
    </Trazo>
  )
}

function IconoComida() {
  return (
    <Trazo>
      <path d="M7 3v8M4.5 3v5a2.5 2.5 0 0 0 5 0V3M7 11v10M17 21V3c-2.2 1.2-3.5 3.8-3.5 7v3H17" />
    </Trazo>
  )
}

function IconoCuerpo() {
  return (
    <Trazo>
      <path d="M12 20.5s-7.5-4.6-7.5-10A4.3 4.3 0 0 1 12 7.6a4.3 4.3 0 0 1 7.5 2.9c0 5.4-7.5 10-7.5 10Z" />
    </Trazo>
  )
}

function IconoSemana() {
  return (
    <Trazo>
      <rect x="3.5" y="5" width="17" height="15" rx="3" />
      <path d="M3.5 10h17M8 3v4M16 3v4" />
    </Trazo>
  )
}

function IconoTu() {
  return (
    <Trazo>
      <circle cx="12" cy="8.5" r="3.8" />
      <path d="M4.5 20c1.2-3.6 4-5.2 7.5-5.2s6.3 1.6 7.5 5.2" />
    </Trazo>
  )
}
