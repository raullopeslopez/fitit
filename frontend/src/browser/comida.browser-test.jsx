// Comida, medida donde se puede medir: en un navegador con motor de maquetación.
//
// Lo que esta suite comprueba es exactamente lo que jsdom no puede decir. La
// pantalla se sostiene sobre una distinción que es **de color y de altura**: un
// total desconocido se imprime `—` y no `0`, y esa raya tiene que (a) pintarse
// con la misma tinta que las cifras de al lado, para que se lea como un valor y
// no como un hueco, y (b) ocupar la misma altura de línea, para que la columna
// no se hunda. Ninguna de las dos cosas existe en jsdom: no hay pintado y
// `getBoundingClientRect()` devuelve ceros.
//
// Lo demás es geometría de teléfono: la semana en siete columnas en 430 px sin
// desbordar, y la casilla por delante de la barra de pestañas flotante en
// vez de debajo de ella — que es el defecto que esta suite se creó para cazar en
// el editor.
import { afterEach } from 'vitest'

import { page } from '@vitest/browser/context'
import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { foodDayIso } from '../food.js'
import { FOOD_DAY, abreComidas, mountComida } from './screen.jsx'
import {
  backdropOf,
  clearForcedTheme,
  contrastRatio,
  forceTheme,
  overlap,
  paintedRect,
  parseColor,
  settle,
} from './geometry.js'

afterEach(() => clearForcedTheme())

// El valor de un token, resuelto por el propio navegador.
//
// `getPropertyValue('--accent')` devuelve la cadena tal cual está escrita
// —`#e4571b`, o un `color-mix(...)` sin evaluar—, que no se puede comparar
// con un `backgroundColor` ya calculado. Pintarlo en un elemento de mentira
// y leerlo de vuelta lo normaliza, que es la única forma de comparar un
// token con un píxel sin reimplementar `color-mix` aquí.
const token = (name) => {
  const probe = document.createElement('span')
  probe.style.color = getComputedStyle(document.documentElement).getPropertyValue(name)
  document.body.appendChild(probe)
  const value = parseColor(getComputedStyle(probe).color)
  probe.remove()
  return value
}
const rgb = ([r, g, b]) => [r, g, b].map((n) => Math.round(n))
// Un token tal como lo ve un elemento: dentro de una cabecera de color no vale lo
// mismo que en la raíz.
const tokenEn = (el, name) => {
  const probe = document.createElement('span')
  probe.style.color = `var(${name})`
  el.appendChild(probe)
  const value = parseColor(getComputedStyle(probe).color)
  probe.remove()
  return value
}
const cabecera = () => document.querySelector('.comida-cabecera')
const bg = (el) => parseColor(getComputedStyle(el).backgroundColor)

// Los grupos de tomas, uno por comida (DESIGN.md → «Comida», 9A).
const grupos = () => [...document.querySelectorAll('.toma-grupo')]
const grupo = (slot) => document.querySelector(`.toma-grupo[data-slot="${slot}"]`)

// Lo que devuelve de verdad una búsqueda de «huevo» contra el catálogo CIQUAL:
// treinta filas, que es el tope del servidor (`SEARCH_LIMIT`). El tamaño es el
// dato — con una sola fila la hoja cabe en cualquier pantalla y no hay nada
// que medir.
const HUEVOS = Array.from({ length: 30 }, (_, i) => ({
  id: 700 + i,
  name: `Huevo de gallina, ${['entero', 'clara', 'yema'][i % 3]}, variedad ${i + 1}`,
  brand: null,
  source: 'ciqual',
  kcal_100g: 130 + i,
  protein_100g: 12,
  fat_100g: 9,
  carbs_100g: 0.7,
  fiber_100g: 0,
  portions: [],
  is_mine: false,
}))


// Se entra a añadir por la casilla, una sola en la pantalla, y la comida se
// elige dentro (2026-12-24). Devuelve el botón de esa comida.
async function botonAnadir(slot) {
  await userEvent.click(await screen.findByRole('button', { name: /^Añadir algo más/ }))
  return screen.findByRole('button', { name: `Destino: ${slot[0].toUpperCase()}${slot.slice(1)}` })
}

describe('Comida', () => {
  it('llega con el día pintado', async () => {
    await mountComida()
    expect(document.querySelector('.comida-cabecera')).not.toBeNull()
    expect(document.querySelector('.comida-cifra').textContent).toBe('1575')
    // Sólo lo comido: ninguna comida vacía ocupa sitio.
    expect(grupos().length).toBeGreaterThan(0)
    for (const g of grupos()) expect(g.querySelector('.comida-que')).not.toBeEmptyDOMElement()
    expect(screen.getAllByRole('button', { name: /^Añadir algo más/ })).toHaveLength(1)
  })

  it('la semana son siete columnas en una fila, y cada día es un objetivo de dedo', async () => {
    await mountComida()
    document.querySelector('.comida-titulo button').click()
    const fila = await vi.waitFor(() => {
      const el = document.querySelector('.comida-semana')
      expect(el).not.toBeNull()
      return el
    })
    const dias = [...fila.children]
    expect(dias).toHaveLength(7)
    const boxes = dias.map(paintedRect)
    const middle = (box) => box.top + box.height / 2
    for (const box of boxes) expect(middle(box)).toBeCloseTo(middle(boxes[0]), 0)
    for (const dia of dias) {
      const box = paintedRect(dia)
      expect(box.width, dia.getAttribute('aria-label')).toBeGreaterThanOrEqual(44)
      expect(box.height, dia.getAttribute('aria-label')).toBeGreaterThanOrEqual(44)
    }
    expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(window.innerWidth)
  })

  it('la raya de un dato desconocido se pinta como una cifra, no como un hueco', async () => {
    // Lo que queda no se sabe: «—», con la tinta de una cifra y no en --muted
    // (CLAUDE.md, «NULL no es 0»). Un JPEG no distingue estos dos colores;
    // `getComputedStyle` sí.
    const dia = { ...FOOD_DAY, totals: { ...FOOD_DAY.totals, kcal: null }, remaining_kcal: null }
    await mountComida({ routes: [[/\/food-log$/, dia]] })
    const cifra = document.querySelector('.comida-cifra')
    expect(cifra.textContent).toBe('—')
    for (const theme of ['light', 'dark']) {
      forceTheme(theme)
      await settle()
      expect(rgb(parseColor(getComputedStyle(cifra).color)), theme).toEqual(rgb(tokenEn(cabecera(), '--text')))
      expect(rgb(parseColor(getComputedStyle(cifra).color)), theme).not.toEqual(rgb(tokenEn(cabecera(), '--muted')))
    }
  })

  it('el pie explica la raya, se lee y ahora se toca', async () => {
    await mountComida()
    await userEvent.setup().click(screen.getByRole('button', { name: 'Ver las cifras del día' }))
    await settle()
    const note = document.querySelector('.food-unknown-chip')
    expect(note.textContent).toBe('— no es cero: 1 entrada sin proteína, 1 sin fibra.')
    expect(note.tagName).toBe('BUTTON')
    for (const theme of ['light', 'dark']) {
      forceTheme(theme)
      await settle()
      const ratio = contrastRatio(
        parseColor(getComputedStyle(note).color),
        backdropOf(note),
      )
      // 4.5 es el suelo de AA para texto normal; el pie es prosa, no un sello.
      expect(ratio, `${theme}: ${ratio.toFixed(2)}`).toBeGreaterThanOrEqual(4.5)
    }
  })

  it('la cabecera cabe en 430 px sin desbordar', async () => {
    await mountComida()
    const cabecera = document.querySelector('.comida-cabecera')
    expect(cabecera.scrollWidth).toBeLessThanOrEqual(cabecera.clientWidth)
    const box = paintedRect(cabecera)
    for (const cell of cabecera.querySelectorAll('.comida-numero, .comida-raya')) {
      const rect = paintedRect(cell)
      expect(rect.left).toBeGreaterThanOrEqual(box.left - 0.5)
      expect(rect.right).toBeLessThanOrEqual(box.right + 0.5)
    }
    // La página entera tampoco: un scroll horizontal en un teléfono es un fallo.
    expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(window.innerWidth)
  })

  it('un nombre largo no se sale de su fila', async () => {
    await mountComida()
    await abreComidas()
    const row = [...document.querySelectorAll('.toma')].find((el) => el.textContent.includes('Pan de centeno'))
    const rowBox = paintedRect(row)
    expect(paintedRect(row.querySelector('.toma-nombre')).right).toBeLessThanOrEqual(rowBox.right + 0.5)
    expect(paintedRect(row.querySelector('.toma-medida')).right).toBeLessThanOrEqual(rowBox.right + 0.5)
  })

  it('abrir la CTA trae el buscador a la pantalla', async () => {
    await mountComida()
    const user = userEvent.setup()
    await user.click(await botonAnadir('snack'))
    await settle()

    // El panel se abre al pie de una lista que ya pasa de la línea de
    // flotación. Sin traerlo a la vista, pulsar el botón no mueve la pantalla —
    // y un control que no responde se lee como roto, no como "hay más abajo".
    const field = await screen.findByLabelText('Buscar alimento')
    const rect = paintedRect(field)
    expect(rect, 'el buscador no se está pintando').not.toBeNull()
    expect(rect.top).toBeGreaterThanOrEqual(0)
    expect(rect.bottom).toBeLessThanOrEqual(window.innerHeight)

    // Y no debajo de la barra de pestañas, que es fija y va por delante.
    const nav = document.querySelector('nav.bottom-nav')
    expect(overlap(paintedRect(nav), rect), 'la barra tapa el buscador').toBeNull()

    // El cursor ya está dentro: lo siguiente que ibas a hacer era escribir.
    expect(document.activeElement).toBe(field)
  })

  // Comida simple: los frecuentes son filas (nombre, cantidad, «+»).
  it('los frecuentes son filas que se tocan, y no desbordan la pantalla', async () => {
    // Se mudaron de Comida a Añadir: la pregunta «¿qué registro?» sólo te la
    // haces cuando ya has decidido registrar algo. Y de tira horizontal pasaron
    // a chips que envuelven, porque aquí no compiten con el objetivo del día —
    // lo que antes obligaba a caber en una sola fila.
    const user = userEvent.setup()
    await mountComida()
    await user.click(await botonAnadir('desayuno'))
    await settle()
    const filas = [...document.querySelectorAll('.add-fila')]
    expect(filas.length, 'los frecuentes no se están pintando').toBeGreaterThanOrEqual(4)
    for (const fila of filas) {
      fila.scrollIntoView({ block: 'center' })
      await settle()
      // Objetivo de dedo, como todo lo que se pulsa en esta app. Los nombres de
      // CIQUAL son largos: la fila crece hacia abajo, no hacia fuera.
      for (const boton of fila.querySelectorAll('button')) {
        const rect = paintedRect(boton)
        expect(rect.height, boton.getAttribute('aria-label')).toBeGreaterThanOrEqual(36)
        expect(rect.right, boton.getAttribute('aria-label')).toBeLessThanOrEqual(window.innerWidth + 0.5)
      }
      expect(paintedRect(fila.querySelector('.add-fila-mas')).height).toBeGreaterThanOrEqual(44)
    }
    expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(window.innerWidth)
  })

  it('la puerta para añadir es un objetivo de dedo y no queda bajo la barra', async () => {
    await mountComida()
    const nav = document.querySelector('nav.bottom-nav')
    const adds = screen.getAllByRole('button', { name: /^Añadir algo más/ })
    expect(adds).toHaveLength(1)
    for (const add of adds) {
      add.scrollIntoView({ block: 'center' })
      await settle()
      const rect = paintedRect(add)
      expect(rect.height).toBeGreaterThanOrEqual(44)
      expect(rect.width).toBeGreaterThanOrEqual(44)
      expect(overlap(paintedRect(nav), rect), 'la barra flotante tapa la casilla').toBeNull()
    }
  })

  it('una comida vacía no ocupa sitio', async () => {
    await mountComida()
    // Snack es la única comida sin entradas en el fixture.
    expect(grupo('snack')).toBeNull()
  })

  it('las cinco comidas a elegir caben en una fila, también en 360 px', async () => {
    await page.viewport(360, 800)
    try {
      await mountComida()
      await botonAnadir('cena')
      await settle()
      const botones = [...document.querySelectorAll('.add-comida')]
      expect(botones).toHaveLength(5)
      for (const b of botones) {
        expect(b.scrollWidth, b.textContent).toBeLessThanOrEqual(b.clientWidth)
        expect(paintedRect(b).right).toBeLessThanOrEqual(360)
      }
    } finally {
      await page.viewport(430, 932)
    }
  })

  it('dentro de un grupo, el texto de cada fila empieza en la misma columna', async () => {
    await mountComida()
    await abreComidas()
    // El nombre empieza siempre en la misma columna: es la que se barre.
    const desayuno = grupo('desayuno')
    desayuno.scrollIntoView({ block: 'center' })
    await settle()
    const nombres = [...desayuno.querySelectorAll('.toma-nombre')]
    expect(nombres.length).toBeGreaterThanOrEqual(2)
    const izquierda = paintedRect(nombres[0]).left
    // Y más adentro que el de su comida: es suyo.
    expect(izquierda).toBeGreaterThan(paintedRect(desayuno.querySelector('.comida-nombre')).left + 10)
    for (const nombre of nombres) expect(paintedRect(nombre).left, nombre.textContent).toBeCloseTo(izquierda, 0)
    // Y cada fila llega a los dos cantos de la tarjeta.
    const lista = paintedRect(desayuno.querySelector('.toma-lista'))
    for (const fila of desayuno.querySelectorAll('.toma')) {
      const box = paintedRect(fila)
      expect(box.left, fila.textContent).toBeCloseTo(lista.left, 0)
      expect(box.right, fila.textContent).toBeCloseTo(lista.right, 0)
    }
  })

  // El alta manual creció a siete campos —Marca entró con el lector de
  // etiquetas— y «Guardar alimento» se fue por debajo del borde: quedaba a 918
  // px en una pantalla de 932, o sea fuera, y había que arrastrar para llegar a
  // él después de rellenar. Eso no se ve en jsdom, donde toda caja mide cero.
  describe('el alta de alimento', () => {
    async function abrirAlta() {
      const user = userEvent.setup()
      await mountComida()
      await user.click(await botonAnadir('desayuno'))
      await user.type(await screen.findByLabelText('Buscar alimento'), 'piquillos')
      await user.click(await screen.findByRole('button', { name: /^Crear /, timeout: 5000 }))
      await screen.findByLabelText('Nombre')
      await settle()
      return user
    }

    // La acción de la pantalla. Cambia de nombre según de dónde venga el
    // formulario —«Guardar alimento» a mano, «Dar de alta y continuar» tras una
    // lectura— porque no es lo mismo rellenar que revisar. Lo que estas pruebas
    // miden es dónde cae, que es lo mismo en los dos casos.
    const guardar = () =>
      [...document.querySelectorAll('button')].find((b) =>
        ['Guardar alimento', 'Dar de alta y continuar'].includes(b.textContent),
      )

    it('«Guardar alimento» se ve sin arrastrar', async () => {
      await abrirAlta()
      const rect = paintedRect(guardar())
      expect(rect.bottom).toBeLessThanOrEqual(window.innerHeight)
      expect(rect.height).toBeGreaterThanOrEqual(44)
    })

    it('y se puede pulsar: no hay nada por encima suyo', async () => {
      await abrirAlta()
      const boton = guardar()
      const rect = paintedRect(boton)
      // `elementFromPoint` y no sólo la caja: un elemento puede estar dentro de
      // la pantalla y aun así tener la barra de pestañas por delante, que es el
      // defecto que esta suite existe para cazar.
      const encima = document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2)
      expect(boton.contains(encima) || encima === boton).toBe(true)
    })

    // Y en su borde de abajo, que es por donde lo alcanza el pulgar y por donde
    // pasa la barra de pestañas.
    //
    // La comprobación es `elementFromPoint` y no un solapamiento de cajas: la
    // hoja es un modal en `z-40` y la barra vive en `z-10` debajo de su velo,
    // así que cruzarse con ella en la geometría no significa nada. Lo que
    // significa algo es quién recibe el toque.
    it('y también por el borde de abajo, donde pasa la barra de pestañas', async () => {
      await abrirAlta()
      const boton = guardar()
      const rect = paintedRect(boton)
      const abajo = document.elementFromPoint(rect.left + rect.width / 2, rect.bottom - 2)
      expect(boton.contains(abajo) || abajo === boton).toBe(true)
    })

    // Y por la puerta de la cámara, que es la que lo rompía: `AddFood` se
    // desplaza al abrirse, pero al pasar de la búsqueda al formulario no vuelve
    // a hacerlo — y el formulario que sale de una foto es el largo, con las
    // cinco cifras puestas. Medido antes del arreglo: el botón arrancaba a 918
    // px en una pantalla de 932, o sea fuera.
    function conFoto(input) {
      const dt = new DataTransfer()
      dt.items.add(new File([new Uint8Array([255, 216, 255])], 'e.jpg', { type: 'image/jpeg' }))
      input.files = dt.files
      input.dispatchEvent(new Event('change', { bubbles: true }))
    }

    async function fotografiar() {
      const user = userEvent.setup()
      await mountComida()
      await user.click(await botonAnadir('desayuno'))
      conFoto(document.getElementById('food-photo'))
      await screen.findByLabelText('Nombre')
      await settle()
    }

    it('tras leer una etiqueta, «Guardar alimento» también se ve', async () => {
      await fotografiar()
      expect(document.getElementById('food-name').value).toBe('Yogur natural')
      const rect = paintedRect(guardar())
      expect(rect.bottom).toBeLessThanOrEqual(window.innerHeight)
    })

    it('y se sigue viendo la segunda vez que abres el panel', async () => {
      // La primera vuelta salía bien y las siguientes no, que es la forma más
      // cara de tener un fallo: al probarlo una vez parece correcto. `AddFood`
      // se desplazaba en su primer montaje y nunca más, así que en la segunda
      // vuelta el scroll volvía a 0 y el botón nacía a 1047 px de una pantalla
      // de 932. Tres vueltas, porque con una no se distingue.
      const user = userEvent.setup()
      await mountComida()
      for (let vuelta = 1; vuelta <= 3; vuelta++) {
        await user.click(await botonAnadir('desayuno'))
        conFoto(document.getElementById('food-photo'))
        await screen.findByLabelText('Nombre')
        await settle()
        const rect = paintedRect(guardar())
        expect(rect.bottom, `vuelta ${vuelta}`).toBeLessThanOrEqual(window.innerHeight)
        await user.click(
          [...document.querySelectorAll('button')].find((b) => b.textContent === 'Cancelar'),
        )
        await settle()
      }
    })

    it('y lo primero que se ve es qué se leyó, no el final del formulario', async () => {
      await fotografiar()
      // El bloque que dice de qué columna salieron las cifras y cuántas
      // sobrevivieron es el que convierte «confirmar» en algo distinto de
      // «firmar en blanco». Si nace fuera de la pantalla, no lo lee nadie —y
      // entonces la revisión es un trámite, que es exactamente lo que no puede
      // ser.
      const bloque = paintedRect(document.querySelector('.food-origin'))
      expect(bloque.top).toBeGreaterThanOrEqual(0)
      expect(bloque.bottom).toBeLessThanOrEqual(window.innerHeight)
      // Y entero: con la mitad de arriba fuera se lee «de 5 cifras» sin saber
      // cuántas.
      expect(paintedRect(document.querySelector('.food-origin-count')).top).toBeGreaterThanOrEqual(0)
    })
  })

  // ── La pantalla Añadir, medida a 430×932 ────────────────────────────────
  //
  // Sustituye a las pruebas del pie de la hoja, que medían una pareja de
  // cámaras que ya no existe: los dos disparadores eran `.link-btn` sueltos
  // —transparentes, sin borde, tinta plena— que fluían en la misma línea que
  // «Crear …» y «Cancelar» y rompían por donde cupieran. Con una sola cámara en
  // su propia tarjeta y «Crear …» dentro de la lista, ese renglón no existe.
  //
  // Lo que queda por medir es lo de siempre: que se toque, que quepa, y que
  // nada quede debajo de nada.
  describe('la pantalla de añadir', () => {
    async function abrirBuscando(termino = 'pollo') {
      const user = userEvent.setup()
      await mountComida()
      await user.click(await botonAnadir('desayuno'))
      await settle()
      await user.type(document.getElementById('food-q'), termino)
      await vi.waitFor(() => expect(document.querySelector('.food-create')).not.toBeNull(), {
        timeout: 5000,
      })
      await settle()
      return user
    }

    // El viewport vuelve a su sitio pase lo que pase. En el cuerpo de la prueba
    // se lo salta cualquier fallo, y entonces las tres siguientes se miden
    // contra un teléfono de 600 px de alto y fallan por un motivo que no es el
    // suyo — la misma fuga que ya costó media hora con `BarcodeDetector`.
    afterEach(async () => {
      await page.viewport(430, 932)
    })

    // ── Con el teclado subido ────────────────────────────────────────────
    //
    // `interactive-widget=resizes-content` (en `index.html`) hace que el teclado
    // de Android **encoja el viewport de maquetación** en vez de dibujarse
    // encima. Emularlo es exactamente eso: 430×932 pasa a 430×600 con un IME de
    // ~330 px. Y es el estado normal de esta pantalla, no un caso raro — se abre
    // con el foco en el buscador, así que el teclado sube solo.
    //
    // La hoja de antes se rompía justo aquí: tenía techo (88dvh), crecía hacia
    // arriba y con el teclado se comía su propia cabecera; la lista quedaba
    // cortada a media fila y los disparadores apelotonados contra el pie.
    it('con el teclado subido, el buscador sigue arriba y todo se alcanza', async () => {
      const user = await abrirBuscando('pan')
      await page.viewport(430, 600)
      await settle()

      // El campo, entero y dentro: es donde está el cursor y lo que se está
      // escribiendo. Si nace por encima del borde, no hay scroll que lo
      // devuelva —era el defecto de la hoja— y la búsqueda se lee como vacía.
      const campo = paintedRect(screen.getByLabelText('Buscar alimento'))
      expect(campo.top, 'el buscador se ha ido por encima del borde').toBeGreaterThanOrEqual(0)
      expect(campo.bottom).toBeLessThanOrEqual(window.innerHeight)
      expect(campo.height).toBeGreaterThanOrEqual(44)

      // Lo que no cabe rueda, y rueda **la columna**, no la página: un scroll
      // horizontal en un teléfono es un fallo por sí solo.
      const body = document.querySelector('.food-screen-body')
      expect(body.scrollHeight, 'no hay nada que rodar, la prueba no mide nada').toBeGreaterThan(
        body.clientHeight,
      )
      expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(window.innerWidth)

      // La cámara va dentro del buscador (comida simple): con el teclado
      // subido sigue a la vista, a su lado.
      const shoot = paintedRect(document.querySelector('.food-search-camara'))
      expect(shoot.top).toBeGreaterThanOrEqual(0)
      expect(shoot.bottom).toBeLessThanOrEqual(window.innerHeight)
      expect(shoot.height).toBeGreaterThanOrEqual(44)
      // Y al fondo del recorrido se llega a lo último de la columna.
      body.scrollTop = body.scrollHeight
      await settle()
      const ultimo = paintedRect(body.lastElementChild)
      expect(ultimo.top, 'lo último no se alcanza con el teclado subido').toBeLessThanOrEqual(window.innerHeight)
      await user.click(screen.getByRole('button', { name: 'Cancelar' }))
    })

    it('la cámara es una, va en el buscador, se toca y cabe', async () => {
      await abrirBuscando()
      const shoot = document.querySelector('.food-search-camara')
      expect(document.querySelectorAll('.food-search-camara, .food-camera-shoot')).toHaveLength(1)
      expect(document.querySelector('.food-search-field').contains(shoot)).toBe(true)
      const box = paintedRect(shoot)
      // 44px es el suelo de DESIGN.md para todo lo que se toca.
      expect(box.height).toBeGreaterThanOrEqual(44)
      expect(box.right).toBeLessThanOrEqual(window.innerWidth)
      expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(window.innerWidth)
    })

    it('«Crear …» vive dentro de la lista, no como hermano de la cámara', async () => {
      await abrirBuscando()
      const crear = document.querySelector('.food-create')
      // Dentro de la tarjeta de resultados: es el desenlace de esta búsqueda,
      // no una alternativa a la foto. Como hermano del disparador se leería
      // como «o haces una foto, o lo tecleas», que es justo la elección de
      // tecnología que este rediseño quita de en medio.
      expect(document.querySelector('.food-results-card').contains(crear)).toBe(true)
      expect(document.querySelector('.food-search-field').contains(crear)).toBe(false)
    })

    it('la pantalla tapa la barra de pestañas, y no al revés', async () => {
      await abrirBuscando()
      const nav = paintedRect(document.querySelector('nav.bottom-nav'))
      // Añadir es modal y ocupa la pantalla: que cubra la navegación mientras
      // está abierta es lo normal. Lo que sería un defecto es que la barra, con
      // menos `z-index`, gane la carrera y se coma un control — por eso esto no
      // lee el CSS, pregunta con `elementFromPoint` qué hay de verdad ahí.
      const controls = [...document.querySelectorAll('.food-screen button, .food-screen input')]
      expect(controls.length, 'la pantalla no trae controles').toBeGreaterThan(3)
      for (const control of controls) {
        const rect = paintedRect(control)
        const hit = overlap(nav, rect)
        if (!hit) continue
        const atPoint = document.elementFromPoint(
          (hit.left + hit.right) / 2,
          (hit.top + hit.bottom) / 2,
        )
        expect(
          control === atPoint || control.contains(atPoint) || control.parentElement === atPoint,
          `la barra se come «${control.textContent || control.id}»`,
        ).toBe(true)
      }
    })

    it('mientras lee, el disparador se ve apagado de verdad', async () => {
      const user = await abrirBuscando()
      const real = window.fetch
      // La lectura se queda colgada a propósito: es el estado que dura hasta
      // veintiséis segundos (dos intentos de doce más la espera de en medio,
      // `backend/app/gemini.py`) y el único en el que se puede mirar.
      window.fetch = (url, opts) =>
        String(url).includes('/foods/label') ? new Promise(() => {}) : real(url, opts)
      try {
        await user.upload(
          document.getElementById('food-photo'),
          new File([new Uint8Array([255, 216, 255])], 'e.jpg', { type: 'image/jpeg' }),
        )
        await settle()
        const shoot = document.querySelector('.food-search-camara')
        // Apagado quiere decir apagado, no sólo `disabled` en un input que no
        // se ve: menos tinta, y el cursor deja de prometer que se puede pulsar.
        expect(Number(getComputedStyle(shoot).opacity)).toBeLessThan(1)
        expect(getComputedStyle(shoot).cursor).toBe('default')
        // El punto que late es el mismo de una serie encolada, no uno nuevo; va
        // en la línea «Leyendo…» bajo el buscador.
        expect(document.querySelector('.food-search-note .pending-dot')).not.toBeNull()
      } finally {
        window.fetch = real
      }
    })

    it('el peldaño de en medio pone sus dos salidas hombro con hombro', async () => {
      window.BarcodeDetector = class {
        detect() {
          return Promise.resolve([{ rawValue: '8410128750121' }])
        }
      }
      window.createImageBitmap = () => Promise.resolve({})
      // El código lo contesta el arnés (`/foods/barcode/` → `refusal: unknown`).
      // Envolver `window.fetch` aquí no serviría: `mountComida` instala el suyo
      // encima al montar, y el envoltorio se pierde sin decir nada.
      try {
        const user = userEvent.setup()
        await mountComida()
        await user.click(await botonAnadir('desayuno'))
        await settle()
        await user.upload(
          document.getElementById('food-photo'),
          new File([new Uint8Array([255, 216, 255])], 'c.jpg', { type: 'image/jpeg' }),
        )
        await vi.waitFor(
          () => expect(document.querySelector('.food-escalada-actions')).not.toBeNull(),
          { timeout: 5000 },
        )
        await settle()
        const [foto, teclear] = [...document.querySelectorAll('.food-escalada-actions > *')].map(
          paintedRect,
        )
        // Las dos son salidas válidas, así que pesan lo mismo y van a la par:
        // «Teclearlo» no es rendirse — para un guiso de casa es la vía normal.
        expect(Math.round(foto.top)).toBe(Math.round(teclear.top))
        expect(Math.round(foto.height)).toBe(Math.round(teclear.height))
        expect(foto.height).toBeGreaterThanOrEqual(44)
        expect(foto.right).toBeLessThanOrEqual(teclear.left + 0.5)
        expect(Math.abs(foto.width - teclear.width)).toBeLessThanOrEqual(1)
        expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(window.innerWidth)
      } finally {
        delete window.BarcodeDetector
        delete window.createImageBitmap
      }
    })
  })

  // ── El contrato de color, medido sobre el color realmente pintado ────────
  //
  // Aquí es donde el contrato se puede afirmar de verdad: en jsdom no hay motor
  // de maquetación y `getComputedStyle` no resuelve `color-mix`, así que la
  // suite de siempre sólo puede decir qué pieza lleva cada papel. Esto lee el
  // color que sale por el píxel, en los dos esquemas.
  describe('el contrato de color', () => {

    // La raya del día: lo comido en tinta sobre un carril suave; pasarse no la tiñe.
    it('lo comido se pinta en tinta, sobre el fondo de la pantalla, de día y de noche', async () => {
      await mountComida()
      document.querySelector('.comida-titulo button').click()
      await settle()
      for (const theme of ['light', 'dark']) {
        forceTheme(theme)
        await settle()
        const raya = document.querySelector('.comida-raya')
        expect(paintedRect(raya).height, theme).toBeCloseTo(6, 0)
        const lleno = raya.querySelector('.comida-raya-lleno')
        expect(lleno.getBoundingClientRect().width, theme).toBeGreaterThan(0)
        await new Promise((r) => setTimeout(r, 350))
        expect(rgb(bg(lleno)), theme).toEqual(rgb(token('--text')))
        expect(bg(cabecera())[3], theme).toBe(0)
        // Un gráfico necesita 3:1 contra lo que tiene detrás.
        expect(contrastRatio(bg(lleno), backdropOf(raya)), theme).toBeGreaterThanOrEqual(3)
        const hoy = document.querySelector('.comida-dia.is-actual .comida-dia-barra')
        expect(rgb(bg(hoy)), theme).toEqual(rgb(token('--text')))
      }
    })

    it('sin cerrar el objetivo, --pr no aparece en ninguna barra', async () => {
      await mountComida()
      document.querySelector('.comida-titulo button').click()
      await settle()
      for (const theme of ['light', 'dark']) {
        forceTheme(theme)
        await settle()
        const pr = rgb(token('--pr'))
        // El tono profundo es el momento ganado. Con 1575 kcal por comer no hay
        // momento ganado: `--pr` no puede aparecer.
        const partes = document.querySelectorAll(
          '.comida-raya, .comida-raya-lleno, .comida-dia-caja, .comida-dia-barra',
        )
        expect(partes.length).toBeGreaterThan(2)
        for (const part of partes) {
          expect(rgb(bg(part)), `${theme}: ${part.className}`).not.toEqual(pr)
        }
      }
    })

    // ── Las comidas no llevan color (Marcador, 2026-10-18) ────────────────
    //
    // El nombre y la hora ya las distinguen; con color, Desayuno se confundía
    // con Hombro. El color es de los músculos y de las familias de alimento.
    it('ninguna comida tiñe su nombre, y sus kcal van en gris', async () => {
      await mountComida()
      for (const theme of ['light', 'dark']) {
        forceTheme(theme)
        await settle()
        for (const g of grupos()) {
          for (const parte of ['.comida-nombre', '.comida-kcal']) {
            const el = g.querySelector(parte)
            expect(bg(el)[3], `${el.textContent} · ${theme}`).toBe(0)
            expect(rgb(parseColor(getComputedStyle(el).color)), theme).toEqual(rgb(token(parte === '.comida-kcal' ? '--muted' : '--text')))
          }
        }
      }
    })

    it('el día va a 17 / 600 y la cifra manda, a 54 / 700', async () => {
      await mountComida()
      const titulo = document.querySelector('.comida-titulo button')
      const estilo = getComputedStyle(titulo)
      expect(estilo.fontSize).toBe('17px')
      expect(estilo.fontWeight).toBe('600')
      const cifra = getComputedStyle(document.querySelector('.comida-cifra'))
      expect(cifra.fontSize).toBe('54px')
      expect(cifra.fontWeight).toBe('700')
      expect(estilo.fontFamily).toContain('Host Grotesk')
    })

    it('la comida manda sobre sus alimentos: 600 contra 400, con el mismo cuerpo, y la medida en tinta', async () => {
      await mountComida()
      await abreComidas()
      for (const comida of document.querySelectorAll('.comida-nombre')) {
        expect(getComputedStyle(comida).fontSize).toBe('17px')
        expect(getComputedStyle(comida).fontWeight).toBe('600')
      }
      const tomas = [...document.querySelectorAll('.toma-grupo .toma')]
      expect(tomas.length).toBeGreaterThanOrEqual(5)
      for (const toma of tomas) {
        const nombre = getComputedStyle(toma.querySelector('.toma-nombre'))
        expect(nombre.fontWeight, toma.textContent).toBe('400')
        expect(nombre.fontSize, toma.textContent).toBe('17px')
        const medida = getComputedStyle(toma.querySelector('.toma-medida'))
        expect(medida.fontFamily, toma.textContent).toContain('Host Grotesk')
        expect(rgb(parseColor(medida.color)), toma.textContent).toEqual(rgb(token('--text')))
      }
    })

    // El acento va en la letra de lo que se toca, no de relleno.
    it('ningún botón del día va relleno del acento', async () => {
      await mountComida()
      for (const theme of ['light', 'dark']) {
        forceTheme(theme)
        await settle()
        // El fondo de un botón tarda 150 ms en cambiar de tema.
        await new Promise((r) => setTimeout(r, 250))
        const acento = rgb(token('--accent'))
        const botones = [...document.querySelectorAll('.comida button')].filter((b) => b.getClientRects().length > 0)
        expect(botones.length).toBeGreaterThan(5)
        const rellenos = botones.filter((b) => String(rgb(bg(b))) === String(acento))
        expect(rellenos.map((b) => b.getAttribute('aria-label')), theme).toEqual([])
      }
    })

    it('la cifra de arriba se lee sobre el fondo, en tinta, en los dos esquemas', async () => {
      await mountComida()
      const hero = document.querySelector('.comida-cifra')
      expect(hero.textContent).toBe('1575')
      for (const theme of ['light', 'dark']) {
        forceTheme(theme)
        await settle()
        const ratio = contrastRatio(parseColor(getComputedStyle(hero).color), backdropOf(hero))
        expect(ratio, `${theme}: ${ratio.toFixed(2)}`).toBeGreaterThanOrEqual(4.5)
        // Una cifra va en `--text`: el acento es de la acción, no del dato.
        expect(rgb(parseColor(getComputedStyle(hero).color)), theme).toEqual(rgb(tokenEn(cabecera(), '--text')))
      }
    })
  })

  it('al llegar al fondo, lo último de Comida no queda bajo la barra de pestañas', async () => {
    await mountComida()
    const nav = paintedRect(document.querySelector('nav.bottom-nav'))
    const scroller = document.scrollingElement
    scroller.scrollTop = scroller.scrollHeight
    await settle()
    const ultima = [...document.querySelectorAll('.comidas > .toma-grupo')].at(-1)
    const casilla = paintedRect(document.querySelector('.comida-casilla-dentro'))
    expect(overlap(nav, casilla), 'la barra tapa la casilla').toBeNull()
    expect(overlap(casilla, paintedRect(ultima)), 'la casilla tapa la última comida').toBeNull()
  })


  // ── La hoja del buscador con una búsqueda de verdad ─────────────────────
  //
  // «huevo» no devuelve un alimento: devuelve los treinta que cabe devolver
  // (`SEARCH_LIMIT`). Treinta filas de ~44 px son ~1.300 px de lista dentro de
  // una hoja anclada abajo en un teléfono de 932 px. Lo que pasaba entonces es
  // que la hoja crecía **hacia arriba**, fuera del `.sheet-scrim` fijo, y como
  // nada de eso tenía scroll propio no había forma de volver: el campo de
  // búsqueda y las primeras coincidencias quedaban por encima del borde
  // superior de la pantalla, y lo único visible era el pie —«Crear «huevo»» y
  // «Cancelar»—, que es exactamente lo que se lee como «no está en el
  // catálogo».
  it('treinta resultados no empujan el buscador fuera de la pantalla', async () => {
    await mountComida({ catalogue: HUEVOS })
    const user = userEvent.setup()
    await user.click(await botonAnadir('desayuno'))
    await user.type(screen.getByLabelText('Buscar alimento'), 'huevo')
    await vi.waitFor(
      () =>
        expect(document.querySelectorAll('.food-result:not(.food-create)').length).toBe(
          HUEVOS.length,
        ),
      { timeout: 5000 },
    )
    await settle()

    const field = paintedRect(screen.getByLabelText('Buscar alimento'))
    expect(field.top, 'el campo de búsqueda se ha ido por encima del borde').toBeGreaterThanOrEqual(0)
    expect(field.bottom).toBeLessThanOrEqual(window.innerHeight)

    // Y la salida sigue estando dentro, que es lo otro que se pierde cuando la
    // hoja desborda por los dos lados.
    const cancel = paintedRect(screen.getByRole('button', { name: 'Cancelar' }))
    expect(cancel.bottom, 'Cancelar cae fuera de la pantalla').toBeLessThanOrEqual(
      window.innerHeight + 0.5,
    )
  })

  it('la pantalla rueda entera, y el último de treinta resultados se alcanza', async () => {
    await mountComida({ catalogue: HUEVOS })
    const user = userEvent.setup()
    await user.click(await botonAnadir('desayuno'))
    await user.type(screen.getByLabelText('Buscar alimento'), 'huevo')
    await vi.waitFor(
      () =>
        expect(document.querySelectorAll('.food-result:not(.food-create)').length).toBe(
          HUEVOS.length,
        ),
      { timeout: 5000 },
    )
    await settle()

    // Treinta filas no caben: el desbordamiento tiene que ser *scroll*, no
    // recorte. Sin esto la mitad del catálogo es inalcanzable.
    //
    // Lo que rueda ya no es la lista sino la columna entera. Con la hoja hacía
    // falta que la lista tuviera su propio recorrido, porque el campo de
    // búsqueda y los botones del pie estaban clavados dentro de un techo de
    // 88dvh; sin techo, la pantalla se comporta como una pantalla y buscar un
    // segundo término se resuelve subiendo, como en cualquier lista.
    const body = document.querySelector('.food-screen-body')
    expect(body.scrollHeight, 'la columna cabe entera, la prueba no mide nada').toBeGreaterThan(
      body.clientHeight,
    )

    body.scrollTop = body.scrollHeight
    await settle()
    expect(body.scrollTop, 'la columna no se desplaza').toBeGreaterThan(0)

    // Y al llegar abajo, el último resultado se ve de verdad.
    const rows = [...document.querySelectorAll('.food-result:not(.food-create)')]
    const last = paintedRect(rows[rows.length - 1])
    expect(last.bottom).toBeLessThanOrEqual(window.innerHeight + 0.5)
    expect(last.top).toBeGreaterThanOrEqual(0)
  })

  // Un día de cuatro comidas, y la que toca con lo de siempre (#524).
  const HABITUAL = ['Pechuga de pollo a la plancha', 'Arroz blanco cocido', 'Manzana'].map((name, i) => ({
    food_id: 600 + i,
    name,
    grams: 150,
    meal_slot: 'snack',
  }))
  const CUATRO = { ...FOOD_DAY, entries: FOOD_DAY.entries.filter((e) => e.meal_slot) }
  async function cuatroComidas() {
    vi.setSystemTime(new Date(`${foodDayIso()}T18:00:00`))
    await mountComida({ routes: [[/\/food-log$/, CUATRO], [/\/foods\/habitual$/, HABITUAL]] })
    await waitFor(() => expect(document.querySelector('.comida-prevista')).not.toBeNull())
    await Promise.all(document.getAnimations().map((a) => a.finished.catch(() => {})))
    await settle()
  }
  afterEach(() => vi.useRealTimers())

  it('un día de cuatro comidas cabe sin bajar en un móvil de 390 × 844', async () => {
    await page.viewport(390, 844)
    try {
      await cuatroComidas()
      expect(document.querySelectorAll('.comidas > .toma-grupo')).toHaveLength(4)
      expect(document.documentElement.scrollHeight).toBeLessThanOrEqual(window.innerHeight)
    } finally {
      await page.viewport(430, 932)
    }
  })

  // Visto en el móvil (2027-01-01): «Borrar desayuno» salía encima de la comida
  // siguiente, y Android pintaba la fila de celeste al tocarla.
  it('al abrir una comida, lo de dentro nunca pisa a la de debajo', async () => {
    await cuatroComidas()
    const [una, otra] = document.querySelectorAll('.comidas > .toma-grupo')
    una.querySelector('.comida-abre').click()
    await vi.waitFor(() => expect(una.querySelector('.comida-dentro')).not.toBeNull())
    const mueven = document.getAnimations().filter((a) => a.effect.target.closest?.('.comidas'))
    expect(mueven.length).toBeGreaterThan(0)
    for (const a of mueven) a.pause()
    for (let t = 0; t < 320; t += 20) {
      for (const a of mueven) a.currentTime = t
      const tapado = Number(getComputedStyle(una).clipPath.match(/^inset\(0px 0px ([\d.-]+)px/)?.[1] ?? 0)
      const seVeHasta = una.getBoundingClientRect().bottom - tapado
      expect(seVeHasta, `a los ${t} ms`).toBeLessThanOrEqual(otra.getBoundingClientRect().top + 1)
    }
    for (const a of mueven) a.finish()
  })

  it('tocar no pinta el resalte de Android', async () => {
    await cuatroComidas()
    const fila = document.querySelector('.comida-abre')
    expect(getComputedStyle(fila).webkitTapHighlightColor).toBe('rgba(0, 0, 0, 0)')
  })

  it('lo que «Apuntar» va a registrar se lee entero al tocar la fila', async () => {
    await cuatroComidas()
    await userEvent.setup().click(screen.getByRole('button', { name: /^Snack, lo de siempre/ }))
    await settle()
    const nombres = [...document.querySelectorAll('.comida-dentro .toma-nombre')]
    expect(nombres.map((n) => n.textContent)).toEqual(HABITUAL.map((h) => h.name))
    for (const n of nombres) expect(n.scrollWidth, n.textContent).toBeLessThanOrEqual(n.clientWidth)
  })

  it('en 360 px y con la letra al 130 %, abierto todo, nada se sale ni se pisa', async () => {
    await page.viewport(360, 740)
    try {
      await cuatroComidas()
      await abreComidas()
      const raiz = document.querySelector('.comida-nueva')
      const con = [...raiz.querySelectorAll('*:not(.visually-hidden)')].filter((el) => [...el.childNodes].some((n) => n.nodeType === 3 && n.data.trim()))
      // Primero medir, luego agrandar: si no, lo heredado crecería dos veces.
      const letras = con.map((el) => parseFloat(getComputedStyle(el).fontSize))
      con.forEach((el, i) => el.style.setProperty('font-size', `${letras[i] * 1.3}px`, 'important'))
      await settle()
      const fuera = con.filter((el) => el.getBoundingClientRect().right > window.innerWidth - 8 || el.scrollWidth > el.clientWidth + 1 && getComputedStyle(el).display !== 'inline')
      expect(fuera.map((el) => el.textContent)).toEqual([])
      for (const t of document.querySelectorAll('.comida-dentro .toma-texto')) {
        const [nombre, medida] = t.children
        expect(overlap(paintedRect(nombre) ?? new DOMRect(), paintedRect(medida) ?? new DOMRect()), t.textContent).toBeNull()
      }
    } finally {
      await page.viewport(430, 932)
    }
  })

  it('todo el texto del día pasa AA, de día y de noche, y cada control es de dedo', async () => {
    await cuatroComidas()
    await abreComidas()
    for (const theme of ['light', 'dark']) {
      forceTheme(theme)
      await new Promise((r) => setTimeout(r, 300))
      for (const el of document.querySelectorAll('.comida-nombre, .comida-kcal, .comida-que, .comida-plan, .comida-acciones button, .comida-proteina, .comida-dia-letra, .toma-nombre, .toma-medida, .comida-casilla-texto')) {
        const ratio = contrastRatio(parseColor(getComputedStyle(el).color), backdropOf(el))
        expect(ratio, `${theme}: ${el.className} ${el.textContent}`).toBeGreaterThanOrEqual(4.5)
      }
    }
    for (const b of document.querySelectorAll('.comida-nueva button')) {
      const r = b.getBoundingClientRect()
      expect(Math.min(r.width, r.height), b.getAttribute('aria-label') ?? b.textContent).toBeGreaterThanOrEqual(43.5)
    }
  })

  it('lo abierto queda a la vista, por encima de la casilla', async () => {
    await page.viewport(390, 700)
    try {
      await mountComida()
      const ultima = [...document.querySelectorAll('.comidas > .toma-grupo')].at(-1)
      ultima.querySelector('.comida-abre').click()
      await vi.waitFor(() => expect(ultima.querySelector('.comida-dentro')).not.toBeNull())
      await vi.waitFor(
        () => {
          const r = ultima.getBoundingClientRect()
          const casilla = document.querySelector('.comida-casilla-dentro').getBoundingClientRect()
          expect(r.bottom).toBeLessThanOrEqual(casilla.top)
          expect(r.top).toBeGreaterThanOrEqual(0)
        },
        { timeout: 3000 },
      )
    } finally {
      await page.viewport(430, 932)
    }
  })

  it('la fila dice qué llevaba sin cortar ningún nombre, en 320 px y con la letra al doble', async () => {
    await page.viewport(320, 740)
    try {
      await cuatroComidas()
      for (const el of document.querySelectorAll('.comida-que, .comida-nombre, .comida-kcal, .comida-cifra, .comida-palabra')) {
        el.style.setProperty('font-size', `${parseFloat(getComputedStyle(el).fontSize) * 2}px`, 'important')
      }
      await settle()
      expect(document.querySelectorAll('.comida-que').length).toBeGreaterThan(0)
      for (const el of document.querySelectorAll('.comida-que, .comida-cifra, .comida-palabra')) {
        expect(getComputedStyle(el).textOverflow).toBe('clip')
        expect(el.scrollWidth, el.textContent).toBeLessThanOrEqual(el.clientWidth + 1)
        expect(el.getBoundingClientRect().right).toBeLessThanOrEqual(320)
      }
    } finally {
      await page.viewport(430, 932)
    }
  })

  it('mantener pulsada levanta la fila donde estaba, con el menú pegado y sin salirse', async () => {
    await mountComida()
    const fila = grupo('comida').querySelector('.comida-abre')
    const antes = fila.getBoundingClientRect()
    fila.dispatchEvent(new MouseEvent('contextmenu', { bubbles: true, cancelable: true }))
    const menu = await screen.findByRole('menu')
    await Promise.all(document.getAnimations().map((a) => a.finished.catch(() => {})))
    const alzada = document.querySelector('.comida-alzada').getBoundingClientRect()
    expect(alzada.top).toBeCloseTo(antes.top, 0)
    expect(alzada.height).toBeCloseTo(antes.height, 0)
    const m = menu.getBoundingClientRect()
    expect(m.top - alzada.bottom).toBeGreaterThan(0)
    expect(m.top - alzada.bottom).toBeLessThan(20)
    expect(m.bottom).toBeLessThanOrEqual(window.innerHeight)
  })
})
