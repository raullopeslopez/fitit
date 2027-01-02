import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import Perfil from './Perfil.jsx'
import * as api from './api.js'
import { guardarRecetas, leerRecetas } from './comidaGuardada.js'
import { tiendasCerca } from './cerca.js'
import { canLocate, locate } from './platform/location.js'
import { guardarTu, leerTu } from './tuGuardado.js'
import { publishStepsGoal } from './widgetSummary.js'

vi.mock('./api.js')
vi.mock('./cerca.js', async (real) => ({ ...(await real()), tiendasCerca: vi.fn() }))
vi.mock('./platform/location.js', () => ({ canLocate: vi.fn(), locate: vi.fn() }))
// El mapa de verdad necesita WebGL (`src/browser/mapa.browser-test.jsx`).
vi.mock('./Mapa.jsx', () => ({
  default: ({ tiendas, onAlternar, onZona }) => (
    <div data-testid="mapa">
      {tiendas.map((t) => (
        <button key={t.name} type="button" onClick={() => onAlternar(t.name)}>
          Chincheta {t.name}
        </button>
      ))}
      <button type="button" onClick={() => onZona({ lat: 40, lon: -2 })}>
        Buscar en esta zona
      </button>
    </div>
  ),
}))
vi.mock('./widgetSummary.js', () => ({ publishStepsGoal: vi.fn() }))

const PERFIL = {
  goal: 'cut',
  goal_rate: 0.5,
  height_cm: 190,
  birth_year: 1996,
  sex: 'male',
  steps_goal: 10000,
  objetivo_kcal: 2230,
}
const YO = { id: 1, username: 'raul', objetivo_kcal: 2230, objetivo_proteina: 180, objetivo_hidratos: 220, objetivo_grasa: 70 }
const FASES = { current: { kind: 'cut', started_on: '2026-07-27', ended_on: null, days: 100 }, previous: [] }

// Tú (#537): la fase, el objetivo y todo lo que se corrige, en una pantalla.
const renderPerfil = (props = {}) => render(<Perfil onLogout={() => {}} {...props} />)

// Una fila que abre su hoja, por su etiqueta: su nombre accesible la lleva delante.
const fila = (label) => screen.findByRole('button', { name: new RegExp(`^${label}`) })
const grupo = (name) => screen.findByRole('group', { name })
// Salir de la hoja del año: no hay «Guardar», cerrarla guarda. Escape es el
// Atrás de Android; el fondo, el toque fuera.
const salir = () => userEvent.keyboard('{Escape}')
const tocarFondo = () => userEvent.click(document.querySelector('.sheet-scrim'))

const sinRed = () => {
  for (const f of ['getTargetProfile', 'getMe', 'getPhases']) api[f].mockRejectedValue(new TypeError('Failed to fetch'))
}

describe('Tú', () => {
  beforeEach(() => {
    vi.resetAllMocks()
    localStorage.clear()
    api.getMe.mockResolvedValue(YO)
    api.getPhases.mockResolvedValue(FASES)
    api.getTargetProfile.mockResolvedValue(PERFIL)
    api.saveTargetProfile.mockResolvedValue(PERFIL)
    canLocate.mockResolvedValue(false)
  })

  it('la fase, el objetivo con sus macros y tres grupos: tus datos, tu comida y ajustes', async () => {
    renderPerfil()

    expect(await screen.findByText('2230')).toBeInTheDocument()
    expect(screen.getByText('kcal al día')).toBeInTheDocument()
    expect(screen.getByText('Proteína 180 g · Hidratos 220 g · Grasa 70 g')).toBeInTheDocument()
    expect(screen.getByText('Bajar · desde el 27 de julio')).toBeInTheDocument()
    expect(screen.getAllByRole('heading', { level: 2 }).map((h) => h.textContent)).toEqual(['Tus datos', 'Tu comida', 'Ajustes'])
  })

  it('lo que sobraba ya no está: iniciales, sitios, propuesta, ritmo y peso meta', async () => {
    const { container } = renderPerfil()
    await screen.findByText('2230')

    expect(container.querySelector('.tu-avatar')).toBeNull()
    for (const name of [/Tus sitios/, /^Hoy te propongo/, /^Aceptar/, /^Ver la cuenta/, /^Ritmo/, /^Peso meta/, 'Guardar']) {
      expect(screen.queryByRole('button', { name })).not.toBeInTheDocument()
    }
  })

  describe('El objetivo', () => {
    it('se cambia en su fila, con la rueda, y sus macros se ponen al día', async () => {
      api.acceptTarget.mockResolvedValue({ ...PERFIL, objetivo_kcal: 2240 })
      renderPerfil()
      await userEvent.click(await screen.findByRole('button', { name: /^Objetivo diario.*2230 kcal/ }))
      const hoja = await screen.findByRole('dialog', { name: 'Objetivo diario' })
      expect(hoja).toHaveTextContent('Ahora, 2230 kcal')
      within(hoja).getByRole('slider').focus()
      await userEvent.keyboard('{ArrowRight}')
      api.getTargetProfile.mockResolvedValue({ ...PERFIL, objetivo_kcal: 2240 })
      api.getMe.mockResolvedValue({ ...YO, objetivo_kcal: 2240, objetivo_hidratos: 222 })
      await userEvent.click(within(hoja).getByRole('button', { name: /^Poner 2.?240 kcal$/ }))

      expect(api.acceptTarget).toHaveBeenCalledWith(2240)
      expect(api.saveTargetProfile).not.toHaveBeenCalled()
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
      expect(await screen.findByText('2240')).toBeInTheDocument()
      expect(await screen.findByText('Proteína 180 g · Hidratos 222 g · Grasa 70 g')).toBeInTheDocument()
    })

    // La regla del `NULL`: sin objetivo es una raya, y se dice.
    it('sin objetivo es «—», nunca cero', async () => {
      api.getTargetProfile.mockResolvedValue({ ...PERFIL, objetivo_kcal: null })
      api.getMe.mockResolvedValue({ id: 1, username: 'raul' })
      const { container } = renderPerfil()
      expect(await screen.findByText('Aún sin objetivo')).toBeInTheDocument()
      expect(container.querySelector('.tu-num')).toHaveTextContent('—')
      expect(screen.queryByText(/^Proteína/)).not.toBeInTheDocument()
    })

    it('un macro sin fijar es «—»', async () => {
      api.getMe.mockResolvedValue({ ...YO, objetivo_grasa: null })
      renderPerfil()
      expect(await screen.findByText('Proteína 180 g · Hidratos 220 g · Grasa —')).toBeInTheDocument()
    })

    it('si no se puede guardar, lo dice y se queda como estaba', async () => {
      api.acceptTarget.mockRejectedValue(Object.assign(new Error(), { status: 500 }))
      renderPerfil()
      await userEvent.click(await fila('Objetivo diario'))
      screen.getByRole('slider').focus()
      await userEvent.keyboard('{ArrowRight}')
      await userEvent.click(screen.getByRole('button', { name: /^Poner/ }))
      expect(await screen.findByRole('alert')).toHaveTextContent('No se ha podido guardar')
      expect(screen.getByText('2230')).toBeInTheDocument()
    })
  })

  it('cambiar de fase cambia la línea', async () => {
    api.startPhase.mockResolvedValue({ current: { ...FASES.current, kind: 'maintain' }, previous: [FASES.current] })
    renderPerfil()
    await userEvent.click(await fila('Bajar'))
    api.getPhases.mockResolvedValue({ current: { ...FASES.current, kind: 'maintain' }, previous: [FASES.current] })
    await userEvent.click(screen.getByRole('menuitemradio', { name: 'Mantener' }))
    expect(await fila('Mantener')).toBeInTheDocument()
  })

  describe('Tus datos', () => {
    it('cada dato es una fila con su valor', async () => {
      renderPerfil()
      expect(await screen.findByRole('button', { name: /^Altura.*190 cm/ })).toBeInTheDocument()
      expect(await fila('Año de nacimiento')).toHaveTextContent('1996')
      expect(await fila('Meta de pasos')).toHaveTextContent('10.000')
      expect(within(await grupo('Sexo')).getByRole('button', { name: 'Hombre' })).toHaveAttribute('aria-pressed', 'true')
    })

    it('lo que falta es «—», y ningún sexo elegido', async () => {
      api.getTargetProfile.mockResolvedValue({})
      renderPerfil()
      for (const label of ['Altura', 'Año de nacimiento', 'Meta de pasos']) {
        expect(await fila(label)).toHaveTextContent('—')
      }
      for (const b of within(await grupo('Sexo')).getAllByRole('button')) expect(b).toHaveAttribute('aria-pressed', 'false')
    })

    // El PATCH lleva sólo ese campo: poner la altura no pisa lo que otro
    // dispositivo cambió en el sexo.
    it('la altura se gira y se pone: sólo viaja ella', async () => {
      renderPerfil()
      await userEvent.click(await screen.findByRole('button', { name: /^Altura.*190 cm/ }))
      const hoja = await screen.findByRole('dialog', { name: 'Altura' })
      expect(hoja).toHaveTextContent('Ahora, 190 cm')
      within(hoja).getByRole('slider').focus()
      await userEvent.keyboard('{ArrowLeft}')
      api.getTargetProfile.mockResolvedValue({ ...PERFIL, height_cm: 189 })
      await userEvent.click(within(hoja).getByRole('button', { name: 'Poner 189 cm' }))

      expect(api.saveTargetProfile).toHaveBeenCalledWith({ height_cm: 189 })
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
      expect(await screen.findByRole('button', { name: /^Altura.*189 cm/ })).toBeInTheDocument()
      await waitFor(() => expect(api.getTargetProfile).toHaveBeenCalledTimes(2))
    })

    it('cerrar la rueda, o poner lo que ya había, no manda nada', async () => {
      renderPerfil()
      await userEvent.click(await screen.findByRole('button', { name: /^Altura.*190 cm/ }))
      screen.getByRole('slider').focus()
      await userEvent.keyboard('{ArrowLeft}')
      await tocarFondo()
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()

      await userEvent.click(await fila('Altura'))
      await userEvent.click(screen.getByRole('button', { name: 'Poner 190 cm' }))
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
      expect(api.saveTargetProfile).not.toHaveBeenCalled()
    })

    it('sin altura, la rueda lo dice y no pone nada hasta el botón', async () => {
      api.getTargetProfile.mockResolvedValue({ ...PERFIL, height_cm: null })
      renderPerfil()
      await userEvent.click(await fila('Altura'))
      expect(screen.getByRole('dialog', { name: 'Altura' })).toHaveTextContent('Aún sin poner')
      await userEvent.click(screen.getByRole('button', { name: 'Poner 170 cm' }))
      expect(api.saveTargetProfile).toHaveBeenCalledWith({ height_cm: 170 })
    })

    it('la meta de pasos va de 500 en 500 y se lo cuenta al widget', async () => {
      renderPerfil()
      await userEvent.click(await screen.findByRole('button', { name: /^Meta de pasos.*10\.000/ }))
      const hoja = screen.getByRole('dialog', { name: 'Meta de pasos' })
      expect(hoja).toHaveTextContent('Ahora, 10.000')
      within(hoja).getByRole('slider').focus()
      await userEvent.keyboard('{ArrowRight}')
      await userEvent.click(within(hoja).getByRole('button', { name: 'Poner 10.500 pasos' }))
      expect(api.saveTargetProfile).toHaveBeenCalledWith({ steps_goal: 10500 })
      await waitFor(() => expect(publishStepsGoal).toHaveBeenCalledWith(10500))
    })

    it('la meta no baja de 1.000, que es lo que acepta el servidor', async () => {
      renderPerfil()
      await userEvent.click(await screen.findByRole('button', { name: /^Meta de pasos.*10\.000/ }))
      screen.getByRole('slider').focus()
      await userEvent.keyboard('{Home}')
      expect(screen.getByRole('button', { name: 'Poner 1.000 pasos' })).toBeInTheDocument()
    })

    it('el año se teclea encima: sale seleccionado, y cerrar guarda', async () => {
      renderPerfil()
      await userEvent.click(await screen.findByRole('button', { name: /^Año de nacimiento.*1996/ }))
      const campo = screen.getByRole('textbox', { name: 'Año de nacimiento' })
      expect(campo).toHaveValue('1996')
      expect([campo.selectionStart, campo.selectionEnd]).toEqual([0, 4])
      await userEvent.keyboard('1995')
      await tocarFondo()
      expect(api.saveTargetProfile).toHaveBeenCalledWith({ birth_year: 1995 })
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })

    it('Intro guarda y cierra; salir sin cambiar nada no manda nada', async () => {
      renderPerfil()
      await userEvent.click(await screen.findByRole('button', { name: /^Año de nacimiento.*1996/ }))
      await salir()
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
      expect(api.saveTargetProfile).not.toHaveBeenCalled()

      await userEvent.click(await fila('Año de nacimiento'))
      await userEvent.keyboard('1994{Enter}')
      expect(api.saveTargetProfile).toHaveBeenCalledWith({ birth_year: 1994 })
    })

    it('vaciar el año lo deja sin dato: null, no cero', async () => {
      renderPerfil()
      await userEvent.click(await screen.findByRole('button', { name: /^Año de nacimiento.*1996/ }))
      await userEvent.clear(screen.getByRole('textbox', { name: 'Año de nacimiento' }))
      await salir()
      expect(api.saveTargetProfile).toHaveBeenCalledWith({ birth_year: null })
    })

    // Salir no puede tragarse en silencio lo que tecleaste: la primera salida se
    // queda y dice por qué; la segunda, con lo mismo escrito, deja lo que había.
    it.each(['196', '19x6', '3000'])('«%s» no es un año: lo dice y no borra el dato', async (mal) => {
      renderPerfil()
      await userEvent.click(await screen.findByRole('button', { name: /^Año de nacimiento.*1996/ }))
      await userEvent.keyboard(mal)
      await salir()
      expect(await screen.findByText(`Entre 1900 y ${new Date().getFullYear()}.`)).toBeInTheDocument()
      await salir()
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
      expect(api.saveTargetProfile).not.toHaveBeenCalled()
    })

    it('el sexo se elige en su fila, con un toque; tocar el puesto no hace nada', async () => {
      renderPerfil()
      await screen.findByText('2230')
      const sexo = await grupo('Sexo')
      await userEvent.click(within(sexo).getByRole('button', { name: 'Hombre' }))
      expect(api.saveTargetProfile).not.toHaveBeenCalled()

      api.getTargetProfile.mockResolvedValue({ ...PERFIL, sex: 'female' })
      await userEvent.click(within(sexo).getByRole('button', { name: 'Mujer' }))
      expect(api.saveTargetProfile).toHaveBeenCalledWith({ sex: 'female' })
      expect(within(sexo).getByRole('button', { name: 'Mujer' })).toHaveAttribute('aria-pressed', 'true')
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })

    it('si no se puede guardar, lo dice y la fila vuelve a lo que hay', async () => {
      api.saveTargetProfile.mockRejectedValue(Object.assign(new Error(), { status: 500 }))
      renderPerfil()
      await screen.findByText('2230')
      const sexo = await grupo('Sexo')
      await userEvent.click(within(sexo).getByRole('button', { name: 'Mujer' }))
      expect(await screen.findByRole('alert')).toHaveTextContent('No se ha podido guardar')
      expect(within(sexo).getByRole('button', { name: 'Hombre' })).toHaveAttribute('aria-pressed', 'true')
    })
  })

  // #561: consultar tus recetas sin pasar por Comida.
  describe('Recetas', () => {
    const receta = (id, name, over) => ({
      id, name, servings: 1, kind: 'casa', slots: null, pending: [], per_serving: { kcal: 529 }, notes: null, source_url: null,
      ingredients: [{ id, food_id: id, food_name: 'Arroz', grams: 100 }], ...over,
    })
    const LISTA = [receta(1, 'Pizza casera'), receta(2, 'Lentejas'), receta(3, 'Ramen Shifu', { kind: 'fuera' })]

    beforeEach(() => {
      api.listDishes.mockResolvedValue(LISTA)
    })

    it('su fila dice cuántas tienes, sin los sitios de comer fuera', async () => {
      renderPerfil()
      const grupo = await screen.findByRole('region', { name: 'Tu comida' })
      expect(await within(grupo).findByRole('button', { name: /^Recetas.*2$/ })).toBeInTheDocument()
    })

    const abre = async () => {
      renderPerfil()
      await userEvent.click(await screen.findByRole('button', { name: /^Recetas.*2$/ }))
      return screen.findByRole('region', { name: 'Recetas' })
    }

    it('abre tus recetas para consultarlas, sin apuntar, y se vuelve a Tú', async () => {
      const lista = await abre()
      expect(within(lista).getAllByRole('listitem')).toHaveLength(2)
      expect(screen.queryByRole('button', { name: /^Apuntar/ })).not.toBeInTheDocument()
      await userEvent.click(within(lista).getByRole('button', { name: 'Tú' }))
      expect(screen.queryByRole('region', { name: 'Recetas' })).not.toBeInTheDocument()
    })

    it('ahí también se marca: sube en la lista y queda guardado en el móvil', async () => {
      const lista = await abre()
      const nombres = () => within(lista).getAllByRole('listitem').map((li) => li.textContent.split('529')[0])
      expect(nombres()).toEqual(['Lentejas', 'Pizza casera'])
      await userEvent.click(within(lista).getByRole('button', { name: /^Pizza casera/ }))
      const abierta = screen.getByRole('dialog', { name: 'Pizza casera' })
      await userEvent.click(within(abierta).getByRole('button', { name: 'Favorito' }))
      expect(api.ponFavorito).toHaveBeenCalledWith('plato', 1, true)
      await userEvent.click(within(abierta).getByRole('button', { name: 'Recetas' }))
      expect(nombres()).toEqual(['Pizza casera, favorito', 'Lentejas'])
      expect(leerRecetas().find((r) => r.id === 1).favorite).toBe(true)
    })

    it('una lista que venía de camino no pisa lo que acabas de marcar', async () => {
      guardarRecetas(LISTA)
      let llega
      api.listDishes.mockImplementation(() => new Promise((r) => (llega = r)))
      const lista = await abre()
      await userEvent.click(within(lista).getByRole('button', { name: /^Pizza casera/ }))
      await userEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Favorito' }))
      await act(async () => llega(LISTA))
      expect(within(screen.getByRole('dialog')).getByRole('button', { name: 'Favorito', pressed: true })).toBeInTheDocument()
      expect(leerRecetas().find((r) => r.id === 1).favorite).toBe(true)
    })

    it('sin red, las guardadas; sin ninguna guardada, no dice que son cero', async () => {
      guardarRecetas(LISTA)
      api.listDishes.mockRejectedValue(new TypeError('Failed to fetch'))
      sinRed()
      const { unmount } = renderPerfil()
      await userEvent.click(await screen.findByRole('button', { name: /^Recetas.*2$/ }))
      await userEvent.click(await screen.findByRole('button', { name: /^Pizza casera/ }))
      expect(screen.getByRole('dialog', { name: 'Pizza casera' })).toHaveTextContent('100 g')
      unmount()

      localStorage.clear()
      renderPerfil()
      expect(await screen.findByRole('button', { name: /^Recetas.*—$/ })).toBeInTheDocument()
    })

    it('sin recetas son 0, y al abrir dice cómo se hacen', async () => {
      api.listDishes.mockResolvedValue([])
      renderPerfil()
      await userEvent.click(await screen.findByRole('button', { name: /^Recetas.*0$/ }))
      expect(screen.getByText('Aún no tienes recetas.')).toBeInTheDocument()
    })
  })

  describe('Dónde compras', () => {
    const con = (shops, shops_from_diary = false) => {
      api.getTargetProfile.mockResolvedValue({ ...PERFIL, shops, shops_from_diary })
      renderPerfil()
    }
    const hoja = () => screen.getByRole('dialog', { name: 'Dónde compras' })
    const tienda = (name) => within(hoja()).getByRole('button', { name: new RegExp(`^${name}`) })

    it('es la primera fila de Ajustes y dice tus tiendas', async () => {
      con(['Mercadona', 'Lidl'])
      expect(await fila('Dónde compras')).toHaveTextContent('Mercadona y Lidl')
      const ajustes = screen.getByRole('region', { name: 'Ajustes' })
      expect(within(ajustes).getAllByRole('button')[0]).toHaveTextContent('Dónde compras')
    })

    it('con más de dos, la principal y cuántas más', async () => {
      con(['Mercadona', 'Lidl', 'Dia'])
      expect(await fila('Dónde compras')).toHaveTextContent('Mercadona y 2 más')
    })

    it('se eligen tocando, la primera es la principal, y salir guarda', async () => {
      con([])
      expect(await fila('Dónde compras')).toHaveTextContent('Sin elegir')
      await userEvent.click(await fila('Dónde compras'))
      await userEvent.click(tienda('Mercadona'))
      await userEvent.click(tienda('Lidl'))
      expect(tienda('Mercadona')).toHaveTextContent('Principal')
      expect(tienda('Lidl')).not.toHaveTextContent('Principal')
      await salir()
      expect(api.saveTargetProfile).toHaveBeenCalledExactlyOnceWith({ shops: ['Mercadona', 'Lidl'] })
    })

    it('quitar la principal deja de principal a la siguiente', async () => {
      con(['Mercadona', 'Lidl'])
      await userEvent.click(await fila('Dónde compras'))
      await userEvent.click(tienda('Mercadona'))
      expect(tienda('Lidl')).toHaveTextContent('Principal')
    })

    it('cualquier otra tienda se escribe, y cuenta aunque se salga sin añadirla', async () => {
      con(['Mercadona'])
      await userEvent.click(await fila('Dónde compras'))
      const campo = within(hoja()).getByRole('textbox', { name: 'Otra tienda' })
      await userEvent.type(campo, 'Mercado de abastos')
      await userEvent.click(within(hoja()).getByRole('button', { name: 'Añadir' }))
      expect(tienda('Mercado de abastos')).toHaveAttribute('aria-pressed', 'true')
      await userEvent.type(campo, 'lidl')
      await tocarFondo()
      expect(api.saveTargetProfile).toHaveBeenCalledWith({ shops: ['Mercadona', 'Mercado de abastos', 'Lidl'] })
    })

    it('las que dice tu diario vienen marcadas, se dice, y mirarlas no las guarda', async () => {
      con(['Mercadona'], true)
      await userEvent.click(await fila('Dónde compras'))
      expect(within(hoja()).getByText('Lo sé por lo que apuntas. Cámbialo si no es así.')).toBeInTheDocument()
      expect(tienda('Mercadona')).toHaveAttribute('aria-pressed', 'true')
      await salir()
      expect(api.saveTargetProfile).not.toHaveBeenCalled()

      await userEvent.click(await fila('Dónde compras'))
      await userEvent.click(tienda('Lidl'))
      expect(within(hoja()).queryByText(/^Lo sé por lo que apuntas/)).not.toBeInTheDocument()
    })

    describe('los sitios cerca', () => {
      const AQUI = { lat: 40.4168, lon: -3.7038, metros: 30 }
      const CERCA = [
        { name: 'Lidl', metres: 342, lat: 40.41, lon: -3.7 },
        { name: 'Mercadona', metres: 612, lat: 40.42, lon: -3.7 },
        { name: 'Mercado de abastos', metres: 1240, lat: 40.43, lon: -3.7 },
      ]
      const abrir = async (shops = []) => {
        con(shops)
        await userEvent.click(await fila('Dónde compras'))
      }
      const buscar = () => userEvent.click(within(hoja()).getByRole('button', { name: 'Buscar sitios cerca' }))
      const filas = () => [...hoja().querySelectorAll('.tu-tiendas-fila')].map((f) => f.textContent)

      beforeEach(() => {
        locate.mockResolvedValue(AQUI)
        tiendasCerca.mockResolvedValue(CERCA)
      })

      it('buscar cambia la lista por lo que hay cerca, con su distancia', async () => {
        await abrir()
        expect(locate).not.toHaveBeenCalled()
        await buscar()
        expect(await within(hoja()).findByTestId('mapa')).toBeInTheDocument()
        expect(tiendasCerca).toHaveBeenCalledExactlyOnceWith(AQUI, [])
        expect(filas()).toEqual(['Lidl350 m', 'Mercadona600 m', 'Mercado de abastos1,2 km'])
      })

      it('mientras busca, la lista guarda el sitio de las que van a salir', async () => {
        let llega
        tiendasCerca.mockReturnValue(new Promise((r) => (llega = r)))
        await abrir()
        await buscar()
        await within(hoja()).findByTestId('mapa')
        expect(filas()).toEqual([])
        expect(hoja().querySelectorAll('.tu-tiendas-hueco')).toHaveLength(5)
        llega(CERCA)
        expect(await within(hoja()).findByText('350 m')).toBeInTheDocument()
        expect(hoja().querySelectorAll('.tu-tiendas-hueco')).toHaveLength(0)
      })

      it('marcar en el mapa marca en la lista, y se guarda igual', async () => {
        await abrir()
        await buscar()
        await userEvent.click(await within(hoja()).findByRole('button', { name: 'Chincheta Mercadona' }))
        expect(tienda('Mercadona')).toHaveAttribute('aria-pressed', 'true')
        expect(tienda('Mercadona')).toHaveTextContent('Principal')
        await salir()
        expect(api.saveTargetProfile).toHaveBeenCalledExactlyOnceWith({ shops: ['Mercadona'] })
      })

      it('la tuya que no está cerca sigue en la lista, delante', async () => {
        await abrir(['Eroski'])
        await buscar()
        await within(hoja()).findByText('350 m')
        expect(filas()[0]).toBe('EroskiPrincipal')
      })

      it('con el permiso ya dado, busca solo al abrir', async () => {
        canLocate.mockResolvedValue(true)
        await abrir()
        expect(await within(hoja()).findByText('350 m')).toBeInTheDocument()
        expect(within(hoja()).queryByRole('button', { name: 'Buscar sitios cerca' })).not.toBeInTheDocument()
      })

      it('con la ubicación aproximada no se inventa la distancia', async () => {
        locate.mockResolvedValue({ ...AQUI, metros: 2000 })
        await abrir()
        await buscar()
        await within(hoja()).findByRole('button', { name: 'Chincheta Lidl' })
        expect(filas()).toEqual(['Lidl', 'Mercadona', 'Mercado de abastos'])
      })

      it('sin permiso, el mapa se acerca a mano y se busca en esa zona', async () => {
        locate.mockResolvedValue(null)
        await abrir()
        await buscar()
        expect(await within(hoja()).findByText('Sin tu ubicación, acerca el mapa a tu zona o elige de la lista.')).toBeInTheDocument()
        expect(tienda('Carrefour')).toBeInTheDocument()
        await userEvent.click(await within(hoja()).findByRole('button', { name: 'Buscar en esta zona' }))
        expect(tiendasCerca).toHaveBeenCalledExactlyOnceWith({ lat: 40, lon: -2 }, [])
        await waitFor(() => expect(filas()).toEqual(['Lidl', 'Mercadona', 'Mercado de abastos']))
      })

      it('si la búsqueda falla, se dice, queda la lista y se puede reintentar', async () => {
        tiendasCerca.mockRejectedValueOnce(new Error('503'))
        await abrir()
        await buscar()
        expect(await within(hoja()).findByText('No se ha podido buscar cerca. Puedes elegir de la lista.')).toBeInTheDocument()
        expect(tienda('Carrefour')).toBeInTheDocument()
        await userEvent.click(within(hoja()).getByRole('button', { name: 'Reintentar' }))
        expect(await within(hoja()).findByText('350 m')).toBeInTheDocument()
      })

      it('sin ubicación posible, el botón sigue ahí', async () => {
        locate.mockRejectedValue(new Error('apagada'))
        await abrir()
        await buscar()
        expect(await within(hoja()).findByText(/^No se ha podido buscar cerca/)).toBeInTheDocument()
        expect(within(hoja()).getByRole('button', { name: 'Buscar sitios cerca' })).toBeEnabled()
      })

      it('si no hay nada cerca, lo dice y deja la lista de partida', async () => {
        tiendasCerca.mockResolvedValue([])
        await abrir()
        await buscar()
        expect(
          await within(hoja()).findByText('No he encontrado sitios cerca. Elige de la lista o escribe el tuyo.'),
        ).toBeInTheDocument()
        expect(tienda('Carrefour')).toBeInTheDocument()
      })
    })

    it('si no se guarda, lo dice en Ajustes y vuelve lo de antes', async () => {
      con(['Mercadona'])
      api.saveTargetProfile.mockRejectedValue(new Error('500'))
      await userEvent.click(await fila('Dónde compras'))
      await userEvent.click(tienda('Lidl'))
      await salir()
      const ajustes = screen.getByRole('region', { name: 'Ajustes' })
      expect(await within(ajustes).findByRole('alert')).toHaveTextContent('No se ha podido guardar')
      expect(await fila('Dónde compras')).toHaveTextContent(/Mercadona$/)
    })
  })

  describe('Ajustes', () => {
    it('el descanso entre series se elige aquí y se recuerda', async () => {
      renderPerfil()
      const descanso = await grupo('Descanso')
      expect(within(descanso).getAllByRole('button').map((b) => b.textContent)).toEqual(['Sin', '60 s', '90 s', '120 s'])
      // 90 s si nunca se eligió nada.
      expect(within(descanso).getByRole('button', { name: '90 s' })).toHaveAttribute('aria-pressed', 'true')
      await userEvent.click(within(descanso).getByRole('button', { name: '120 s' }))
      expect(within(descanso).getByRole('button', { name: '120 s' })).toHaveAttribute('aria-pressed', 'true')
      expect(localStorage.getItem('fitit_rest_seconds')).toBe('120')
    })

    describe('Descarga', () => {
      beforeEach(() => {
        vi.useFakeTimers({ shouldAdvanceTime: true })
        vi.setSystemTime(new Date(2026, 6, 22, 12)) // miércoles, semana del 20 jul
      })
      afterEach(() => vi.useRealTimers())

      it('marca la semana en curso, por su lunes, y dice cuál es', async () => {
        renderPerfil()
        const descarga = await grupo('Descarga')
        expect(screen.getByText('Esta semana, 20–26 jul')).toBeInTheDocument()
        expect(within(descarga).getByRole('button', { name: 'No' })).toHaveAttribute('aria-pressed', 'true')
        await userEvent.click(within(descarga).getByRole('button', { name: 'Sí' }))
        expect(JSON.parse(localStorage.getItem('fitit_deload_weeks'))).toEqual(['2026-07-20'])
        expect(within(descarga).getByRole('button', { name: 'Sí' })).toHaveAttribute('aria-pressed', 'true')
      })

      it('se quita igual que se pone, y no toca otras semanas', async () => {
        localStorage.setItem('fitit_deload_weeks', JSON.stringify(['2026-06-01', '2026-07-20']))
        renderPerfil()
        await userEvent.click(within(await grupo('Descarga')).getByRole('button', { name: 'No' }))
        expect(JSON.parse(localStorage.getItem('fitit_deload_weeks'))).toEqual(['2026-06-01'])
      })
    })

    it('el tema se elige aquí, se aplica al momento y se recuerda', async () => {
      window.matchMedia = vi.fn(() => ({ matches: false, addEventListener() {}, removeEventListener() {} }))
      delete document.documentElement.dataset.theme
      renderPerfil()
      const tema = await grupo('Tema')
      // Sin elegir nada, sigue al móvil.
      expect(within(tema).getByRole('button', { name: 'Móvil' })).toHaveAttribute('aria-pressed', 'true')
      await userEvent.click(within(tema).getByRole('button', { name: 'Oscuro' }))
      expect(document.documentElement.dataset.theme).toBe('dark')
      expect(localStorage.getItem('fitit_theme')).toBe('dark')
      await userEvent.click(within(tema).getByRole('button', { name: 'Móvil' }))
      expect(document.documentElement.dataset.theme).toBe('light')
      expect(localStorage.getItem('fitit_theme')).toBe('system')
    })
  })

  describe('Sin conexión', () => {
    beforeEach(() => {
      guardarTu({ perfil: PERFIL, yo: YO, fases: FASES })
      sinRed()
    })

    it('se ve todo, y sólo se toca lo del móvil', async () => {
      renderPerfil()
      expect(await screen.findByText('Sin conexión')).toBeInTheDocument()
      expect(screen.getByText('2230')).toBeInTheDocument()
      expect(screen.getByText('Bajar · desde el 27 de julio')).toBeInTheDocument()
      for (const texto of ['190 cm', '1996', 'Hombre', '10.000']) expect(screen.getByText(texto)).toBeInTheDocument()

      for (const name of [/^Bajar/, /^Objetivo diario/, /^Altura/, /^Año/, /^Meta de pasos/, 'Mujer']) {
        expect(screen.queryByRole('button', { name })).not.toBeInTheDocument()
      }
      await userEvent.click(within(await grupo('Descanso')).getByRole('button', { name: '60 s' }))
      expect(localStorage.getItem('fitit_rest_seconds')).toBe('60')
    })

    it('al volver la red se pone al día solo', async () => {
      renderPerfil()
      await screen.findByText('Sin conexión')
      api.getTargetProfile.mockResolvedValue({ ...PERFIL, objetivo_kcal: 2100 })
      api.getMe.mockResolvedValue(YO)
      api.getPhases.mockResolvedValue(FASES)
      act(() => window.dispatchEvent(new Event('online')))
      expect(await screen.findByText('2100')).toBeInTheDocument()
      expect(screen.queryByText('Sin conexión')).not.toBeInTheDocument()
      expect(leerTu().perfil.objetivo_kcal).toBe(2100)
    })
  })

  it('si falla el servidor, se ve lo último y se puede reintentar', async () => {
    guardarTu({ perfil: PERFIL, yo: YO, fases: FASES })
    api.getTargetProfile.mockRejectedValue(Object.assign(new Error(), { status: 500 }))
    renderPerfil()
    expect(await screen.findByText('No se ha podido actualizar')).toBeInTheDocument()
    expect(screen.getByText('2230')).toBeInTheDocument()
    api.getTargetProfile.mockResolvedValue(PERFIL)
    await userEvent.click(screen.getByRole('button', { name: 'Reintentar' }))
    await waitFor(() => expect(screen.queryByText('No se ha podido actualizar')).not.toBeInTheDocument())
  })

  // La ODbL de Open Food Facts y la Licence Ouverte de Ciqual piden citar la
  // fuente. Al pie, a un toque.
  it('«De dónde salen los alimentos» cita las fuentes con su licencia', async () => {
    renderPerfil()
    await userEvent.click(await screen.findByRole('button', { name: 'De dónde salen los alimentos' }))
    const hoja = screen.getByRole('dialog', { name: 'De dónde salen los alimentos' })
    expect(hoja).toHaveTextContent('Ciqual, de ANSES (Licence Ouverte 2.0)')
    expect(hoja).toHaveTextContent('Open Food Facts (ODbL)')
    expect(within(hoja).getByRole('link', { name: 'Ciqual' })).toHaveAttribute('href', 'https://ciqual.anses.fr')
    expect(within(hoja).getByRole('link', { name: 'Open Food Facts' })).toHaveAttribute('href', 'https://world.openfoodfacts.org')
  })

  it('«Salir» cierra la sesión', async () => {
    const onLogout = vi.fn()
    renderPerfil({ onLogout })
    await userEvent.click(await screen.findByRole('button', { name: /^salir$/i }))
    expect(onLogout).toHaveBeenCalled()
  })
})
