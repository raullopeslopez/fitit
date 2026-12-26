import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { tap } from './platform/haptics.js'
import { HojaRueda, girar } from './Rueda.jsx'

vi.mock('./platform/haptics.js', () => ({ tap: vi.fn(), doble: vi.fn() }))

const ALTURA = { titulo: 'Altura', unidad: 'cm', min: 140, max: 220, paso: 1, valor: 190, nota: 'Ahora, 190 cm' }

function montar(props = {}) {
  const onPoner = vi.fn()
  const onClose = vi.fn()
  render(<HojaRueda {...ALTURA} {...props} onPoner={onPoner} onClose={onClose} />)
  return { onPoner, onClose, rueda: screen.getByRole('slider') }
}

// El giro con el dedo y dónde cae cada raya se miden en `browser/rueda`: aquí
// no hay maquetación.
describe('La rueda (#537)', () => {
  beforeEach(() => vi.clearAllMocks())

  it('empieza en el valor de ahora y dice sus extremos', () => {
    const { rueda } = montar()
    expect(rueda).toHaveAccessibleName('Altura')
    expect(rueda).toHaveAttribute('aria-valuenow', '190')
    expect(rueda).toHaveAttribute('aria-valuemin', '140')
    expect(rueda).toHaveAttribute('aria-valuemax', '220')
    expect(rueda).toHaveAttribute('aria-valuetext', '190 cm')
    expect(screen.getByText('Ahora, 190 cm')).toBeInTheDocument()
  })

  it('el botón dice lo que pone, y lo pone', async () => {
    const { onPoner, rueda } = montar()
    rueda.focus()
    await userEvent.keyboard('{ArrowRight}{ArrowRight}')
    await userEvent.click(screen.getByRole('button', { name: 'Poner 192 cm' }))
    expect(onPoner).toHaveBeenCalledWith(192)
  })

  it('vibra una vez por raya, y no contra el tope', async () => {
    const { rueda } = montar({ valor: 219 })
    rueda.focus()
    await userEvent.keyboard('{ArrowRight}')
    expect(tap).toHaveBeenCalledTimes(1)
    await userEvent.keyboard('{ArrowRight}{ArrowRight}')
    expect(rueda).toHaveAttribute('aria-valuenow', '220')
    expect(tap).toHaveBeenCalledTimes(1)
  })

  it('cerrarla sin tocar el botón no pone nada', async () => {
    const { onPoner, onClose, rueda } = montar()
    rueda.focus()
    await userEvent.keyboard('{ArrowRight}{Escape}')
    expect(onClose).toHaveBeenCalled()
    expect(onPoner).not.toHaveBeenCalled()
  })

  it('con decimales no arrastra restos de coma flotante, y se leen con coma', async () => {
    const { onPoner, rueda } = montar({ titulo: 'Peso', unidad: 'kg', min: 40, max: 160, paso: 0.1, valor: 97.8 })
    rueda.focus()
    await userEvent.keyboard('{ArrowRight}')
    await userEvent.click(screen.getByRole('button', { name: 'Poner 97,9 kg' }))
    expect(onPoner).toHaveBeenCalledWith(97.9)
  })

  it('los miles, con punto', () => {
    montar({ titulo: 'Meta de pasos', unidad: 'pasos', min: 1000, max: 100000, paso: 500, valor: 7500 })
    expect(screen.getByRole('button', { name: 'Poner 7.500 pasos' })).toBeInTheDocument()
  })

  it('un valor de fuera se queda en el extremo', () => {
    const { rueda } = montar({ valor: 90 })
    expect(rueda).toHaveAttribute('aria-valuenow', '140')
  })

  // El centro de la rueda, en (195, 275); 2,25 grados por raya.
  it('girar a la derecha baja y a la izquierda sube, según el ángulo', () => {
    const arriba = { x: 195, y: 64 }
    const enRaya = (n) => {
      const a = (n * 2.25 * Math.PI) / 180
      return { x: 195 + 211 * Math.sin(a), y: 275 - 211 * Math.cos(a) }
    }
    const centro = { x: 195, y: 275 }
    expect(girar(centro, arriba, enRaya(4))).toBeCloseTo(-4)
    expect(girar(centro, arriba, enRaya(-7))).toBeCloseTo(7)
  })
})
