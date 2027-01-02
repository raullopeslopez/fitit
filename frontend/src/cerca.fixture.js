// Un mapa de prueba: trozos de verdad, con las tiendas que se digan. Lo que se prueba
// lee los mismos bytes que manda OpenFreeMap.
import { PbfWriter } from 'pbf'

const Z = 14
const LADO = 4096

function tesela(x, y, sitios) {
  const claves = ['name', 'name:es', 'subclass']
  const valores = []
  const puntos = []
  for (const { nombre, es, clase = 'supermarket', lat, lon } of sitios) {
    const gx = ((lon + 180) / 360) * 2 ** Z
    const gy = ((1 - Math.asinh(Math.tan((lat * Math.PI) / 180)) / Math.PI) / 2) * 2 ** Z
    // Con margen: las teselas repiten lo que cae justo al otro lado del borde.
    if (gx < x - 0.05 || gx > x + 1.05 || gy < y - 0.05 || gy > y + 1.05) continue
    const tags = []
    for (const [i, v] of [nombre, es, clase].entries()) if (v) tags.push(i, valores.push(v) - 1)
    puntos.push({ tags, x: Math.round((gx - x) * LADO), y: Math.round((gy - y) * LADO) })
  }
  const zigzag = (n) => (n << 1) ^ (n >> 31)
  const pbf = new PbfWriter()
  pbf.writeMessage(3, (_, capa) => {
    capa.writeVarintField(15, 2)
    capa.writeStringField(1, 'poi')
    for (const p of puntos) {
      capa.writeMessage(2, (__, f) => {
        f.writePackedVarint(2, p.tags)
        f.writeVarintField(3, 1)
        f.writePackedVarint(4, [9, zigzag(p.x), zigzag(p.y)])
      })
    }
    for (const c of claves) capa.writeStringField(3, c)
    for (const v of valores) capa.writeMessage(4, (__, f) => f.writeStringField(1, v))
    capa.writeVarintField(5, LADO)
  })
  return pbf.finish()
}

/** `fetch` con esas tiendas en el mapa; lo demás lo contesta `resto`. */
export const mapaCon = (sitios, resto) => async (url, opciones) => {
  const dir = String(url?.url ?? url)
  if (dir.endsWith('/planet')) return Response.json({ tiles: ['https://mapa.test/{z}/{x}/{y}.pbf'] })
  const trozo = dir.match(/^https:\/\/mapa\.test\/14\/(\d+)\/(\d+)\.pbf$/)
  return trozo ? new Response(tesela(+trozo[1], +trozo[2], sitios)) : resto(url, opciones)
}
