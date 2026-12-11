import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { acceptTarget, getTargetProfile, getTargetProposal } from './api.js'
import ObjetivoLinea from './ObjetivoLinea.jsx'

vi.mock('./api.js')

const PROPUESTA = {
  kcal: 2569,
  source: 'formula',
  days: 0,
  missing: [],
  protein: 202,
  carbs: 280,
  fat: 71,
  floored: false,
}

beforeEach(() => {
  vi.clearAllMocks()
  getTargetProposal.mockResolvedValue(PROPUESTA)
  acceptTarget.mockResolvedValue({})
})

describe('La línea del objetivo en Comida', () => {
  // Con objetivo no hay línea: se acepta una vez y cada día lo copia. Decir a
  // diario el ritmo y la cifra hacía creer que había que calcularlo cada día.
  it('con objetivo no se dibuja', async () => {
    getTargetProfile.mockResolvedValue({ goal: 'cut', goal_rate: 0.5, objetivo_kcal: 2569 })
    const { container } = render(<ObjetivoLinea targetKcal={2230} onAccepted={() => {}} />)
    await waitFor(() => expect(getTargetProfile).toHaveBeenCalled())
    expect(container).toBeEmptyDOMElement()
  })

  // El caso que empezó todo: una propuesta calculada en Perfil, sin aceptar,
  // y Comida sin decir que faltaba nada. Se dice como invitación, no como falta.
  it('sin objetivo invita a calcularlo y abre la propuesta', async () => {
    getTargetProfile.mockResolvedValue({ goal: 'cut', goal_rate: 0.5 })
    const user = userEvent.setup()
    render(<ObjetivoLinea targetKcal={null} onAccepted={() => {}} />)

    await user.click(await screen.findByRole('button', { name: 'Calcula tu objetivo' }))

    const hoja = await screen.findByRole('dialog', { name: 'Tu objetivo' })
    expect(hoja).toHaveTextContent('2569')
  })

  it('accepting fixes the target, closes the sheet and tells Comida', async () => {
    getTargetProfile.mockResolvedValue({ goal: 'cut', goal_rate: 0.5 })
    const onAccepted = vi.fn()
    const user = userEvent.setup()
    render(<ObjetivoLinea targetKcal={null} onAccepted={onAccepted} />)

    await user.click(await screen.findByRole('button', { name: 'Calcula tu objetivo' }))
    await screen.findByRole('dialog', { name: 'Tu objetivo' })
    await user.click(screen.getByRole('button', { name: /^Aceptar/ }))

    expect(acceptTarget).toHaveBeenCalledWith(2569)
    await waitFor(() => expect(onAccepted).toHaveBeenCalledOnce())
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  // Un perfil que no llega no se come la invitación.
  it('survives a profile that fails to load', async () => {
    getTargetProfile.mockRejectedValue(new Error('offline'))
    render(<ObjetivoLinea targetKcal={null} onAccepted={() => {}} />)
    expect(await screen.findByRole('button', { name: 'Calcula tu objetivo' })).toBeInTheDocument()
  })
})
