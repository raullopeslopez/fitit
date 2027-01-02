import { mapaCon } from './cerca.fixture.js'
import { tiendasCerca } from './cerca.js'

const AQUI = { lat: 40.41678, lon: -3.70379 }
const METROS_POR_GRADO = 111_195
const a = (metros, nombre, mas = {}) => ({ nombre, lat: AQUI.lat + metros / METROS_POR_GRADO, lon: AQUI.lon, ...mas })
const nombres = (tiendas) => tiendas.map((t) => t.name)
let pedidas

function hay(...sitios) {
  pedidas = []
  const mapa = mapaCon(sitios)
  vi.stubGlobal('fetch', (url, opciones) => {
    pedidas.push(String(url))
    return mapa(url, opciones)
  })
}

describe('Las tiendas cercanas, del propio mapa', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('de cada cadena sale una vez la más próxima, de cerca a lejos', async () => {
    hay(a(900, 'Mercadona'), a(400, 'Mercadona'), a(700, 'Lidl'), a(200, 'Mercado de abastos', { clase: 'marketplace' }))
    const tiendas = await tiendasCerca(AQUI)
    expect(nombres(tiendas)).toEqual(['Mercado de abastos', 'Mercadona', 'Lidl'])
    expect(tiendas[1].metres).toBeGreaterThan(390)
    expect(tiendas[1].metres).toBeLessThan(410)
    expect(tiendas[1].lat).toBeCloseTo(AQUI.lat + 400 / METROS_POR_GRADO, 4)
  })

  it('los formatos de una cadena son la misma tienda', async () => {
    hay(a(800, 'Dia'), a(300, 'DIA Market'), a(400, 'Dia%'), a(500, 'Carrefour City'), a(1200, 'Carrefour'), a(600, 'Aldi'))
    expect(nombres(await tiendasCerca(AQUI))).toEqual(['Dia', 'Carrefour', 'Aldi'])
  })

  it('dos tiendas sin cadena no se juntan por empezar igual, y sin nombre no cuenta', async () => {
    hay(a(300, 'Mercado'), a(500, 'Mercado Central'), a(600, 'La Huerta'), a(100, ''))
    expect(nombres(await tiendasCerca(AQUI))).toEqual(['Mercado', 'Mercado Central', 'La Huerta'])
  })

  it('usa el nombre en español si lo hay', async () => {
    hay(a(300, 'Mercat Central', { es: 'Mercado Central' }))
    expect(nombres(await tiendasCerca(AQUI))).toEqual(['Mercado Central'])
  })

  it('en la ciudad, las tiendas de barrio no salen', async () => {
    hay(a(50, 'Alimentación Sol', { clase: 'convenience' }), a(60, 'Zapatería', { clase: 'shoes' }), a(300, 'Lidl'), a(400, 'Aldi'), a(500, 'Dia'))
    expect(nombres(await tiendasCerca(AQUI))).toEqual(['Lidl', 'Aldi', 'Dia'])
  })

  it('con pocas cerca, mira más lejos y cuenta las de barrio', async () => {
    hay(a(700, 'Lidl'), a(3000, 'Autoservicio Ana', { clase: 'convenience' }), a(4500, 'Consum'))
    expect(nombres(await tiendasCerca(AQUI))).toEqual(['Lidl', 'Autoservicio Ana', 'Consum'])
  })

  it('en el centro, las pequeñas no echan a las cadenas ni a las tuyas', async () => {
    const chicas = Array.from({ length: 14 }, (_, n) => a(50 + n, `Tienda ${n}`))
    hay(...chicas, a(900, 'Mercadona'), a(1000, 'Lidl'), a(1200, 'La Huerta'))
    const salen = nombres(await tiendasCerca(AQUI, ['La Huerta']))
    expect(salen).toHaveLength(12)
    expect(salen).toEqual(expect.arrayContaining(['Mercadona', 'Lidl', 'La Huerta']))
  })

  it('que no haya ninguna es una respuesta, no un fallo', async () => {
    hay()
    expect(await tiendasCerca(AQUI)).toEqual([])
  })

  it('no dice dónde estás: pide los trozos del mapa', async () => {
    hay(a(300, 'Lidl'), a(400, 'Aldi'), a(500, 'Dia'))
    await tiendasCerca(AQUI)
    expect(pedidas.length).toBeLessThanOrEqual(10)
    expect(pedidas.join()).not.toMatch(/40\.4|3\.70/)
  })

  it('si falta un trozo del mapa, falla: no es que no haya tiendas', async () => {
    vi.stubGlobal('fetch', async (url) =>
      String(url).endsWith('/planet')
        ? Response.json({ tiles: ['https://mapa.test/{z}/{x}/{y}.pbf'] })
        : new Response('', { status: 503 }),
    )
    await expect(tiendasCerca(AQUI)).rejects.toThrow()
  })
})
