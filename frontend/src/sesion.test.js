// La sesión caduca a los siete días de no usarla (backend: `POST /auth/renew`).
// Aquí, cuándo se renueva y qué no puede pisar.
import { renewSession } from './api.js'
import { clearToken, getToken, setToken } from './auth.js'
import { renuevaSesion } from './sesion.js'

vi.mock('./api.js')

const HORA = 60 * 60 * 1000

describe('renuevaSesion', () => {
  beforeEach(() => {
    localStorage.clear()
    vi.resetAllMocks()
    vi.useFakeTimers({ now: new Date('2026-12-25T10:00:00') })
    renewSession.mockResolvedValue('tok-nuevo')
  })
  afterEach(() => vi.useRealTimers())

  it('recién entrado no pregunta; al día siguiente, sí, y guarda la nueva', async () => {
    setToken('tok')
    expect(await renuevaSesion()).toBeNull()
    expect(renewSession).not.toHaveBeenCalled()

    vi.advanceTimersByTime(25 * HORA)
    expect(await renuevaSesion()).toBe('tok-nuevo')
    expect(getToken()).toBe('tok-nuevo')

    // Una vez al día basta: la siguiente apertura no vuelve a preguntar.
    expect(await renuevaSesion()).toBeNull()
    expect(renewSession).toHaveBeenCalledTimes(1)
  })

  it('una sesión de antes de esta versión, sin fecha, se renueva al abrir', async () => {
    localStorage.setItem('fitit_token', 'tok-viejo')
    expect(await renuevaSesion()).toBe('tok-nuevo')
  })

  it('sin sesión no hay nada que renovar', async () => {
    expect(await renuevaSesion()).toBeNull()
    expect(renewSession).not.toHaveBeenCalled()
  })

  it('si falla, la de ahora sigue valiendo y se reintenta otro rato', async () => {
    localStorage.setItem('fitit_token', 'tok')
    renewSession.mockRejectedValueOnce(new TypeError('Failed to fetch'))
    expect(await renuevaSesion()).toBeNull()
    expect(getToken()).toBe('tok')
    expect(await renuevaSesion()).toBe('tok-nuevo')
  })

  // Salir mientras viaja la petición no puede volver a meterte.
  it('no resucita una sesión que has cerrado entretanto', async () => {
    localStorage.setItem('fitit_token', 'tok')
    const pendiente = renuevaSesion()
    clearToken()
    expect(await pendiente).toBeNull()
    expect(getToken()).toBeNull()
  })
})
