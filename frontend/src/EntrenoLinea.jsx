import { useState } from 'react'

import { refSerie } from './cambios.js'
import { cifra, numero, textoDe } from './entrenoModelo.js'
import { Mas, Menos } from './iconosEntreno.jsx'
import { useRepetir } from './repetir.js'

// Una línea del día: el ejercicio y sus series en una cifra. Se toca y se abre
// para corregir —todas las series o una—; al cerrarla ya está guardado.

const MAX_SERIES = 12

function Paso({ etiqueta, valor, onPaso, onEscribir }) {
  const [escrito, setEscrito] = useState(null)
  const repetir = useRepetir()
  const guardar = () => {
    const n = numero(escrito)
    if (escrito != null && n >= 0) onEscribir(n)
    setEscrito(null)
  }
  return (
    <div className="ent-paso">
      <span>{etiqueta}</span>
      <div>
        <button type="button" aria-label={`Menos ${etiqueta}`} {...repetir(() => onPaso(-1))}>
          <Menos />
        </button>
        <input
          inputMode="decimal"
          aria-label={etiqueta}
          className={valor === 'varios' ? 'es-varios' : ''}
          value={escrito ?? valor}
          onFocus={(e) => e.target.select()}
          onChange={(e) => setEscrito(e.target.value)}
          onBlur={guardar}
          onKeyDown={(e) => e.key === 'Enter' && e.target.blur()}
        />
        <button type="button" aria-label={`Más ${etiqueta}`} {...repetir(() => onPaso(1))}>
          <Mas />
        </button>
      </div>
    </div>
  )
}

// La misma cifra en todas, o «varios».
const comun = (sets, de) => (sets.every((s) => de(s) === de(sets[0])) ? cifra(de(sets[0])) : 'varios')

function Editor({ linea, duda, otros, nota, onCambiar, onQuitar, onQuitarLinea, onOtra, onEsOtro, onNota }) {
  const { sets, kind, name } = linea
  const [elegida, setElegida] = useState(null)
  const [cambiando, setCambiando] = useState(false)
  const [anotando, setAnotando] = useState(false)
  const indice = sets.findIndex((s) => refSerie(s) === elegida)
  const suyas = indice >= 0 ? [sets[indice]] : sets
  const cual = sets.length < 2 ? '' : indice >= 0 ? `, serie ${indice + 1}` : ', todas'
  const cardio = kind === 'cardio'

  // Cada serie se mueve desde lo suyo: subir 2,5 a todas respeta la que iba más
  // cargada. Lo escrito, en cambio, es para todas.
  const campo = (etiqueta, de, a, paso) => ({
    etiqueta: `${etiqueta}${cual}`,
    valor: comun(suyas, de),
    onPaso: (d) => onCambiar(suyas, (s) => a(de(s) + d * paso)),
    onEscribir: (n) => onCambiar(suyas, () => a(n)),
  })
  const minutos = campo('Minutos', (s) => Math.round(s.duration_seconds / 60), (n) => ({ duration_seconds: Math.max(1, Math.round(n)) * 60 }), 1)
  const km = campo('Km', (s) => s.distance ?? 0, (n) => ({ distance: Math.max(0, n) || null }), 0.5)
  const kg = campo(sets.some((s) => s.weight != null) ? 'Kg' : 'Lastre', (s) => s.weight ?? 0, (n) => ({ weight: Math.max(0, n) || null }), 2.5)
  const reps = campo('Reps', (s) => s.reps, (n) => ({ reps: Math.max(1, Math.round(n)) }), 1)

  const opciones = duda ? duda.otros : cambiando ? otros : null
  return (
    <div className="ent-editor">
      {opciones && (
        <div className="ent-opciones">
          {opciones.map((o) => (
            <button key={o} type="button" onClick={() => onEsOtro(o)}>
              {o}
            </button>
          ))}
          {duda && (
            <button type="button" onClick={() => onEsOtro(null)}>
              Es otro
            </button>
          )}
        </div>
      )}
      {(!cardio || sets.length > 1) && (
        <div className="ent-series">
          {sets.map((s, i) => (
            <button
              key={refSerie(s)}
              type="button"
              aria-label={`Serie ${i + 1}`}
              aria-pressed={i === indice}
              onClick={() => setElegida(i === indice ? null : refSerie(s))}
            >
              {cardio ? Math.round(s.duration_seconds / 60) : s.weight == null ? s.reps : cifra(s.weight)}
              <small>{cardio ? 'min' : s.weight == null ? 'reps' : `× ${s.reps}`}</small>
            </button>
          ))}
          {!cardio && sets.length < MAX_SERIES && (
            <button type="button" className="ent-otra" aria-label="Añadir serie" onClick={onOtra}>
              <Mas />
            </button>
          )}
        </div>
      )}
      <div className="ent-pasos">
        <Paso {...(cardio ? minutos : kg)} />
        <Paso {...(cardio ? km : reps)} />
      </div>
      {(nota || anotando) && (
        <input
          className="ent-nota"
          aria-label={`Nota de ${name}`}
          placeholder="Nota del ejercicio"
          defaultValue={nota ?? ''}
          // eslint-disable-next-line jsx-a11y/no-autofocus
          autoFocus={anotando}
          onBlur={(e) => {
            setAnotando(false)
            const texto = e.target.value.trim()
            if (texto !== (nota ?? '')) onNota(texto)
          }}
          onKeyDown={(e) => e.key === 'Enter' && e.target.blur()}
        />
      )}
      <div className="ent-acciones">
        {!duda && otros.length > 0 && (
          <button type="button" aria-expanded={cambiando} onClick={() => setCambiando((c) => !c)}>
            Cambiar ejercicio
          </button>
        )}
        {!nota && !anotando && onNota && (
          <button type="button" onClick={() => setAnotando(true)}>
            Nota
          </button>
        )}
        {indice >= 0 && sets.length > 1 ? (
          <button
            type="button"
            className="es-quitar"
            onClick={() => {
              setElegida(null)
              onQuitar(sets[indice])
            }}
          >
            Quitar serie {indice + 1}
          </button>
        ) : (
          <button type="button" className="es-quitar" onClick={onQuitarLinea}>
            Quitar ejercicio
          </button>
        )}
      </div>
    </div>
  )
}

export default function EntrenoLinea({ linea, abierta, ultima, etiqueta, duda, onAbrir, ...editor }) {
  const hoy = textoDe(linea.sets)
  const antes = textoDe(ultima)
  return (
    <li className="ent-fila" data-fila={linea.name}>
      <button type="button" className="ent-linea" aria-expanded={abierta} onClick={onAbrir}>
        <span className="ent-linea-nombre">
          <span className="ent-nombre">{linea.name}</span>
          {etiqueta && <b className={etiqueta === 'Récord' ? 'ent-record' : 'ent-nuevo'}>{etiqueta}</b>}
        </span>
        <span className="ent-cifra">{hoy}</span>
        {duda ? (
          <span className="ent-detalle">
            <i>Escribiste «{duda.escrito}»</i>
          </span>
        ) : (
          antes &&
          antes !== hoy && (
            <span className="ent-detalle">
              <i>Última vez</i> {antes}
            </span>
          )
        )}
      </button>
      {abierta && <Editor linea={linea} duda={duda} {...editor} />}
    </li>
  )
}
