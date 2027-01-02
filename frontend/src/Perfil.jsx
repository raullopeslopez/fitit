import { useEffect, useRef, useState } from 'react'

import { acceptTarget, listDishes, saveTargetProfile } from './api.js'
import { guardarRecetas, leerRecetas } from './comidaGuardada.js'
import { currentWeek, isDeload, toggleDeload } from './deload.js'
import FaseTu from './FaseTu.jsx'
import { formatRange } from './format.js'
import { conMiles } from './food.js'
import { onResume } from './platform/lifecycle.js'
import { REST_OPTIONS, getRestSeconds, setRestSeconds } from './prefs.js'
import Recetas from './Recetas.jsx'
import { HojaRueda } from './Rueda.jsx'
import { miles } from './steps.js'
import HojaTiendas, { enCorto } from './Tiendas.jsx'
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
  // El objetivo no va por PATCH: fijarlo reparte también sus macros (`acceptTarget`).
  objetivo: {
    titulo: 'Objetivo diario', campo: 'objetivo_kcal', unidad: 'kcal', min: 1200, max: 5000, paso: 10, partida: 2000,
    nota: (p) => `Ahora, ${conMiles(p.objetivo_kcal)} kcal`,
  },
  altura: {
    titulo: 'Altura', campo: 'height_cm', unidad: 'cm', min: 140, max: 220, paso: 1, partida: 170,
    nota: (p) => `Ahora, ${conComa(p.height_cm)} cm`,
  },
  pasos: {
    titulo: 'Meta de pasos', campo: 'steps_goal', unidad: 'pasos', min: 1000, max: 100000, paso: 500, medio: 2, partida: 10000,
    marca: (v) => `${v / 1000} mil`,
    nota: (p) => `Ahora, ${miles(p.steps_goal)}`,
  },
}

const conComa = (n) => String(n).replace('.', ',')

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
  const { perfil, yo, fases, estado, pedir, pon } = useTu()
  const recetas = useRecetas()
  // 'anio', 'recetas', 'tiendas', 'fuentes' o una clave de `RUEDAS`.
  const [hoja, setHoja] = useState(null)
  // Lo último que no se pudo hacer: { donde, texto }.
  const [fallo, setFallo] = useState(null)

  const sinRed = estado === 'sinred'
  const p = perfil ?? {}
  const cerrar = () => setHoja(null)

  async function guardar(campo, valor, donde = 'datos') {
    setFallo(null)
    // Lo que eliges tú deja de venir del diario.
    pon({ perfil: { ...p, [campo]: valor, ...(campo === 'shops' && { shops_from_diary: false }) } })
    try {
      await saveTargetProfile({ [campo]: valor })
      // El widget de Android dibuja la barra contra este número.
      if (campo === 'steps_goal') publishStepsGoal(valor)
    } catch {
      pon({ perfil: p })
      setFallo({ donde, texto: 'No se ha podido guardar' })
    }
    await pedir()
  }

  async function ponerObjetivo(kcal) {
    setFallo(null)
    pon({ perfil: { ...p, objetivo_kcal: kcal } })
    try {
      await acceptTarget(kcal)
    } catch {
      pon({ perfil: p })
      setFallo({ donde: 'objetivo', texto: 'No se ha podido guardar' })
    }
    // Los macros los reparte el servidor: se vuelven a leer.
    await pedir()
  }

  const rueda = RUEDAS[hoja]
  const deRueda = (clave) => {
    const { titulo, campo, unidad } = RUEDAS[clave]
    const valor = p[campo]
    const texto = { pasos: miles, objetivo: conMiles }[clave] ?? conComa
    return (
      <Fila
        nombre={titulo}
        valor={perfil && (valor == null ? '—' : `${texto(valor)}${unidad === 'pasos' ? '' : ` ${unidad}`}`)}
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
      {perfil && p.objetivo_kcal == null && <p className="tu-nota">Aún sin objetivo</p>}
      {macros(yo) && <p className="tu-macros">{macros(yo)}</p>}
      {fallo?.donde === 'objetivo' && <Fallo>{fallo.texto}</Fallo>}

      <Grupo nombre="Tus datos" fallo={fallo?.donde === 'datos' && fallo.texto}>
        {deRueda('objetivo')}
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

      <Grupo nombre="Tu comida">
        <Fila nombre="Recetas" valor={recetas.cuantas} abrir={() => setHoja('recetas')} />
      </Grupo>

      <Ajustes fallo={fallo?.donde === 'ajustes' && fallo.texto}>
        <Fila
          nombre="Dónde compras"
          valor={perfil && (p.shops?.length ? enCorto(p.shops) : 'Sin elegir')}
          larga
          abrir={perfil && !sinRed ? () => setHoja('tiendas') : null}
        />
      </Ajustes>

      <p className="tu-pie">
        <button type="button" className="tu-enlace" onClick={() => setHoja('fuentes')}>
          De dónde salen los alimentos
        </button>
        {/* Lo más raro que se hace, al final. */}
        <button type="button" className="tu-enlace" onClick={onLogout}>
          Salir
        </button>
      </p>

      {rueda && (
        <HojaRueda
          {...rueda}
          nota={p[rueda.campo] == null ? 'Aún sin poner' : rueda.nota(p)}
          valor={p[rueda.campo] ?? rueda.partida}
          onClose={cerrar}
          onPoner={(valor) => {
            cerrar()
            if (valor === p[rueda.campo]) return
            if (rueda.campo === 'objetivo_kcal') ponerObjetivo(valor)
            else guardar(rueda.campo, valor)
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
      {hoja === 'tiendas' && (
        <HojaTiendas
          tiendas={p.shops ?? []}
          delDiario={Boolean(p.shops_from_diary)}
          onClose={cerrar}
          onPoner={(tiendas) => {
            cerrar()
            guardar('shops', tiendas, 'ajustes')
          }}
        />
      )}
      {hoja === 'recetas' && (
        <Recetas
          recetas={recetas.recetas}
          estado={recetas.estado}
          dia="Tú"
          sinRed={sinRed}
          onReintentar={recetas.pedir}
          onFavorito={recetas.marcar}
          onCerrar={cerrar}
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

// Tus recetas, como en Comida: lo último guardado desde el primer instante y encima
// lo que conteste el servidor. Sin red, se consultan las guardadas.
function useRecetas() {
  const [recetas, setRecetas] = useState(leerRecetas)
  // null · 'cargando' · 'fallo'
  const [estado, setEstado] = useState('cargando')
  const vivo = useRef(true)
  const pedido = useRef(0)
  const ultimas = useRef(recetas)

  function poner(lista) {
    ultimas.current = lista
    setRecetas(lista)
    guardarRecetas(lista)
  }

  async function pedir() {
    const n = (pedido.current += 1)
    const vale = () => vivo.current && n === pedido.current
    setEstado('cargando')
    try {
      const llegadas = (await listDishes()) ?? []
      if (!vale()) return
      poner(llegadas)
      setEstado(null)
    } catch {
      if (vale()) setEstado('fallo')
    }
  }

  // Lo que acabas de marcar. Una lista que venía de camino ya no lo pisa.
  function marcar(id, favorite) {
    if (!vivo.current) return
    pedido.current += 1
    poner(ultimas.current.map((r) => (r.id === id ? { ...r, favorite } : r)))
  }

  useEffect(() => {
    vivo.current = true
    pedir()
    const deja = onResume(pedir)
    window.addEventListener('online', pedir)
    return () => {
      vivo.current = false
      deja()
      window.removeEventListener('online', pedir)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Un sitio de comer fuera no es una receta. Sin saberlas no son cero: «—».
  const cuantas = recetas ? recetas.filter((r) => r.kind !== 'fuera').length : estado === 'fallo' ? '—' : null
  return { recetas, estado, cuantas, pedir, marcar }
}

const Fallo = ({ children }) => (
  <p className="tu-fallo" role="alert">
    {children}
  </p>
)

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
function Fila({ nombre, valor, larga = false, abrir = null }) {
  const clase = `tu-fila${larga ? ' es-larga' : ''}`
  const dentro = (
    <>
      <span className="tu-fila-nombre">{nombre}</span>
      <span className="tu-fila-valor">{valor}</span>
      {abrir && <Chevron />}
    </>
  )
  return abrir ? (
    <button type="button" className={clase} onClick={abrir}>
      {dentro}
    </button>
  ) : (
    <div className={clase}>{dentro}</div>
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

// Los del móvil: se aplican al tocarlos y no necesitan red. Dónde compras va
// delante (`children`), y ése sí es del servidor: lo usan la compra y el chat.
function Ajustes({ fallo, children }) {
  // El descanso de partida para todos los ejercicios. El que ajustas en el
  // marcador se recuerda en su ejercicio (descanso.js).
  const [descanso, setDescanso] = useState(getRestSeconds)
  const [tema, setTema] = useState(getThemePref)
  // Sólo la semana en curso: una descarga se planea, no se archiva después.
  // Series por músculo la lee y cambia su referencia mientras dure.
  const semana = currentWeek()
  const [descarga, setDescarga] = useState(() => isDeload(semana.start))

  return (
    <Grupo nombre="Ajustes" fallo={fallo}>
      {children}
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
