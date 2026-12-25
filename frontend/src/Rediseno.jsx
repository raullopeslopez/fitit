import { useEffect, useState } from 'react'

import { listDays } from './api.js'
import CabeceraColor from './CabeceraColor.jsx'
import Comida from './Comida.jsx'
import Days from './Days.jsx'
import { PorMusculo, Records, SeguirEntreno } from './EntrenoNuevo.jsx'
import { foodDayIso } from './food.js'
import PlanPantalla from './PlanPantalla.jsx'
import Progress from './Progress.jsx'
import { IconoComida, IconoEntreno, IconoResumen, IconoSemana, IconoTu } from './iconosNuevos.jsx'
import { RepResumen } from './Resumen.jsx'

export { RepResumen }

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

// El detalle de la puerta Cuerpo (mapa, «Por decidir» 1 y 2): la sección
// Cuerpo de Progreso tal cual —peso, pasos de siete días, días cuidados—.
export function RepCuerpo({ onVolver }) {
  return (
    <section className="rep">
      <Volver a="Resumen" onClick={onVolver} />
      <Progress partes={['cuerpo']} titulo="Cuerpo" />
    </section>
  )
}

// Entreno (E4.4, #476; DESIGN.md → «El sistema» → «Entreno»): «Seguir» o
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
      <CabeceraColor tono="tomate" className="cabecera-entreno">
        <h1 className="rep-titulo">Entreno</h1>
        <SeguirEntreno days={days} hoy={hoy} onTrain={onTrain} />
      </CabeceraColor>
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
      <Days onOpenWorkout={onOpenWorkout} />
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
      <Progress partes={['musculos']} titulo="Por músculo" ritmoAbierto={grupo} />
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
export function RepComida({ onSemana }) {
  return (
    <>
      <Comida />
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

// La barra flotante de la base común (DESIGN.md → «El sistema» → Barra de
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
