// «¿Dónde sueles comprar?», al empezar (#566): sale una vez, a quien ni lo ha
// elegido ni lo dice su diario (eso lo decide el servidor, `ask_shops`).
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import App from './App.jsx'
import * as api from './api.js'
import { setToken } from './auth.js'
import { tiendasCerca } from './cerca.js'
import { canLocate, locate } from './platform/location.js'
import { setOpenWorkout } from './prefs.js'
import { leerTu } from './tuGuardado.js'

vi.mock('./api.js')
vi.mock('./cerca.js', async (real) => ({ ...(await real()), tiendasCerca: vi.fn() }))
vi.mock('./platform/location.js', () => ({ canLocate: vi.fn(), locate: vi.fn() }))
vi.mock('./Mapa.jsx', () => ({
  default: ({ tiendas, onAlternar }) => (
    <div data-testid="mapa">
      {tiendas.map((t) => (
        <button key={t.name} type="button" onClick={() => onAlternar(t.name)}>
          Chincheta {t.name}
        </button>
      ))}
    </div>
  ),
}))

const DIA = {
  date: '2026-07-15',
  entries: [],
  totals: { kcal: null, protein: null, fat: null, carbs: null, fiber: null },
  unknown: { kcal: 0, protein: 0, fat: 0, carbs: 0, fiber: 0 },
}
const SIN_SABER = { shops: [], shops_from_diary: false, ask_shops: true }
const AQUI = { lat: 40.4168, lon: -3.7038, metros: 30 }
const CERCA = [
  { name: 'Lidl', metres: 342, lat: 40.41, lon: -3.7 },
  { name: 'Mercadona', metres: 612, lat: 40.42, lon: -3.7 },
]

const pregunta = () => screen.findByRole('dialog', { name: '¿Dónde sueles comprar?' })
const noHay = () => expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
const boton = (name) => screen.getByRole('button', { name })
const tienda = (name) => screen.getByRole('button', { name: new RegExp(`^${name}`) })
const buscar = async () => {
  await pregunta()
  await userEvent.click(boton('Buscar sitios cerca'))
}

describe('La pregunta al empezar', () => {
  beforeEach(() => {
    vi.resetAllMocks()
    localStorage.clear()
    api.getFoodDay.mockResolvedValue(DIA)
    for (const f of ['usualExercises', 'myFoods', 'habitualFoods', 'getFoodWeek', 'listDishes', 'listDays', 'listExercises']) {
      api[f].mockResolvedValue([])
    }
    api.getPlan.mockResolvedValue(null)
    api.getTargetProfile.mockResolvedValue(SIN_SABER)
    api.saveTargetProfile.mockResolvedValue({})
    tiendasCerca.mockResolvedValue(CERCA)
    canLocate.mockResolvedValue(false)
    locate.mockResolvedValue(AQUI)
    setToken('tok')
  })

  it('sale al abrir, tapa la app y no pide la ubicación', async () => {
    // Ni con el permiso ya dado: se busca cuando lo tocas.
    canLocate.mockResolvedValue(true)
    render(<App />)
    const hoja = await pregunta()
    expect(within(hoja).getByText('Fitit usará los alimentos de esos sitios en tus recetas, tu semana y tu lista.')).toBeInTheDocument()
    expect(within(hoja).getAllByRole('button').map((b) => b.textContent)).toEqual(['Buscar sitios cerca', 'Ahora no'])
    expect(document.querySelector('.container')).toHaveAttribute('inert')
    expect(locate).not.toHaveBeenCalled()
  })

  it('no sale si el servidor ya lo sabe, y no lo vuelve a mirar', async () => {
    api.getTargetProfile.mockResolvedValue({ shops: ['Lidl'], shops_from_diary: true, ask_shops: false })
    const { unmount } = render(<App />)
    await waitFor(() => expect(leerTu().perfil?.ask_shops).toBe(false))
    noHay()
    unmount()
    render(<App />)
    await screen.findByRole('heading', { level: 1, name: /^Hoy/ })
    expect(api.getTargetProfile).toHaveBeenCalledOnce()
  })

  it('«Ahora no» la cierra, se guarda y no se repite', async () => {
    const { unmount } = render(<App />)
    await pregunta()
    await userEvent.click(boton('Ahora no'))
    noHay()
    expect(document.querySelector('.container')).not.toHaveAttribute('inert')
    expect(api.saveTargetProfile).toHaveBeenCalledExactlyOnceWith({ shops_asked: true })
    unmount()
    render(<App />)
    await screen.findByRole('heading', { level: 1, name: /^Hoy/ })
    noHay()
  })

  it('buscar, tocar una tienda y seguir: queda guardada', async () => {
    render(<App />)
    await buscar()
    expect(await screen.findByText('Elige uno o varios. El primero es el principal.')).toBeInTheDocument()
    expect(boton('Seguir')).toBeDisabled()
    await userEvent.click(await screen.findByRole('button', { name: 'Chincheta Mercadona' }))
    expect(tienda('Mercadona')).toHaveTextContent('Principal')
    await userEvent.click(boton('Seguir'))
    await waitFor(noHay)
    expect(api.saveTargetProfile).toHaveBeenCalledExactlyOnceWith({ shops: ['Mercadona'] })
    expect(leerTu().perfil).toMatchObject({ shops: ['Mercadona'], ask_shops: false })
  })

  it('mientras busca no hay tiendas que tocar', async () => {
    let llega
    tiendasCerca.mockReturnValue(new Promise((r) => (llega = r)))
    render(<App />)
    await buscar()
    expect(await screen.findByText('Buscando sitios cerca…')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Carrefour' })).not.toBeInTheDocument()
    llega(CERCA)
    expect(await screen.findByText('350 m')).toBeInTheDocument()
  })

  it('sin permiso se elige igual, de la lista', async () => {
    locate.mockResolvedValue(null)
    render(<App />)
    await buscar()
    expect(await screen.findByText('Sin tu ubicación, acerca el mapa a tu zona o elige de la lista.')).toBeInTheDocument()
    await userEvent.click(tienda('Carrefour'))
    await userEvent.click(boton('Seguir'))
    expect(api.saveTargetProfile).toHaveBeenCalledExactlyOnceWith({ shops: ['Carrefour'] })
  })

  it('una que no está se escribe, y «Seguir» la cuenta', async () => {
    render(<App />)
    await buscar()
    await userEvent.type(await screen.findByRole('textbox', { name: 'Otra tienda' }), 'Mercado de abastos')
    await userEvent.click(boton('Seguir'))
    expect(api.saveTargetProfile).toHaveBeenCalledExactlyOnceWith({ shops: ['Mercado de abastos'] })
  })

  it('con la ubicación apagada se elige igual y se puede reintentar', async () => {
    locate.mockRejectedValueOnce(new Error('apagada'))
    render(<App />)
    await buscar()
    expect(await screen.findByText('No se ha podido buscar cerca. Puedes elegir de la lista.')).toBeInTheDocument()
    expect(tienda('Carrefour')).toBeEnabled()
    await userEvent.click(boton('Reintentar'))
    expect(await screen.findByText('350 m')).toBeInTheDocument()
  })

  it('si no se guarda, lo dice y no pierde lo elegido', async () => {
    api.saveTargetProfile.mockRejectedValueOnce(new Error('500'))
    render(<App />)
    await buscar()
    await userEvent.click(await screen.findByRole('button', { name: 'Chincheta Lidl' }))
    await userEvent.click(boton('Seguir'))
    expect(await screen.findByRole('alert')).toHaveTextContent('No se ha podido guardar')
    expect(tienda('Lidl')).toHaveAttribute('aria-pressed', 'true')
    await userEvent.click(boton('Seguir'))
    await waitFor(noHay)
  })

  it('no se pone delante de lo que ya estás tocando', async () => {
    let llega
    api.getTargetProfile.mockReturnValue(new Promise((r) => (llega = r)))
    render(<App />)
    fireEvent.pointerDown(await screen.findByRole('heading', { level: 1, name: /^Hoy/ }))
    llega(SIN_SABER)
    await waitFor(() => expect(leerTu().perfil).toEqual(SIN_SABER))
    noHay()
  })

  it('ni de un entreno abierto', async () => {
    setOpenWorkout(12)
    api.getWorkout.mockResolvedValue({ id: 12, date: '2026-07-15', name: null, sets: [] })
    render(<App />)
    await waitFor(() => expect(leerTu().perfil).toEqual(SIN_SABER))
    noHay()
  })

  it('sin red no sale', async () => {
    api.getTargetProfile.mockRejectedValue(new TypeError('Failed to fetch'))
    render(<App />)
    await waitFor(() => expect(api.getTargetProfile).toHaveBeenCalled())
    noHay()
  })
})
