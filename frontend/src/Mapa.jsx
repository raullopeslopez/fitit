import { useEffect, useRef, useState } from 'react'
import { LngLatBounds, Map as MapLibre, Marker, setWorkerUrl } from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
// Tal cual viene: ya está compilado, y volver a hacerlo lo rompe sin avisar y deja el
// plano en blanco. Sólo se ve en la app publicada (`npm run test:mapa-compilado`).
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'

import { MAPA } from './cerca.js'

setWorkerUrl(workerUrl)

// Por debajo de este zoom se ve media provincia: buscar ahí no es buscar cerca.
const ZOOM_DE_ZONA = 11
// Desde aquí el plano trae los nombres de calles y barrios.
const ZOOM_DE_CALLES = 14

const ANCHOS = { motorway: 7, trunk: 7, primary: 6, secondary: 4.5, tertiary: 3.5, minor: 1.6 }

// Se rotula lo justo para saber dónde estás: las calles grandes, el barrio y, de
// lejos, las ciudades.
const CON_NOMBRE = ['motorway', 'trunk', 'primary', 'secondary', 'tertiary']
const BARRIOS = ['suburb', 'quarter', 'neighbourhood', 'village', 'town']
const NOMBRE = ['coalesce', ['get', 'name:es'], ['get', 'name']]

// El plano, con los colores de la app y apagado: lo que destaca son las tiendas.
function estilo(color) {
  const calle = (clase, ancho) => ({
    id: clase,
    type: 'line',
    source: 'osm',
    'source-layer': 'transportation',
    filter: ['==', ['get', 'class'], clase],
    layout: { 'line-cap': 'round', 'line-join': 'round' },
    paint: {
      'line-color': color('calle'),
      'line-width': ['interpolate', ['exponential', 1.5], ['zoom'], 6, ancho / 8, 14, ancho, 18, ancho * 5],
    },
  })
  const mancha = (id, capa, tinta, filter) => ({
    id,
    type: 'fill',
    source: 'osm',
    'source-layer': capa,
    paint: { 'fill-color': color(tinta) },
    ...(filter && { filter }),
  })
  const rotulo = (id, capa, filter, layout, maxzoom = 24) => ({
    id,
    maxzoom,
    type: 'symbol',
    source: 'osm',
    'source-layer': capa,
    filter,
    layout: { 'text-field': NOMBRE, 'text-font': ['Noto Sans Regular'], 'text-size': 11, ...layout },
    paint: { 'text-color': color('rotulo'), 'text-halo-color': color('calle'), 'text-halo-width': 1.5 },
  })
  return {
    version: 8,
    glyphs: 'https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf',
    sources: { osm: { type: 'vector', url: MAPA } },
    layers: [
      { id: 'suelo', type: 'background', paint: { 'background-color': color('suelo') } },
      mancha('verde', 'landcover', 'verde', ['in', ['get', 'class'], ['literal', ['grass', 'wood']]]),
      mancha('agua', 'water', 'agua'),
      ...Object.entries(ANCHOS)
        .reverse()
        .map(([clase, ancho]) => calle(clase, ancho)),
      rotulo('calles', 'transportation_name', ['in', ['get', 'class'], ['literal', CON_NOMBRE]], {
        'symbol-placement': 'line',
        'symbol-spacing': 200,
      }),
      rotulo('ciudades', 'place', ['==', ['get', 'class'], 'city'], { 'text-size': 13 }, 12),
      rotulo('barrios', 'place', ['in', ['get', 'class'], ['literal', BARRIOS]], { 'text-letter-spacing': 0.06 }),
    ],
  }
}

const pieza = (clase, texto) => {
  const el = document.createElement('div')
  el.className = clase
  if (texto) {
    const nombre = document.createElement('span')
    nombre.className = 'mapa-nombre'
    nombre.textContent = texto
    el.append(nombre)
  }
  return el
}

// Dos nombres encima no se lee ninguno: el que choca se queda en su punto. Las
// elegidas y las más cercanas van antes, y ninguno tapa dónde estás.
//
// Se mide la maqueta y no lo pintado: al llegar y al marcarse, el nombre se mueve.
function rectNombre(el) {
  const { left, top } = el.getBoundingClientRect()
  return { left, top, right: left + el.firstChild.offsetWidth, bottom: top + el.firstChild.offsetHeight }
}

function sinChoques(chinchetas, tu) {
  const puestas = tu ? [tu.getBoundingClientRect()] : []
  const orden = [...chinchetas].sort((a, b) => b.puesta - a.puesta)
  for (const { el } of orden) el.classList.remove('es-punto')
  for (const { el } of orden) {
    const r = rectNombre(el)
    const choca = puestas.some(
      (p) => r.left < p.right + 2 && r.right > p.left - 2 && r.top < p.bottom + 2 && r.bottom > p.top - 2,
    )
    el.classList.toggle('es-punto', choca)
    if (!choca) puestas.push(r)
  }
}

// Lo que hace falta mover el mapa para que una tienda, con su nombre, quede dentro.
function loQueFalta(m, { el, marca }) {
  const { x, y } = m.project(marca.getLngLat())
  const { clientWidth: ancho, clientHeight: alto } = m.getContainer()
  const medio = el.firstChild.offsetWidth / 2 + 16
  const hasta = (v, min, max) => (v < min ? v - min : v > max ? v - max : 0)
  return [hasta(x, medio, ancho - medio), hasta(y, 56, alto - 40)]
}

/**
 * El mapa de Dónde compras. Se carga aparte: sólo lo paga esta pantalla.
 *
 * Fuera del árbol de accesibilidad a propósito: la lista de debajo tiene las mismas
 * tiendas, con su distancia, y dice cuáles están puestas.
 *
 * `foco`: la que se acaba de marcar en la lista. Si queda fuera, el mapa va hasta ella.
 */
export default function Mapa({ centro, tu, tiendas, puesta, foco, onAlternar, onZona, onFallo }) {
  const caja = useRef(null)
  const mapa = useRef(null)
  const chinchetas = useRef([])
  const yo = useRef(null)
  const alternar = useRef(onAlternar)
  const [zona, setZona] = useState(null)

  useEffect(() => {
    alternar.current = onAlternar
  })

  useEffect(() => {
    const css = getComputedStyle(caja.current)
    let m
    try {
      m = new MapLibre({
        container: caja.current,
        style: estilo((n) => css.getPropertyValue(`--mapa-${n}`).trim()),
        center: [centro.lon, centro.lat],
        zoom: centro.zoom ?? 14,
        attributionControl: false,
        keyboard: false,
        dragRotate: false,
        pitchWithRotate: false,
        touchPitch: false,
      })
    } catch {
      // Sin WebGL no hay mapa; la lista sigue.
      onFallo()
      return undefined
    }
    m.touchZoomRotate.disableRotation()
    m.getCanvas().tabIndex = -1
    m.on('moveend', (e) => {
      sinChoques(chinchetas.current, yo.current)
      if (!e.originalEvent) return
      const { lat, lng } = m.getCenter()
      setZona(m.getZoom() >= ZOOM_DE_ZONA ? { lat, lon: lng } : null)
    })
    mapa.current = m
    return () => {
      mapa.current = null
      m.remove()
    }
    // El mapa se crea una vez; lo que cambia después entra por los otros efectos.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    if (!mapa.current || !tu) return undefined
    yo.current = pieza('mapa-tu')
    const marca = new Marker({ element: yo.current }).setLngLat([tu.lon, tu.lat]).addTo(mapa.current)
    return () => {
      yo.current = null
      marca.remove()
    }
  }, [tu])

  useEffect(() => {
    const m = mapa.current
    if (!m) return undefined
    setZona(null)
    const nuevas = tiendas.map((t, i) => {
      const el = pieza('mapa-tienda', t.name)
      // Llegan de cerca a lejos.
      el.style.setProperty('--turno', i)
      el.addEventListener('click', () => alternar.current(t.name))
      return { el, nombre: t.name, puesta: null, marca: new Marker({ element: el, anchor: 'bottom' }).setLngLat([t.lon, t.lat]).addTo(m) }
    })
    chinchetas.current = nuevas
    // Tú y las más cercanas, sin alejarse hasta la última: el resto, moviéndolo.
    const dentro = new LngLatBounds([centro.lon, centro.lat], [centro.lon, centro.lat])
    for (const t of tiendas.slice(0, 6)) dentro.extend([t.lon, t.lat])
    if (tiendas.length) {
      const todas = m.cameraForBounds(dentro, { padding: { top: 56, bottom: 40, left: 56, right: 56 }, maxZoom: 15.5 })
      // Si por poco no se leen las calles, mejor leerlas: la que quede fuera está en la lista.
      const cerca = todas.zoom < ZOOM_DE_CALLES && todas.zoom > ZOOM_DE_CALLES - 1
      m.flyTo(cerca ? { center: [centro.lon, centro.lat], zoom: ZOOM_DE_CALLES } : todas)
    }
    else m.jumpTo({ center: [centro.lon, centro.lat], zoom: centro.zoom ?? 14 })
    return () => nuevas.forEach((c) => c.marca.remove())
  }, [tiendas, centro])

  useEffect(() => {
    for (const c of chinchetas.current) {
      const ahora = puesta(c.nombre)
      // Bota al marcarla, no al llegar ya marcada.
      c.el.classList.toggle('es-recien', ahora && c.puesta === false)
      c.puesta = ahora
      c.el.classList.toggle('es-puesta', ahora)
    }
    sinChoques(chinchetas.current, yo.current)
  }, [puesta, tiendas])

  useEffect(() => {
    const m = mapa.current
    const c = foco && chinchetas.current.find((t) => t.nombre === foco.nombre)
    if (!m || !c) return
    const falta = loQueFalta(m, c)
    if (falta.some(Boolean)) m.panBy(falta, { duration: 600 })
  }, [foco])

  return (
    <div className="mapa">
      <div ref={caja} className="mapa-plano" aria-hidden="true" />
      {zona && (
        <button type="button" className="mapa-zona" onClick={() => onZona(zona)}>
          Buscar en esta zona
        </button>
      )}
      <p className="mapa-credito">
        <a href="https://openmaptiles.org/" target="_blank" rel="noreferrer">
          © OpenMapTiles
        </a>{' '}
        <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">
          © OpenStreetMap
        </a>
      </p>
    </div>
  )
}
