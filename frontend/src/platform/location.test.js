import { Geolocation } from '@capacitor/geolocation'

import { canLocate, locate } from './location.js'
import { isNative } from './native.js'

vi.mock('./native.js', () => ({ isNative: vi.fn() }))
vi.mock('@capacitor/geolocation', () => ({
  Geolocation: { checkPermissions: vi.fn(), requestPermissions: vi.fn(), getCurrentPosition: vi.fn() },
}))

const AQUI = { coords: { latitude: 40.4, longitude: -3.7, accuracy: 25 } }

describe('Dónde estás', () => {
  beforeEach(() => {
    vi.resetAllMocks()
    isNative.mockReturnValue(true)
    Geolocation.getCurrentPosition.mockResolvedValue(AQUI)
  })

  it('en el APK pide el permiso y luego la posición', async () => {
    Geolocation.requestPermissions.mockResolvedValue({ location: 'granted', coarseLocation: 'granted' })
    expect(await locate()).toEqual({ lat: 40.4, lon: -3.7, metros: 25 })
  })

  it('vale la ubicación aproximada', async () => {
    Geolocation.requestPermissions.mockResolvedValue({ location: 'denied', coarseLocation: 'granted' })
    expect(await locate()).toMatchObject({ lat: 40.4 })
  })

  it('decir que no es un null, no un error', async () => {
    Geolocation.requestPermissions.mockResolvedValue({ location: 'denied', coarseLocation: 'denied' })
    expect(await locate()).toBeNull()
    expect(Geolocation.getCurrentPosition).not.toHaveBeenCalled()
  })

  it('en el navegador no se pide aparte, y el «no» llega como código 1', async () => {
    isNative.mockReturnValue(false)
    Geolocation.getCurrentPosition.mockRejectedValue({ code: 1 })
    expect(await locate()).toBeNull()
    expect(Geolocation.requestPermissions).not.toHaveBeenCalled()
  })

  it('con la ubicación apagada, deja que Android ofrezca encenderla', async () => {
    Geolocation.requestPermissions.mockRejectedValue(new Error('OS-PLUG-GLOC-0007'))
    expect(await locate()).toMatchObject({ lat: 40.4 })
  })

  it('sin señal se lanza', async () => {
    Geolocation.requestPermissions.mockResolvedValue({ location: 'granted' })
    Geolocation.getCurrentPosition.mockRejectedValue({ code: 'OS-PLUG-GLOC-0010' })
    await expect(locate()).rejects.toMatchObject({ code: 'OS-PLUG-GLOC-0010' })
  })

  it('sabe si ya hay permiso, y un teléfono con la ubicación apagada es que no', async () => {
    Geolocation.checkPermissions.mockResolvedValue({ location: 'granted' })
    expect(await canLocate()).toBe(true)
    Geolocation.checkPermissions.mockRejectedValue(new Error('apagada'))
    expect(await canLocate()).toBe(false)
  })
})
