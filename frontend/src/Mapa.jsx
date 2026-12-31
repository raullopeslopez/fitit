import { useEffect, useRef, useState } from 'react'
import { LngLatBounds, Map as MapLibre, Marker, setWorkerUrl } from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'

setWorkerUrl(workerUrl)

// Por debajo de este zoom se ve media provincia: buscar ahí no es buscar cerca.
const ZOOM_DE_ZONA = 11

const ANCHOS = { motorway: 5, trunk: 5, primary: 4.5, secondary: 3.5, tertiary: 3, minor: 1.8 }

// El plano, con los colores de la app y sin rótulos: lo que se lee son las tiendas.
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
  return {
    version: 8,
    sources: { osm: { type: 'vector', url: 'https://tiles.openfreemap.org/planet' } },
    layers: [
      { id: 'suelo', type: 'background', paint: { 'background-color': color('suelo') } },
      mancha('verde', 'landcover', 'verde', ['in', ['get', 'class'], ['literal', ['grass', 'wood']]]),
      mancha('agua', 'water', 'agua'),
      ...Object.entries(ANCHOS)
        .reverse()
        .map(([clase, ancho]) => calle(clase, ancho)),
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
function sinChoques(chinchetas, tu) {
  const puestas = tu ? [tu.getBoundingClientRect()] : []
  const orden = [...chinchetas].sort((a, b) => b.puesta - a.puesta)
  for (const { el } of orden) el.classList.remove('es-punto')
  for (const { el } of orden) {
    const r = el.firstChild.getBoundingClientRect()
    const choca = puestas.some(
      (p) => r.left < p.right + 2 && r.right > p.left - 2 && r.top < p.bottom + 2 && r.bottom > p.top - 2,
    )
    el.classList.toggle('es-punto', choca)
    if (!choca) puestas.push(r)
  }
}

/**
 * El mapa de Dónde compras. Se carga aparte: sólo lo paga esta pantalla.
 *
 * Fuera del árbol de accesibilidad a propósito: la lista de debajo tiene las mismas
 * tiendas, con su distancia, y dice cuáles están puestas.
 */
export default function Mapa({ centro, tu, tiendas, puesta, onAlternar, onZona, onFallo }) {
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
    const nuevas = tiendas.map((t) => {
      const el = pieza('mapa-tienda', t.name)
      el.addEventListener('click', () => alternar.current(t.name))
      return { el, nombre: t.name, puesta: false, marca: new Marker({ element: el, anchor: 'bottom' }).setLngLat([t.lon, t.lat]).addTo(m) }
    })
    chinchetas.current = nuevas
    // Tú y las más cercanas, sin alejarse hasta la última: el resto, moviéndolo.
    const dentro = new LngLatBounds([centro.lon, centro.lat], [centro.lon, centro.lat])
    for (const t of tiendas.slice(0, 6)) dentro.extend([t.lon, t.lat])
    if (tiendas.length) m.fitBounds(dentro, { padding: { top: 56, bottom: 40, left: 56, right: 56 }, maxZoom: 15.5 })
    else m.jumpTo({ center: [centro.lon, centro.lat], zoom: centro.zoom ?? 14 })
    return () => nuevas.forEach((c) => c.marca.remove())
  }, [tiendas, centro])

  useEffect(() => {
    for (const c of chinchetas.current) {
      c.puesta = puesta(c.nombre)
      c.el.classList.toggle('es-puesta', c.puesta)
    }
    sinChoques(chinchetas.current, yo.current)
  }, [puesta, tiendas])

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
