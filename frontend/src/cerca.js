// Las tiendas de alrededor, leídas del mismo mapa que se dibuja (docs/super-cercanos.md).
//
// Cada trozo del mapa de OpenFreeMap trae sus comercios con nombre y clase. Los pide
// el móvil: no hay lista nuestra que envejezca, ni otro servicio que pueda rechazar
// a nuestro servidor, y dónde estás no sale de aquí.
//
// Se elige cadena, no tienda: de cada una queda la más próxima.
import { VectorTile } from '@mapbox/vector-tile'
import { PbfReader } from 'pbf'

export const MAPA = 'https://tiles.openfreemap.org/planet'
// Las cadenas que salen de partida. Valen también para juntar sus formatos.
export const CADENAS = ['Mercadona', 'Carrefour', 'Lidl', 'Dia', 'Aldi', 'Alcampo', 'Eroski', 'Consum']

// El zoom en el que vienen todos los comercios.
const ZOOM = 14
// Hasta dónde se mira, en metros. Con menos de `BASTAN` se amplía solo: en un
// pueblo, la tienda de siempre puede estar en el de al lado.
const CERCA = 1500
const LEJOS = 10_000
const BASTAN = 3
// En el centro hay más sitios que filas: las cadenas van primero, con hueco para
// el mercado o la tienda sin cadena.
const MAXIMO = 12
const MAXIMO_CADENAS = 9
const PACIENCIA = 15_000

const SUPER = ['supermarket', 'marketplace']
// Las de barrio, sólo de lejos: en un pueblo, el súper suele estar apuntado como una
// de ellas; en una ciudad son cientos.
const BARRIO = [...SUPER, 'convenience']

const RAD = Math.PI / 180

/** Sin acentos, mayúsculas ni signos: «Dia%» es «dia». */
const pelado = (nombre) =>
  nombre
    .normalize('NFD')
    .replace(/\p{M}/gu, '')
    .toLowerCase()
    .replace(/[^\p{L}\p{N}]+/gu, ' ')
    .trim()
const empieza = (nombre, cadena) => nombre === cadena || nombre.startsWith(`${cadena} `)

/** Metros en línea recta. */
function distancia(a, b) {
  const h =
    Math.sin(((b.lat - a.lat) * RAD) / 2) ** 2 +
    Math.cos(a.lat * RAD) * Math.cos(b.lat * RAD) * Math.sin(((b.lon - a.lon) * RAD) / 2) ** 2
  return 2 * 6_371_000 * Math.asin(Math.sqrt(h))
}

async function pide(url, signal) {
  const respuesta = await fetch(url, { signal })
  // En mitad del mar no hay trozo.
  if (respuesta.status === 404 || respuesta.status === 204) return null
  if (!respuesta.ok) throw new Error(`mapa ${respuesta.status}`)
  return respuesta
}

/** Los comercios con nombre de un trozo del mapa. */
async function comercios(plantilla, x, y, signal) {
  const url = plantilla.replace('{z}', ZOOM).replace('{x}', x).replace('{y}', y)
  const respuesta = await pide(url, signal)
  if (!respuesta) return []
  const capa = new VectorTile(new PbfReader(new Uint8Array(await respuesta.arrayBuffer()))).layers.poi
  const sitios = []
  for (let i = 0; i < (capa?.length ?? 0); i++) {
    const punto = capa.feature(i)
    const { subclass: clase } = punto.properties
    const nombre = (punto.properties['name:es'] || punto.properties.name || '').trim().replace(/\s+/g, ' ')
    if (!nombre || !BARRIO.includes(clase)) continue
    const [[{ x: px, y: py }]] = punto.loadGeometry()
    // El borde se repite en el trozo de al lado.
    if (px < 0 || py < 0 || px >= capa.extent || py >= capa.extent) continue
    const norte = Math.PI * (1 - (2 * (y + py / capa.extent)) / 2 ** ZOOM)
    sitios.push({
      nombre,
      clase,
      lat: Math.atan(Math.sinh(norte)) / RAD,
      lon: ((x + px / capa.extent) / 2 ** ZOOM) * 360 - 180,
    })
  }
  return sitios
}

async function alrededor(plantilla, { lat, lon }, radio, signal) {
  const mitad = (radio / (40_075_016 * Math.cos(lat * RAD))) * 2 ** ZOOM
  const x = ((lon + 180) / 360) * 2 ** ZOOM
  const y = ((1 - Math.asinh(Math.tan(lat * RAD)) / Math.PI) / 2) * 2 ** ZOOM
  const trozos = []
  for (let i = Math.floor(x - mitad); i <= x + mitad; i++) {
    for (let j = Math.floor(y - mitad); j <= y + mitad; j++) trozos.push(comercios(plantilla, i, j, signal))
  }
  return (await Promise.all(trozos)).flat()
}

/** De cada cadena, su tienda más próxima. */
function porCadena(sitios, aqui, radio, clases) {
  const dentro = sitios
    .filter((s) => clases.includes(s.clase))
    .map((s) => ({ ...s, clave: pelado(s.nombre), metros: distancia(aqui, s) }))
    .filter((s) => s.clave && s.metros <= radio)
    .sort((a, b) => a.metros - b.metros)
  // El mapa no dice la marca. Un súper cuyo nombre se repite también es una cadena.
  const veces = {}
  for (const { clave, clase } of dentro) if (clase === 'supermarket') veces[clave] = (veces[clave] ?? 0) + 1
  const salen = new Map()
  for (const { nombre, clave, metros, lat, lon } of dentro) {
    const conocida = CADENAS.find((c) => empieza(clave, pelado(c)))
    const id = conocida ? pelado(conocida) : clave
    if (salen.has(id)) continue
    salen.set(id, {
      name: (conocida ?? nombre).slice(0, 60),
      metres: Math.round(metros),
      lat,
      lon,
      cadena: Boolean(conocida) || veces[clave] > 1,
    })
  }
  return [...salen.values()]
}

function lasQueCaben(tiendas, mias) {
  if (tiendas.length <= MAXIMO) return tiendas
  const tuyas = new Set(mias.map(pelado))
  const primero = tiendas.filter((t) => tuyas.has(pelado(t.name)))
  const cadenas = [...primero, ...tiendas.filter((t) => t.cadena && !primero.includes(t))]
  const otras = tiendas.filter((t) => !cadenas.includes(t))
  const salen = cadenas.slice(0, Math.max(MAXIMO_CADENAS, MAXIMO - otras.length))
  return [...salen, ...otras.slice(0, MAXIMO - salen.length)].sort((a, b) => a.metres - b.metres)
}

/**
 * Las cadenas de alrededor de `aqui` (`{lat, lon}`), la más cercana delante. Las que
 * ya son tuyas (`mias`) salen siempre que estén. Si el mapa no llega entero, falla.
 */
export async function tiendasCerca(aqui, mias = []) {
  const signal = AbortSignal.timeout(PACIENCIA)
  const mapa = await pide(MAPA, signal)
  const [plantilla] = (await mapa.json()).tiles
  let tiendas = porCadena(await alrededor(plantilla, aqui, CERCA, signal), aqui, CERCA, SUPER)
  if (tiendas.length < BASTAN) {
    tiendas = porCadena(await alrededor(plantilla, aqui, LEJOS, signal), aqui, LEJOS, BARRIO)
  }
  return lasQueCaben(tiendas, mias)
}
