import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import * as api from './api.js'
import FaseTu from './FaseTu.jsx'

// E4.5 (#477): la fase en Tú (19C). Una fila «Fase · Bajar · desde 1 dic» que
// abre un menú: las tres fases y «Cambiar el inicio…».
vi.mock('./api.js')

const FASE = { kind: 'cut', started_on: '2026-12-01', ended_on: null, days: 12 }

beforeEach(() => {
  vi.clearAllMocks()
  vi.mocked(api.getPhases).mockResolvedValue({ current: FASE, previous: [{ ...FASE, kind: 'maintain', started_on: '2026-07-27' }] })
  vi.mocked(api.startPhase).mockImplementation(async (kind, startedOn) => ({
    current: { ...FASE, kind, started_on: startedOn ?? '2026-12-12' },
    previous: [],
  }))
})

const fila = () => screen.getByRole('button', { name: /^Fase/ })

describe('La fase en Tú (19C)', () => {
  it('dice la fase y desde cuándo', async () => {
    render(<FaseTu />)
    expect(await screen.findByText('Bajar · desde 1 dic')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Tu fase' })).toBeInTheDocument()
  })

  it('cambiar de fase son dos toques: la fila y la fase', async () => {
    const onCambio = vi.fn()
    render(<FaseTu onCambio={onCambio} />)
    await screen.findByText('Bajar · desde 1 dic')
    await userEvent.click(fila())
    const menu = screen.getByRole('menu', { name: 'Fase' })
    expect(within(menu).getByRole('menuitemradio', { name: 'Bajar' })).toHaveAttribute('aria-checked', 'true')
    expect(within(menu).getAllByRole('menuitemradio').map((b) => b.textContent.replace('✓', ''))).toEqual(['Bajar', 'Mantener', 'Volumen'])

    await userEvent.click(within(menu).getByRole('menuitemradio', { name: 'Volumen' }))
    expect(api.startPhase).toHaveBeenCalledWith('gain')
    expect(screen.queryByRole('menu')).not.toBeInTheDocument()
    expect(await screen.findByText('Volumen · desde 12 dic')).toBeInTheDocument()
    expect(onCambio).toHaveBeenCalled()
  })

  it('elegir la que ya rige sólo cierra el menú', async () => {
    render(<FaseTu />)
    await screen.findByText('Bajar · desde 1 dic')
    await userEvent.click(fila())
    await userEvent.click(screen.getByRole('menuitemradio', { name: 'Bajar' }))
    expect(api.startPhase).not.toHaveBeenCalled()
    expect(screen.queryByRole('menu')).not.toBeInTheDocument()
  })

  it('«Cambiar el inicio…» mueve el inicio de la misma fase', async () => {
    render(<FaseTu />)
    await screen.findByText('Bajar · desde 1 dic')
    await userEvent.click(fila())
    await userEvent.click(screen.getByRole('menuitem', { name: 'Cambiar el inicio…' }))
    const fecha = screen.getByLabelText('Inicio de la fase')
    expect(fecha).toHaveValue('2026-12-01')
    // No antes de que empezara la anterior, ni después de hoy.
    expect(fecha).toHaveAttribute('min', '2026-07-28')
    await userEvent.clear(fecha)
    await userEvent.type(fecha, '2026-11-25')
    await userEvent.tab()
    expect(api.startPhase).toHaveBeenCalledWith('cut', '2026-11-25')
    expect(await screen.findByText('Bajar · desde 25 nov')).toBeInTheDocument()
  })

  it('sin fase: «Sin elegir», y el menú sin «Cambiar el inicio…»', async () => {
    vi.mocked(api.getPhases).mockResolvedValue({ current: null, previous: [] })
    render(<FaseTu />)
    expect(await screen.findByText('Sin elegir')).toBeInTheDocument()
    await userEvent.click(fila())
    expect(screen.queryByRole('menuitem', { name: 'Cambiar el inicio…' })).not.toBeInTheDocument()
    expect(screen.getAllByRole('menuitemradio').every((b) => b.getAttribute('aria-checked') === 'false')).toBe(true)
  })
})
