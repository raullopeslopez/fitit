import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import Login from './Login.jsx'
import * as api from './api.js'

vi.mock('./api.js')

const conEstado = (status) => Object.assign(new Error('rejected'), { status })
const espera = () => new Promise(() => {})

// El sitio de Google, sin Google: quien prueba hace de quien elige cuenta.
const google = vi.hoisted(() => ({ pide: null, texto: null }))
vi.mock('./platform/googleIdentity.js', () => ({
  showGoogleSignIn: ({ onCredential, texto }) => {
    google.pide = onCredential
    google.texto = texto
    return () => {}
  },
}))

async function rellena(usuario, clave) {
  await userEvent.type(screen.getByLabelText('Usuario'), usuario)
  await userEvent.type(screen.getByLabelText('Contraseña'), clave)
  await userEvent.click(screen.getByRole('button', { name: 'Entrar' }))
}

describe('Login', () => {
  beforeEach(() => {
    vi.resetAllMocks()
    vi.stubEnv('VITE_GOOGLE_CLIENT_ID', 'fitit-test.apps.googleusercontent.com')
  })
  afterEach(() => {
    vi.useRealTimers()
    vi.unstubAllEnvs()
  })

  it('abre con el nombre de la app y Google; la contraseña, a un toque', async () => {
    render(<Login onAuthenticated={() => {}} />)
    expect(screen.getByRole('heading', { name: 'fitit' })).toBeInTheDocument()
    expect(google.pide).not.toBeNull()
    expect(screen.queryByLabelText('Usuario')).toBeNull()

    await userEvent.click(screen.getByRole('button', { name: 'Entrar con contraseña' }))
    // El toque que añade abrirla lo quita no tener que tocar el primer campo.
    expect(screen.getByLabelText('Usuario')).toHaveFocus()

    await userEvent.click(screen.getByRole('button', { name: 'Volver' }))
    expect(screen.getByRole('button', { name: 'Entrar con contraseña' })).toBeInTheDocument()
  })

  // Un build sin Google (desarrollo, una preview) sólo tiene una puerta: un
  // botón delante de ella no decidiría nada.
  it('sin Google, abre directamente en usuario y contraseña', () => {
    vi.stubEnv('VITE_GOOGLE_CLIENT_ID', '')
    render(<Login onAuthenticated={() => {}} />)
    expect(screen.getByLabelText('Usuario')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Volver' })).toBeNull()
  })

  describe('con contraseña', () => {
    beforeEach(() => vi.stubEnv('VITE_GOOGLE_CLIENT_ID', ''))

    it('entra y entrega el token', async () => {
      api.login.mockResolvedValue('tok-123')
      const onAuthenticated = vi.fn()
      render(<Login onAuthenticated={onAuthenticated} />)
      await rellena('raul', 's3cret')
      expect(api.login).toHaveBeenCalledWith('raul', 's3cret')
      await waitFor(() => expect(onAuthenticated).toHaveBeenCalledWith('tok-123'))
    })

    it('la contraseña se puede ver antes de enviarla', async () => {
      render(<Login onAuthenticated={() => {}} />)
      const clave = screen.getByLabelText('Contraseña')
      expect(clave).toHaveAttribute('type', 'password')
      await userEvent.click(screen.getByRole('button', { name: 'Ver la contraseña' }))
      expect(clave).toHaveAttribute('type', 'text')
      await userEvent.click(screen.getByRole('button', { name: 'Ocultar la contraseña' }))
      expect(clave).toHaveAttribute('type', 'password')
    })

    it('con un campo vacío no pregunta al servidor: te lleva a él', async () => {
      render(<Login onAuthenticated={() => {}} />)
      await userEvent.type(screen.getByLabelText('Usuario'), 'raul')
      await userEvent.click(screen.getByRole('button', { name: 'Entrar' }))
      expect(screen.getByLabelText('Contraseña')).toHaveFocus()
      expect(api.login).not.toHaveBeenCalled()
    })

    // Decía «Usuario o contraseña incorrectos» fallara lo que fallara, también
    // sin red: te ponía a repasar una contraseña que estaba bien.
    it.each([
      ['rechazada', conEstado(401), 'Usuario o contraseña incorrectos'],
      ['sin red', new TypeError('Failed to fetch'), 'Sin conexión. Inténtalo otra vez'],
      ['el servidor caído', conEstado(503), 'Fitit no responde. Inténtalo otra vez'],
    ])('%s, dice lo que ha pasado', async (_, error, aviso) => {
      api.login.mockRejectedValue(error)
      render(<Login onAuthenticated={() => {}} />)
      await rellena('raul', 'loquesea')
      expect(await screen.findByRole('alert')).toHaveTextContent(aviso)
      // Lo escrito sigue ahí, y al corregir se va el aviso.
      expect(screen.getByLabelText('Usuario')).toHaveValue('raul')
      await userEvent.type(screen.getByLabelText('Contraseña'), 'x')
      expect(screen.queryByRole('alert')).toBeNull()
    })
  })

  it('mientras espera lo dice, y no deja pedirlo dos veces', async () => {
    vi.stubEnv('VITE_GOOGLE_CLIENT_ID', '')
    api.login.mockImplementation(espera)
    render(<Login onAuthenticated={() => {}} />)
    await rellena('raul', 's3cret')
    expect(screen.getByRole('button', { name: 'Entrando…' })).toBeDisabled()
    expect(screen.queryByText('Puede tardar un minuto.')).toBeNull()
  })

  it('si el servidor estaba dormido, avisa de que tarda', () => {
    vi.useFakeTimers()
    api.googleLogin.mockImplementation(espera)
    render(<Login onAuthenticated={() => {}} />)
    act(() => void google.pide('id-token'))
    expect(screen.getByRole('button', { name: 'Entrando…' })).toBeDisabled()
    act(() => vi.advanceTimersByTime(4100))
    expect(screen.getByRole('status')).toHaveTextContent('Puede tardar un minuto.')
  })

  describe('con Google', () => {
    it('cambia la cuenta elegida por un token nuestro', async () => {
      api.googleLogin.mockResolvedValue('tok-google')
      const onAuthenticated = vi.fn()
      render(<Login onAuthenticated={onAuthenticated} />)
      await act(() => google.pide('id-token'))
      expect(api.googleLogin).toHaveBeenCalledWith('id-token')
      expect(onAuthenticated).toHaveBeenCalledWith('tok-google')
    })

    // Producción sólo abre cuentas nuevas a los emails de ALLOWED_EMAILS. Decir
    // «inténtalo otra vez» ahí te tiene repitiendo algo que no va a funcionar.
    it('una cuenta sin permiso: lo dice y ofrece otra', async () => {
      api.googleLogin.mockRejectedValue(conEstado(403))
      render(<Login onAuthenticated={() => {}} />)
      await act(() => google.pide('id-token'))
      expect(screen.getByRole('alert')).toHaveTextContent('Cuenta sin acceso')
      expect(google.texto).toBe('Usar otra cuenta de Google')
    })

    it.each([
      ['el selector falla', null, undefined, 'No se pudo entrar con Google. Inténtalo otra vez'],
      ['el servidor no la acepta', 'id', conEstado(401), 'No se pudo entrar con Google. Inténtalo otra vez'],
      ['sin red', 'id', new TypeError('Failed to fetch'), 'Sin conexión. Inténtalo otra vez'],
    ])('%s', async (_, credencial, error, aviso) => {
      if (error) api.googleLogin.mockRejectedValue(error)
      render(<Login onAuthenticated={() => {}} />)
      await act(() => google.pide(credencial))
      expect(screen.getByRole('alert')).toHaveTextContent(aviso)
    })
  })

  it('si te ha echado la sesión, lo dice y tranquiliza', () => {
    render(<Login onAuthenticated={() => {}} caducada />)
    expect(screen.getByRole('heading', { name: 'Sesión caducada' })).toBeInTheDocument()
    expect(screen.getByText('Tus series siguen guardadas.')).toBeInTheDocument()
  })

  // En producción el registro está cerrado: un formulario que acaba en un
  // rechazo son toques tirados.
  it.each([
    [false, 1],
    [true, 0],
  ])('«Crear cuenta» sólo fuera de producción (PROD=%s)', async (prod, cuantos) => {
    vi.stubEnv('PROD', prod)
    render(<Login onAuthenticated={() => {}} onSwitchToRegister={() => {}} />)
    await userEvent.click(screen.getByRole('button', { name: 'Entrar con contraseña' }))
    expect(screen.queryAllByRole('button', { name: 'Crear cuenta' })).toHaveLength(cuantos)
  })
})
