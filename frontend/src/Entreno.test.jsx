import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import * as api from './api.js'
import Entreno from './Entreno.jsx'
import { leerEntrenos, olvidarEntrenos } from './entrenosGuardados.js'
import { ESPERA_BORRAR_MS } from './useEntrenos.js'

// La pestaña Entreno (#526).
vi.mock('./api.js')
vi.mock('./platform/recorder.js', () => ({ canRecord: () => true, startRecording: vi.fn() }))

const HOY = '2026-12-25'
let id
const varias = (n, exercise_name, muscle_group, weight = 40, reps = 10, extra = {}) =>
  Array.from({ length: n }, () => ({ id: (id += 1), exercise_name, muscle_group, kind: 'strength', weight, reps, created_at: null, ...extra }))
const dia = (date, ...workouts) => ({ id: (id += 1), date, workouts: workouts.map((w) => ({ id: (id += 1), date, name: null, sets: [], blocks: [], ...w })) })
const CORRER = { id: 9001, kind: 'run', label: null, minutes: [45, 45], duration_exact: true, distance_km: 5, speed_kmh: null, incline_pct: null, note: null }

function historia() {
  id = 0
  return [
    dia('2026-12-21', { id: 130, name: 'Correr', blocks: [CORRER] }),
    dia('2026-12-18', { id: 129, sets: varias(5, 'Prensa', 'Cuádriceps') }),
    dia('2026-12-16', { id: 128, name: 'Fondos + Press', sets: [...varias(4, 'Fondos', 'Pecho', 0), ...varias(4, 'Press', 'Pecho', 50)] }),
    dia('2026-12-14', { id: 127, name: 'Espalda', sets: varias(4, 'Remo T', 'Espalda', 55) }),
    dia('2026-11-26', { id: 120, name: 'Pull', sets: varias(4, 'Remo T', 'Espalda', 50) }),
    dia('2026-10-30', { id: 110, name: 'Push', sets: varias(3, 'Press', 'Pecho', 45) }),
    dia('2025-10-01', { id: 90, name: 'Viejo', sets: varias(1, 'Press', 'Pecho', 40) }),
  ]
}

const enRed = (si) => vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(si)
const pinta = () => {
  const props = { onAbrir: vi.fn(), onApuntar: vi.fn().mockResolvedValue(), onRepetir: vi.fn().mockResolvedValue(), onIr: vi.fn() }
  return { user: userEvent.setup({ advanceTimers: vi.advanceTimersByTime }), ...props, ...render(<Entreno {...props} />) }
}
const fila = (nombre) => screen.getByRole('button', { name: new RegExp(`^[A-ZÁÉ]{3} \\d+ ?${nombre}`) })
const mantener = (el) => fireEvent.contextMenu(el)

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  vi.setSystemTime(new Date('2026-12-25T12:00:00'))
  vi.resetAllMocks()
  localStorage.clear()
  olvidarEntrenos()
  api.listDays.mockResolvedValue(historia())
  api.deleteWorkout.mockResolvedValue(null)
})
afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
})

describe('arriba: cuánto hace', () => {
  it('Pull, Push y Pierna, con los días desde el último', async () => {
    const { user, onIr } = pinta()
    await screen.findByText('Diciembre · 4 entrenos')
    const cuanto = screen.getByRole('button', { name: /^Por músculo/ })
    expect(cuanto).toHaveTextContent('Pull, hace 11 días Push, hace 9 días Pierna, hace 7 días')
    await user.click(cuanto)
    expect(onIr).toHaveBeenCalledWith('musculos')
    await user.click(screen.getByRole('button', { name: 'Ejercicios' }))
    expect(onIr).toHaveBeenCalledWith('ejercicio')
  })

  it('hoy y ayer se dicen; lo que no consta es una raya', async () => {
    id = 0
    api.listDays.mockResolvedValue([
      dia(HOY, { sets: varias(3, 'Remo T', 'Espalda') }),
      dia('2026-12-24', { sets: varias(3, 'Press', 'Pecho') }),
    ])
    pinta()
    await screen.findByText('Diciembre · 2 entrenos')
    expect(screen.getByRole('button', { name: /^Por músculo/ })).toHaveTextContent('Pull hoy Push ayer Pierna —')
  })
})

describe('la lista', () => {
  it('cada entreno: fecha, nombre, qué hiciste y cuánto; los del chat también', async () => {
    pinta()
    await screen.findByText('Diciembre · 4 entrenos')
    expect(fila('Correr')).toHaveTextContent('LUN 21Correr5 km45 min')
    expect(fila('Pecho')).toHaveTextContent('MIÉ 16PechoRécord · Fondos, Press8 series')
    expect(fila('Pull')).toHaveTextContent('Remo T4 series')
    expect(fila('Pull')).not.toHaveTextContent('Récord')
  })

  it('tocarla abre el entreno con lo que ya se sabe de él', async () => {
    const { user, onAbrir } = pinta()
    await screen.findByText('Diciembre · 4 entrenos')
    await user.click(fila('Espalda'))
    expect(onAbrir).toHaveBeenCalledWith(127, expect.objectContaining({ id: 127, date: '2026-12-14' }))
  })

  it('lo viejo va plegado por meses y años, y se abre en su sitio', async () => {
    const { user } = pinta()
    await screen.findByText('Antes')
    expect(screen.queryByText('Viejo')).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Octubre 1 entreno' }))
    expect(fila('Push')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: '2025 1 entreno' }))
    await user.click(screen.getByRole('button', { name: 'Octubre 2025 1 entreno' }))
    expect(fila('Viejo')).toBeInTheDocument()
  })
})

describe('apuntar', () => {
  it('sin entreno hoy: «Apuntar entreno», un toque', async () => {
    const { user, onApuntar } = pinta()
    await screen.findByText('Diciembre · 4 entrenos')
    await user.click(screen.getByRole('button', { name: 'Apuntar entreno' }))
    expect(onApuntar).toHaveBeenCalledWith(HOY, undefined)
  })

  it('a medias: «Seguir»; terminado o contado: «Añadir algo más»', async () => {
    id = 0
    const hace = (min) => new Date(Date.now() - min * 60000).toISOString()
    api.listDays.mockResolvedValue([dia(HOY, { id: 5, sets: varias(2, 'Remo T', 'Espalda', 40, 10, { created_at: hace(10) }) })])
    const uno = pinta()
    await uno.user.click(await screen.findByRole('button', { name: 'Seguir' }))
    expect(uno.onAbrir).toHaveBeenCalledWith(5, expect.objectContaining({ id: 5 }), undefined)
    uno.unmount()

    api.listDays.mockResolvedValue([dia(HOY, { id: 6, name: 'Correr', blocks: [CORRER] })])
    pinta()
    expect(await screen.findByRole('button', { name: 'Añadir algo más' })).toBeInTheDocument()
  })

  it('el micrófono la abre ya escuchando', async () => {
    const { user, onApuntar } = pinta()
    await screen.findByText('Diciembre · 4 entrenos')
    await user.click(screen.getByRole('button', { name: 'Dictar entreno' }))
    expect(onApuntar).toHaveBeenCalledWith(HOY, { dictar: true })
  })

  it('otro día: ayer y anteayer a un toque, y cualquier fecha hasta hoy', async () => {
    const { user, onApuntar, onAbrir } = pinta()
    await screen.findByText('Diciembre · 4 entrenos')
    await user.click(screen.getByRole('button', { name: 'Apuntar otro día' }))
    await user.click(screen.getByRole('menuitem', { name: 'Ayer' }))
    expect(onApuntar).toHaveBeenLastCalledWith('2026-12-24')
    await user.click(screen.getByRole('button', { name: 'Apuntar otro día' }))
    await user.click(screen.getByRole('menuitem', { name: 'Anteayer' }))
    expect(onApuntar).toHaveBeenLastCalledWith('2026-12-23')
    // Si ese día ya hay uno, se sigue ése.
    fireEvent.change(screen.getByLabelText('Fecha del entreno'), { target: { value: '2026-12-16' } })
    await waitFor(() => expect(onAbrir).toHaveBeenCalledWith(128, expect.objectContaining({ id: 128 })))
    expect(screen.getByLabelText('Fecha del entreno')).toHaveAttribute('max', HOY)
  })

  it('si no se puede abrir, lo dice', async () => {
    const { user, onApuntar } = pinta()
    onApuntar.mockRejectedValue(new Error('x'))
    await screen.findByText('Diciembre · 4 entrenos')
    await user.click(screen.getByRole('button', { name: 'Apuntar entreno' }))
    expect(await screen.findByText('No se ha podido abrir. Inténtalo otra vez')).toBeInTheDocument()
  })
})

describe('mantener pulsada una fila', () => {
  it('con el dedo quieto sale su menú, y soltar no la abre', async () => {
    const { onAbrir } = pinta()
    await screen.findByText('Diciembre · 4 entrenos')
    const el = fila('Espalda')
    fireEvent.pointerDown(el, { button: 0 })
    act(() => vi.advanceTimersByTime(500))
    expect(screen.getByRole('menu', { name: 'Espalda' })).toBeInTheDocument()
    fireEvent.pointerUp(el)
    fireEvent.click(el, { detail: 1 })
    expect(onAbrir).not.toHaveBeenCalled()
  })

  it('«Repetir hoy» sólo donde hay series que repetir', async () => {
    const { user, onRepetir } = pinta()
    await screen.findByText('Diciembre · 4 entrenos')
    mantener(fila('Correr'))
    expect(within(screen.getByRole('menu')).getAllByRole('menuitem').map((b) => b.textContent)).toEqual(['Borrar'])
    await user.keyboard('{Escape}')
    expect(screen.queryByRole('menu')).not.toBeInTheDocument()
    mantener(fila('Espalda'))
    await user.click(screen.getByRole('menuitem', { name: 'Repetir hoy' }))
    expect(onRepetir).toHaveBeenCalledWith(expect.objectContaining({ id: 127 }))
  })

  it('borrar se deshace, y hasta entonces no se ha borrado nada', async () => {
    const { user } = pinta()
    await screen.findByText('Diciembre · 4 entrenos')
    mantener(fila('Espalda'))
    await user.click(screen.getByRole('menuitem', { name: 'Borrar' }))
    expect(screen.getByText('Diciembre · 3 entrenos')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Deshacer' }))
    expect(screen.getByText('Diciembre · 4 entrenos')).toBeInTheDocument()
    await act(() => vi.advanceTimersByTimeAsync(ESPERA_BORRAR_MS + 100))
    expect(api.deleteWorkout).not.toHaveBeenCalled()
  })

  it('pasada la espera, borra ése y sólo ése', async () => {
    const { user } = pinta()
    await screen.findByText('Diciembre · 4 entrenos')
    mantener(fila('Espalda'))
    await user.click(screen.getByRole('menuitem', { name: 'Borrar' }))
    await act(() => vi.advanceTimersByTimeAsync(ESPERA_BORRAR_MS + 100))
    expect(api.deleteWorkout.mock.calls).toEqual([[127]])
    expect(api.deleteDay).not.toHaveBeenCalled()
    expect(leerEntrenos().some((w) => w.id === 127)).toBe(false)
  })

  it('si te vas antes, se borra al irte', async () => {
    const { user, unmount } = pinta()
    await screen.findByText('Diciembre · 4 entrenos')
    mantener(fila('Correr'))
    await user.click(screen.getByRole('menuitem', { name: 'Borrar' }))
    unmount()
    expect(api.deleteWorkout).toHaveBeenCalledWith(130)
  })

  it('si no se puede borrar, vuelve y lo dice', async () => {
    api.deleteWorkout.mockRejectedValue(Object.assign(new Error('x'), { status: 500 }))
    const { user } = pinta()
    await screen.findByText('Diciembre · 4 entrenos')
    mantener(fila('Pecho'))
    await user.click(screen.getByRole('menuitem', { name: 'Borrar' }))
    await act(() => vi.advanceTimersByTimeAsync(ESPERA_BORRAR_MS + 100))
    expect(screen.getByText('No se ha podido borrar')).toBeInTheDocument()
    expect(fila('Pecho')).toBeInTheDocument()
  })
})

describe('sin red, sin nada y mientras carga', () => {
  it('sin conexión enseña lo último guardado y lo dice', async () => {
    const antes = pinta()
    await screen.findByText('Diciembre · 4 entrenos')
    antes.unmount()
    enRed(false)
    api.listDays.mockRejectedValue(new TypeError('Failed to fetch'))
    const { user } = pinta()
    expect(fila('Espalda')).toBeInTheDocument()
    expect(await screen.findByText('Sin conexión')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Dictar necesita conexión' })).toBeDisabled()
    mantener(fila('Espalda'))
    await user.click(screen.getByRole('menuitem', { name: 'Borrar' }))
    expect(screen.getByText('Sin conexión no se puede borrar')).toBeInTheDocument()
    expect(fila('Espalda')).toBeInTheDocument()
  })

  it('en el móvil sólo se guardan los tres últimos meses, con sus récords', async () => {
    pinta()
    await screen.findByText('Diciembre · 4 entrenos')
    const guardado = JSON.parse(localStorage.getItem('fitit_entrenos'))
    expect(guardado.map((w) => w.id)).toEqual([130, 129, 128, 127, 120, 110])
    expect(guardado.find((w) => w.id === 127).record).toBe(true)
  })

  it('si falla y no hay nada guardado, lo dice y se reintenta', async () => {
    api.listDays.mockRejectedValueOnce(Object.assign(new Error('x'), { status: 500 }))
    const { user } = pinta()
    expect(await screen.findByText('No se han podido cargar tus entrenos')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Reintentar' }))
    expect(await screen.findByText('Diciembre · 4 entrenos')).toBeInTheDocument()
  })

  it('sin ningún entreno, dice cómo se hace', async () => {
    api.listDays.mockResolvedValue([])
    pinta()
    expect(await screen.findByText('Di lo que has hecho y queda apuntado.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Apuntar entreno' })).toBeInTheDocument()
  })

  it('si tarda, el esqueleto; nunca «vacío»', async () => {
    api.listDays.mockImplementation(() => new Promise(() => {}))
    const { container } = pinta()
    await act(() => vi.advanceTimersByTimeAsync(300))
    expect(container.querySelectorAll('.sk').length).toBeGreaterThan(0)
    expect(screen.queryByText('Di lo que has hecho y queda apuntado.')).not.toBeInTheDocument()
  })
})
