// La tarjeta que Fitit enseña dentro del chat (`backend/app/mcp_card.html`). No es
// de la app, pero es HTML y JavaScript, y aquí es donde hay con qué ejecutarlo.
// El chat es esta prueba: contesta por `postMessage` como manda MCP Apps.
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

import { JSDOM } from 'jsdom'

const HTML = readFileSync(resolve(process.cwd(), '../backend/app/mcp_card.html'), 'utf8')

const HUEVO = { id: 1, food_id: 10, food: 'Huevo', grams: 120, meal: 'desayuno', kcal: 170, estimated: false, measure: null, measure_count: null }
const CAFE = { id: 2, food_id: 11, food: 'Café con leche', grams: 200, meal: 'desayuno', kcal: null, estimated: true, measure: 'taza', measure_count: 1 }
const DIA = { date: '2026-12-29', kcal: 170, protein: null, target_kcal: 2230, remaining_kcal: 2060 }

function abre({ logged = [HUEVO, CAFE], items = [{ food_id: 10, pieces: 2 }, { food_id: 11, measure: 'taza', count: 1 }], day = DIA, unresolved = [], guardado = logged, falla = () => false, args = {} } = {}) {
  const llamadas = []
  const avisos = []
  let filas = structuredClone(guardado)
  const herramienta = ({ name, arguments: a }) => {
    if (name === 'get_day') return { date: day.date, entries: filas, totals: { kcal: day.kcal }, target_kcal: day.target_kcal }
    if (name === 'undo_entries') return { undone: a.entry_ids }
    const fila = filas.find((f) => f.id === a.entry_id)
    const grams = a.grams ?? (a.pieces ? a.pieces * 60 : fila.grams * (a.measure_count / fila.measure_count))
    const nueva = { ...fila, grams, kcal: fila.kcal && (fila.kcal * grams) / fila.grams, measure_count: a.measure_count ?? fila.measure_count }
    filas = filas.map((f) => (f === fila ? nueva : f))
    return { before: fila, entry: nueva, day: { ...day, kcal: 999 } }
  }
  const dom = new JSDOM(HTML, {
    runScripts: 'dangerously',
    pretendToBeVisual: true,
    beforeParse(w) {
      const manda = (m) => setTimeout(() => w.dispatchEvent(new w.MessageEvent('message', { data: { jsonrpc: '2.0', ...m } })))
      w.postMessage = (m) => {
        if (m.method === 'ui/initialize') manda({ id: m.id, result: { protocolVersion: '2026-01-26', hostCapabilities: { serverTools: {}, updateModelContext: {} }, hostContext: { theme: 'dark' } } })
        else if (m.method === 'ui/notifications/initialized') {
          manda({ method: 'ui/notifications/tool-input', params: { arguments: { items, ...args } } })
          manda({ method: 'ui/notifications/tool-result', params: { content: [], structuredContent: { logged, unresolved, day } } })
        } else if (m.method === 'tools/call') {
          llamadas.push(m.params)
          manda(falla(m.params) ? { id: m.id, result: { isError: true, content: [{ type: 'text', text: 'no' }] } } : { id: m.id, result: { content: [], structuredContent: herramienta(m.params) } })
        } else if (m.method === 'ui/update-model-context') {
          avisos.push(m.params.content[0].text)
          manda({ id: m.id, result: {} })
        }
      }
    },
  })
  const doc = dom.window.document
  return {
    doc,
    llamadas,
    avisos,
    texto: () => doc.querySelector('main').textContent.replace(/\s+/g, ' ').trim(),
    boton: (nombre) => [...doc.querySelectorAll('button')].find((b) => (b.getAttribute('aria-label') ?? b.textContent) === nombre),
    escrituras: () => llamadas.filter((l) => l.name !== 'get_day'),
  }
}
const espera = (fn) => vi.waitFor(fn, { timeout: 3000 })

describe('la tarjeta de comida en el chat', () => {
  it('enseña lo apuntado con las cifras de Fitit, y lo desconocido como —', async () => {
    const t = abre()
    await espera(() => expect(t.texto()).toContain('Desayuno'))
    expect(t.texto()).toContain('Huevo170 kcal')
    expect(t.texto()).toContain('Café con leche≈ — kcal')
    expect(t.texto()).toContain('Llevas 170 de 2.230 kcal')
    expect(t.doc.documentElement.dataset.theme).toBe('dark')
  })

  it('un toque en + corrige las piezas, y las kcal las dice Fitit', async () => {
    const t = abre()
    await espera(() => expect(t.boton('Más Huevo')).toBeTruthy())
    t.boton('Más Huevo').click()
    expect(t.texto()).toContain('−3+')
    await espera(() => expect(t.texto()).toContain('255 kcal'))
    expect(t.texto()).toContain('Llevas 999 de 2.230 kcal')
    expect(t.escrituras()).toEqual([{ name: 'edit_entry', arguments: { request_id: expect.any(String), entry_id: 1, pieces: 3 } }])
    await espera(() => expect(t.avisos.at(-1)).toContain('Huevo'))
  })

  it('varios toques seguidos se guardan de una vez', async () => {
    const t = abre()
    await espera(() => expect(t.boton('Más Café con leche')).toBeTruthy())
    for (let i = 0; i < 3; i++) t.boton('Más Café con leche').click()
    await espera(() => expect(t.escrituras()).toHaveLength(1))
    expect(t.escrituras()[0].arguments).toMatchObject({ entry_id: 2, measure_count: 4 })
  })

  it('lo pesado en gramos va de 10 en 10 y no baja de ahí', async () => {
    const t = abre({ logged: [{ ...HUEVO, food: 'Arroz', grams: 20 }], items: [{ food_id: 10, grams: 20 }] })
    await espera(() => expect(t.boton('Menos Arroz')).toBeTruthy())
    t.boton('Menos Arroz').click()
    expect(t.boton('Menos Arroz').disabled).toBe(true)
    await espera(() => expect(t.escrituras()[0]?.arguments).toMatchObject({ entry_id: 1, grams: 10 }))
  })

  it('si no se guarda, vuelve a lo que había y lo dice', async () => {
    const t = abre({ falla: (p) => p.name === 'edit_entry' })
    await espera(() => expect(t.boton('Más Huevo')).toBeTruthy())
    t.boton('Más Huevo').click()
    await espera(() => expect(t.texto()).toContain('No se ha podido cambiar'))
    expect(t.texto()).toContain('−2+')
  })

  it('Deshacer lo quita todo', async () => {
    const t = abre()
    await espera(() => expect(t.boton('Deshacer')).toBeTruthy())
    t.boton('Deshacer').click()
    await espera(() => expect(t.texto()).toContain('Quitado de tu diario'))
    expect(t.escrituras()).toEqual([{ name: 'undo_entries', arguments: { request_id: expect.any(String), entry_ids: [1, 2] } }])
    expect(t.boton('Más Huevo')).toBeUndefined()
  })

  it('al volver al chat enseña lo que hay ahora, no lo que hubo', async () => {
    const t = abre({ guardado: [{ ...HUEVO, grams: 180, kcal: 255 }] })
    await espera(() => expect(t.texto()).toContain('Huevo255 kcal−3+'))
    expect(t.texto()).not.toContain('Café')
  })

  it('dice lo que no se apuntó', async () => {
    const t = abre({ unresolved: [{ text: 'lentejas', status: 'ambiguous' }] })
    await espera(() => expect(t.texto()).toContain('Sin apuntar: lentejas'))
  })
})
