import { act, render, screen } from '@testing-library/react'
import { useState } from 'react'
import { afterEach, describe, expect, it } from 'vitest'

import { useAtras } from './useAtras.js'

// El marcador con su hoja encima: dos cosas abiertas, un solo gesto de atrás.
function Capa({ nombre, cerrar, children }) {
  useAtras(true, cerrar)
  return (
    <div>
      <p>{nombre}</p>
      <button type="button" onClick={cerrar}>{`Cerrar ${nombre}`}</button>
      {children}
    </div>
  )
}
function Dos() {
  const [marcador, setMarcador] = useState(true)
  const [hoja, setHoja] = useState(true)
  return (
    <>
      {marcador && <Capa nombre="marcador" cerrar={() => setMarcador(false)} />}
      {hoja && <Capa nombre="hoja" cerrar={() => setHoja(false)} />}
    </>
  )
}
const atras = () =>
  act(async () => {
    window.history.back()
    await new Promise((r) => setTimeout(r, 60))
  })
const quieta = () => act(() => new Promise((r) => setTimeout(r, 60)))

afterEach(quieta)

describe('el gesto de atrás', () => {
  it('cierra sólo lo de encima, y luego lo siguiente', async () => {
    render(<Dos />)
    await atras()
    expect(screen.queryByText('hoja')).toBeNull()
    expect(screen.getByText('marcador')).toBeVisible()
    await atras()
    expect(screen.queryByText('marcador')).toBeNull()
  })

  it('cerrar la de encima con su botón no cierra la de debajo', async () => {
    render(<Dos />)
    await act(async () => screen.getByText('Cerrar hoja').click())
    await quieta()
    expect(screen.getByText('marcador')).toBeVisible()
    await atras()
    expect(screen.queryByText('marcador')).toBeNull()
  })
})
