import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it, vi } from 'vitest'

import * as api from './api.js'
import Favorito, { favoritosPrimero } from './Favorito.jsx'

vi.mock('./api.js', () => ({ ponFavorito: vi.fn() }))
const red = vi.hoisted(() => ({ fuera: false }))
vi.mock('./platform/network.js', async (real) => ({ ...(await real()), isKnownOffline: () => red.fuera }))

beforeEach(() => {
  red.fuera = false
  api.ponFavorito.mockReset().mockResolvedValue(null)
})

it('un toque lo marca y otro lo quita', async () => {
  const onCambio = vi.fn()
  render(<Favorito que="alimento" id={6} favorito={false} onCambio={onCambio} />)
  const boton = screen.getByRole('button', { name: 'Favorito', pressed: false })
  await userEvent.click(boton)
  expect(boton).toHaveAttribute('aria-pressed', 'true')
  expect(api.ponFavorito).toHaveBeenLastCalledWith('alimento', 6, true)
  await waitFor(() => expect(onCambio).toHaveBeenLastCalledWith(true))
  await userEvent.click(boton)
  expect(boton).toHaveAttribute('aria-pressed', 'false')
  expect(api.ponFavorito).toHaveBeenLastCalledWith('alimento', 6, false)
})

it('si no se guarda, vuelve atrás y lo dice', async () => {
  const onCambio = vi.fn()
  api.ponFavorito.mockRejectedValue(new Error('500'))
  render(<Favorito que="plato" id={2} favorito={false} onCambio={onCambio} />)
  await userEvent.click(screen.getByRole('button', { name: 'Favorito' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('No se ha podido guardar.')
  expect(screen.getByRole('button', { name: 'Favorito' })).toHaveAttribute('aria-pressed', 'false')
  expect(onCambio).not.toHaveBeenCalled()
})

it('dos toques seguidos acaban como el último, aunque el primero tarde', async () => {
  let suelta
  api.ponFavorito.mockImplementationOnce(() => new Promise((r) => (suelta = r)))
  render(<Favorito que="plato" id={2} favorito={false} onCambio={() => {}} />)
  const boton = screen.getByRole('button', { name: 'Favorito' })
  await userEvent.click(boton)
  await userEvent.click(boton)
  expect(api.ponFavorito).toHaveBeenCalledTimes(1)
  await act(async () => suelta(null))
  await waitFor(() => expect(api.ponFavorito).toHaveBeenLastCalledWith('plato', 2, false))
  expect(boton).toHaveAttribute('aria-pressed', 'false')
})

it('sin conexión no se toca', () => {
  red.fuera = true
  render(<Favorito que="plato" id={2} favorito onCambio={() => {}} />)
  expect(screen.getByRole('button', { name: 'Favorito' })).toBeDisabled()
})

it('favoritos delante, luego lo más repetido y, a igualdad, como estaban', () => {
  const de = (id, favorite, times) => ({ id, favorite, times })
  const lista = [de('a', false, 1), de('b', false, 5), de('c', true, 0), de('d', false, 5), de('e', true, 3), de('f')]
  expect(favoritosPrimero(lista).map((x) => x.id)).toEqual(['e', 'c', 'b', 'd', 'a', 'f'])
  expect(lista[0].id).toBe('a')
})
