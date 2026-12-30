import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import * as api from './api.js'
import FaseTu from './FaseTu.jsx'
import { hoyIso } from './fases.js'

// La línea de fase (#537): «Bajar · desde el 1 de diciembre», que abre el menú
// 19C (E4.5, #477): las tres fases y «Cambiar el inicio…».
vi.mock('./api.js')

const FASE = { kind: 'cut', started_on: '2026-12-01', ended_on: null, days: 12 }
const FASES = { current: FASE, previous: [{ ...FASE, kind: 'maintain', started_on: '2026-07-27' }] }

beforeEach(() => {
  vi.clearAllMocks()
  vi.mocked(api.startPhase).mockImplementation(async (kind, startedOn) => ({
    current: { ...FASE, kind, started_on: startedOn ?? hoyIso() },
    previous: [],
  }))
})

const linea = () => screen.getByRole('button', { name: /^Bajar/ })

describe('La fase en Tú', () => {
  it('dice la fase y desde cuándo, en una línea', () => {
    render(<FaseTu fases={FASES} />)
    expect(linea()).toHaveTextContent('Bajar · desde el 1 de diciembre')
  })

  it('la que empieza hoy, «desde hoy»', () => {
    render(<FaseTu fases={{ current: { ...FASE, started_on: hoyIso() }, previous: [] }} />)
    expect(linea()).toHaveTextContent('Bajar · desde hoy')
  })

  it('cambiar de fase son dos toques: la línea y la fase', async () => {
    const onCambio = vi.fn()
    render(<FaseTu fases={FASES} onCambio={onCambio} />)
    await userEvent.click(linea())
    const menu = screen.getByRole('menu', { name: 'Fase' })
    expect(within(menu).getByRole('menuitemradio', { name: 'Bajar' })).toHaveAttribute('aria-checked', 'true')
    expect(within(menu).getAllByRole('menuitemradio').map((b) => b.textContent.replace('✓', ''))).toEqual(['Bajar', 'Mantener', 'Volumen'])

    await userEvent.click(within(menu).getByRole('menuitemradio', { name: 'Volumen' }))
    expect(api.startPhase).toHaveBeenCalledWith('gain')
    expect(screen.queryByRole('menu')).not.toBeInTheDocument()
    expect(onCambio).toHaveBeenCalledWith(expect.objectContaining({ current: expect.objectContaining({ kind: 'gain' }) }))
  })

  it('elegir la que ya rige sólo cierra el menú', async () => {
    render(<FaseTu fases={FASES} />)
    await userEvent.click(linea())
    await userEvent.click(screen.getByRole('menuitemradio', { name: 'Bajar' }))
    expect(api.startPhase).not.toHaveBeenCalled()
    expect(screen.queryByRole('menu')).not.toBeInTheDocument()
  })

  it('Escape cierra el menú y no cambia nada', async () => {
    render(<FaseTu fases={FASES} />)
    await userEvent.click(linea())
    await userEvent.keyboard('{Escape}')
    expect(screen.queryByRole('menu')).not.toBeInTheDocument()
    expect(api.startPhase).not.toHaveBeenCalled()
  })

  it('«Cambiar el inicio…» mueve el inicio de la misma fase', async () => {
    const onCambio = vi.fn()
    render(<FaseTu fases={FASES} onCambio={onCambio} />)
    await userEvent.click(linea())
    await userEvent.click(screen.getByRole('menuitem', { name: 'Cambiar el inicio…' }))
    const fecha = screen.getByLabelText('Inicio de la fase')
    expect(fecha).toHaveValue('2026-12-01')
    // No antes de que empezara la anterior, ni después de hoy.
    expect(fecha).toHaveAttribute('min', '2026-07-28')
    await userEvent.clear(fecha)
    await userEvent.type(fecha, '2026-11-25')
    await userEvent.tab()
    expect(api.startPhase).toHaveBeenCalledWith('cut', '2026-11-25')
    expect(onCambio).toHaveBeenCalled()
  })

  it('si no llega al servidor, lo dice', async () => {
    api.startPhase.mockRejectedValue(new Error('red'))
    const onFallo = vi.fn()
    render(<FaseTu fases={FASES} onFallo={onFallo} />)
    await userEvent.click(linea())
    await userEvent.click(screen.getByRole('menuitemradio', { name: 'Volumen' }))
    await vi.waitFor(() => expect(onFallo).toHaveBeenCalled())
  })

  it('sin fase: «Elegir fase», y el menú sin «Cambiar el inicio…»', async () => {
    render(<FaseTu fases={{ current: null, previous: [] }} />)
    await userEvent.click(screen.getByRole('button', { name: 'Elegir fase' }))
    expect(screen.queryByRole('menuitem', { name: 'Cambiar el inicio…' })).not.toBeInTheDocument()
    expect(screen.getAllByRole('menuitemradio').every((b) => b.getAttribute('aria-checked') === 'false')).toBe(true)
  })

  it('sin red se lee, y no se toca', () => {
    render(<FaseTu fases={FASES} sinRed />)
    expect(screen.getByText('Bajar · desde el 1 de diciembre')).toBeInTheDocument()
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })
})
