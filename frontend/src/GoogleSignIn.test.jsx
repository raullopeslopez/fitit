import { render, screen, waitFor } from '@testing-library/react'

import GoogleSignIn from './GoogleSignIn.jsx'

const CLIENT_ID = 'fitit-test.apps.googleusercontent.com'

// Stands in for the script Google would have loaded. `initialize` is where the
// page hands over its callback, so the tests keep hold of it: calling it is the
// only way to play the part of somebody tapping the button.
function fakeGis() {
  const calls = { initialize: null, renderButton: null, prompted: false }
  window.google = {
    accounts: {
      id: {
        initialize: (config) => {
          calls.initialize = config
        },
        renderButton: (element, options) => {
          calls.renderButton = { element, options }
          element.appendChild(document.createTextNode('Continuar con Google'))
        },
        prompt: () => {
          calls.prompted = true
        },
      },
    },
  }
  return calls
}

describe('GoogleSignIn', () => {
  beforeEach(() => {
    vi.resetAllMocks()
    vi.stubEnv('VITE_GOOGLE_CLIENT_ID', CLIENT_ID)
  })

  afterEach(() => {
    vi.unstubAllEnvs()
    delete window.google
  })

  it('renders nothing at all when no client id is configured', () => {
    vi.stubEnv('VITE_GOOGLE_CLIENT_ID', '')
    fakeGis()
    const { container } = render(<GoogleSignIn onCredential={() => {}} />)
    expect(container).toBeEmptyDOMElement()
  })

  it('hands Google the client id and draws the outline button', async () => {
    const calls = fakeGis()
    render(<GoogleSignIn onCredential={() => {}} />)

    await waitFor(() => expect(calls.initialize).not.toBeNull())
    expect(calls.initialize.client_id).toBe(CLIENT_ID)
    expect(calls.renderButton.options.theme).toBe('outline')
    expect(await screen.findByText(/continuar con google/i)).toBeInTheDocument()
  })

  it('offers One Tap so a returning account needs no tap at all', async () => {
    const calls = fakeGis()
    render(<GoogleSignIn onCredential={() => {}} />)
    await waitFor(() => expect(calls.prompted).toBe(true))
  })

  it('entrega la credencial a quien lo puso', async () => {
    const calls = fakeGis()
    const onCredential = vi.fn()
    render(<GoogleSignIn onCredential={onCredential} />)

    await waitFor(() => expect(calls.initialize).not.toBeNull())
    calls.initialize.callback({ credential: 'id-token-from-google' })
    expect(onCredential).toHaveBeenCalledWith('id-token-from-google')
  })

  // Google guarda la función que se le dio al principio; la pantalla cambia.
  it('avisa siempre a la última función, sin volver a pintar el botón', async () => {
    const calls = fakeGis()
    const [antes, ahora] = [vi.fn(), vi.fn()]
    const { rerender } = render(<GoogleSignIn onCredential={antes} />)
    await waitFor(() => expect(calls.initialize).not.toBeNull())
    const primera = calls.initialize
    rerender(<GoogleSignIn onCredential={ahora} />)
    expect(calls.initialize).toBe(primera)
    primera.callback({ credential: 'x' })
    expect(antes).not.toHaveBeenCalled()
    expect(ahora).toHaveBeenCalledWith('x')
  })
})
