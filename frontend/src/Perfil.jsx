import { useState } from 'react'

import { acceptTarget, saveTargetProfile } from './api.js'
import { currentWeek, isDeload, toggleDeload } from './deload.js'
import FaseTu from './FaseTu.jsx'
import { formatRange } from './format.js'
import ObjetivoSheet, { conMiles } from './Objetivo.jsx'
import { REST_OPTIONS, getRestSeconds, setRestSeconds } from './prefs.js'
import { HojaRueda } from './Rueda.jsx'
import { miles } from './steps.js'
import { applyTheme, getThemePref, setThemePref } from './theme.js'
import { Sheet } from './ui'
import { useTu } from './useTu.js'
import { publishStepsGoal } from './widgetSummary.js'

const SEXOS = [
  ['male', 'Hombre'],
  ['female', 'Mujer'],
]
const DESCANSOS = REST_OPTIONS.map((s) => [s, s === 0 ? 'Sin' : `${s} s`])
const TEMAS = [
  ['system', 'Móvil'],
  ['light', 'Claro'],
  ['dark', 'Oscuro'],
]

// Lo que se corrige girando. `campo` es la columna que PATCH /targets recibe:
// viaja ella sola, así editar la altura no puede pisar lo que otro dispositivo
// cambió en el sexo. `partida` es sólo por dónde empieza la rueda cuando aún no
// hay dato: nada se guarda sin el botón. La meta va de lo mínimo a lo máximo
// que acepta el servidor.
const RUEDAS = {
  altura: {
    titulo: 'Altura', campo: 'height_cm', unidad: 'cm', min: 140, max: 220, paso: 1, partida: 170,
    nota: (p) => `Ahora, ${conComa(p.height_cm)} cm`,
  },
  pasos: {
    titulo: 'Meta de pasos', campo: 'steps_goal', unidad: 'pasos', min: 1000, max: 100000, paso: 500, medio: 2, partida: 10000,
    marca: (v) => `${v / 1000} mil`,
    nota: (p, propuesta) =>
      propuesta?.steps_per_day == null
        ? `Ahora, ${miles(p.steps_goal)}`
        : `Últimas 4 semanas, ${miles(propuesta.steps_per_day)} al día`,
  },
}

const conComa = (n) => String(n).replace('.', ',')

// «Gastas unas 2864 y quieres bajar 0,5 kg por semana»: de dónde sale lo que se
// propone, sin abrir nada. «Unas» si el gasto es estimado; medido, la cifra.
function porQue(perfil, propuesta) {
  if (propuesta.kcal == null) return propuesta.missing?.length ? `Falta: ${propuesta.missing.join(', ')}` : null
  if (propuesta.plan?.reached) return 'Has llegado a tu peso meta: te propongo mantener'
  if (propuesta.expenditure == null) return null
  const gasto = `Gastas ${propuesta.source === 'measured' ? '' : 'unas '}${conMiles(propuesta.expenditure)}`
  const ritmo = perfil.goal_rate ? ` ${conComa(perfil.goal_rate)} kg por semana` : ''
  const quieres = {
    cut: ` y quieres bajar${ritmo}`,
    maintain: ' y quieres mantenerte',
    gain: ` y quieres subir${ritmo}`,
  }[perfil.goal]
  const suelo = propuesta.floored ? '. Con ese ritmo saldría menos, pero no baja de 1.200 kcal' : ''
  return gasto + (quieres ?? '') + suelo
}

// `null` cuando no hay ninguno; uno suelto sin fijar es «—», nunca cero.
function macros(yo) {
  const tres = [
    ['Proteína', yo?.objetivo_proteina],
    ['Hidratos', yo?.objetivo_hidratos],
    ['Grasa', yo?.objetivo_grasa],
  ]
  if (tres.every(([, g]) => g == null)) return null
  return tres.map(([nombre, g]) => `${nombre} ${g == null ? '—' : `${Math.round(g)} g`}`).join(' · ')
}

/**
 * Tú (#537): qué fase llevas, cuánto te toca comer y todo lo que se corrige de
 * vez en cuando, en una pantalla. Lo que cabe en su fila se cambia en su fila;
 * la altura y la meta de pasos, con la rueda; el año, con el teclado.
 *
 * Sin conexión se ve lo último que se supo: lo que necesita al servidor se lee
 * y no se toca, y los ajustes, que son del móvil, siguen valiendo.
 */
export default function Perfil({ onLogout }) {
  const { perfil, yo, propuesta, fases, estado, pedir, pon } = useTu()
  // 'objetivo', 'anio', 'fuentes' o una clave de `RUEDAS`.
  const [hoja, setHoja] = useState(null)
  const [aceptando, setAceptando] = useState(false)
  // Lo último que no se pudo hacer: { donde, texto }.
  const [fallo, setFallo] = useState(null)

  const sinRed = estado === 'sinred'
  const p = perfil ?? {}
  const kcal = propuesta?.kcal ?? null
  const cerrar = () => setHoja(null)

  async function guardar(campo, valor) {
    setFallo(null)
    pon({ perfil: { ...p, [campo]: valor } })
    try {
      await saveTargetProfile({ [campo]: valor })
      // El widget de Android dibuja la barra contra este número.
      if (campo === 'steps_goal') publishStepsGoal(valor)
    } catch {
      pon({ perfil: p })
      setFallo({ donde: 'datos', texto: 'No se ha podido guardar' })
    }
    // Y se vuelve a preguntar: la propuesta depende de lo que se acaba de guardar.
    await pedir()
  }

  async function aceptar() {
    setFallo(null)
    setAceptando(true)
    try {
      await acceptTarget(kcal)
      pon({
        perfil: { ...p, objetivo_kcal: kcal },
        yo: propuesta.protein == null ? yo : {
          ...yo,
          objetivo_proteina: propuesta.protein,
          objetivo_hidratos: propuesta.carbs,
          objetivo_grasa: propuesta.fat,
        },
      })
    } catch {
      setFallo({ donde: 'objetivo', texto: 'No se ha podido aceptar' })
    }
    await pedir()
    setAceptando(false)
  }

  const rueda = RUEDAS[hoja]
  const deRueda = (clave) => {
    const { titulo, campo, unidad } = RUEDAS[clave]
    const valor = p[campo]
    const texto = clave === 'pasos' ? miles : conComa
    return (
      <Fila
        nombre={titulo}
        valor={perfil && (valor == null ? '—' : `${texto(valor)}${unidad === 'cm' ? ' cm' : ''}`)}
        abrir={perfil && !sinRed ? () => setHoja(clave) : null}
      />
    )
  }

  return (
    <section className="rep tu">
      <div className="tu-cab">
        <h1 className="rep-titulo">Tú</h1>
        {sinRed && <p className="tu-estado">Sin conexión</p>}
      </div>
      {estado === 'fallo' && (
        <p className="tu-reintentar">
          No se ha podido actualizar
          <button type="button" className="tu-enlace" onClick={pedir}>
            Reintentar
          </button>
        </p>
      )}

      <FaseTu
        fases={fases}
        sinRed={sinRed}
        onCambio={(nuevas) => {
          setFallo(null)
          if (nuevas) pon({ fases: nuevas })
          pedir()
        }}
        onFallo={() => {
          setFallo({ donde: 'objetivo', texto: 'No se ha podido cambiar de fase' })
          pedir()
        }}
      />

      <p className="tu-cifra">
        <span className="tu-num">
          {p.objetivo_kcal != null ? conMiles(p.objetivo_kcal) : perfil || estado !== 'cargando' ? '—' : '\u00a0'}
        </span>{' '}
        <span className="tu-unidad">kcal al día</span>
      </p>
      {perfil && p.objetivo_kcal == null && <p className="tu-nota">Aún no has aceptado ninguno</p>}
      {macros(yo) && <p className="tu-macros">{macros(yo)}</p>}
      {fallo?.donde === 'objetivo' && <Fallo>{fallo.texto}</Fallo>}

      {perfil && propuesta && (
        <Propuesta
          perfil={p}
          propuesta={propuesta}
          sinRed={sinRed}
          ocupado={aceptando}
          onAceptar={aceptar}
          onCuenta={() => setHoja('objetivo')}
        />
      )}

      <Grupo nombre="Tus datos" fallo={fallo?.donde === 'datos' && fallo.texto}>
        {deRueda('altura')}
        <Fila
          nombre="Año de nacimiento"
          valor={perfil && (p.birth_year ?? '—')}
          abrir={perfil && !sinRed ? () => setHoja('anio') : null}
        />
        {sinRed ? (
          <Fila nombre="Sexo" valor={perfil && (SEXOS.find(([v]) => v === p.sex)?.[1] ?? '—')} />
        ) : (
          <Eleccion nombre="Sexo" opciones={SEXOS} valor={p.sex} apagada={!perfil} onElegir={(v) => guardar('sex', v)} />
        )}
        {deRueda('pasos')}
      </Grupo>

      <Ajustes />

      <p className="tu-pie">
        <button type="button" className="tu-enlace" onClick={() => setHoja('fuentes')}>
          De dónde salen los alimentos
        </button>
        {/* Lo más raro que se hace, al final. */}
        <button type="button" className="tu-enlace" onClick={onLogout}>
          Salir
        </button>
      </p>

      {hoja === 'objetivo' && (
        <ObjetivoSheet
          perfil={p}
          propuesta={propuesta}
          soloVer={sinRed}
          onClose={cerrar}
          onSaved={pedir}
          onAccepted={async () => {
            cerrar()
            await pedir()
          }}
        />
      )}
      {rueda && (
        <HojaRueda
          {...rueda}
          nota={p[rueda.campo] == null ? 'Aún sin poner' : rueda.nota(p, propuesta)}
          valor={p[rueda.campo] ?? rueda.partida}
          onClose={cerrar}
          onPoner={(valor) => {
            cerrar()
            if (valor !== p[rueda.campo]) guardar(rueda.campo, valor)
          }}
        />
      )}
      {hoja === 'anio' && (
        <HojaAnio
          anio={p.birth_year ?? null}
          onClose={cerrar}
          onPoner={(valor) => {
            cerrar()
            if (valor !== (p.birth_year ?? null)) guardar('birth_year', valor)
          }}
        />
      )}
      {hoja === 'fuentes' && (
        // La ODbL de Open Food Facts y la Licence Ouverte de Ciqual piden citar
        // la fuente (DATA_LICENSES.md). A un toque, al pie.
        <Sheet open title="De dónde salen los alimentos" onClose={cerrar}>
          <p className="tu-fuente">
            <a href="https://ciqual.anses.fr" target="_blank" rel="noreferrer">
              Ciqual
            </a>
            , de ANSES (Licence Ouverte 2.0)
          </p>
          <p className="tu-fuente">
            <a href="https://world.openfoodfacts.org" target="_blank" rel="noreferrer">
              Open Food Facts
            </a>{' '}
            (ODbL)
          </p>
        </Sheet>
      )}
    </section>
  )
}

const Fallo = ({ children }) => (
  <p className="tu-fallo" role="alert">
    {children}
  </p>
)

// Lo que hoy tocaría comer y por qué. Aceptar es un toque aquí mismo; la cuenta
// entera, y cambiarla, detrás del enlace. Mirarla no fija nada.
function Propuesta({ perfil, propuesta, sinRed, ocupado, onAceptar, onCuenta }) {
  const { kcal } = propuesta
  const lomismo = kcal != null && perfil.objetivo_kcal != null && Math.round(kcal) === Math.round(perfil.objetivo_kcal)
  const titulo =
    kcal == null ? 'Aún no puedo proponerte nada' : lomismo ? 'Hoy te propongo lo mismo' : `Hoy te propongo ${conMiles(kcal)}`
  const motivo = porQue(perfil, propuesta)

  return (
    <div className="tu-propuesta">
      <div className="tu-propuesta-fila">
        <div className="tu-propuesta-texto">
          <p className="tu-propuesta-titulo">{titulo}</p>
          {motivo && <p className="tu-propuesta-motivo">{motivo}</p>}
        </div>
        {kcal != null && !lomismo && !sinRed && (
          <button
            type="button"
            className="primary tu-aceptar"
            aria-label={`Aceptar ${conMiles(kcal)} kcal`}
            disabled={ocupado}
            onClick={onAceptar}
          >
            Aceptar
          </button>
        )}
      </div>
      <button type="button" className="tu-enlace es-accion" onClick={onCuenta}>
        {sinRed ? 'Ver la cuenta' : 'Ver la cuenta y cambiarla'}
        <Chevron />
      </button>
    </div>
  )
}

const Chevron = () => (
  <svg className="tu-chevron" aria-hidden="true" width="18" height="18" viewBox="0 0 24 24">
    <path d="M9.5 6l6 6-6 6" />
  </svg>
)

function Grupo({ nombre, fallo, children }) {
  return (
    <section aria-label={nombre} data-seccion>
      <h2 className="tu-grupo-nombre">{nombre}</h2>
      {fallo && <Fallo>{fallo}</Fallo>}
      <div className="tu-grupo">{children}</div>
    </section>
  )
}

// Un dato que se corrige en su hoja. Sin `abrir` (sin red, o aún cargando) se
// lee, y no es un botón.
function Fila({ nombre, valor, abrir = null }) {
  const dentro = (
    <>
      <span className="tu-fila-nombre">{nombre}</span>
      <span className="tu-fila-valor">{valor}</span>
      {abrir && <Chevron />}
    </>
  )
  return abrir ? (
    <button type="button" className="tu-fila" onClick={abrir}>
      {dentro}
    </button>
  ) : (
    <div className="tu-fila">{dentro}</div>
  )
}

// Un dato de pocas opciones, en su propia fila: un toque. Tocar la que ya está
// no hace nada.
function Eleccion({ nombre, detalle, opciones, valor, apagada = false, onElegir }) {
  return (
    <div className="tu-fila es-eleccion">
      <span className="tu-fila-nombre">
        {nombre}
        {detalle && <span className="tu-fila-detalle">{detalle}</span>}
      </span>
      <span className="tu-opciones" role="group" aria-label={nombre}>
        {opciones.map(([v, texto]) => (
          <button
            key={texto}
            type="button"
            className="tu-opcion"
            aria-pressed={valor === v}
            disabled={apagada}
            onClick={() => valor !== v && onElegir(v)}
          >
            {texto}
          </button>
        ))}
      </span>
    </div>
  )
}

// Los del móvil: se aplican al tocarlos y no necesitan red.
function Ajustes() {
  // El descanso de partida para todos los ejercicios. El que ajustas en el
  // marcador se recuerda en su ejercicio (descanso.js).
  const [descanso, setDescanso] = useState(getRestSeconds)
  const [tema, setTema] = useState(getThemePref)
  // Sólo la semana en curso: una descarga se planea, no se archiva después.
  // Series por músculo la lee y cambia su referencia mientras dure.
  const semana = currentWeek()
  const [descarga, setDescarga] = useState(() => isDeload(semana.start))

  return (
    <Grupo nombre="Ajustes">
      <Eleccion
        nombre="Descanso"
        opciones={DESCANSOS}
        valor={descanso}
        onElegir={(s) => {
          setRestSeconds(s)
          setDescanso(s)
        }}
      />
      <Eleccion
        nombre="Descarga"
        detalle={`Esta semana, ${formatRange(semana.start, semana.end)}`}
        opciones={[
          [false, 'No'],
          [true, 'Sí'],
        ]}
        valor={descarga}
        onElegir={(v) => {
          toggleDeload(semana.start)
          setDescarga(v)
        }}
      />
      <Eleccion
        nombre="Tema"
        opciones={TEMAS}
        valor={tema}
        onElegir={(v) => {
          setThemePref(v)
          applyTheme(v)
          setTema(v)
        }}
      />
    </Grupo>
  )
}

// El año, con el teclado y ya seleccionado: se escribe encima. Sin «Guardar»:
// salir es guardar, y todas las salidas —el fondo, Escape (el Atrás de Android)
// e Intro— pasan por `salir`.
//
// Vacío es `null`, «sin dato», nunca cero. Lo que no es un año no se manda ni
// borra lo que había: la hoja se queda diciendo por qué, y salir otra vez con lo
// mismo escrito la cierra sin tocar nada.
function HojaAnio({ anio, onPoner, onClose }) {
  const [texto, setTexto] = useState(anio == null ? '' : String(anio))
  const [avisado, setAvisado] = useState(null)
  const hasta = new Date().getFullYear()
  const mal = avisado !== null && avisado === texto

  function salir() {
    const t = texto.trim()
    if (t === '') return onPoner(null)
    const valor = /^\d{4}$/.test(t) ? Number(t) : NaN
    if (valor >= 1900 && valor <= hasta) return onPoner(valor)
    return avisado === texto ? onClose() : setAvisado(texto)
  }

  return (
    <Sheet open title="Año de nacimiento" onClose={salir}>
      <form
        onSubmit={(event) => {
          event.preventDefault()
          salir()
        }}
      >
        <input
          className="tu-anio"
          aria-label="Año de nacimiento"
          inputMode="numeric"
          enterKeyHint="done"
          autoComplete="off"
          autoFocus
          onFocus={(e) => e.target.select()}
          value={texto}
          onChange={(e) => setTexto(e.target.value)}
          aria-describedby={mal ? 'tu-anio-error' : undefined}
        />
        {mal && (
          <p id="tu-anio-error" className="perfil-aviso">
            {`Entre 1900 y ${hasta}.`}
          </p>
        )}
      </form>
    </Sheet>
  )
}
