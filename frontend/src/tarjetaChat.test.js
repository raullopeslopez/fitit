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

function abre({ logged = [HUEVO, CAFE], items = [{ food_id: 10, pieces: 2 }, { food_id: 11, measure: 'taza', count: 1 }], day = DIA, unresolved = [], guardado = logged, falla = () => false, porque = 'no', args = {}, resultado = { logged, unresolved, day }, contesta } = {}) {
  const llamadas = []
  const avisos = []
  const abiertos = []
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
        if (m.method === 'ui/initialize') manda({ id: m.id, result: { protocolVersion: '2026-01-26', hostCapabilities: { openLinks: {}, serverTools: {}, updateModelContext: {} }, hostContext: { theme: 'dark' } } })
        else if (m.method === 'ui/notifications/initialized') {
          manda({ method: 'ui/notifications/tool-input', params: { arguments: { items, ...args } } })
          manda({ method: 'ui/notifications/tool-result', params: { content: [], structuredContent: resultado } })
        } else if (m.method === 'tools/call') {
          llamadas.push(m.params)
          manda(falla(m.params) ? { id: m.id, result: { isError: true, content: [{ type: 'text', text: porque }] } } : { id: m.id, result: { content: [], structuredContent: (contesta ?? herramienta)(m.params) } })
        } else if (m.method === 'ui/open-link') {
          abiertos.push(m.params.url)
          manda({ id: m.id, result: {} })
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
    abiertos,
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

// Lo que contesta `save_dish`, con la misma página. Una receta es un solo objeto: lo
// tocado se guarda junto y sobre lo que hay ahora, no sobre lo que se pintó.
const POLLO = { food_id: 20, food: 'Pechuga de pollo', grams: 300, kcal: 330, estimated: false, source_text: '300 g de pollo' }
const ACEITE = { food_id: 21, food: 'Aceite de oliva', grams: 20, kcal: 180, estimated: true, source_text: 'un chorrito de aceite' }
const SAL = { food_id: 22, food: 'Sal', grams: 3, kcal: 0, estimated: true, source_text: null }
const YUZU = { name: 'Yuzu', grams: 10, estimated: true, source_text: 'un poco de yuzu' }

function abreReceta({ lineas = [POLLO, ACEITE, SAL], sueltos = [], ahora, falla = () => false, ...mas } = {}) {
  let receta = ahora ?? { dish_id: 7, name: 'Brochetas', servings: 2, ingredients: lineas, unresolved: sueltos, per_serving: { kcal: sueltos.length ? null : 255 } }
  const t = abre({
    falla,
    resultado: { dish_id: 7, name: 'Brochetas', saved: true, replaced: false, already_saved: false, from_video: false, servings: 2, ingredients: lineas, unresolved: sueltos.map((p) => ({ text: p.name, status: 'missing' })), per_serving: { kcal: sueltos.length ? null : 255 }, ...mas },
    contesta: ({ name, arguments: a }) => {
      if (name === 'get_dish') return { recipe: structuredClone(receta), candidates: [] }
      const con = a.ingredients.filter((i) => i.food_id).map((i) => ({ ...receta.ingredients.find((r) => r.food_id === i.food_id), ...i }))
      const sin = a.ingredients.filter((i) => !i.food_id)
      receta = { ...receta, ingredients: con, unresolved: sin, per_serving: { kcal: sin.length ? null : 300 } }
      return { ...receta, saved: true, replaced: true, unresolved: sin.map((p) => ({ text: p.name, status: 'missing' })) }
    },
  })
  return { ...t, cambiaReceta: (f) => { receta = f(receta) } }
}
const guardados = (t) => t.llamadas.filter((l) => l.name === 'save_dish').map((l) => l.arguments)

describe('la tarjeta de la receta guardada en el chat', () => {
  it('enseña la receta, lo estimado con ≈ y de dónde salió', async () => {
    const t = abreReceta({ from_video: true })
    await espera(() => expect(t.texto()).toContain('Brochetas'))
    expect(t.texto()).toContain('Guardada · 2 raciones · sacada del vídeo')
    expect(t.texto()).toContain('Pechuga de pollo−300 g+')
    expect(t.texto()).toContain('Aceite de oliva−≈ 20 g+')
    expect(t.texto()).toContain('255 kcal por ración')
    expect(t.boton('Deshacer')).toBeUndefined()
  })

  it('dice si ya la tenías o si se ha corregido, y una ración en singular', async () => {
    const ya = abreReceta({ saved: false, already_saved: true })
    await espera(() => expect(ya.texto()).toContain('Ya la tenías · 2 raciones'))
    expect(ya.texto()).not.toContain('vídeo')
    const corregida = abreReceta({ replaced: true, servings: 1, ahora: { dish_id: 7, name: 'Brochetas', servings: 1, ingredients: [POLLO], unresolved: [], per_serving: { kcal: 330 } } })
    await espera(() => expect(corregida.texto()).toContain('Corregida · 1 ración'))
  })

  it('un toque en + guarda la receta entera con esa cantidad, que ya no es estimada', async () => {
    const t = abreReceta()
    await espera(() => expect(t.boton('Más Aceite de oliva')).toBeTruthy())
    t.boton('Más Aceite de oliva').click()
    expect(t.texto()).toContain('−25 g+')
    expect(t.texto()).toContain('… kcal por ración')
    await espera(() => expect(t.texto()).toContain('300 kcal por ración'))
    expect(guardados(t)).toEqual([{
      request_id: expect.any(String),
      dish_id: 7,
      user_confirmed: true,
      ingredients: [
        { food_id: 20, grams: 300, estimated: false, source_text: '300 g de pollo' },
        { food_id: 21, grams: 25, estimated: false, source_text: 'un chorrito de aceite' },
        { food_id: 22, grams: 3, estimated: true, source_text: null },
      ],
    }])
    await espera(() => expect(t.avisos.at(-1)).toContain('Aceite de oliva 25 g'))
  })

  it('dos ingredientes tocados seguidos se guardan juntos, sin pisarse', async () => {
    const t = abreReceta()
    await espera(() => expect(t.boton('Más Sal')).toBeTruthy())
    t.boton('Más Pechuga de pollo').click()
    t.boton('Más Sal').click()
    await espera(() => expect(t.texto()).toContain('300 kcal por ración'))
    expect(guardados(t).map((g) => g.ingredients.map((i) => i.grams))).toEqual([[310, 20, 4]])
  })

  it('lo tocado mientras se guarda se guarda después, sobre lo anterior', async () => {
    const t = abreReceta()
    await espera(() => expect(t.boton('Más Sal')).toBeTruthy())
    t.boton('Más Pechuga de pollo').click()
    await espera(() => expect(guardados(t)).toHaveLength(1))
    t.boton('Más Sal').click()
    await espera(() => expect(guardados(t)).toHaveLength(2))
    expect(guardados(t)[1].ingredients.map((i) => i.grams)).toEqual([310, 20, 4])
  })

  it('lo que Fitit no conoce se ve, deja las kcal en — y no se pierde al corregir', async () => {
    const t = abreReceta({ sueltos: [YUZU] })
    await espera(() => expect(t.texto()).toContain('Yuzu−≈ 10 g+'))
    expect(t.texto()).toContain('— kcal por ración')
    expect(t.texto()).toContain('Fitit no conoce Yuzu y no puede sumar las kcal.')
    t.boton('Más Pechuga de pollo').click()
    await espera(() => expect(guardados(t)).toHaveLength(1))
    expect(guardados(t)[0].ingredients.at(-1)).toEqual({ name: 'Yuzu', grams: 10, estimated: true, source_text: 'un poco de yuzu' })
    await espera(() => expect(t.texto()).toContain('Yuzu−≈ 10 g+'))
  })

  it('al volver al chat enseña la receta de ahora', async () => {
    const t = abreReceta({ ahora: { dish_id: 7, name: 'Brochetas de martes', servings: 2, ingredients: [{ ...POLLO, grams: 400 }], unresolved: [], per_serving: { kcal: 220 } } })
    await espera(() => expect(t.texto()).toContain('Brochetas de martes'))
    expect(t.texto()).toContain('−400 g+')
    expect(t.texto()).not.toContain('Aceite')
    expect(t.texto()).toContain('220 kcal por ración')
  })

  it('si la receta ha cambiado por otro lado, no la pisa: enseña la de ahora', async () => {
    const t = abreReceta()
    await espera(() => expect(t.boton('Más Sal')).toBeTruthy())
    await espera(() => expect(t.llamadas).toHaveLength(1))
    t.cambiaReceta((r) => ({ ...r, ingredients: [POLLO, SAL] }))
    t.boton('Más Sal').click()
    await espera(() => expect(t.texto()).toContain('La receta ha cambiado. Prueba otra vez.'))
    expect(guardados(t)).toEqual([])
    expect(t.texto()).not.toContain('Aceite')
  })

  it('si no se guarda, vuelve a lo que había y lo dice', async () => {
    const t = abreReceta({ falla: (p) => p.name === 'save_dish' })
    await espera(() => expect(t.boton('Más Sal')).toBeTruthy())
    t.boton('Más Sal').click()
    await espera(() => expect(t.texto()).toContain('No se ha podido cambiar. Prueba otra vez.'))
    expect(t.texto()).toContain('Sal−≈ 3 g+')
  })

  const VIDEO = 'https://www.youtube.com/watch?v=OJIuSDgylfs'
  it('de un vídeo, enseña su miniatura, y tocarla lo abre', async () => {
    const t = abreReceta({ source_url: VIDEO })
    await espera(() => expect(t.boton('Ver el vídeo')).toBeTruthy())
    const foto = t.doc.querySelector('img')
    expect(foto.src).toBe('https://i.ytimg.com/vi/OJIuSDgylfs/hq720.jpg')
    t.boton('Ver el vídeo').click()
    await espera(() => expect(t.abiertos).toEqual([VIDEO]))
    // Tocar una cantidad no la vuelve a cargar.
    t.boton('Más Sal').click()
    expect(t.doc.querySelector('img')).toBe(foto)
  })

  it('si la grande no existe prueba la pequeña, y si tampoco, se queda sin imagen', async () => {
    const t = abreReceta({ source_url: VIDEO })
    await espera(() => expect(t.doc.querySelector('img')).toBeTruthy())
    const falla = () => t.doc.querySelector('img').dispatchEvent(new t.doc.defaultView.Event('error'))
    falla()
    expect(t.doc.querySelector('img').src).toBe('https://i.ytimg.com/vi/OJIuSDgylfs/mqdefault.jpg')
    falla()
    expect(t.boton('Ver el vídeo')).toBeUndefined()
    t.boton('Más Sal').click()
    expect(t.doc.querySelector('img')).toBeNull()
  })

  it('el hueco gris que YouTube manda por una miniatura que no existe tampoco vale', async () => {
    const t = abreReceta({ source_url: VIDEO })
    await espera(() => expect(t.doc.querySelector('img')).toBeTruthy())
    const foto = t.doc.querySelector('img')
    Object.defineProperty(foto, 'naturalWidth', { value: 120 })
    foto.dispatchEvent(new t.doc.defaultView.Event('load'))
    expect(foto.src).toBe('https://i.ytimg.com/vi/OJIuSDgylfs/mqdefault.jpg')
  })

  it('de una web o del chat, sin imagen', async () => {
    for (const source_url of ['https://blog.example/receta?v=OJIuSDgylfs', null]) {
      const t = abreReceta({ source_url })
      await espera(() => expect(t.texto()).toContain('Brochetas'))
      expect(t.doc.querySelector('img')).toBeNull()
    }
  })

  it('dice con qué se cocina, a cuánto y cuánto rato, antes de los ingredientes', async () => {
    const t = abreReceta({ cooking: [{ how: 'Sartén', heat: 'fuego medio', time: '3 min por lado' }, { how: 'Batidora', heat: null, time: null }, { how: 'Air fryer', heat: '≈ 180 °C', time: '12 min' }] })
    await espera(() => expect(t.texto()).toContain('Sartén fuego medio · 3 min por lado'))
    expect(t.texto()).toMatch(/Batidora ?Air fryer ≈ 180 °C · 12 min ?Pechuga de pollo/)
  })

  const CON_PASOS = (notes) => ({ dish_id: 7, name: 'Brochetas', servings: 2, ingredients: [POLLO], unresolved: [], per_serving: { kcal: 255 }, notes })
  it('los pasos van plegados, numerados, y siguen abiertos al tocar una cantidad', async () => {
    const t = abreReceta({ ahora: CON_PASOS('1. Mezcla la carne.\n\n- Air fryer a 180 °C, 12 min.') })
    await espera(() => expect(t.doc.querySelector('summary')?.textContent).toBe('Ver los 2 pasos'))
    const pasos = () => t.doc.querySelector('details')
    expect(pasos().open).toBe(false)
    expect([...pasos().querySelectorAll('ol li')].map((p) => p.textContent)).toEqual(['Mezcla la carne.', 'Air fryer a 180 °C, 12 min.'])
    pasos().open = true
    await espera(() => expect(t.doc.querySelector('summary').textContent).toBe('Pasos'))
    t.boton('Más Pechuga de pollo').click()
    expect(pasos().open).toBe(true)
  })

  it('sin pasos no hay nada que desplegar', async () => {
    const t = abreReceta({ ahora: CON_PASOS(null) })
    await espera(() => expect(t.llamadas).toHaveLength(1))
    expect(t.doc.querySelector('details')).toBeNull()
  })

  it('la cifra va antes que los ingredientes', async () => {
    const t = abreReceta()
    await espera(() => expect(t.texto()).toMatch(/255 kcal por ración.*Pechuga de pollo/))
  })
})

// Lo que contesta `preview_dish`: la receta que aún no es tuya, con el botón que la guarda.
const PASOS = 'Mezcla la carne.\nAir fryer a 180 °C, 12 min.'
const COCINA = [{ how: 'Air fryer', heat: '180 °C', time: '12 min' }]
function abreBorrador({ lineas = [POLLO, ACEITE], sueltos = [], tengo = null, args = {}, ...mas } = {}) {
  const pedido = {
    name: 'Brochetas', servings: 2, notes: PASOS, cooking: COCINA, import_attempt_id: 'imp_1',
    ingredients: [...lineas.map((l) => ({ food_id: l.food_id, grams: l.grams })), ...sueltos.filter((s) => s.status === 'missing').map(() => YUZU)], ...args,
  }
  const previa = (ls) => ({ name: 'Brochetas', fixed: false, servings: 2, ingredients: ls, unresolved: sueltos, per_serving: { kcal: 255 }, already_saved: null, from_video: true, source_url: null, cooking: COCINA, ...mas })
  let guardada = tengo
  return abre({
    args: pedido,
    resultado: previa(lineas),
    falla: mas.falla,
    porque: mas.porque,
    contesta: ({ name, arguments: a }) => {
      const con = (a.ingredients ?? []).filter((i) => i.food_id).map((i) => ({ ...lineas.find((l) => l.food_id === i.food_id), ...i }))
      if (name === 'get_dish') return { recipe: structuredClone(guardada), candidates: [] }
      if (name === 'preview_dish') return { ...previa(con), per_serving: { kcal: 300 }, already_saved: guardada?.source_url && guardada.source_url === mas.source_url ? { dish_id: 9, name: 'Brochetas' } : null }
      guardada = { dish_id: 9, name: 'Brochetas', servings: 2, ingredients: con, unresolved: a.ingredients.filter((i) => !i.food_id), per_serving: { kcal: 300 }, cooking: COCINA, notes: PASOS, source_url: null }
      return { ...guardada, saved: true, replaced: !!a.dish_id, already_saved: false, from_video: true, unresolved: guardada.unresolved.map((u) => ({ text: u.name, status: 'missing' })) }
    },
  })
}

describe('la tarjeta de la vista previa de una receta', () => {
  it('es la misma tarjeta, dice que no está guardada y no escribe nada', async () => {
    const t = abreBorrador()
    await espera(() => expect(t.boton('Guardar receta')).toBeTruthy())
    expect(t.texto()).toContain('Sin guardar · 2 raciones · sacada del vídeo')
    expect(t.texto()).toContain('255 kcal por ración')
    expect(t.texto()).toContain('Air fryer 180 °C · 12 min')
    expect(t.texto()).toContain('Aceite de oliva−≈ 20 g+')
    expect(t.texto()).toContain('Ver los 2 pasos')
    expect(guardados(t)).toEqual([])
  })

  it('un toque la guarda entera, y pasa a ser la guardada', async () => {
    const t = abreBorrador()
    await espera(() => expect(t.boton('Guardar receta')).toBeTruthy())
    t.boton('Guardar receta').click()
    await espera(() => expect(t.texto()).toContain('Guardada · 2 raciones · sacada del vídeo'))
    expect(guardados(t)).toEqual([{
      request_id: expect.any(String), user_confirmed: true, name: 'Brochetas', servings: 2, notes: PASOS, cooking: COCINA, import_attempt_id: 'imp_1',
      ingredients: [
        { food_id: 20, grams: 300, estimated: false, source_text: '300 g de pollo' },
        { food_id: 21, grams: 20, estimated: true, source_text: 'un chorrito de aceite' },
      ],
    }])
    expect(t.boton('Guardar receta')).toBeUndefined()
    expect(t.avisos.at(-1)).toMatch(/saved.*dish_id 9/i)
    // Y desde ahí `+` corrige la guardada.
    t.boton('Más Aceite de oliva').click()
    await espera(() => expect(guardados(t)).toHaveLength(2))
    expect(guardados(t)[1].dish_id).toBe(9)
  })

  it('corregir una cantidad recalcula sin guardar, y se guarda lo corregido', async () => {
    const t = abreBorrador()
    await espera(() => expect(t.boton('Más Aceite de oliva')).toBeTruthy())
    t.boton('Más Aceite de oliva').click()
    expect(t.texto()).toContain('… kcal por ración')
    await espera(() => expect(t.texto()).toContain('300 kcal por ración'))
    expect(guardados(t)).toEqual([])
    expect(t.avisos.at(-1)).toMatch(/not saved yet.*Aceite de oliva 25 g/i)
    t.boton('Guardar receta').click()
    await espera(() => expect(guardados(t)).toHaveLength(1))
    expect(guardados(t)[0].ingredients.map((i) => i.grams)).toEqual([300, 25])
  })

  it('guardar justo después de tocar guarda lo que se ve', async () => {
    const t = abreBorrador()
    await espera(() => expect(t.boton('Más Aceite de oliva')).toBeTruthy())
    t.boton('Más Aceite de oliva').click()
    t.boton('Guardar receta').click()
    expect(t.boton('Guardando…').disabled).toBe(true)
    await espera(() => expect(t.texto()).toContain('Guardada'))
    expect(guardados(t).map((g) => g.ingredients.map((i) => i.grams))).toEqual([[300, 25]])
    expect(guardados(t)[0].ingredients[1].estimated).toBe(false)
  })

  it('si no se puede guardar lo dice, y se puede volver a tocar', async () => {
    const t = abreBorrador({ falla: (p) => p.name === 'save_dish' })
    await espera(() => expect(t.boton('Guardar receta')).toBeTruthy())
    t.boton('Guardar receta').click()
    await espera(() => expect(t.texto()).toContain('No se ha podido guardar. Prueba otra vez.'))
    expect(t.boton('Guardar receta').disabled).toBe(false)
  })

  it('si ya hay otra receta con ese nombre dice eso, porque volver a tocar no lo arregla', async () => {
    const t = abreBorrador({ falla: (p) => p.name === 'save_dish', porque: 'the user already has a recipe called "Brochetas" (dish_id 3).' })
    await espera(() => expect(t.boton('Guardar receta')).toBeTruthy())
    t.boton('Guardar receta').click()
    await espera(() => expect(t.texto()).toContain('Ya tienes otra receta que se llama Brochetas. Pídele al chat otro nombre.'))
  })

  it('dos toques seguidos guardan una vez', async () => {
    const t = abreBorrador()
    await espera(() => expect(t.boton('Guardar receta')).toBeTruthy())
    const b = t.boton('Guardar receta')
    b.click()
    b.click()
    await espera(() => expect(t.texto()).toContain('Guardada'))
    expect(guardados(t)).toHaveLength(1)
  })

  it('mientras el chat tiene que elegir un alimento no enseña nada a medias', async () => {
    const t = abreBorrador({ sueltos: [{ text: 'Queso', status: 'ambiguous' }] })
    await new Promise((r) => setTimeout(r, 100))
    expect(t.texto()).toBe('')
  })

  it('lo que Fitit no conoce se ve y se guarda con su cantidad', async () => {
    const t = abreBorrador({ sueltos: [{ text: 'Yuzu', status: 'missing' }], per_serving: { kcal: null } })
    await espera(() => expect(t.texto()).toContain('Yuzu−≈ 10 g+'))
    expect(t.texto()).toContain('Fitit no conoce Yuzu y no puede sumar las kcal.')
    t.boton('Guardar receta').click()
    await espera(() => expect(guardados(t)).toHaveLength(1))
    expect(guardados(t)[0].ingredients.at(-1)).toEqual({ name: 'Yuzu', grams: 10, estimated: true, source_text: 'un poco de yuzu' })
  })

  const TUYA = { dish_id: 9, name: 'Brochetas', servings: 2, ingredients: [POLLO, ACEITE], unresolved: [], per_serving: { kcal: 255 }, cooking: COCINA, notes: PASOS, source_url: null }
  it('al volver al chat, si ya la guardaste, no ofrece guardarla otra vez', async () => {
    const t = abreBorrador({ tengo: TUYA })
    await espera(() => expect(t.texto()).toContain('Guardada · 2 raciones'))
    expect(t.boton('Guardar receta')).toBeUndefined()
  })

  it('y si vino de un enlace también, aunque el chat repita la vista previa de entonces', async () => {
    const url = 'https://www.youtube.com/watch?v=OJIuSDgylfs'
    const t = abreBorrador({ tengo: { ...TUYA, source_url: url }, source_url: url })
    await espera(() => expect(t.texto()).toContain('Guardada · 2 raciones'))
    expect(t.boton('Guardar receta')).toBeUndefined()
    expect(guardados(t)).toEqual([])
  })

  it('si ya tienes esa receta con otras cantidades, corrige esa: no hace otra', async () => {
    const t = abreBorrador({ tengo: { ...TUYA, ingredients: [{ ...POLLO, grams: 400 }, ACEITE] } })
    await espera(() => expect(t.boton('Guardar cambios')).toBeTruthy())
    expect(t.texto()).toContain('Cambios sin guardar · 2 raciones')
    t.boton('Guardar cambios').click()
    await espera(() => expect(t.texto()).toContain('Corregida'))
    expect(guardados(t)[0].dish_id).toBe(9)
  })

  it('otra receta de un enlace distinto que se llama igual no se pisa', async () => {
    const t = abreBorrador({ tengo: TUYA, source_url: 'https://www.youtube.com/watch?v=OJIuSDgylfs' })
    await espera(() => expect(t.boton('Guardar receta')).toBeTruthy())
    await new Promise((r) => setTimeout(r, 100))
    t.boton('Guardar receta').click()
    await espera(() => expect(guardados(t)).toHaveLength(1))
    expect(guardados(t)[0].dish_id).toBeUndefined()
  })
})
