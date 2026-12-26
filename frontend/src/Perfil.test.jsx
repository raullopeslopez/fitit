import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import Perfil from './Perfil.jsx'
import * as api from './api.js'
import { guardarTu, leerTu } from './tuGuardado.js'
import { publishStepsGoal } from './widgetSummary.js'

vi.mock('./api.js')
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
const PROPUESTA = { kcal: 2314, expenditure: 2864, source: 'formula', days: 0, missing: [], steps_per_day: 7089 }
const FASES = { current: { kind: 'cut', started_on: '2026-07-27', ended_on: null, days: 100 }, previous: [] }

// Tú (#537): la fase, el objetivo y todo lo que se corrige, en una pantalla.
const renderPerfil = (props = {}) => render(<Perfil onLogout={() => {}} {...props} />)

// Una fila que abre su hoja, por su etiqueta: su nombre accesible la lleva delante.
const fila = (label) => screen.findByRole('button', { name: new RegExp(`^${label}`) })
const grupo = (name) => screen.findByRole('group', { name })
const tarjeta = async () => (await screen.findByRole('button', { name: /^Ver la cuenta/ })).closest('.tu-propuesta')

// Salir de la hoja del año: no hay «Guardar», cerrarla guarda. Escape es el
// Atrás de Android; el fondo, el toque fuera.
const salir = () => userEvent.keyboard('{Escape}')
const tocarFondo = () => userEvent.click(document.querySelector('.sheet-scrim'))

const sinRed = () => {
  for (const f of ['getTargetProfile', 'getMe', 'getTargetProposal', 'getPhases']) api[f].mockRejectedValue(new TypeError('Failed to fetch'))
}

describe('Tú', () => {
  beforeEach(() => {
    vi.resetAllMocks()
    localStorage.clear()
    api.getMe.mockResolvedValue(YO)
    api.getPhases.mockResolvedValue(FASES)
    api.getTargetProfile.mockResolvedValue(PERFIL)
    api.saveTargetProfile.mockResolvedValue(PERFIL)
    api.getTargetProposal.mockResolvedValue(PROPUESTA)
  })

  it('la fase, el objetivo con sus macros y dos grupos: tus datos y ajustes', async () => {
    renderPerfil()

    expect(await screen.findByText('2230')).toBeInTheDocument()
    expect(screen.getByText('kcal al día')).toBeInTheDocument()
    expect(screen.getByText('Proteína 180 g · Hidratos 220 g · Grasa 70 g')).toBeInTheDocument()
    expect(screen.getByText('Bajar · desde el 27 de julio')).toBeInTheDocument()
    expect(screen.getAllByRole('heading', { level: 2 }).map((h) => h.textContent)).toEqual(['Tus datos', 'Ajustes'])
  })

  it('lo que sobraba ya no está: iniciales, sitios, peso meta y filas a la misma hoja', async () => {
    const { container } = renderPerfil()
    await screen.findByText('2230')

    expect(container.querySelector('.tu-avatar')).toBeNull()
    for (const name of [/Tus sitios/, /^Objetivo diario/, /^Propuesta/, /^Ritmo/, /^Peso meta/, 'Guardar']) {
      expect(screen.queryByRole('button', { name })).not.toBeInTheDocument()
    }
  })

  describe('El objetivo', () => {
    it('la propuesta dice de dónde sale, y se acepta con un toque', async () => {
      api.acceptTarget.mockResolvedValue({ ...PERFIL, objetivo_kcal: 2314 })
      renderPerfil()
      const t = await tarjeta()
      expect(t).toHaveTextContent('Hoy te propongo 2314')
      expect(t).toHaveTextContent('Gastas unas 2864 y quieres bajar 0,5 kg por semana')

      api.getTargetProfile.mockResolvedValue({ ...PERFIL, objetivo_kcal: 2314 })
      api.getMe.mockResolvedValue({ ...YO, objetivo_kcal: 2314, objetivo_hidratos: 241 })
      await userEvent.click(within(t).getByRole('button', { name: 'Aceptar 2314 kcal' }))

      expect(api.acceptTarget).toHaveBeenCalledWith(2314)
      expect(await screen.findByText('2314')).toBeInTheDocument()
      expect(await screen.findByText('Proteína 180 g · Hidratos 241 g · Grasa 70 g')).toBeInTheDocument()
      expect(screen.queryByRole('button', { name: /^Aceptar/ })).not.toBeInTheDocument()
      expect(await tarjeta()).toHaveTextContent('Hoy te propongo lo mismo')
    })

    it('un gasto medido no lleva «unas»', async () => {
      api.getTargetProposal.mockResolvedValue({ ...PROPUESTA, source: 'measured', days: 21 })
      renderPerfil()
      expect(await tarjeta()).toHaveTextContent('Gastas 2864 y quieres bajar 0,5 kg por semana')
    })

    it.each([
      [{ goal: 'gain', goal_rate: 0.25 }, 'quieres subir 0,25 kg por semana'],
      [{ goal: 'maintain', goal_rate: 0 }, 'quieres mantenerte'],
    ])('con %o dice «%s»', async (cambio, frase) => {
      api.getTargetProfile.mockResolvedValue({ ...PERFIL, ...cambio })
      renderPerfil()
      expect(await tarjeta()).toHaveTextContent(`Gastas unas 2864 y ${frase}`)
    })

    it('si no baja de 1.200, lo dice', async () => {
      api.getTargetProposal.mockResolvedValue({ ...PROPUESTA, kcal: 1200, floored: true })
      renderPerfil()
      expect(await tarjeta()).toHaveTextContent('Con ese ritmo saldría menos, pero no baja de 1.200 kcal')
    })

    it('al llegar al peso meta, propone mantener', async () => {
      api.getTargetProposal.mockResolvedValue({ ...PROPUESTA, plan: { reached: true, week: 9, weeks: 9 } })
      renderPerfil()
      expect(await tarjeta()).toHaveTextContent('Has llegado a tu peso meta: te propongo mantener')
    })

    // La regla del `NULL`: sin objetivo aceptado es una raya, y se dice.
    it('sin objetivo aceptado es «—», nunca cero', async () => {
      api.getTargetProfile.mockResolvedValue({ ...PERFIL, objetivo_kcal: null })
      api.getMe.mockResolvedValue({ id: 1, username: 'raul' })
      const { container } = renderPerfil()
      expect(await screen.findByText('Aún no has aceptado ninguno')).toBeInTheDocument()
      expect(container.querySelector('.tu-num')).toHaveTextContent('—')
      expect(screen.queryByText(/^Proteína/)).not.toBeInTheDocument()
    })

    it('un macro sin fijar es «—»', async () => {
      api.getMe.mockResolvedValue({ ...YO, objetivo_grasa: null })
      renderPerfil()
      expect(await screen.findByText('Proteína 180 g · Hidratos 220 g · Grasa —')).toBeInTheDocument()
    })

    it('si le falta algo, dice qué en vez de una cifra, y no hay qué aceptar', async () => {
      api.getTargetProposal.mockResolvedValue({ kcal: null, source: null, days: 0, missing: ['peso', 'altura'] })
      renderPerfil()
      const t = await tarjeta()
      expect(t).toHaveTextContent('Aún no puedo proponerte nada')
      expect(t).toHaveTextContent('Falta: peso, altura')
      expect(screen.queryByRole('button', { name: /^Aceptar/ })).not.toBeInTheDocument()
    })

    it('«Ver la cuenta y cambiarla» abre la hoja, y aceptar allí la cierra', async () => {
      api.acceptTarget.mockResolvedValue({ ...PERFIL, objetivo_kcal: 2314 })
      renderPerfil()
      await userEvent.click(await screen.findByRole('button', { name: 'Ver la cuenta y cambiarla' }))
      const hoja = await screen.findByRole('dialog', { name: 'Tu objetivo' })
      expect(api.acceptTarget).not.toHaveBeenCalled()
      await userEvent.click(within(hoja).getByRole('button', { name: /^Aceptar/ }))
      await waitFor(() => expect(api.acceptTarget).toHaveBeenCalledWith(2314))
      await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    })

    it('«Guardar» deja la hoja abierta con la cifra nueva', async () => {
      renderPerfil()
      await userEvent.click(await screen.findByRole('button', { name: 'Ver la cuenta y cambiarla' }))
      const hoja = await screen.findByRole('dialog', { name: 'Tu objetivo' })

      api.getTargetProposal.mockResolvedValue({ kcal: 2480, source: 'formula', days: 0, missing: [] })
      await userEvent.click(within(hoja).getByRole('button', { name: 'Volumen' }))
      await userEvent.click(within(hoja).getByRole('button', { name: 'Guardar' }))

      await waitFor(() => expect(api.saveTargetProfile).toHaveBeenCalled())
      expect(api.saveTargetProfile.mock.calls[0][0]).toMatchObject({ goal: 'gain' })
      expect(await within(hoja).findByText('2480')).toBeInTheDocument()
    })

    it('si no se puede aceptar, lo dice y se queda como estaba', async () => {
      api.acceptTarget.mockRejectedValue(Object.assign(new Error(), { status: 500 }))
      renderPerfil()
      await userEvent.click(await screen.findByRole('button', { name: 'Aceptar 2314 kcal' }))
      expect(await screen.findByRole('alert')).toHaveTextContent('No se ha podido aceptar')
      expect(screen.getByText('2230')).toBeInTheDocument()
    })
  })

  it('cambiar de fase cambia la línea y vuelve a pedir la propuesta', async () => {
    api.startPhase.mockResolvedValue({ current: { ...FASES.current, kind: 'maintain' }, previous: [FASES.current] })
    renderPerfil()
    await userEvent.click(await fila('Bajar'))
    api.getTargetProposal.mockResolvedValue({ ...PROPUESTA, kcal: 2864 })
    api.getPhases.mockResolvedValue({ current: { ...FASES.current, kind: 'maintain' }, previous: [FASES.current] })
    await userEvent.click(screen.getByRole('menuitemradio', { name: 'Mantener' }))
    expect(await fila('Mantener')).toBeInTheDocument()
    await waitFor(async () => expect(await tarjeta()).toHaveTextContent('Hoy te propongo 2864'))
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
      await waitFor(() => expect(api.getTargetProposal).toHaveBeenCalledTimes(2))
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

    it('la meta de pasos va de 500 en 500, dice lo que andas y se lo cuenta al widget', async () => {
      renderPerfil()
      await userEvent.click(await screen.findByRole('button', { name: /^Meta de pasos.*10\.000/ }))
      const hoja = screen.getByRole('dialog', { name: 'Meta de pasos' })
      expect(hoja).toHaveTextContent('Últimas 4 semanas, 7.089 al día')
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
      guardarTu({ perfil: PERFIL, yo: YO, propuesta: PROPUESTA, fases: FASES })
      sinRed()
    })

    it('se ve todo, y sólo se toca lo del móvil', async () => {
      renderPerfil()
      expect(await screen.findByText('Sin conexión')).toBeInTheDocument()
      expect(screen.getByText('2230')).toBeInTheDocument()
      expect(screen.getByText('Bajar · desde el 27 de julio')).toBeInTheDocument()
      expect(screen.getByText('Hoy te propongo 2314')).toBeInTheDocument()
      for (const texto of ['190 cm', '1996', 'Hombre', '10.000']) expect(screen.getByText(texto)).toBeInTheDocument()

      for (const name of [/^Bajar/, /^Aceptar/, /^Altura/, /^Año/, /^Meta de pasos/, 'Mujer']) {
        expect(screen.queryByRole('button', { name })).not.toBeInTheDocument()
      }
      await userEvent.click(within(await grupo('Descanso')).getByRole('button', { name: '60 s' }))
      expect(localStorage.getItem('fitit_rest_seconds')).toBe('60')
    })

    it('la cuenta se mira, sin nada que cambiar', async () => {
      renderPerfil()
      await screen.findByText('Sin conexión')
      await userEvent.click(screen.getByRole('button', { name: 'Ver la cuenta' }))
      const hoja = screen.getByRole('dialog', { name: 'Tu objetivo' })
      expect(within(hoja).getByRole('list', { name: 'La cuenta' })).toBeInTheDocument()
      expect(within(hoja).queryByRole('button')).not.toBeInTheDocument()
      expect(within(hoja).queryByRole('textbox')).not.toBeInTheDocument()
    })

    it('al volver la red se pone al día solo', async () => {
      renderPerfil()
      await screen.findByText('Sin conexión')
      api.getTargetProfile.mockResolvedValue({ ...PERFIL, objetivo_kcal: 2100 })
      api.getMe.mockResolvedValue(YO)
      api.getTargetProposal.mockResolvedValue(PROPUESTA)
      api.getPhases.mockResolvedValue(FASES)
      act(() => window.dispatchEvent(new Event('online')))
      expect(await screen.findByText('2100')).toBeInTheDocument()
      expect(screen.queryByText('Sin conexión')).not.toBeInTheDocument()
      expect(leerTu().perfil.objetivo_kcal).toBe(2100)
    })
  })

  it('si falla el servidor, se ve lo último y se puede reintentar', async () => {
    guardarTu({ perfil: PERFIL, yo: YO, propuesta: PROPUESTA, fases: FASES })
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
